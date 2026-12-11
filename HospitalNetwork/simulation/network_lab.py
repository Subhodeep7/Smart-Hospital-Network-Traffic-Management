#!/usr/bin/env python3
"""Local Linux lab agent. Owns Mininet, real traffic, collection and repeatable trials."""
import argparse
import csv
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import random
import signal
import socket
import subprocess
import threading
import time
import traceback
import urllib.error
import urllib.request
from mininet.net import Mininet
from mininet.link import TCLink
from mininet.log import setLogLevel
from topology import HospitalTopo
from icu_receiver import IcuCollector
from event_receiver import EventReceiver
from policy_evidence import verify
from monitor import get_tc_stats, post_telemetry

ROOT = Path(__file__).resolve().parents[1]


def request(api, path, method='GET', body=None):
    req = urllib.request.Request(api.rstrip('/')+path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Content-Type':'application/json'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f'{method} {path}: HTTP {exc.code}: {exc.read().decode()[:500]}') from exc
        except (OSError, urllib.error.URLError):
            # Only replay idempotent reads/stops, never experiment creation.
            if method == 'POST' or attempt == 2: raise
            time.sleep(.1 * (attempt+1))


def percentile(values, q=.95):
    values = sorted(v for v in values if v is not None)
    return values[max(0, math.ceil(len(values)*q)-1)] if values else None


def summarize(records):
    delays = [r['icuDelayP95Ms'] for r in records if r.get('icuDelayP95Ms') is not None]
    losses = [r['icuLossRate'] for r in records if r.get('icuLossRate') is not None]
    return {'windows':len(records), 'medianWindowP95Ms':percentile(delays,.5),
        'p95OfWindowP95Ms':percentile(delays),
        'meanLossRate':sum(losses)/len(losses) if losses else None,
        'meanUtilization':sum(r.get('bottleneckUtilization',0) for r in records)/len(records) if records else None}


class Lab:
    def __init__(self, api):
        self.api = api
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.worker = None
        self.collector = None
        self.event_receiver = None
        self.event_sequence = time.time_ns() // 1000
        self.event_lock = threading.Lock()
        self.event_log = []
        self.state = {'available':True,'busy':False,'phase':'READY','runtime':'Linux Mininet + Open vSwitch + tc',
            'experimentId':None,'mode':None,'elapsed':0,'duration':0,'error':None}
        self.results_dir = ROOT/'results'
        self.results_dir.mkdir(exist_ok=True)
        setLogLevel('warning')
        self.net = Mininet(topo=HospitalTopo(), controller=None, link=TCLink, autoSetMacs=True)
        self.net.start()
        if self.net.pingAll(timeout='2') > 0:
            self.net.stop()
            raise RuntimeError('Mininet connectivity check failed')

    def update(self, **fields):
        with self.lock:
            self.state.update(fields)

    def status(self):
        with self.lock:
            return dict(self.state)

    def start(self, options, compare=False):
        mode = options.get('mode','ADAPTIVE')
        duration = int(options.get('duration',90))
        trials = int(options.get('trials',1))
        seed = int(options.get('seed',42))
        if mode not in ('NONE','STATIC','ADAPTIVE') or not 30 <= duration <= 300 or not 1 <= trials <= 5 or not 0 <= seed <= 2147483647:
            raise ValueError('mode must be NONE/STATIC/ADAPTIVE; duration 30..300; trials 1..5; seed 0..2147483647')
        with self.lock:
            if self.state['busy']:
                raise RuntimeError('A network run is already active')
            self.state.update(busy=True,error=None,phase='STARTING',comparison=compare)
        self.stop.clear()
        self.worker = threading.Thread(target=self.job,args=(mode,duration,trials,seed,compare),daemon=True)
        self.worker.start()
        return self.status()

    def trigger(self, scheduled=False):
        with self.event_lock:
            state = self.status()
            if not state['busy'] or self.event_receiver is None:
                raise RuntimeError('Start a trial before triggering an ICU event')
            if state.get('comparison') and not scheduled:
                raise RuntimeError('Manual events are disabled during matched replay')
            self.event_sequence += 1
            # Fixed command and host; no client-supplied executable, address, or arguments.
            process = self.net.get('h1').popen(['python3', str(ROOT/'simulation/icu_event.py'),
                '--sequence', str(self.event_sequence)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout, stderr = process.communicate(timeout=3)
            if process.returncode:
                raise RuntimeError('ICU sender failed: '+stderr.decode()[:200])
            packet = json.loads(stdout)
            packet.update(scheduled=scheduled, elapsed=state['elapsed'], status='SENT; reception pending')
            self.event_log.append(packet)
            return packet

    def evidence(self, experiment_id):
        with self.event_lock:
            return self._evidence(experiment_id)

    def _evidence(self, experiment_id):
        if experiment_id == self.status().get('experimentId') and self.collector is not None:
            result = self.collector.evidence()
            result.update(events=self.event_receiver.snapshot() if self.event_receiver else [],
                sends=list(self.event_log), experimentId=experiment_id, live=True)
            try:
                result['qdiscs'] = json.loads(subprocess.run(['tc','-s','-j','qdisc','show','dev','s1-eth4'],
                    capture_output=True,text=True,check=True,timeout=3).stdout)
                result['classes'] = subprocess.run(['tc','-s','class','show','dev','s1-eth4'],
                    capture_output=True,text=True,check=True,timeout=3).stdout
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                result['readbackError'] = str(exc)
            result['networkVerification'] = verify(result.get('classes',''), result.get('qdiscs',[]))
            result['capturedAt'] = datetime.now(timezone.utc).isoformat()
            return result
        path = self.results_dir/f'experiment_{experiment_id}'/'packet_evidence.json'
        return json.loads(path.read_text()) if path.exists() else {'live':False,'packets':[], 'events':[],
            'experimentId':experiment_id,'scope':'Packet evidence unavailable for this older trial'}

    def job(self, mode, duration, trials, seed, compare):
        try:
            for trial in range(trials):
                modes = ['NONE','STATIC','ADAPTIVE'] if compare else [mode]
                if compare:
                    random.Random(seed+trial).shuffle(modes)
                for chosen in modes:
                    if self.stop.is_set():
                        return
                    self.trial(chosen,duration,seed+trial)
        except Exception as exc:
            self.update(error=str(exc),phase='ERROR')
            print('LAB ERROR:',repr(exc),flush=True)
            traceback.print_exc()
        finally:
            if self.status()['phase'] != 'ERROR':
                self.update(phase='STOPPED' if self.stop.is_set() else 'COMPLETE')
            self.update(busy=False)

    def trial(self, mode, duration, seed):
        exp = request(self.api,'/api/experiments','POST', {'qosMode':mode,'trafficSeed':seed,
            'label':f'{mode} real network / seed {seed}',
            'notes':'Mininet; 10 Mbps; fixed 5 ms netem; low -> overload -> recovery; real packets'})
        exp_id = exp['id']
        folder = self.results_dir/f'experiment_{exp_id}'
        folder.mkdir(exist_ok=True)
        processes, logs = [], []
        collector = None
        records = []
        captured = False
        self.update(experimentId=exp_id,mode=mode,seed=seed,duration=duration,elapsed=0,phase='LOW LOAD')
        def launch(host, name, command):
            log = open(folder/f'{name}.log','w')
            logs.append(log)
            proc = host.popen(command,stdout=log,stderr=subprocess.STDOUT) if host else subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
            processes.append(proc)
            return proc
        try:
            collector = IcuCollector()
            self.collector = collector
            self.event_receiver = EventReceiver()
            self.event_log = []
            h1,h2,h3,h4 = self.net.get('h1','h2','h3','h4')
            launch(h4,'iperf_lab_server',['iperf3','-s','-p','5201'])
            launch(h4,'iperf_guest_server',['iperf3','-s','-p','5202'])
            launch(None,'iot_gateway',['python3',str(ROOT/'simulation/iot_gateway.py'),'--experiment-id',str(exp_id),
                '--api',self.api,'--duration',str(duration+8)])
            time.sleep(.7)
            for host,device in ((h1,'icu-01'),(h2,'lab-01'),(h3,'room-01')):
                launch(host,device,['python3',str(ROOT/'simulation/iot_sensor.py'),'--device',device,
                    '--duration',str(duration+2),'--seed',str(seed)])
            launch(h1,'icu_stream',['python3',str(ROOT/'simulation/icu_sender.py'),'--dest','10.0.0.254',
                '--duration',str(duration+2),'--rate','200','--seed',str(seed)])
            start = time.monotonic()
            second = int(time.time())
            previous_stats = get_tc_stats('s1-eth4')
            def read_bytes(iface):
                return int(Path(f'/sys/class/net/{iface}/statistics/rx_bytes').read_text())
            previous_lab, previous_guest = read_bytes('s1-eth2'),read_bytes('s1-eth3')
            previous_time = start
            tcp = []
            last_phase = None
            scheduled_events = iter([duration*.1, duration*.45, duration*.8])
            next_event = next(scheduled_events, None)
            while time.monotonic()-start < duration and not self.stop.is_set():
                elapsed = time.monotonic()-start
                phase = 'LOW LOAD' if elapsed < duration*.2 else ('OVERLOAD' if elapsed < duration*.65 else 'RECOVERY')
                if phase != last_phase:
                    for proc in tcp:
                        if proc.poll() is None:
                            proc.terminate(); proc.wait(timeout=3)
                    tcp=[]
                    time.sleep(.25)  # let each iperf server finish the prior client
                    # Each client has a separate server port, so tests run concurrently.
                    rates = ('6M','20M') if phase == 'OVERLOAD' else ('1M','2M')
                    for host,name,port,rate in ((h2,'lab',5201,rates[0]),(h3,'guest',5202,rates[1])):
                        tcp.append(launch(host,f'{name}_{phase}', ['iperf3','-c','10.0.0.4','-p',str(port),
                            '-t',str(duration),'-b',rate,'-l','1200','--pacing-timer','1000','--json']))
                    last_phase = phase
                self.update(phase=phase,elapsed=round(elapsed,1))
                if next_event is not None and elapsed >= next_event:
                    self.trigger(scheduled=True)
                    next_event = next(scheduled_events, None)
                if self.stop.wait(max(0,second+1.08-time.time())):
                    break
                now = time.monotonic()
                stats = get_tc_stats('s1-eth4')
                lab_bytes, guest_bytes = read_bytes('s1-eth2'),read_bytes('s1-eth3')
                interval = now-previous_time
                payload = collector.take(second)
                policy = request(self.api,'/api/qos/current')
                payload.update(experimentId=exp_id,windowStart=datetime.fromtimestamp(second,timezone.utc).isoformat(),
                    bottleneckUtilization=min(1,max(0,stats['sent_bytes']-previous_stats['sent_bytes'])*8/(interval*1e7)),
                    labThroughputMbps=max(0,lab_bytes-previous_lab)*8/(interval*1e6),
                    guestThroughputMbps=max(0,guest_bytes-previous_guest)*8/(interval*1e6),
                    queueBacklogBytes=stats['backlog_bytes'],queueBacklogPackets=stats['backlog_pkt'],
                    qdiscBytesSent=stats['sent_bytes'],qdiscDrops=stats['drops'],qdiscOverlimits=stats['overlimits'],
                    activePolicy=policy['profile'])
                post_telemetry(self.api,payload)
                payload['phase'] = phase
                records.append(payload)
                previous_stats,previous_time,previous_lab,previous_guest=stats,now,lab_bytes,guest_bytes
                second+=1
            # Record actual installed classes and policies before teardown.
            for kind in ('qdisc','class','filter'):
                snapshot=subprocess.run(['tc','-s','-j',kind,'show','dev','s1-eth4'],capture_output=True,text=True,check=True)
                # Some iproute2 HTB class dumps ignore -j and return plain text.
                try:
                    json.loads(snapshot.stdout)
                    extension='json'
                except ValueError:
                    extension='txt'
                (folder/f'tc_{kind}.{extension}').write_text(snapshot.stdout)
            (folder/'iot_devices.json').write_text(json.dumps(request(self.api,f'/api/iot/devices?experimentId={exp_id}'),indent=2))
            (folder/'predictions.json').write_text(json.dumps(request(self.api,f'/api/predictions/{exp_id}'),indent=2))
            (folder/'events.json').write_text(json.dumps([e for e in request(self.api,'/api/qos/events') if e['experimentId']==exp_id],indent=2))
            captured = True
        finally:
            for proc in reversed(processes):
                if proc.poll() is None:
                    proc.terminate()
            for proc in processes:
                try: proc.wait(timeout=4)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()
            for log in logs: log.close()
            evidence = {}
            if collector:
                try:
                    evidence = self.evidence(exp_id)
                    evidence['live'] = False
                    (folder/'packet_evidence.json').write_text(json.dumps(evidence,indent=2))
                except Exception as exc:
                    captured = False
                    self.update(error='Packet evidence capture failed: '+str(exc))
                finally:
                    collector.close()
            with self.event_lock:
                if self.event_receiver: self.event_receiver.close()
                self.event_receiver = None
                self.collector = None
            stop_error = None
            try:
                request(self.api,f'/api/experiments/{exp_id}/stop','PUT')
            except Exception as exc:
                stop_error = str(exc)
            if records:
                (folder/'metrics.json').write_text(json.dumps(records,indent=2))
                with open(folder/'metrics.csv','w',newline='') as output:
                    writer=csv.DictWriter(output,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
                result={'experimentId':exp_id,'mode':mode,'seed':seed,'duration':duration,
                    'completed':captured and not self.stop.is_set() and len(records)>=duration-2 and stop_error is None,
                    'stopError':stop_error,
                    'eventScheduleFractions':[.1,.45,.8], 'manualEvents':sum(not e['scheduled'] for e in self.event_log),
                    'packetP50Ms':evidence.get('p50Ms'), 'packetP95Ms':evidence.get('p95Ms'),
                    'icuThroughputMbps':evidence.get('throughputMbps'),
                    'meanJitterMs':(sum(r['icuJitterMs'] for r in records if r.get('icuJitterMs') is not None)/sum(r.get('icuJitterMs') is not None for r in records)) if any(r.get('icuJitterMs') is not None for r in records) else None,
                    'runtime':'real Mininet packets',**summarize(records),
                    'overload':summarize([r for r in records if r['phase']=='OVERLOAD'])}
                (folder/'summary.json').write_text(json.dumps(result,indent=2))
            if stop_error:
                raise RuntimeError('Trial captured but policy cleanup failed: '+stop_error)
        self.update(elapsed=duration)

    def results(self):
        return [json.loads(path.read_text()) for path in sorted(self.results_dir.glob('experiment_*/summary.json'),key=lambda p:int(p.parent.name.split('_')[1]),reverse=True)]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api',default='http://127.0.0.1:8080')
    parser.add_argument('--port',type=int,default=5002)
    parser.add_argument('--bind',default='127.0.0.1')
    args=parser.parse_args()
    lab=Lab(args.api)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def respond(self,status,payload):
            body=json.dumps(payload).encode();self.send_response(status)
            self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)))
            self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.path=='/status': self.respond(200,lab.status())
            elif self.path=='/results': self.respond(200,lab.results())
            elif self.path.startswith('/evidence/') and self.path[10:].isdigit():
                self.respond(200,lab.evidence(int(self.path[10:])))
            else:self.respond(404,{'error':'Not found'})
        def do_POST(self):
            try:
                if self.path=='/event':
                    self.respond(202,lab.trigger());return
                if self.path=='/stop':
                    lab.stop.set();self.respond(200,lab.status());return
                if self.path not in ('/run','/compare'):
                    self.respond(404,{'error':'Not found'});return
                length=int(self.headers.get('Content-Length',0))
                if length>4096: raise ValueError('Request too large')
                options=json.loads(self.rfile.read(length))
                self.respond(202,lab.start(options,self.path=='/compare'))
            except RuntimeError as exc:self.respond(409,{'error':str(exc)})
            except (ValueError,TypeError,AttributeError) as exc:self.respond(400,{'error':str(exc)})
    server=ThreadingHTTPServer((args.bind,args.port),Handler)
    def shutdown(*_):
        lab.stop.set()
        threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,shutdown);signal.signal(signal.SIGINT,shutdown)
    print(f'Network lab READY on {args.bind}:{args.port}',flush=True)
    try:server.serve_forever()
    finally:
        lab.stop.set()
        if lab.worker:lab.worker.join(20)
        server.server_close();lab.net.stop()

if __name__=='__main__':main()
