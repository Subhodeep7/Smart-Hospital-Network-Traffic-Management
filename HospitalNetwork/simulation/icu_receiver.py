#!/usr/bin/env python3
"""ICU receiver with unique-sequence accounting and RFC-style transit jitter."""
import argparse
from collections import defaultdict, deque
import json
import math
import socket
import struct
import threading
import time
from monitor import post_telemetry


class IcuCollector:
    def __init__(self, bind='10.0.0.254', port=5005):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((bind, port))
        self.sock.settimeout(0.2)
        self.lock = threading.Lock()
        self.windows = defaultdict(list)
        self.seen = set()
        self.previous_transit = None
        self.jitter = 0.0
        self.last_sequence = 0
        self.recent = deque(maxlen=200)
        self.delays = []
        self.measured_windows = []
        self.received_bytes = 0
        self.started = time.monotonic()
        self.running = True
        self.thread = threading.Thread(target=self.receive, daemon=True)
        self.thread.start()

    def receive(self):
        while self.running:
            try:
                data, _ = self.sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if len(data) < 16:
                continue
            sequence, sent_us = struct.unpack_from('!QQ', data)
            received = time.time()
            delay = (received * 1e6 - sent_us) / 1000
            if not 0 <= delay <= 60000:
                continue
            with self.lock:
                if sequence in self.seen:
                    continue
                self.seen.add(sequence)
                self.delays.append(delay)
                self.received_bytes += len(data)
                self.recent.append({'sequence': sequence, 'class': 'ICU', 'source': '10.0.0.1',
                    'sentUs': sent_us, 'receivedUs': round(received * 1e6), 'delayMs': delay})
                if self.previous_transit is not None:
                    self.jitter += (abs(delay-self.previous_transit)-self.jitter)/16
                self.previous_transit = delay
                self.windows[int(received)].append((sequence, delay, self.jitter, len(data)))

    def evidence(self):
        with self.lock:
            delays = sorted(self.delays)
            return {'packets': list(self.recent), 'windows': list(self.measured_windows), 'received': len(delays),
                'p50Ms': delays[max(0, math.ceil(len(delays)*.5)-1)] if delays else None,
                'p95Ms': delays[max(0, math.ceil(len(delays)*.95)-1)] if delays else None,
                'throughputMbps': self.received_bytes*8/max(.001,time.monotonic()-self.started)/1e6,
                'scope': 'All received ICU stream packets since collector start; UDP payload throughput'}

    def take(self, second):
        with self.lock:
            packets = self.windows.pop(second, [])
        delays = sorted(p[1] for p in packets)
        with self.lock:
            self.measured_windows.append({'windowStart': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(second)),
                'icuDelayP50Ms': delays[max(0, math.ceil(len(delays)*.5)-1)] if delays else None,
                'icuPayloadMbps': sum(p[3] for p in packets)*8/1e6})
        highest = max((p[0] for p in packets), default=self.last_sequence)
        expected = max(len(packets), highest - self.last_sequence)
        self.last_sequence = max(self.last_sequence, highest)
        # Sequence-gap estimate: delayed/reordered packets can move between windows.
        return {'icuPacketsReceived': len(packets), 'icuPacketsExpected': expected,
            'icuDelayMeanMs': sum(delays)/len(delays) if delays else None,
            'icuDelayP95Ms': delays[max(0, math.ceil(len(delays)*.95)-1)] if delays else None,
            'icuJitterMs': sum(p[2] for p in packets)/len(packets) if packets else None,
            'icuLossRate': max(0, 1-len(packets)/expected) if expected else None}

    def close(self):
        self.running = False
        self.sock.close()
        self.thread.join(1)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bind', default='0.0.0.0')
    p.add_argument('--port', type=int, default=5005)
    p.add_argument('--api', default='http://10.0.0.254:8080')
    p.add_argument('--experiment-id', type=int, required=True)
    p.add_argument('--duration', type=int, default=60)
    a = p.parse_args()
    collector = IcuCollector(a.bind, a.port)
    second = int(time.time())
    try:
        for _ in range(a.duration):
            time.sleep(max(0, second+1.05-time.time()))
            payload = collector.take(second)
            payload.update(experimentId=a.experiment_id,
                windowStart=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(second)))
            post_telemetry(a.api, payload)
            second += 1
    finally:
        collector.close()
