"""Lifecycle tests use fake processes, never substitute for a real NetAnim run."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import netanim_launcher as launcher

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        self.trace=self.folder/'ml-adaptive'/'hospital-ml-adaptive.xml'
        self.trace.parent.mkdir()
        self.trace.write_text('<anim/>')
        self.replay=dict(status='OPEN',pid=123,file=str(self.trace),runId='test')
        self.process=Mock(pid=123)
        self.process.poll.return_value=None
        self.patcher=patch.object(launcher,'managed_process',self.process)
        self.patcher.start();self.addCleanup(self.patcher.stop)
    def marker(self,**changes):
        data=dict(pid=123,trace=str(self.trace),finished=True);data.update(changes)
        (self.folder/'netanim_ready.json.finished').write_text(json.dumps(data))
    def test_playing_is_not_finished(self):
        self.assertEqual(launcher.replay_status(self.replay)['status'],'OPEN')
    def test_exact_completion(self):
        self.marker();self.assertEqual(launcher.replay_status(self.replay)['status'],'FINISHED')
    def test_foreign_trace_or_process_cannot_complete(self):
        for changes in [dict(pid=999),dict(trace='other.xml'),dict(finished=False)]:
            self.marker(**changes);self.assertEqual(launcher.replay_status(self.replay)['status'],'OPEN')
    def test_unique_launch_marker(self):
        ready=self.folder/'netanim_unique.json'
        self.replay['readyFile']=str(ready)
        Path(str(ready)+'.finished').write_text(json.dumps(dict(pid=123,trace=str(self.trace),finished=True)))
        self.assertEqual(launcher.replay_status(self.replay)['status'],'FINISHED')
    def test_ack_path_cannot_escape_run(self):
        with patch.object(launcher,'NETANIM',self.trace),patch.dict('os.environ',{'DISPLAY':':0'}):
            with self.assertRaises(ValueError):launcher.open_replay(self.folder,'ml-adaptive',ready_name='../other.json')
    def test_clean_close(self):
        self.process.poll.return_value=0
        self.assertEqual(launcher.replay_status(self.replay)['status'],'CLOSED')
    def test_crash_is_failure(self):
        self.process.poll.return_value=139
        self.assertEqual(launcher.replay_status(self.replay)['status'],'FAILED')
    def test_unrelated_exit_is_ignored(self):
        self.process.pid=999;self.process.poll.return_value=0
        self.assertEqual(launcher.replay_status(self.replay)['status'],'OPEN')
    def test_wrong_native_ack_rejected(self):
        native=Mock(pid=123);native.poll.return_value=None
        (self.folder/'netanim_ready.json').unlink(missing_ok=True)
        def launch(*args,**kwargs):
            (self.folder/'netanim_ready.json').write_text(json.dumps(dict(loaded=True,pid=999,trace=str(self.trace.resolve()))))
            return native
        with patch.object(launcher,'NETANIM',self.trace),patch.dict('os.environ',{'DISPLAY':':0'}),patch.object(launcher.subprocess,'Popen',side_effect=launch):
            with self.assertRaisesRegex(RuntimeError,'acknowledge'):launcher.open_replay(self.folder,'ml-adaptive')
        native.terminate.assert_called_once()

if __name__=='__main__':unittest.main()
