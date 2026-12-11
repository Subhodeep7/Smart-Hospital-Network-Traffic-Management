import json
import socket
import struct
import time
import unittest
from icu_receiver import IcuCollector
from monitor import parse_tc

class MeasurementTests(unittest.TestCase):
    def test_root_bytes_are_not_counted_again_at_leaf(self):
        result=parse_tc([{'root':True,'bytes':1000,'drops':3,'overlimits':7,'backlog':200},
            {'parent':'1:10','bytes':600,'backlog':100,'qlen':1},
            {'parent':'1:20','bytes':400,'backlog':100,'qlen':2}])
        self.assertEqual(result['sent_bytes'],1000)
        self.assertEqual(result['backlog_bytes'],200)
        self.assertEqual(result['backlog_pkt'],3)

    def test_jitter_duplicates_and_sequence_gap(self):
        collector=IcuCollector('127.0.0.1',0)
        address=collector.sock.getsockname()
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                for sequence,delay in ((1,10),(1,10),(3,30)):
                    sock.sendto(struct.pack('!QQ',sequence,int((time.time()-delay/1000)*1e6)),address)
                time.sleep(.1)
            seconds=list(collector.windows)
            rows=[collector.take(second) for second in sorted(seconds)]
            self.assertEqual(sum(r['icuPacketsReceived'] for r in rows),2)
            self.assertGreater(max(r['icuJitterMs'] for r in rows),0)
            self.assertEqual(sum(r['icuPacketsExpected'] for r in rows),3)
        finally:collector.close()

if __name__=='__main__':unittest.main()
