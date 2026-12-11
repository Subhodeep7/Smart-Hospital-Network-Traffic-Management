#!/usr/bin/env python3
"""Independently verify packet measurements, training features, model responses and actuation."""
import argparse,csv,json,math,struct
from pathlib import Path
import joblib
import numpy as np
from ml_adapter import load_contract,Policy
from run_demo import PORTAL

def rows(path):
    with path.open() as f:return list(csv.DictReader(f))

def check_pcap(folder,telemetry):
    # ns-3 PPP pcap, microsecond timestamp precision. ICU payload contains SeqTsSizeHeader.
    files=list(folder.glob('server-*.pcap')); assert len(files)==1
    bins={}; previous=None;jitter=0
    with files[0].open('rb') as f:
        header=f.read(24);magic=header[:4]
        endian='<' if magic==b'\xd4\xc3\xb2\xa1' else '>'
        assert magic in (b'\xd4\xc3\xb2\xa1',b'\xa1\xb2\xc3\xd4')
        assert struct.unpack(endian+'I',header[20:24])[0]==9,'Expected PPP capture'
        while ph:=f.read(16):
            sec,usec,size,_=struct.unpack(endian+'IIII',ph);packet=f.read(size)
            if len(packet)<30 or packet[:2]!=b'\x00\x21':continue
            ip=packet[2:];ihl=(ip[0]&15)*4
            if ip[9]!=17:continue
            udp=ip[ihl:];port=struct.unpack('!H',udp[2:4])[0]
            if port!=5001:continue
            payload=udp[8:];length,seq,sent=struct.unpack('!QIQ',payload[:20])
            assert length==len(payload)
            received=sec+usec/1e6;delay=(received-sent/1e9)*1000
            if previous is not None:jitter+=(abs(delay-previous)-jitter)/16
            previous=delay
            bins.setdefault(sec,[]).append((seq+1,delay,jitter))
    last=0;total=0;max_error=0
    for row in telemetry:
        packets=bins.get(int(float(row['time_s']))-1,[]);n=len(packets);total+=n
        highest=max([p[0] for p in packets] or [last]);expected=max(n,highest-last);last=max(last,highest)
        assert int(float(row['icuPacketsReceived']))==n
        assert int(float(row['icuPacketsExpected']))==expected
        if n:
            delays=sorted(p[1] for p in packets)
            values={'icuDelayMeanMs':sum(delays)/n,'icuDelayP95Ms':delays[math.ceil(n*.95)-1],
                    'icuJitterMs':sum(p[2] for p in packets)/n,'icuLossRate':max(0,1-n/expected)}
            for key,value in values.items():
                error=abs(float(row[key])-value);max_error=max(max_error,error)
                assert error<.0011,(folder,key,row['time_s'],error)
    return {'icuPacketsIndependentlyDecoded':total,'maxMeasurementErrorMs':max_error,
            'toleranceMs':.0011,'reason':'PCAP capture timestamps have microsecond resolution'}

def verify(folder,portal):
    training,names,metadata,digest,cfg=load_contract(portal)
    manifest=json.loads((folder/'manifest.json').read_text());assert manifest['modelSha256']==digest
    model=joblib.load(portal/'ml-service/models/rf_model.joblib')
    report={'run':folder.name,'modelVersion':metadata['modelVersion'],'modelUnchanged':True,'modes':{}}
    for mode in manifest['modes']:
        root=folder/mode;raw=rows(root/'telemetry.csv');q=rows(root/'queue_timeline.csv');flows=rows(root/'flow_results.csv')
        assert raw and q and flows
        assert max(int(r['total_q_packets']) for r in q)<=120
        for f in flows: assert int(f['tx_packets'])==int(f['rx_packets'])+int(f['lost_packets']),f
        result={'telemetrySeconds':len(raw),'flows':len(flows),'maxQueuePackets':max(int(r['total_q_packets']) for r in q),
                'queueDrops':int(q[-1]['drops']),'pcapCheck':check_pcap(root,raw)}
        if mode=='ml-adaptive':
            decisions=rows(root/'ml_decisions.csv');ack={float(r['time_s']):r for r in rows(root/'policy_timeline.csv') if r['event']=='controller-ack'}
            assert len(decisions)==len(raw)
            policy=Policy(cfg);calls=0;changes=[]
            for i,d in enumerate(decisions):
                old=policy.weights;t=float(d['time_s']);assert t==float(raw[i]['time_s'])
                if i<9:assert d['request_status']=='WARMUP'
                else:
                    segment=[{k:None if v in ('null','') else float(v) for k,v in r.items()} for r in raw[i-9:i+1]]
                    features=training.extract_features(segment);payload=json.loads(d['input_json'])
                    assert list(payload)==names
                    np.testing.assert_allclose([payload[n] for n in names],features,rtol=1e-12,atol=1e-12)
                    assert d['source']=='ML_SERVICE' and d['request_status']=='OK' and not d['fallback']
                    response=json.loads(d['api_response']);assert response['model_version']==metadata['modelVersion']
                    probability=model.predict_proba(np.asarray([features],dtype=np.float32))[0,list(model.classes_).index(1)]
                    assert abs(probability-response['congestion_risk'])<1e-12
                    action=policy.consume(response['congestion_risk'],t)
                    assert action==d['selected_action'];calls+=1
                weights=':'.join(map(str,policy.weights));assert weights==d['new_weights']==ack[t]['new_weights']
                assert ':'.join(map(str,old))==d['old_weights']==ack[t]['old_weights']
                assert ack[t]['reason']==d['selected_action']
                if old!=policy.weights:changes.append({'time_s':t,'risk':d['congestion_risk'],'action':d['selected_action'],'weights':weights})
            result.update(livePredictorCalls=calls,featureParity=True,responseParity=True,actuatorAcknowledgements=len(ack),weightChanges=changes)
        report['modes'][mode]=result
    (folder/'verification.json').write_text(json.dumps(report,indent=2));return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('--portal',type=Path,default=PORTAL)
    a=p.parse_args();print(json.dumps(verify(a.run,a.portal),indent=2))
