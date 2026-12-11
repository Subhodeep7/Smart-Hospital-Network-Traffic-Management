# Code Blue: synthetic ICU environmental sensor -> MQTT -> ns-3 -> ACK.
# No patient data. Public demo broker; run-scoped messages, no retained values.
import network, time, machine, dht, ujson
from umqtt.simple import MQTTClient

TOPIC = "hospital-qos-demo/0cdc1ea67d3c4577bf7d819992f66bef"
BROKER = "broker.hivemq.com"
sensor = dht.DHT22(machine.Pin(15))
led = machine.Pin(2, machine.Pin.OUT)
run_id = None
sequence = 0
last_ack = None

def receive(topic, message):
    global run_id, sequence, last_ack
    try:
        data = ujson.loads(message)
        if topic.decode().endswith('/control'):
            if data.get('command') == 'START':
                run_id = data['runId']; sequence = 0; last_ack = None
                print('RUN', run_id, '- sensor acquisition started')
            elif data.get('command') == 'STOP' and data.get('runId') == run_id:
                run_id = None; led.off(); print('Run finished. Waiting for dashboard Run.')
        elif data.get('runId') == run_id:
            last_ack = data
            led.value(data.get('status') == 'ON TIME')
            print('RECEIVER ACK #{}: {} / {} ms ns-3 delay'.format(data['seq'], data['status'], data['delayMs']))
    except Exception as error:
        print('Invalid message:', error)

wifi = network.WLAN(network.STA_IF)
wifi.active(True); wifi.connect('Wokwi-GUEST', '')
while not wifi.isconnected(): time.sleep(.1)
print('WiFi connected. Synthetic data only.')
client = MQTTClient('codeblue-'+str(time.ticks_ms()), BROKER, keepalive=30)
client.set_callback(receive)
client.connect()
client.subscribe((TOPIC+'/control').encode())
client.subscribe((TOPIC+'/ack').encode())
print('CONNECTED TO PROJECT. Click Run experiment in the dashboard.')
last_status = last_reading = time.ticks_ms()-3000
while True:
    try:
        client.check_msg()
        now = time.ticks_ms()
        if time.ticks_diff(now,last_status)>=2000:
            client.publish((TOPIC+'/status').encode(),ujson.dumps({'device':'icu-esp32','synthetic':True,
                'state':'RUNNING' if run_id else 'READY','runId':run_id}).encode())
            last_status=now
        if run_id and time.ticks_diff(now,last_reading)>=1000:
            sensor.measure()
            data={'device':'icu-esp32','synthetic':True,'runId':run_id,'seq':sequence,
                'temperature':sensor.temperature(),'humidity':sensor.humidity(),'acquiredTicks':now}
            client.publish((TOPIC+'/telemetry').encode(),ujson.dumps(data).encode())
            print('SENT #{}: {} C / {}% RH'.format(sequence,data['temperature'],data['humidity']))
            sequence+=1;last_reading=now
        time.sleep_ms(30)
    except OSError as error:
        led.off();print('MQTT connection interrupted:',error)
        time.sleep(2)
        try:
            client.connect();client.subscribe((TOPIC+'/control').encode());client.subscribe((TOPIC+'/ack').encode())
        except OSError:time.sleep(2)
