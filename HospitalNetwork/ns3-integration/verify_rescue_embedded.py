"""Validate and preserve the completed embedded Wokwi run without changing its controls."""
import json
from pathlib import Path
from urllib.request import urlopen
s=json.load(urlopen('http://192.0.2.254:5004/status',timeout=10))
assert not s['busy'] and s['source']=='embedded' and not s['error'], 'Complete a embedded Wokwi run first'
assert s['before']['late']>0, 'No baseline deadline misses observed'
assert s['after']['received']>=5 and s['after']['p95Ms']<50, 'Recovery not established'
assert s['queue']['enabled'], 'No native protection acknowledgement'
received=[r for r in s['readings'] if 'delayMs' in r]
assert all(r['source']=='embedded' and r.get('payloadVerified') for r in received)
assert len({r['seq'] for r in received})==len(received)
Path(__file__).resolve().parents[1].joinpath('docs/rescue-embedded-verified.json').write_text(json.dumps(s,indent=2))
print(json.dumps({'runId':s['runId'],'before':s['before'],'after':s['after'],'received':len(received),'payloadsMatched':True,'weights':s['queue']['weights']},indent=2))
