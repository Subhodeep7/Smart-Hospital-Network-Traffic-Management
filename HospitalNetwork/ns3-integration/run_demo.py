#!/usr/bin/env python3
"""CLI experiment runner. All shell execution stays in the backend/CLI, never the browser."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
from datetime import datetime,timezone
from ml_adapter import Adapter,Bridge,load_contract

PROJECT=Path(__file__).resolve().parents[1]
PORTAL=Path('/mnt/c/Users/mitra/Documents/Documents/ComputerNetworks_CaseStudy/HospitalNetwork')
NS3=Path('/home/mitra/ns-3-dev/ns-3.46.1')
MODES=['baseline','static','ml-adaptive','threshold-demo']

def run(mode,output,duration=60,portal=PORTAL,ns3=NS3,predictor='http://192.0.2.254:5001',scenario='original-udp'):
    output=Path(output).resolve(); output.mkdir(parents=True,exist_ok=True)
    modes=MODES if mode=='all' else [mode]
    if any(m not in MODES for m in modes): raise ValueError('Unknown simulation mode')
    if not 15<=duration<=300: raise ValueError('Duration must be 15..300 simulation seconds')
    if scenario not in ['original-udp','hospital-phases']: raise ValueError('Unknown traffic scenario')
    if any((output/m).exists() for m in modes): raise FileExistsError(f'Refusing to overwrite an existing trial in {output}')
    training,names,metadata,digest,cfg=load_contract(portal)
    manifest=dict(createdAt=datetime.now(timezone.utc).isoformat(),modes=modes,duration=duration,
                  portal=str(portal),ns3=str(ns3),predictor=predictor,modelVersion=metadata['modelVersion'],
                  modelSha256=digest,featureOrder=names,controller=cfg,
                  ns3Weights={'static':[1,1,1],'relaxed':[1,1,1],'protected':[7,2,1]},
                  policyAdapter='Existing ns-3 profiles selected by original Java risk hysteresis; not Linux HTB',
                  scenario=scenario,
                  workload='Original UDP 6/5.5/4.5 Mbps, 25 ms' if scenario=='original-udp' else 'ICU UDP 200 kbps/200 B; TCP lab 1/6/1 Mbps and guest 2/20/2 Mbps; 20%/45%/35% phases; 5 ms',
                  seed=1,run=1)
    binary=PROJECT/'tools/hospital-qos-sim'
    if not binary.exists(): binary=ns3/'build/scratch/ns3.46.1-hospital-qos-sim-default'
    manifest['binarySha256']=hashlib.sha256(binary.read_bytes()).hexdigest()
    manifest['sourceSha256']={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [
        portal/'ml-service/train.py',portal/'ml-service/serve.py',PROJECT/'src/hospital-qos-sim.cc',
        PROJECT/'src/instrumentation.h',PROJECT/'scripts/ml_adapter.py']}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2))
    for selected in modes:
        folder=output/selected
        if folder.exists(): raise FileExistsError(f'Refusing to overwrite existing trial: {folder}')
        folder.mkdir()
        adapter=bridge=thread=None; socket_path=''
        try:
            if selected=='ml-adaptive':
                adapter=Adapter(portal,predictor,folder); bridge=Bridge(adapter)
                socket_path=bridge.server_address
                thread=threading.Thread(target=bridge.serve_forever,daemon=True); thread.start()
            command=[str(binary),f'--mode={selected}',f'--output={output}',f'--duration={duration}',f'--scenario={scenario}']
            if socket_path: command.append(f'--controllerSocket={socket_path}')
            env=dict(os.environ,LD_LIBRARY_PATH=str(ns3/'build/lib')+':'+os.environ.get('LD_LIBRARY_PATH',''))
            print('Starting',selected,'→',folder,flush=True)
            with (folder/'console.log').open('w') as log:
                subprocess.run(command,cwd=ns3,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=600)
        finally:
            if bridge: bridge.shutdown(); bridge.server_close(); thread.join()
            if adapter: adapter.close()
    if hashlib.sha256((portal/'ml-service/models/rf_model.joblib').read_bytes()).hexdigest()!=digest:
        raise RuntimeError('Model artifact changed during run')
    print('Finished:',output,flush=True)
    return output

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['all',*MODES],default='all'); p.add_argument('--duration',type=int,default=60)
    p.add_argument('--output',type=Path,default=PROJECT/'results'/datetime.now().strftime('run_%Y%m%d_%H%M%S'))
    p.add_argument('--portal',type=Path,default=PORTAL); p.add_argument('--ns3',type=Path,default=NS3)
    p.add_argument('--predictor',default='http://192.0.2.254:5001')
    p.add_argument('--scenario',choices=['original-udp','hospital-phases'],default='original-udp')
    a=p.parse_args(); run(a.mode,a.output,a.duration,a.portal,a.ns3,a.predictor,a.scenario)
