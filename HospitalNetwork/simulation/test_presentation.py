import json
from pathlib import Path
import socket
import struct
import time
import unittest
from icu_receiver import IcuCollector
from policy_evidence import verify

class PresentationTests(unittest.TestCase):
    def test_real_packet_percentiles_and_payload_throughput(self):
        collector = IcuCollector('127.0.0.1', 0)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                for seq, delay in [(1, 10), (2, 30), (3, 20), (3, 20)]:
                    sock.sendto(struct.pack('!QQ', seq, int((time.time()-delay/1000)*1e6)), collector.sock.getsockname())
            deadline = time.monotonic()+2
            while collector.evidence()['received'] < 3 and time.monotonic() < deadline:
                time.sleep(.01)
            evidence = collector.evidence()
            self.assertEqual(evidence['received'], 3)
            self.assertGreater(evidence['p95Ms'], evidence['p50Ms'])
            for packet in evidence['packets']:
                self.assertAlmostEqual(packet['delayMs'], (packet['receivedUs']-packet['sentUs'])/1000, places=2)
            rows = [collector.take(second) for second in sorted(collector.windows)]
            self.assertEqual(sum(r['icuPacketsReceived'] for r in rows), 3)
            self.assertAlmostEqual(sum(w['icuPayloadMbps'] for w in collector.evidence()['windows']), 3*16*8/1e6)
        finally:
            collector.close()

    def test_readback_rejects_broken_icu_reservation(self):
        folder = Path(__file__).resolve().parents[1]/'results/experiment_50'
        classes = (folder/'tc_class.txt').read_text()
        qdiscs = json.loads((folder/'tc_qdisc.json').read_text())
        self.assertTrue(verify(classes, qdiscs)['verified'])
        self.assertFalse(verify(classes.replace('rate 2Mbit', 'rate 1Mbit'), qdiscs)['verified'])
        qdiscs[1]['options']['delay']['delay'] = .001
        self.assertFalse(verify(classes, qdiscs)['verified'])

if __name__ == '__main__':
    unittest.main()
