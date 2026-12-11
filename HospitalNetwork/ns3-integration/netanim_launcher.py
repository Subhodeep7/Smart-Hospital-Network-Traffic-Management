"""Launch only the completed run's allowlisted XML; require native parser acknowledgement."""
import json
import os
from pathlib import Path
import subprocess
import time

NETANIM=Path('/mnt/c/Users/mitra/downloads/NS3/netanim/build/netanim')
managed_process=None

def replay_status(replay):
    """Only accept completion from the process and trace opened for this run."""
    if replay.get('status') != 'OPEN': return replay
    marker=Path(str(replay['readyFile'])+'.finished') if replay.get('readyFile') else Path(replay['file']).parent.parent/'netanim_ready.json.finished'
    if marker.is_file():
        try:
            data=json.loads(marker.read_text())
            if data.get('finished') is True and data.get('pid')==replay['pid'] and data.get('trace')==replay['file']:
                return {**replay,'status':'FINISHED'}
        except (OSError,ValueError): pass
    if managed_process is not None and managed_process.pid==replay['pid']:
        code=managed_process.poll()
        if code is not None:
            return {**replay,'status':'CLOSED' if code==0 else 'FAILED',
                    'error':None if code==0 else f'NetAnim exited with code {code}; inspect netanim.log'}
    return replay

def open_replay(folder,mode,timeout=90,ready_name=None):
    global managed_process
    if mode not in ('baseline','static','ml-adaptive','threshold-demo'):raise ValueError('Invalid replay mode')
    folder=Path(folder).resolve()
    trace=folder/mode/f'hospital-{mode}.xml'
    if not trace.is_file() or trace.stat().st_size==0:raise FileNotFoundError(f'Replay missing: {trace}')
    if not NETANIM.is_file():raise FileNotFoundError('NetAnim is not installed')
    if not os.environ.get('DISPLAY') and not os.environ.get('WAYLAND_DISPLAY'):
        raise RuntimeError('No Linux graphical session is available; open the XML manually in NetAnim')
    if ready_name is not None and (Path(ready_name).name!=ready_name or not ready_name.endswith('.json')):raise ValueError('Invalid acknowledgement name')
    ready=folder/(ready_name or 'netanim_ready.json')
    if ready.exists():raise FileExistsError('This replay already has a launch acknowledgement')
    with (folder/'netanim.log').open('w') as log:
        process=subprocess.Popen([str(NETANIM),'--trace',str(trace),'--ready-file',str(ready),'--autoplay'],
            cwd=NETANIM.parent,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    deadline=time.monotonic()+timeout
    try:
        while time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError(f'NetAnim exited with code {process.returncode}; inspect netanim.log')
            if ready.is_file():
                reply=json.loads(ready.read_text())
                if reply.get('loaded') is not True or reply.get('trace')!=str(trace.resolve()) or reply.get('pid')!=process.pid:
                    raise RuntimeError('NetAnim did not acknowledge the requested run')
                previous=managed_process;managed_process=process
                # Only replace a replay created by this worker; leave manually opened windows alone.
                if previous is not None and previous.poll() is None:previous.terminate()
                return {'status':'OPEN','runId':folder.name,'mode':mode,'file':str(trace),
                        'pid':process.pid,'readyFile':str(ready),'autoplay':reply.get('autoplay') is True,'error':None}
            time.sleep(.2)
        raise TimeoutError('NetAnim did not finish loading within 90 seconds; the simulation results are saved')
    except Exception:
        if process.poll() is None:process.terminate()
        raise
