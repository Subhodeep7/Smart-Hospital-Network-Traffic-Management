#!/usr/bin/env python3
"""Install the minimal portal worker and native replay interface in existing WSL paths."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import urllib.request

SOURCE=Path(__file__).resolve().parent
PROJECT=Path('/home/mitra/Hospital_IoT_QoS_ns3_demo/Hospital_IoT_QoS_ns3_demo')
TARGET=PROJECT/'scripts'
URL='http://192.0.2.254:5003/status'
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def status():
    with opener.open(URL,timeout=3) as response:return json.load(response)

if sys.platform!='linux':raise SystemExit('Run this installer inside Ubuntu-24.04.')
if not (TARGET/'run_demo.py').is_file():raise SystemExit('Existing simulation scripts were not found at '+str(TARGET))
try:
    current=status()
except OSError:current=None
if current and (current.get('busy') or current.get('replay',{}).get('status')=='OPEN'):
    raise SystemExit('Finish the active simulation/replay before installing.')
# Build first: a compiler failure leaves the running worker untouched.
subprocess.run([sys.executable,str(SOURCE/'install_netanim_cli.py')],check=True)
worker=TARGET/'portal_agent.py'
pidfile=PROJECT/'runtime/ns3-agent.pid'
pid=int(pidfile.read_text()) if pidfile.exists() else None
if current:
    if pid is None:raise SystemExit('Worker PID is unavailable; identify and stop the existing worker before continuing.')
    proc=Path('/proc')/str(pid)/'cmdline'
    args=proc.read_bytes().split(b'\0') if proc.exists() else []
    if str(worker).encode() not in args:raise SystemExit('Worker PID does not match the expected portal_agent.py; no process stopped.')
    os.kill(pid,signal.SIGTERM)
    for _ in range(50):
        try:status()
        except OSError:break
        time.sleep(.2)
    else:raise SystemExit('Worker did not stop; installation halted.')
for name in ['portal_agent.py','netanim_launcher.py','install_netanim_cli.py']:
    shutil.copy2(SOURCE/name,TARGET/name)
subprocess.run([sys.executable,str(TARGET/'start_services.py')],cwd=PROJECT,check=True)
if 'replay' not in status():raise SystemExit('Worker does not expose replay status.')
print('Automatic replay service installed. Run the live browser test next.')
