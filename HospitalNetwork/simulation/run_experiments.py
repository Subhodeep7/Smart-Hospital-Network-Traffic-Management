#!/usr/bin/env python3
"""Run real trials through the local lab agent (start the lab first)."""
import argparse
import json
import time
import urllib.request

def call(api,path,body=None):
    req=urllib.request.Request(api.rstrip('/')+'/api/lab/'+path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=15) as response:return json.loads(response.read())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--api',default='http://127.0.0.1:8080')
    p.add_argument('--mode',choices=['NONE','STATIC','ADAPTIVE'])
    p.add_argument('--trials',type=int,default=3)
    p.add_argument('--duration',type=int,default=90)
    p.add_argument('--seed',type=int,default=42)
    a=p.parse_args()
    call(a.api,'run' if a.mode else 'compare',{'mode':a.mode or 'ADAPTIVE','trials':a.trials,'duration':a.duration,'seed':a.seed})
    previous=None
    while True:
        state=call(a.api,'status')
        progress=(state.get('experimentId'),state['phase'])
        if progress!=previous:print(json.dumps(state),flush=True);previous=progress
        if not state['busy']:
            if state.get('error'):raise RuntimeError(state['error'])
            break
        time.sleep(2)
    print('Finished. Raw measurements and installed tc configuration are in results/experiment_ID/.')
if __name__=='__main__':main()
