#!/usr/bin/env python3
"""tc statistics: root bytes only, leaf backlog only, no double counting."""
import argparse
import json
import subprocess
import time
import urllib.request
import urllib.error


def parse_tc(data):
    root = next((q for q in data if q.get('root')), {})
    leaves = [q for q in data if not q.get('root')]
    return {'sent_bytes': int(root.get('bytes', 0)),
            'drops': int(root.get('drops', 0)),
            'overlimits': int(root.get('overlimits', 0)),
            'backlog_bytes': sum(int(q.get('backlog', 0)) for q in leaves),
            'backlog_pkt': sum(int(q.get('qlen', 0)) for q in leaves)}


def get_tc_stats(iface):
    result = subprocess.run(['tc', '-s', '-j', 'qdisc', 'show', 'dev', iface],
                            capture_output=True, text=True, timeout=3, check=True)
    return parse_tc(json.loads(result.stdout))


def post_telemetry(api, payload):
    req = urllib.request.Request(api.rstrip('/') + '/api/telemetry',
        data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=3) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError:
            raise
        except (OSError, urllib.error.URLError):
            # Backend upserts by experiment + second, making this retry idempotent.
            if attempt == 2: raise
            time.sleep(.1 * (attempt+1))


def monitor(args):
    previous = get_tc_stats(args.iface)
    before = time.monotonic()
    end = before + args.duration
    while time.monotonic() < end:
        time.sleep(1)
        now = time.monotonic()
        stats = get_tc_stats(args.iface)
        delta = max(0, stats['sent_bytes'] - previous['sent_bytes'])
        post_telemetry(args.api, {'experimentId': args.experiment_id,
            'windowStart': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time()-1)),
            'bottleneckUtilization': min(1, delta*8 / ((now-before)*args.bottleneck_bw*1e6)),
            'queueBacklogBytes': stats['backlog_bytes'], 'queueBacklogPackets': stats['backlog_pkt'],
            'qdiscBytesSent': stats['sent_bytes'], 'qdiscDrops': stats['drops'],
            'qdiscOverlimits': stats['overlimits']})
        previous, before = stats, now


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--iface', default='s1-eth4')
    p.add_argument('--api', default='http://127.0.0.1:8080')
    p.add_argument('--experiment-id', type=int, required=True)
    p.add_argument('--duration', type=int, default=60)
    p.add_argument('--bottleneck-bw', type=float, default=10)
    monitor(p.parse_args())
