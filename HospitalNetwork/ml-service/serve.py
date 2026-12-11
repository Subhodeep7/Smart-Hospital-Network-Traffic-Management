#!/usr/bin/env python3
"""Loopback HTTP inference service; no trained model is explicitly reported as unavailable."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import argparse
import math
from pathlib import Path
import threading
import joblib
import numpy as np

BASE=Path(__file__).resolve().parent/'models'
lock=threading.Lock()
model=None
features=[]
metadata={}


def load_model():
    global model,features,metadata
    with lock:
        if not (BASE/'rf_model.joblib').exists():
            model=None;metadata={};return
        loaded=joblib.load(BASE/'rf_model.joblib')
        names=json.loads((BASE/'feature_names.json').read_text())
        details=json.loads((BASE/'metadata.json').read_text())
        model,features,metadata=loaded,names,details


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,data):
        body=json.dumps(data,allow_nan=False).encode();self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)))
        self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.path=='/health':self.send(200,{'status':'UP','model_loaded':model is not None,'model_version':metadata.get('modelVersion'),'report':metadata})
        else:self.send(404,{'error':'Not found'})
    def do_POST(self):
        if self.path=='/reload':
            try:load_model();self.send(200,{'model_loaded':model is not None})
            except Exception as ex:self.send(500,{'error':str(ex)})
            return
        if self.path!='/predict':self.send(404,{'error':'Not found'});return
        try:
            length=int(self.headers.get('Content-Length',0))
            if not 0<length<16384:raise ValueError('Invalid request size')
            payload=json.loads(self.rfile.read(length))
            with lock:
                if model is None:self.send(503,{'error':'Train a model first','model_loaded':False});return
                vector=[float(payload[name]) for name in features]
                if not all(math.isfinite(x) for x in vector):raise ValueError('Features must be finite')
                probability=model.predict_proba(np.array([vector],dtype=np.float32))[0]
                classes=list(model.classes_)
                risk=float(probability[classes.index(1)]) if 1 in classes else 0.
                self.send(200,{'congestion_risk':risk,'congestion_predicted':risk>=.7,
                    'model_loaded':True,'model_version':metadata['modelVersion']})
        except (ValueError,KeyError,TypeError) as ex:self.send(400,{'error':str(ex)})

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bind',default='127.0.0.1')
    args=parser.parse_args()
    load_model()
    print(f'ML service on {args.bind}:5001; model loaded:',model is not None,flush=True)
    ThreadingHTTPServer((args.bind,5001),Handler).serve_forever()
