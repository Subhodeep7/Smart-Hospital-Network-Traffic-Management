#!/usr/bin/env python3
"""
T04 — ICU Telemetry UDP Sender
================================
Simulates ICU monitor packets with embedded sequence numbers and timestamps.
Receiver-side metrics (delay, jitter, loss) are computed from these fields.

Protocol (UDP payload, 64 bytes):
  [8B seq_number] [8B send_timestamp_us] [48B padding]

Usage:
  python3 icu_sender.py --dest 10.0.0.4 --port 5005 --rate 200 --duration 60

Arguments:
  --dest     Destination IP (hospital server)
  --port     UDP port (default: 5005)
  --rate     Target bitrate in kbps (default: 200)
  --duration Seconds to run (default: 60)
  --seed     Random seed for jitter simulation (default: 42)
"""

import argparse
import socket
import struct
import time
import random
import sys

PAYLOAD_SIZE = 200  # bytes per ICU packet
SEQ_FORMAT   = '!QQ'  # network byte order: uint64 seq + uint64 timestamp_us
HEADER_SIZE  = struct.calcsize(SEQ_FORMAT)  # 16 bytes


def send_icu(args):
    seq = 0
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 65536)

    # Calculate inter-packet interval from target rate
    # rate (kbps) = (packet_size_bytes * 8 / 1000) / interval_s → interval_s
    bits_per_packet = PAYLOAD_SIZE * 8
    interval_s = bits_per_packet / (args.rate * 1000)

    rng = random.Random(args.seed)
    start = time.time()
    end   = start + args.duration

    print(f'[ICU Sender] dest={args.dest}:{args.port} rate={args.rate}kbps '
          f'interval={interval_s*1000:.1f}ms payload={PAYLOAD_SIZE}B', flush=True)

    try:
        while time.time() < end:
            seq += 1
            now_us = int(time.time() * 1_000_000)

            # Build packet: header + zero-padded payload
            header = struct.pack(SEQ_FORMAT, seq, now_us)
            padding = bytes(PAYLOAD_SIZE - HEADER_SIZE)
            packet = header + padding

            sock.sendto(packet, (args.dest, args.port))

            # Sleep until next send time (busy-sleep for precision)
            next_send = start + (seq * interval_s)
            sleep_s = next_send - time.time()
            if sleep_s > 0.001:
                time.sleep(sleep_s - 0.001)
            while time.time() < next_send:
                pass  # busy wait for last ms

    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
        elapsed = time.time() - start
        print(f'[ICU Sender] Sent {seq} packets in {elapsed:.1f}s '
              f'({seq/elapsed:.1f} pps)', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='ICU Telemetry UDP Sender (T04)')
    parser.add_argument('--dest',     required=True,    help='Destination IP')
    parser.add_argument('--port',     type=int, default=5005, help='UDP port')
    parser.add_argument('--rate',     type=int, default=200,  help='Target kbps')
    parser.add_argument('--duration', type=int, default=60,   help='Duration seconds')
    parser.add_argument('--seed',     type=int, default=42,   help='Random seed')
    args = parser.parse_args()
    if args.rate <= 0 or args.duration <= 0:
        parser.error('rate and duration must be positive')
    send_icu(args)
