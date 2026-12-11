"""Explicit real-lab integration check; creates one manual and three matched 30 s trials."""
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

API = 'http://192.0.2.254:8081'

def api(path, body=None):
    request = urllib.request.Request(API+path, data=None if body is None else json.dumps(body).encode(),
        headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read())

def wait_idle():
    deadline = time.monotonic()+240
    previous = None
    while time.monotonic() < deadline:
        state = api('/api/lab/status')
        if state.get('error'):
            raise RuntimeError(state['error'])
        if state.get('experimentId') != previous:
            print(json.dumps(state), flush=True)
            previous = state.get('experimentId')
        if not state['busy']:
            return state
        time.sleep(2)
    raise RuntimeError('Experiment did not finish')

def main():
    state = api('/api/lab/status')
    assert state['available'] and not state['busy'], state
    before = {r['experimentId'] for r in api('/api/lab/results')}
    api('/api/lab/run', {'mode':'STATIC','duration':30,'seed':1842})
    time.sleep(4)
    sent = api('/api/lab/event', {})
    manual_state = wait_idle()
    evidence = api('/api/lab/evidence/'+str(manual_state['experimentId']))
    receipt = next(p for p in evidence['events'] if p['sequence'] == sent['sequence'])
    assert receipt['source'] == '10.0.0.1' and receipt['delayMs'] >= 0
    assert evidence['networkVerification']['verified'], evidence['networkVerification']
    api('/api/lab/compare', {'mode':'ADAPTIVE','duration':30,'seed':1843,'trials':1})
    try:
        api('/api/lab/event', {})
        raise AssertionError('Manual injection accepted during comparison')
    except urllib.error.HTTPError as error:
        assert error.code == 409, error.code
    wait_idle()
    rows = [r for r in api('/api/lab/results') if r['experimentId'] not in before]
    matched = [r for r in rows if r['seed'] == 1843]
    assert len(matched) == 3 and {r['mode'] for r in matched} == {'NONE','STATIC','ADAPTIVE'}
    checks = []
    for row in matched:
        assert row['completed'] and row['duration'] == 30 and row['manualEvents'] == 0, row
        e = api('/api/lab/evidence/'+str(row['experimentId']))
        assert len(e['sends']) == 3 and all(p['scheduled'] for p in e['sends'])
        assert e['networkVerification']['verified'], e['networkVerification']
        assert e['p50Ms'] is not None and e['p95Ms'] >= e['p50Ms']
        predictions = api('/api/predictions/'+str(row['experimentId']))
        if row['mode'] == 'ADAPTIVE':
            assert predictions and len(json.loads(predictions[0]['inputFeaturesJson'])) == 15
        checks.append({'experimentId':row['experimentId'],'mode':row['mode'],
            'receivedEvents':len(e['events']), 'sentEvents':len(e['sends']),
            'networkVerification':e['networkVerification'],
            'predictionSources':sorted({p['predictionSource'] for p in predictions})})
    report = {'manualEvent':receipt, 'manualTrial':manual_state['experimentId'], 'matchedTrials':checks,
        'results':rows, 'checkedAt':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
    output = Path(__file__).resolve().parents[1]/'docs/operations_live_verification.json'
    output.write_text(json.dumps(report,indent=2))
    print('PASS: real h1 event delivery, matched replay, injection lock, model inputs and tc readback',flush=True)

if __name__ == '__main__':
    main()
