"""Bounded packet evidence for synthetic events traversing the real ICU path."""
from collections import deque
import json
import socket
import threading
import time

class EventReceiver:
    def __init__(self, bind='10.0.0.254', port=5011):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((bind, port))
        self.sock.settimeout(.2)
        self.lock = threading.Lock()
        self.packets = deque(maxlen=200)
        self.running = True
        self.thread = threading.Thread(target=self.receive, daemon=True)
        self.thread.start()

    def receive(self):
        while self.running:
            try:
                data, source = self.sock.recvfrom(4096)
                received = time.time_ns() // 1000
                if source[0] != '10.0.0.1':
                    continue
                packet = json.loads(data)
                if not isinstance(packet.get('sequence'), int) or not isinstance(packet.get('sentUs'), int):
                    continue
                delay = (received - packet['sentUs']) / 1000
                if not 0 <= delay <= 60000:
                    continue
                with self.lock:
                    self.packets.append({**packet, 'source': source[0], 'class': 'ICU',
                        'receivedUs': received, 'delayMs': delay})
            except socket.timeout:
                continue
            except (ValueError, TypeError, AttributeError):
                continue
            except OSError:
                break

    def snapshot(self):
        with self.lock:
            return list(self.packets)

    def close(self):
        self.running = False
        self.sock.close()
        self.thread.join(1)
