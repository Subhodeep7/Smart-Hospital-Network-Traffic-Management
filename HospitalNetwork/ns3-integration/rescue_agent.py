"""Public synthetic MQTT -> real-time ns-3 -> receiver evidence. Loopback management only."""
import csv
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import random
import signal
import shutil
import subprocess
import sys
import threading
import time
import tempfile
import uuid
import netanim_launcher

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'runtime/rescue-deps'))
import paho.mqtt.client as mqtt
from ml_adapter import Adapter, Bridge, RAW

CONFIG=ROOT/'runtime/rescue-mqtt.json'
if not CONFIG.exists():
    CONFIG.write_text(json.dumps({'broker':'broker.hivemq.com','port':1883,
        'topic':'hospital-qos-demo/'+uuid.uuid4().hex},indent=2))
SETTINGS=json.loads(CONFIG.read_text())

def percentile(values,q):
    values=sorted(values)
    return values[max(0,math.ceil(len(values)*q)-1)] if values else None

class Rescue:
    def __init__(self):
        self.lock=threading.RLock()
        self.process=None
        self.connected=False
        self.sensor_seen=0
        self.sensor_status={}
        self.state={'busy':False,'phase':'READY','runId':None,'error':None}
        self.readings={}
        self.events=[]
        self.telemetry=[]
        self.latest_queue={}
        self.enabled_at=None
        self.started=0
        self.source='wokwi'
        self.last_transit=None
        self.jitter=0
        self.last_receive=None
        self.last_good=None
        self.replay={"status":"READY","kind":"recorded replay","error":None}
        self.auto_replay=True
        self.folder=None
        saved=sorted((ROOT/'results').glob('rescue_*/rescue.json'),key=lambda p:p.stat().st_mtime,reverse=True)
        if saved:
            try:
                previous=json.loads(saved[0].read_text())
                self.state={k:previous.get(k) for k in ('phase','runId','error','duration','source')}
                self.state['busy']=False
                self.source=previous.get('source','wokwi')
                self.readings={r['seq']:r for r in previous.get('readings',[])}
                self.events=previous.get('events',[]);self.telemetry=previous.get('telemetry',[])
                self.latest_queue=previous.get('queue',{});self.enabled_at=previous.get('enabledAt')
                self.last_receive=previous.get('lastReceive');self.last_good=previous.get('lastGood')
                self.folder=saved[0].parent
            except (OSError,ValueError,KeyError):pass
        self.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='hospital-bridge-'+uuid.uuid4().hex[:12])
        self.client.on_connect=self.on_connect
        self.client.on_disconnect=self.on_disconnect
        self.client.on_message=self.on_message
        self.client.reconnect_delay_set(1,15)
        self.client.connect_async(SETTINGS['broker'],SETTINGS['port'],30)
        # Paho's loop_start uses TCP 127.0.0.1 for its wakeup socketpair, which
        # this machine's WSL VirtioProxy cannot reliably deliver. Its documented
        # blocking network loop works in our owned thread without that socketpair.
        self.mqtt_thread=threading.Thread(target=self.client.loop_forever,
            kwargs={'retry_first_connection':True},daemon=True)
        self.mqtt_thread.start()

    def on_connect(self,client,userdata,flags,reason,properties):
        with self.lock:self.connected=not reason.is_failure
        if self.connected:
            client.subscribe(SETTINGS['topic']+'/telemetry',qos=0)
            client.subscribe(SETTINGS['topic']+'/status',qos=0)

    def on_disconnect(self,client,userdata,flags,reason,properties):
        with self.lock:self.connected=False

    def on_message(self,client,userdata,message):
        if len(message.payload)>2048 or message.retain:return
        try:
            data=json.loads(message.payload)
            if not isinstance(data,dict):return
            if message.topic.endswith('/status'):
                if data.get('device')=='icu-esp32' and data.get('synthetic') is True:
                    with self.lock:self.sensor_seen=time.monotonic();self.sensor_status=data
            else:self.ingest(data,'wokwi')
        except (ValueError,TypeError,KeyError,RuntimeError,OSError):pass

    def embedded_event(self,data):
        if not isinstance(data,dict) or data.get('device')!='icu-esp32' or data.get('synthetic') is not True:
            raise ValueError('Only synthetic ICU sensor events are accepted')
        instance=data.get('instance')
        if not isinstance(instance,str) or not 1<=len(instance)<=80:raise ValueError('Sensor instance required')
        if data.get('type')=='status':
            with self.lock:self.sensor_seen=time.monotonic();self.sensor_status={**data,'transport':'embedded-serial'}
        elif data.get('type')=='reading':self.ingest(data,'embedded')
        else:raise ValueError('Unknown sensor event')
        return {'accepted':True}

    def command(self,command):
        if not self.process or self.process.poll() is not None:raise RuntimeError('Network simulator is not running')
        self.process.stdin.write(command+'\n');self.process.stdin.flush()

    def ingest(self,data,source):
        with self.lock:
            if not self.state['busy'] or self.source!=source or data.get('runId')!=self.state['runId']:return
            if self.state.get('instance') and data.get('instance')!=self.state['instance']:return
            seq=data.get('seq');temperature=data.get('temperature');humidity=data.get('humidity')
            if type(seq) is not int or not 0<=seq<=10000000 or seq in self.readings:return
            if data.get('synthetic') is not True or data.get('device')!='icu-esp32':return
            if any(type(v) not in (int,float) or not math.isfinite(v) for v in (temperature,humidity)):return
            if not -40<=temperature<=80 or not 0<=humidity<=100:return
            if len(self.readings)>=3600:return
            now=time.monotonic()
            if self.readings and now-self.last_ingest<.045:return
            self.last_ingest=now
            reading={k:data[k] for k in ('seq','temperature','humidity','device','synthetic')}
            reading.update(source=source,bridgeReceivedAt=datetime.now(timezone.utc).isoformat(),
                bridgeElapsed=now-self.started,status='BRIDGED; awaiting network injection')
            # A final MQTT reading can race with natural simulator completion.
            # Never let that expected boundary kill the MQTT network thread.
            if not self.process or self.process.poll() is not None:return
            try:self.command(f'READING {seq} {temperature} {humidity}')
            except (RuntimeError,OSError):return
            self.readings[seq]=reading

    def start(self,options):
        source=options.get('source','wokwi');duration=options.get('duration',120)
        auto_replay=options.get('openNetAnim',True)
        if type(auto_replay) is not bool:raise ValueError('openNetAnim must be true or false')
        if source not in ('wokwi','embedded','local') or type(duration) is not int or not 30<=duration<=180:
            raise ValueError('source must be wokwi/embedded/local and duration an integer 30..180')
        with self.lock:
            if self.state['busy']:raise RuntimeError('A rescue experiment is already running')
            if self.replay.get('status')=='LOADING':raise RuntimeError('Wait for NetAnim to finish loading')
            self.auto_replay=auto_replay
            self.replay={'status':'WAITING_FOR_TRACE','kind':'recorded replay','error':None}
            if source in ('wokwi','embedded') and (time.monotonic()-self.sensor_seen>8 or (source=='wokwi' and not self.connected)):
                raise RuntimeError('Start the configured Wokwi circuit first; waiting for its MQTT heartbeat')
            instance=options.get('instance')
            if instance is not None and (not isinstance(instance,str) or len(instance)>80):raise ValueError('Invalid sensor instance')
            if source in ('wokwi','embedded') and instance and self.sensor_status.get('instance')!=instance:raise RuntimeError('Waiting for this dashboard sensor heartbeat')
            run_id='rescue_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]
            self.saved_folder=ROOT/'results'/run_id;self.saved_folder.mkdir()
            # Per-packet XML/PCAP and CSV flushing on /mnt/c can stall real-time
            # simulation. Run on Linux tmp storage, then preserve all artifacts.
            folder=Path(tempfile.mkdtemp(prefix=run_id+'_'))
            self.folder=folder;self.source=source;self.readings={};self.events=[];self.telemetry=[]
            self.latest_queue={};self.enabled_at=None;self.last_receive=None;self.last_good=None
            self.last_transit=None;self.jitter=0;self.started=time.monotonic();self.last_ingest=0
            self.state={'busy':True,'phase':'STARTING','runId':run_id,'duration':duration,'source':source,'instance':instance,'error':None}
            self.adapter=Adapter(ROOT,'http://192.0.2.254:5001',folder)
            self.bridge=Bridge(self.adapter)
            threading.Thread(target=self.bridge.serve_forever,daemon=True).start()
            try:
                self.log=open(folder/'console.log','w')
                self.process=subprocess.Popen([str(ROOT/'runtime/rescue-build/live-rescue'),'--mode=ml-adaptive',
                    '--scenario=hospital-phases',f'--duration={duration}',f'--output={folder}',
                    f'--controllerSocket={self.bridge.server_address}'],stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,stderr=self.log,text=True,bufsize=1)
            except Exception:
                self.state['busy']=False;self.bridge.shutdown();self.bridge.server_close();self.adapter.close();self.log.close();raise
            self.started=time.monotonic()
            threading.Thread(target=self.collect,daemon=True).start()
            if source=='wokwi':self.client.publish(SETTINGS['topic']+'/control',json.dumps({'command':'START','runId':run_id,'instance':instance}),retain=False)
            elif source=='local':threading.Thread(target=self.local_sensor,args=(run_id,),daemon=True).start()
            return self.snapshot()

    def local_sensor(self,run_id):
        rng=random.Random(42);seq=0
        while self.state['busy'] and self.state['runId']==run_id:
            time.sleep(1)
            self.ingest({'device':'icu-esp32','synthetic':True,'runId':run_id,'seq':seq,
                'temperature':round(24+rng.uniform(-.5,.5),2),'humidity':round(40+rng.uniform(-1,1),1)},'local')
            seq+=1

    def enable(self):
        with self.lock:
            if not self.state['busy']:raise RuntimeError('Start an experiment first')
            if self.enabled_at is not None:raise RuntimeError('Adaptive protection is already enabled')
            self.command('ENABLE')
            return {'requested':True,'verified':False,'note':'Wait for simulator acknowledgement'}

    def stop(self):
        with self.lock:
            if self.state['busy']:self.command('STOP')
            return {'stopping':self.state['busy']}

    def collect(self):
        try:
            for line in self.process.stdout:
                self.log.write(line);self.log.flush()
                if line.startswith('EVENT '):self.event(json.loads(line[6:]))
                elif line.startswith('TELEMETRY '):
                    values=line[10:].strip().split(',')
                    row={k:None if v=='null' else float(v) for k,v in zip(RAW,values)}
                    with self.lock:self.telemetry.append(row)
            code=self.process.wait()
            if code:raise RuntimeError('ns-3 exited with code '+str(code)+'; see run console.log')
        except Exception as exc:
            with self.lock:self.state['error']=str(exc)
        finally:
            self.client.publish(SETTINGS['topic']+'/control',json.dumps({'command':'STOP','runId':self.state['runId']}),retain=False)
            self.bridge.shutdown();self.bridge.server_close();self.adapter.close();self.log.close()
            with self.lock:
                self.state.update(busy=False,phase='ERROR' if self.state['error'] else 'COMPLETE')
                (self.folder/'rescue.json').write_text(json.dumps(self.snapshot(),indent=2))
                shutil.copytree(self.folder,self.saved_folder,dirs_exist_ok=True)
                self.folder=self.saved_folder
                self.replay={'status':'READY','kind':'recorded replay','runId':self.state['runId'],'error':None}
                if self.auto_replay and not self.state['error']:
                    try:self.open_animation()
                    except Exception as exc:self.replay={'status':'FAILED','kind':'recorded replay','error':str(exc)}

    def open_animation(self):
        with self.lock:
            if self.state['busy']:raise RuntimeError('NetAnim needs the completed trace; use the live network panel during the run')
            if not self.folder or self.state.get('error'):raise RuntimeError('No successful run is ready for replay')
            self.replay=netanim_launcher.replay_status(self.replay)
            if self.replay.get('status') in ('LOADING','OPEN'):return dict(self.replay)
            folder=self.folder;run_id=self.state['runId']
            trace=folder/'ml-adaptive/hospital-ml-adaptive.xml'
            if not trace.is_file():raise RuntimeError('This run has no NetAnim trace')
            self.replay={'status':'LOADING','kind':'recorded replay','runId':run_id,'error':None}
            def launch():
                try:
                    replay=netanim_launcher.open_replay(folder,'ml-adaptive',ready_name='netanim_'+uuid.uuid4().hex+'.json')
                    replay['kind']='recorded replay'
                except Exception as exc:replay={'status':'FAILED','kind':'recorded replay','runId':run_id,'error':str(exc)}
                with self.lock:
                    self.replay=replay
                    (folder/'replay_status.json').write_text(json.dumps(replay,indent=2))
            threading.Thread(target=launch,daemon=True).start()
            return dict(self.replay)

    def event(self,event):
        with self.lock:
            kind=event['type']
            if kind=='queue':
                self.latest_queue=event
                self.state['phase']='CONGESTION' if event['time']>=12.5 else 'NORMAL TRAFFIC'
                return
            if kind=='enabled':self.enabled_at=event['time']
            elif kind in ('inject','receive'):
                reading=self.readings.get(event['seq'])
                if not reading:return
                if kind=='receive':
                    if reading.get('receivedSimMs') is not None:return
                    if reading['temperature']!=event['temperature'] or reading['humidity']!=event['humidity']:
                        self.state['error']='Receiver payload differs from source';return
                    delay=event['delayMs']
                    if self.last_transit is not None:self.jitter+=(abs(delay-self.last_transit)-self.jitter)/16
                    self.last_transit=delay
                    event.update(status='ON TIME' if delay<=50 else 'LATE',jitterMs=self.jitter,
                        receiverWallAt=datetime.now(timezone.utc).isoformat(),payloadVerified=True)
                    reading.update(event)
                    self.last_receive=dict(reading)
                    if delay<=50:self.last_good=dict(reading)
                    if self.source=='wokwi':self.client.publish(SETTINGS['topic']+'/ack',json.dumps({
                        'runId':self.state['runId'],'seq':event['seq'],'status':event['status'],'delayMs':round(delay,3)}),retain=False)
                else:reading.update(event,status='IN FLIGHT' if event['accepted'] else 'SEND FAILED')
            self.events.append(event)

    def snapshot(self):
        with self.lock:
            readings=list(self.readings.values());received=[r for r in readings if 'delayMs' in r]
            before=[r for r in received if self.enabled_at is None or r['sentSimMs']<self.enabled_at*1000]
            after=[r for r in received if self.enabled_at is not None and r['sentSimMs']>=(self.enabled_at+2)*1000]
            def summary(items):
                delays=[r['delayMs'] for r in items]
                return {'received':len(items),'p50Ms':percentile(delays,.5),'p95Ms':percentile(delays,.95),
                    'late':sum(d>50 for d in delays),'meanJitterMs':sum(r['jitterMs'] for r in items)/len(items) if items else None}
            predictions=[]
            if self.folder:
                try:
                    with (self.folder/'ml_decisions.csv').open() as f:predictions=list(csv.DictReader(f))[-30:]
                except (OSError,csv.Error):pass
            now=time.monotonic();sim=self.latest_queue.get('time',0)
            drift=max(0,now-self.started-sim) if self.state['busy'] else None
            self.replay=netanim_launcher.replay_status(self.replay)
            return {**self.state,'netanim':self.replay,'available':True,'brokerConnected':self.connected,
                'sensorConnected':now-self.sensor_seen<8 and (self.sensor_status.get('transport')=='embedded-serial' or self.connected),'sensor':self.sensor_status,
                'topic':SETTINGS['topic'],'broker':SETTINGS['broker'],'deadlineMs':50,
                'queue':self.latest_queue,'enabledAt':self.enabled_at,'simulatorLagMs':drift*1000 if drift is not None else None,
                'latestSource':readings[-1] if readings else None,'lastReceive':self.last_receive,'lastGood':self.last_good,
                'readings':readings[-200:],'events':self.events[-100:],'telemetry':self.telemetry,
                'predictions':predictions,'before':summary(before),'after':summary(after),
                'summary':{**summary(received),'bridged':len(readings),
                    'unreceivedOver1s':sum('receivedSimMs' not in r and sim*1000-r.get('sentSimMs',sim*1000)>1000 for r in readings)},
                'clock':'ns-3 simulation time; excludes public MQTT transport',
                'engine':'ns-3 real-time, existing weighted deficit round robin; not Linux HTB'}

def main():
    rescue=Rescue()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,status,data):
            body=json.dumps(data,allow_nan=False).encode();self.send_response(status)
            self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)))
            self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.path=='/status':self.send(200,rescue.snapshot())
            else:self.send(404,{'error':'Not found'})
        def do_POST(self):
            try:
                size=int(self.headers.get('Content-Length',0))
                if not 0<=size<=4096:raise ValueError('Request too large')
                body=json.loads(self.rfile.read(size) or '{}')
                actions={'/netanim':rescue.open_animation,'/sensor-event':lambda:rescue.embedded_event(body),'/run':lambda:rescue.start(body),'/enable':rescue.enable,'/stop':rescue.stop}
                if self.path not in actions:self.send(404,{'error':'Not found'});return
                self.send(202,actions[self.path]())
            except (ValueError,TypeError) as exc:self.send(400,{'error':str(exc)})
            except (RuntimeError,OSError) as exc:self.send(409,{'error':str(exc)})
    server=ThreadingHTTPServer(('192.0.2.254',5004),Handler)
    def shutdown(*args):
        rescue.stop();threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,shutdown)
    print('Rescue bridge ready on 192.0.2.254:5004',flush=True)
    try:server.serve_forever()
    finally:rescue.client.disconnect();rescue.mqtt_thread.join(2);server.server_close()

if __name__=='__main__':main()
