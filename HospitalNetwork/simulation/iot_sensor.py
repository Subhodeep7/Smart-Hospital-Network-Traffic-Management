#!/usr/bin/env python3
"""Synthetic IoT device: timestamped JSON datagrams, no third-party packages."""
import argparse
from datetime import datetime, timezone
import json
import random
import socket
import time

DEVICES = {"icu-01": (75, 5), "lab-01": (4, 0.3), "room-01": (23, 0.5)}


def run(args):
    rng = random.Random(args.seed)
    mean, spread = DEVICES[args.device]
    end = time.monotonic() + args.duration
    sequence = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        while time.monotonic() < end:
            packet = {"deviceId": args.device, "sequenceNumber": sequence,
                      "sensorValue": round(rng.gauss(mean, spread), 2),
                      "sentAt": datetime.now(timezone.utc).isoformat()}
            sock.sendto(json.dumps(packet).encode(), (args.gateway, args.port))
            sequence += 1
            time.sleep(args.interval)
    print(f"{args.device}: sent {sequence} UDP readings", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=DEVICES, required=True)
    parser.add_argument("--gateway", default="10.0.0.254")
    parser.add_argument("--port", type=int, default=5010)
    parser.add_argument("--duration", type=float, default=60)
    parser.add_argument("--interval", type=float, default=1)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.interval <= 0 or args.duration <= 0:
        parser.error("interval and duration must be positive")
    run(args)
