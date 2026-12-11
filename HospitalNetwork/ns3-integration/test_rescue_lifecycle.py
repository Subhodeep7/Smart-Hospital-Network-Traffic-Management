import threading
import unittest
from unittest.mock import Mock
from rescue_agent import Rescue

class LifecycleTest(unittest.TestCase):
    def make(self):
        r=Rescue.__new__(Rescue)
        r.lock=threading.RLock();r.state={'busy':True,'runId':'test'}
        r.source='wokwi';r.readings={};r.started=0;r.last_ingest=0
        r.process=Mock();r.process.poll.return_value=None
        return r
    def reading(self):
        return dict(runId='test',seq=1,synthetic=True,device='icu-esp32',temperature=24,humidity=40)
    def test_late_reading_after_process_exit(self):
        r=self.make();r.process.poll.return_value=0
        r.ingest(self.reading(),'wokwi')
        self.assertEqual({},r.readings)
        r.process.stdin.write.assert_not_called()
    def test_pipe_closes_during_send(self):
        r=self.make();r.command=Mock(side_effect=BrokenPipeError())
        r.ingest(self.reading(),'wokwi')
        self.assertEqual({},r.readings)
    def test_other_dashboard_sensor_is_rejected(self):
        r=self.make();r.state['instance']='this-dashboard'
        data=self.reading();data['instance']='other-dashboard'
        r.ingest(data,'wokwi')
        self.assertEqual({},r.readings)
        r.process.stdin.write.assert_not_called()
    def test_live_reading_is_injected(self):
        r=self.make();r.ingest(self.reading(),'wokwi')
        self.assertEqual(24,r.readings[1]['temperature'])
        r.process.stdin.write.assert_called_once_with('READING 1 24 40\n')

if __name__=='__main__':unittest.main()
