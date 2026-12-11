#!/usr/bin/env python3
"""Read-only pre-presentation checks for the packaged lab and reference evidence."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import urllib.request
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api',default='http://192.0.2.254:8081')
    a=parser.parse_args()
    def get(path):
        with urllib.request.urlopen(a.api+path,timeout=5) as response:return json.loads(response.read())
    assert get('/api/health')['status']=='UP'
    state=get('/api/lab/status')
    assert state['available'] and not state['busy'],'Run this preflight when the lab is idle'
    assert not state.get('error'),state.get('error')
    model=get('/api/lab/model');assert model['model_loaded']
    comparison=json.loads((ROOT/'results/comparison.json').read_text())
    assert set(comparison)=={'NONE','STATIC','ADAPTIVE'}
    checked=[];transitions=[]
    for mode,group in comparison.items():
        assert len(group['trials'])==3,'Reference comparison needs three completed trials per mode'
        for exp in group['trials']:
            folder=ROOT/'results'/f'experiment_{exp}'
            summary=json.loads((folder/'summary.json').read_text())
            assert summary['completed'] and summary['mode']==mode
            records=json.loads((folder/'metrics.json').read_text());assert len(records)>=88
            devices=json.loads((folder/'iot_devices.json').read_text())
            assert {d['latest']['sourceIp'] for d in devices}=={'10.0.0.1','10.0.0.2','10.0.0.3'}
            events=json.loads((folder/'events.json').read_text());assert all(e['success'] for e in events)
            if mode=='ADAPTIVE':
                assert any(e['newProfile']=='ADAPTIVE_PROTECT' for e in events)
                predictions=json.loads((folder/'predictions.json').read_text())
                assert any(p['predictionSource']=='ML_SERVICE' and p['modelVersion']==model['model_version'] for p in predictions)
                transitions.append(exp)
            assert (folder/'tc_qdisc.json').is_file() and (folder/'tc_filter.json').is_file()
            assert (folder/'tc_class.txt').is_file() or (folder/'tc_class.json').is_file()
            checked.append(exp)
    with urllib.request.urlopen(a.api+'/reports/comparison.png',timeout=5) as response:
        assert response.read(8)==b'\x89PNG\r\n\x1a\n'
    assert get('/reports/comparison.json')==comparison
    suites=[ET.parse(p).getroot() for p in (ROOT/'backend/target/surefire-reports').glob('TEST-*.xml')]
    assert suites and all(int(s.get('failures',0))+int(s.get('errors',0))==0 for s in suites)
    report={'checkedAt':datetime.now(timezone.utc).isoformat(),'passed':True,
        'backendTests':sum(int(s.get('tests',0)) for s in suites),'completeReferenceTrials':sorted(checked),
        'verifiedAdaptiveTransitions':sorted(transitions),'modelVersion':model['model_version'],
        'networkAgent':state['runtime'],'referenceImageServed':True,'threeIoTDevicesInEveryReferenceTrial':True}
    (ROOT/'docs/delivery_check.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
