"""Exact training feature extractor + original risk state machine; explicit ns-3 actuator map."""
import csv
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import socketserver
import tempfile
import time
import urllib.request
import urllib.error
from collections import deque

STATIC=(1,1,1)
PROTECTED=(7,2,1)
RAW=['time_s','bottleneckUtilization','icuDelayMeanMs','icuDelayP95Ms','icuJitterMs',
     'icuLossRate','labThroughputMbps','guestThroughputMbps','queueBacklogBytes',
     'icuPacketsReceived','icuPacketsExpected']

def load_contract(portal):
    portal=Path(portal).resolve()
    path=portal/'ml-service/train.py'
    spec=importlib.util.spec_from_file_location('original_training',path)
    training=importlib.util.module_from_spec(spec); spec.loader.exec_module(training)
    models=portal/'ml-service/models'
    names=json.loads((models/'feature_names.json').read_text())
    metadata=json.loads((models/'metadata.json').read_text())
    if names!=training.FEATURE_NAMES or metadata['featureWindowSeconds']!=10:
        raise ValueError('Unsupported model contract: feature order or window differs from inspected source')
    digest=hashlib.sha256((models/'rf_model.joblib').read_bytes()).hexdigest()
    if metadata['modelVersion']!='rf-'+digest[:10]:
        raise ValueError('Model file does not match metadata version')
    props={}
    for line in (portal/'backend/src/main/resources/application.properties').read_text().splitlines():
        if line and not line.startswith('#') and '=' in line:
            k,v=line.split('=',1); props[k]=v
    required=['qos.risk-threshold-high','qos.risk-threshold-low','qos.high-risk-consecutive',
              'qos.low-risk-consecutive','qos.cooldown-dwell-seconds','ml.service.timeout-ms',
              'ml.circuit-breaker.failure-threshold','ml.circuit-breaker.pause-seconds']
    config={k:float(props[k]) for k in required}
    if config['qos.risk-threshold-high']!=metadata['decisionThreshold']:
        raise ValueError('Configured threshold differs from model metadata')
    return training,names,metadata,digest,config

class Policy:
    def __init__(self,cfg):
        self.cfg=cfg; self.state='NORMAL'; self.high=self.low=0
        self.cooldown=None; self.weights=STATIC
    def fallback(self):
        self.state='NORMAL'; self.high=self.low=0; self.cooldown=None; self.weights=STATIC
        return 'ML_UNAVAILABLE_STATIC_FALLBACK'
    def consume(self,risk,t):
        c=self.cfg
        if self.state=='NORMAL':
            self.high=self.high+1 if risk>=c['qos.risk-threshold-high'] else 0
            if self.high>=c['qos.high-risk-consecutive']:
                self.weights=PROTECTED; self.state='CONGESTION_RISK'; self.high=self.low=0
                return 'PREDICTED_CONGESTION'
        elif self.state=='CONGESTION_RISK':
            self.low=self.low+1 if risk<c['qos.risk-threshold-low'] else 0
            if self.low>=c['qos.low-risk-consecutive']:
                self.state='COOLDOWN'; self.cooldown=t; self.high=0
                return 'ENTER_COOLDOWN'
        else:
            self.high=self.high+1 if risk>=c['qos.risk-threshold-high'] else 0
            if self.high>=c['qos.high-risk-consecutive']:
                self.state='CONGESTION_RISK'; self.high=self.low=0; self.cooldown=None
                return 'RENEWED_CONGESTION'
            if risk<c['qos.risk-threshold-low'] and t>=self.cooldown+c['qos.cooldown-dwell-seconds']:
                self.weights=STATIC; self.state='NORMAL'; self.high=self.low=0; self.cooldown=None
                return 'COOLDOWN_EXPIRED'
        return 'HOLD'

class Adapter:
    def __init__(self,portal,url,output):
        self.training,self.names,self.metadata,self.digest,self.cfg=load_contract(portal)
        self.url=url.rstrip('/')+'/predict'; self.policy=Policy(self.cfg)
        self.window=deque(maxlen=10); self.failures=0; self.open_until=0; self.previous=None
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.file=(Path(output)/'ml_decisions.csv').open('w',newline='')
        self.fields=['time_s',*self.names,'input_json','api_response','request_status','http_status',
                     'request_latency_ms','prediction','congestion_risk','model_version','source',
                     'selected_action','state','old_weights','new_weights','fallback','error']
        self.writer=csv.DictWriter(self.file,fieldnames=self.fields); self.writer.writeheader(); self.file.flush()
    def process(self,line):
        values=line.strip().split(',')
        if len(values)!=len(RAW): raise ValueError('Malformed simulation telemetry')
        record={k:None if v=='null' else float(v) for k,v in zip(RAW,values)}
        t=record['time_s']
        if self.previous is not None and abs(t-self.previous-1)>1e-6:
            raise ValueError('Noncontiguous simulation telemetry')
        self.previous=t; self.window.append(record)
        old=self.policy.weights
        row=dict(time_s=t,input_json='',api_response='',request_status='WARMUP',http_status='',
                 request_latency_ms='',prediction='',congestion_risk='',model_version='',source='WARMUP',
                 selected_action='WAIT_FOR_10_SECONDS',fallback='',error='')
        if len(self.window)==10:
            # Import and call the actual training implementation. No duplicate feature formula.
            features=dict(zip(self.names,self.training.extract_features(list(self.window))))
            row.update(features); row['input_json']=json.dumps(features,allow_nan=False)
            start=time.monotonic()
            try:
                if t<self.open_until:
                    row['request_status']='CIRCUIT_OPEN'; raise RuntimeError('Predictor circuit breaker open')
                req=urllib.request.Request(self.url,data=row['input_json'].encode(),headers={'Content-Type':'application/json'})
                row['request_status']='REQUESTED'
                with self.opener.open(req,timeout=self.cfg['ml.service.timeout-ms']/1000) as response:
                    row['http_status']=response.status; row['api_response']=response.read().decode()
                response=json.loads(row['api_response'])
                risk=response['congestion_risk']
                if type(risk) not in (int,float) or not math.isfinite(risk) or not 0<=risk<=1:
                    raise ValueError('Invalid congestion_risk')
                if response.get('model_loaded') is not True or response.get('model_version')!=self.metadata['modelVersion']:
                    raise ValueError('Predictor loaded a different model or no model')
                if response.get('congestion_predicted') != (risk>=self.cfg['qos.risk-threshold-high']):
                    raise ValueError('Predictor decision disagrees with documented threshold')
                self.failures=0
                row.update(request_status='OK',source='ML_SERVICE',congestion_risk=risk,
                           prediction=response['congestion_predicted'],model_version=response['model_version'],
                           selected_action=self.policy.consume(risk,t))
            except Exception as ex:
                if isinstance(ex,urllib.error.HTTPError):
                    row['http_status']=ex.code; row['api_response']=ex.read().decode()
                if row['request_status']!='CIRCUIT_OPEN':
                    row['request_status']='ERROR'; self.failures+=1
                    if self.failures>=self.cfg['ml.circuit-breaker.failure-threshold']:
                        self.open_until=t+self.cfg['ml.circuit-breaker.pause-seconds']
                row.update(source='STATIC_FALLBACK',fallback='STATIC_1:1:1',error=str(ex),
                           selected_action=self.policy.fallback())
            row['request_latency_ms']=round((time.monotonic()-start)*1000,3)
        row.update(state=self.policy.state,old_weights=':'.join(map(str,old)),new_weights=':'.join(map(str,self.policy.weights)))
        self.writer.writerow(row); self.file.flush()
        risk_token=str(row['congestion_risk']) if row['congestion_risk']!='' else 'NA'
        return ' '.join(map(str,self.policy.weights))+' '+row['selected_action']+' '+risk_token+' '+row['source']+'\n'
    def close(self): self.file.close()

class Bridge(socketserver.UnixStreamServer):
    allow_reuse_address=True
    def __init__(self,adapter):
        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.request.settimeout(5)
                self.wfile.write(adapter.process(self.rfile.readline(8192).decode()).encode())
        self.directory=tempfile.TemporaryDirectory(prefix='hospital-ns3-')
        super().__init__(str(Path(self.directory.name)/'control.sock'),Handler)
    def server_close(self):
        super().server_close(); self.directory.cleanup()
