# Hospital ICU environmental sensor. Real Wokwi DHT22 acquisition.
# Synthetic conditions; serial events bridge to actual ns-3 UDP packets.
import sys, time, machine, dht, ujson, select
INSTANCE='__INSTANCE__'
sensor=dht.DHT22(machine.Pin(15))
led=machine.Pin(2,machine.Pin.OUT)
poller=select.poll();poller.register(sys.stdin,select.POLLIN)
run_id=None;seq=0;last_status=last_sample=time.ticks_ms()-3000
buffer=''
def emit(data):
    data.update({'instance':INSTANCE,'device':'icu-esp32','synthetic':True})
    print('HOSPITAL_EVENT '+ujson.dumps(data))
print('HOSPITAL ICU SENSOR READY - direct serial bridge')
while True:
    if poller.poll(0):
        char=sys.stdin.read(1)
        if char=='\n':
            try:
                command=ujson.loads(buffer)
                if command.get('command')=='START' and command.get('instance')==INSTANCE:
                    run_id=command['runId'];seq=0;last_sample=time.ticks_ms()-2000
                elif command.get('command')=='STOP':run_id=None;led.off()
                elif command.get('command')=='ACK' and command.get('runId')==run_id:
                    led.value(command.get('status')=='ON TIME')
                    print('RECEIVER ACK #{}: {} / {} ms ns-3 delay'.format(command['seq'],command['status'],command['delayMs']))
            except Exception as error:print('Command error:',error)
            buffer=''
        elif len(buffer)<2048:buffer+=char
    now=time.ticks_ms()
    if time.ticks_diff(now,last_status)>=2000:
        emit({'type':'status','state':'RUNNING' if run_id else 'READY','runId':run_id});last_status=now
    if run_id and time.ticks_diff(now,last_sample)>=1000:
        sensor.measure();emit({'type':'reading','runId':run_id,'seq':seq,'temperature':sensor.temperature(),'humidity':sensor.humidity(),'acquiredTicks':now})
        seq+=1;last_sample=now
    time.sleep_ms(5)
