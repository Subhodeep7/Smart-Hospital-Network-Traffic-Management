import json, time, urllib.request
from pathlib import Path
u='http://192.0.2.254:5004'
def get():return json.load(urllib.request.urlopen(u+'/status',timeout=10))
deadline=time.monotonic()+100
while time.monotonic()<deadline:
 s=get()
 if s.get('queue',{}).get('time',0)>=23:break
 time.sleep(1)
print('BEFORE',s['summary'],'lag',s['simulatorLagMs'],flush=True)
r=urllib.request.Request(u+'/enable',data=b'{}',headers={'Content-Type':'application/json'})
print(json.load(urllib.request.urlopen(r)),flush=True)
while time.monotonic()<deadline:
 s=get()
 if not s['busy']:break
 time.sleep(2)
print('AFTER',s['after'],'queue',s['queue'],'error',s['error'],flush=True)
Path(__file__).resolve().parents[1].joinpath('docs/rescue-local-verified.json').write_text(json.dumps(s,indent=2))
assert s['before']['late']>0 and s['after']['received']>5 and s['after']['p95Ms']<50
assert s['queue']['enabled'] and all(r.get('payloadVerified') for r in s['readings'] if 'delayMs' in r)
print('PASS: local sensor packets cross ns-3, miss deadlines and recover after verified isolation',flush=True)
