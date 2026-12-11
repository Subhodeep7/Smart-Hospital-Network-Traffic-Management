import argparse
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import socket
import threading
import time
import unittest

from iot_gateway import decode_packet, run
from iot_sensor import run as send_sensor


class IotTests(unittest.TestCase):
    def test_validation(self):
        now = datetime.now(timezone.utc)
        packet = {"deviceId": "icu-01", "sequenceNumber": 1, "sensorValue": 75,
                  "sentAt": (now - timedelta(milliseconds=20)).isoformat()}
        payload = decode_packet(json.dumps(packet), "10.0.0.1", 1, now)
        self.assertEqual(payload["sourceIp"], "10.0.0.1")
        with self.assertRaises(ValueError):
            decode_packet(json.dumps(packet), "10.0.0.3", 1, now)
        packet["sensorValue"] = float("nan")
        with self.assertRaises(ValueError):
            decode_packet(json.dumps(packet), "10.0.0.1", 1, now)

    def test_udp_sensor_to_http_gateway(self):
        received = []
        event = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{}')
                event.set()

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        http_thread = threading.Thread(target=server.serve_forever, daemon=True)
        http_thread.start()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        gateway = threading.Thread(target=run, args=(argparse.Namespace(
            bind="127.0.0.1", port=port, api=f"http://127.0.0.1:{server.server_port}",
            experiment_id=7, duration=1.5, local_demo=True),))
        try:
            gateway.start()
            time.sleep(0.1)
            send_sensor(argparse.Namespace(device="icu-01", gateway="127.0.0.1", port=port,
                       seed=42, duration=0.4, interval=0.05))
            self.assertTrue(event.wait(2), "Gateway never forwarded a reading")
            self.assertEqual(received[0]["experimentId"], 7)
            self.assertEqual(received[0]["deviceId"], "icu-01")
            self.assertGreaterEqual(received[0]["receivedAt"], received[0]["sentAt"])
        finally:
            gateway.join(4)
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
