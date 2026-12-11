"""Policy and failure-path tests; synthetic responses are never demonstration evidence."""
import json,tempfile,unittest
from pathlib import Path
from ml_adapter import Adapter,Policy,load_contract,STATIC,PROTECTED
from run_demo import PORTAL

class Response:
    status=200
    def __init__(self,body):self.body=body
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self):return json.dumps(self.body).encode()

class Opener:
    def __init__(self,risk,version):self.risk=risk;self.version=version;self.calls=[]
    def open(self,request,timeout):
        self.calls.append(json.loads(request.data))
        return Response(dict(model_loaded=True,model_version=self.version,congestion_risk=self.risk,congestion_predicted=self.risk>=.7))

class ControllerTests(unittest.TestCase):
    def setUp(self):self.cfg=load_contract(PORTAL)[4]
    def test_hysteresis_and_simulation_cooldown(self):
        p=Policy(self.cfg)
        for t in (10,11):p.consume(.8,t);self.assertEqual(p.weights,STATIC)
        self.assertEqual(p.consume(.8,12),'PREDICTED_CONGESTION');self.assertEqual(p.weights,PROTECTED)
        for t in range(13,18):p.consume(.2,t)
        self.assertEqual(p.state,'COOLDOWN')
        p.consume(.2,46);self.assertEqual(p.weights,PROTECTED)
        self.assertEqual(p.consume(.2,47),'COOLDOWN_EXPIRED');self.assertEqual(p.weights,STATIC)
    def test_response_controls_action_for_identical_queues(self):
        outcomes=[]
        for risk in (.2,.8):
            with tempfile.TemporaryDirectory() as temp:
                a=Adapter(PORTAL,'http://127.0.0.1:5001',temp);stub=Opener(risk,a.metadata['modelVersion']);a.opener=stub
                for t in range(1,13):a.process(f'{t},1,20,25,2,0.02,5,5,149040,100,102')
                self.assertEqual(len(stub.calls),3);outcomes.append(a.policy.weights);a.close()
        self.assertEqual(outcomes,[STATIC,PROTECTED])
    def test_unavailable_and_invalid_model_are_labelled_static(self):
        with tempfile.TemporaryDirectory() as temp:
            a=Adapter(PORTAL,'http://127.0.0.1:5001',temp);a.opener=Opener(.9,'WRONG_MODEL')
            for t in range(1,14):a.process(f'{t},1,20,25,2,0.02,5,5,149040,100,102')
            self.assertEqual(a.policy.weights,STATIC);a.close()
            text=(Path(temp)/'ml_decisions.csv').read_text()
            self.assertIn('STATIC_FALLBACK',text);self.assertIn('CIRCUIT_OPEN',text)
    def test_noncontiguous_seconds_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            a=Adapter(PORTAL,'http://127.0.0.1:5001',temp)
            a.process('1,1,20,25,2,0.02,5,5,100,100,102')
            with self.assertRaises(ValueError):a.process('3,1,20,25,2,0.02,5,5,100,100,102')
            a.close()

if __name__=='__main__':unittest.main()
