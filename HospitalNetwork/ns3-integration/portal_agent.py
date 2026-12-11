#!/usr/bin/env python3
"""Loopback ns-3 worker behind the existing Spring Boot portal."""
import csv
import json
import mimetypes
from pathlib import Path
import shutil
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from datetime import datetime
import uuid
from run_demo import run,PROJECT,PORTAL,NS3,MODES
import netanim_launcher

RESULTS=PROJECT/'results'
lock=threading.Lock()
state={'busy':False,'phase':'READY','runId':None,'error':None,'replay':{'status':'IDLE'}}

def rows(path):
    if not path.exists(): return []
    with path.open() as f: return list(csv.DictReader(f))

def result(run_id):
    if not run_id or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in run_id):
        raise ValueError('Invalid run ID')
    folder=RESULTS/run_id
    if not (folder/'manifest.json').is_file(): raise FileNotFoundError('Run not found')
    modes={}
    for mode in MODES:
        root=folder/mode
        if not root.exists(): continue
        files=[p.name for p in root.iterdir() if p.is_file()]
        modes[mode]={name:rows(root/file) for name,file in [('flows','flow_results.csv'),('queues','queue_timeline.csv'),
                    ('telemetry','telemetry.csv'),('decisions','ml_decisions.csv'),('policies','policy_timeline.csv')]}
        modes[mode]['files']=files
    return {'runId':run_id,'manifest':json.loads((folder/'manifest.json').read_text()),'modes':modes}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,status,value):
        body=json.dumps(value,allow_nan=False).encode()
        self.send_response(status); self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        try:
            parsed=urlparse(self.path); query=parse_qs(parsed.query)
            if parsed.path=='/status':
                with lock:
                    replay=netanim_launcher.replay_status(state['replay'])
                    if replay!=state['replay']:
                        state['replay']=replay
                        (RESULTS/state['runId']/'replay_status.json').write_text(json.dumps(replay,indent=2))
                    snapshot=dict(state)
                snapshot['available']=True
                snapshot['runs']=sorted([p.parent.name for p in RESULTS.glob('*/manifest.json')],reverse=True)
                self.send(200,snapshot)
            elif parsed.path=='/results': self.send(200,result(query.get('run',[''])[0]))
            elif parsed.path=='/artifact':
                run_id=query.get('run',[''])[0]; mode=query.get('mode',[''])[0]; name=query.get('file',[''])[0]
                data=result(run_id)
                if mode not in data['modes'] or name not in data['modes'][mode]['files']: raise ValueError('Artifact not found')
                path=RESULTS/run_id/mode/name
                self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(name)[0] or 'application/octet-stream')
                self.send_header('Content-Length',str(path.stat().st_size)); self.end_headers()
                with path.open('rb') as f: shutil.copyfileobj(f,self.wfile)
            else: self.send(404,{'error':'Unknown endpoint'})
        except (ValueError,FileNotFoundError) as ex: self.send(400,{'error':str(ex)})
        except (BrokenPipeError,ConnectionResetError): pass
    def do_POST(self):
        try:
            if self.path!='/run': self.send(404,{'error':'Unknown endpoint'}); return
            length=int(self.headers.get('Content-Length',0))
            if not 0<length<=4096: raise ValueError('Invalid request size')
            body=json.loads(self.rfile.read(length)); mode=body.get('mode','all'); duration=body.get('duration',60)
            scenario=body.get('scenario','hospital-phases')
            auto_open=body.get('openNetAnim',True)
            if type(auto_open) is not bool:raise ValueError('openNetAnim must be true or false')
            if mode not in ['all',*MODES] or type(duration) is not int or not 15<=duration<=300:
                raise ValueError('Choose a supported mode and integer duration 15..300')
            if scenario not in ['original-udp','hospital-phases']: raise ValueError('Unknown traffic scenario')
            with lock:
                state['replay']=netanim_launcher.replay_status(state['replay'])
                if state['busy'] or state['replay'].get('status')=='OPEN':
                    self.send(409,{'error':'Finish or close the current NetAnim replay first'}); return
                run_id='run_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]
                state.update(busy=True,phase='RUNNING',runId=run_id,error=None,
                             replay={'status':'WAITING' if auto_open else 'DISABLED','runId':run_id})
            def execute():
                try:
                    run(mode,RESULTS/run_id,duration,scenario=scenario)
                    if auto_open:
                        replay_mode='ml-adaptive' if mode=='all' else mode
                        with lock:state.update(phase='OPENING_REPLAY',replay={'status':'OPENING','runId':run_id,'mode':replay_mode})
                        try: replay=netanim_launcher.open_replay(RESULTS/run_id,replay_mode)
                        except Exception as ex:replay={'status':'FAILED','runId':run_id,'mode':replay_mode,'error':str(ex)}
                        (RESULTS/run_id/'replay_status.json').write_text(json.dumps(replay,indent=2))
                        with lock:state['replay']=replay
                    with lock: state.update(busy=False,phase='COMPLETE')
                except Exception as ex:
                    with lock: state.update(busy=False,phase='FAILED',error=str(ex),replay={'status':'NOT_STARTED','runId':run_id})
            threading.Thread(target=execute,daemon=True).start()
            self.send(202,dict(state))
        except (ValueError,TypeError) as ex: self.send(400,{'error':str(ex)})

if __name__=='__main__':
    RESULTS.mkdir(exist_ok=True)
    print('ns-3 worker ready on Linux loopback alias 192.0.2.254:5003',flush=True)
    ThreadingHTTPServer(('192.0.2.254',5003),Handler).serve_forever()
