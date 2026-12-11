"""One ICU event, launched inside h1; separate stream avoids corrupting gap-loss accounting."""
import argparse
import json
import socket
import time

def send(sequence, port=5011):
    packet = {'sequence': sequence, 'class': 'ICU', 'device': 'icu-event',
              'sentUs': time.time_ns() // 1000, 'synthetic': True}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(json.dumps(packet).encode(), ('10.0.0.254', port))
    print(json.dumps(packet), flush=True)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sequence', type=int, required=True)
    send(parser.parse_args().sequence)
