#!/usr/bin/env python3
"""Verify the real backend with three loopback UDP sensors (creates one trial)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import threading
import time
import urllib.request

from iot_gateway import run as run_gateway
from iot_sensor import run as run_sensor


def check(api, output):
    def request(path, method="GET", body=None):
        req = urllib.request.Request(api.rstrip("/") + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as response:
            return json.loads(response.read())

    experiment = request("/api/experiments", "POST", {"qosMode": "NONE", "label": "IoT smoke test"})
    exp_id = experiment["id"]
    report = {"experimentId": exp_id, "transport": "loopback UDP -> HTTP -> database"}
    gateway = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        gateway = threading.Thread(target=run_gateway, args=(argparse.Namespace(
            bind="127.0.0.1", port=port, api=api, experiment_id=exp_id,
            duration=5, local_demo=True),), daemon=True)
        gateway.start()
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(run_sensor, argparse.Namespace(device=device,
                gateway="127.0.0.1", port=port, duration=2, interval=0.1, seed=42))
                for device in ("icu-01", "lab-01", "room-01")]
            for future in futures:
                future.result()
        deadline = time.monotonic() + 5
        while True:
            devices = request(f"/api/iot/devices?experimentId={exp_id}")
            if len(devices) == 3 and all(d["status"] == "ONLINE" for d in devices):
                break
            if time.monotonic() >= deadline:
                raise AssertionError(f"Expected three online devices: {devices}")
            time.sleep(0.2)
        report["online"] = devices
        with urllib.request.urlopen(api.rstrip("/") + "/", timeout=10) as response:
            assert "Hospital IoT Devices" in response.read().decode()
        deadline = time.monotonic() + 14
        while True:
            devices = request(f"/api/iot/devices?experimentId={exp_id}")
            if all(d["status"] == "OFFLINE" for d in devices):
                break
            if time.monotonic() >= deadline:
                raise AssertionError("Devices did not become offline after sensors stopped")
            time.sleep(0.5)
        report["offline"] = devices
        report["result"] = "PASS"
        if output:
            Path(output).write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("PASS: all three sensors persisted; ONLINE -> OFFLINE; dashboard rendered.")
    finally:
        if gateway:
            gateway.join(timeout=3)
        request(f"/api/experiments/{exp_id}/stop", "PUT")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://localhost:8080")
    parser.add_argument("--output", help="Optional JSON verification report path")
    args = parser.parse_args()
    check(args.api, args.output)
