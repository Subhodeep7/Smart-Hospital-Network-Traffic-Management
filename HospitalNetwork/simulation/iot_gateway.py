#!/usr/bin/env python3
"""UDP edge gateway -> HTTP backend. Receive timestamps exclude HTTP queue delay."""
import argparse
from datetime import datetime, timezone
import json
import math
import queue
import socket
import threading
import time
import urllib.request

DEVICE_IPS = {"icu-01": "10.0.0.1", "lab-01": "10.0.0.2", "room-01": "10.0.0.3"}


def decode_packet(data, source_ip, experiment_id, received_at, local_demo=False):
    packet = json.loads(data)
    if not isinstance(packet, dict) or packet.get("deviceId") not in DEVICE_IPS:
        raise ValueError("Unknown device")
    if source_ip != DEVICE_IPS[packet["deviceId"]] and not (local_demo and source_ip == "127.0.0.1"):
        raise ValueError("Device/source mismatch")
    sequence = packet.get("sequenceNumber")
    value = packet.get("sensorValue")
    if type(sequence) is not int or not 0 <= sequence <= 9223372036854775807:
        raise ValueError("Invalid sequence")
    if type(value) not in (int, float) or not math.isfinite(value) or not -100 <= value <= 300:
        raise ValueError("Invalid reading")
    sent = datetime.fromisoformat(packet["sentAt"].replace("Z", "+00:00"))
    if sent.tzinfo is None or not 0 <= (received_at - sent).total_seconds() <= 60:
        raise ValueError("Invalid timestamp; devices must share a synchronized clock")
    return {"experimentId": experiment_id, "deviceId": packet["deviceId"],
            "sequenceNumber": sequence, "sensorValue": value, "sentAt": sent.isoformat(),
            "receivedAt": received_at.isoformat(), "sourceIp": source_ip}


def run(args):
    pending = queue.Queue(maxsize=100)

    def forward():
        while True:
            payload = pending.get()
            try:
                if payload is None:
                    return
                req = urllib.request.Request(args.api.rstrip("/") + "/api/iot/readings",
                    data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=2) as response:
                    response.read()
            except Exception as exc:
                print(f"Gateway forwarding failed (reading dropped): {exc}", flush=True)
            finally:
                pending.task_done()

    worker = threading.Thread(target=forward, daemon=True)
    worker.start()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((args.bind, args.port))
        sock.settimeout(0.5)
        print(f"IoT gateway listening on {args.bind}:{args.port}", flush=True)
        end = time.monotonic() + args.duration
        try:
            while time.monotonic() < end:
                try:
                    data, (source, _) = sock.recvfrom(4096)
                    received = datetime.now(timezone.utc)
                    payload = decode_packet(data, source, args.experiment_id, received, args.local_demo)
                    pending.put_nowait(payload)
                except socket.timeout:
                    continue
                except (ValueError, KeyError, TypeError, AttributeError, queue.Full) as exc:
                    print(f"Gateway dropped packet: {exc}", flush=True)
        except KeyboardInterrupt:
            pass
    # Discard queued readings at shutdown rather than waiting through many HTTP timeouts.
    while True:
        try:
            pending.get_nowait()
            pending.task_done()
        except queue.Empty:
            break
    pending.put(None)
    worker.join(timeout=3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="10.0.0.254")
    parser.add_argument("--port", type=int, default=5010)
    parser.add_argument("--api", default="http://localhost:8080")
    parser.add_argument("--experiment-id", type=int, required=True)
    parser.add_argument("--duration", type=float, default=120)
    parser.add_argument("--local-demo", action="store_true", help="Also accept loopback sensor sources")
    args = parser.parse_args()
    if args.duration <= 0 or args.experiment_id <= 0:
        parser.error("duration and experiment-id must be positive")
    run(args)
