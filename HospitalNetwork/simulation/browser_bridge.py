"""Loopback-only Windows HTTP bridge over WSL stdio; no exposed Linux listener.

Run on Windows with --linux-root; the --worker mode runs inside WSL.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import uuid


def worker(backend_url='http://192.0.2.254:8081'):
    output_lock = threading.Lock()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(item):
        try:
            path = item['path']
            if not path.startswith('/') or path.startswith('//'):
                raise ValueError('Only local application paths are allowed')
            req = urllib.request.Request(backend_url + path,
                data=base64.b64decode(item['body']) if item['method'] == 'POST' else None,
                headers={'Content-Type': 'application/json'}, method=item['method'])
            try:
                response = opener.open(req, timeout=12)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                result = {'id': item['id'], 'status': response.status,
                    'type': response.headers.get('Content-Type', 'application/octet-stream'),
                    'body': base64.b64encode(response.read()).decode('ascii')}
        except Exception as error:
            result = {'id': item['id'], 'status': 502, 'type': 'application/json',
                'body': base64.b64encode(json.dumps({'error': str(error)}).encode()).decode()}
        with output_lock:
            print(json.dumps(result), flush=True)

    with ThreadPoolExecutor(max_workers=12) as pool:
        for line in sys.stdin:
            pool.submit(request, json.loads(line))


def serve(linux_root, port, backend_url='http://192.0.2.254:8081'):
    child = subprocess.Popen(['wsl.exe', '-d', 'Ubuntu-24.04', '-u', 'root', '--exec',
        'python3', '-u', linux_root + '/simulation/browser_bridge.py', '--worker', '--backend-url', backend_url],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8',
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    pending = {}
    lock = threading.Lock()

    def receive():
        for line in child.stdout:
            try:
                result = json.loads(line)
                with lock:
                    entry = pending.get(result['id'])
                    if entry:
                        entry[1].append(result)
                        entry[0].set()
            except (ValueError, KeyError):
                continue
        with lock:
            for event, result in pending.values():
                event.set()

    threading.Thread(target=receive, daemon=True).start()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.forward()

        def do_POST(self):
            self.forward()

        def forward(self):
            request_id = uuid.uuid4().hex
            event, result = threading.Event(), []
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if size < 0 or size > 1048576:
                    self.send_error(413)
                    return
                item = {'id': request_id, 'path': self.path, 'method': self.command,
                    'body': base64.b64encode(self.rfile.read(size)).decode('ascii')}
                with lock:
                    pending[request_id] = (event, result)
                    child.stdin.write(json.dumps(item) + '\n')
                    child.stdin.flush()
                if not event.wait(18) or not result:
                    self.send_error(504, 'Linux bridge unavailable; restart the lab launcher')
                    return
                reply = result[0]
                body = base64.b64decode(reply['body'])
                self.send_response(reply['status'])
                self.send_header('Content-Type', reply['type'])
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                with lock:
                    pending.pop(request_id, None)

    try:
        with ThreadingHTTPServer(('127.0.0.1', port), Handler) as server:
            print(f'Browser bridge ready: http://127.0.0.1:{port}/', flush=True)
            server.serve_forever()
    finally:
        child.terminate()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--linux-root')
    parser.add_argument('--port', type=int, default=8083)
    parser.add_argument('--backend-url', default='http://192.0.2.254:8081')
    args = parser.parse_args()
    if args.worker:
        worker(args.backend_url)
    elif args.linux_root:
        serve(args.linux_root, args.port, args.backend_url)
    else:
        parser.error('--linux-root is required on Windows')
