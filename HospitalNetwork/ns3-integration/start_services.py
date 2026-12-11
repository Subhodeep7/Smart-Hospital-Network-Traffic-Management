#!/usr/bin/env python3
"""Idempotent local launcher; never kills unrelated services on occupied ports."""
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.request
from run_demo import PORTAL,PROJECT
from ml_adapter import load_contract

RUNTIME=PROJECT/'runtime'
RUNTIME.mkdir(exist_ok=True)
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))

def get(url):
    with opener.open(url,timeout=2) as response:return json.loads(response.read())

def start(name,command,url,check,cwd):
    try:
        if check(get(url)):
            print(name,'already ready');return
        raise RuntimeError(f'{url} is occupied by an unexpected service')
    except (OSError,ValueError): pass
    log=(RUNTIME/f'{name}.log').open('a')
    process=subprocess.Popen(command,cwd=cwd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    (RUNTIME/f'{name}.pid').write_text(str(process.pid));log.close()
    for _ in range(120):
        if process.poll() is not None:raise RuntimeError(f'{name} exited; see {RUNTIME/name}.log')
        try:
            if check(get(url)):print(name,'ready');return
        except (OSError,ValueError):pass
        time.sleep(1)
    raise TimeoutError(f'{name} not ready; inspect {RUNTIME/name}.log')

if __name__=='__main__':
    version=load_contract(PORTAL)[2]['modelVersion']
    start('predictor',['python3','-u',str(PORTAL/'ml-service/serve.py'),'--bind','192.0.2.254'],
          'http://192.0.2.254:5001/health',lambda x:x.get('model_loaded') and x.get('model_version')==version,PORTAL)
    start('ns3-agent',['python3','-u',str(PROJECT/'scripts/portal_agent.py')],
          'http://192.0.2.254:5003/status',lambda x:x.get('available') is True,PROJECT)
    start('portal',['java','-Djava.net.preferIPv4Stack=true','-jar',str(PORTAL/'backend/target/hospital-qos-1.0.0-SNAPSHOT.jar'),'--spring.profiles.active=ns3',
          '--server.address=192.0.2.254','--ns3.agent.url=http://192.0.2.254:5003',
          '--spring.web.resources.static-locations='+ (PORTAL/'backend/src/main/resources/static').as_uri()+'/,classpath:/static/'],
          'http://192.0.2.254:8080/api/health',lambda x:x.get('status')=='UP',PORTAL)
    assert get('http://192.0.2.254:8080/api/ns3/status')['available']
    print('READY inside Linux: http://192.0.2.254:8080/ns3.html')
