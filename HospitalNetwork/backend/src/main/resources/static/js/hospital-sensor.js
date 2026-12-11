/* Wokwi experimental MessagePort protocol; based on the vendor's MIT-licensed
 * wokwi/wokwi-embed-example (CodeMagic LTD, 2025). Origin and frame checked. */
'use strict';
window.HospitalSensor=(()=>{
 const origin='https://wokwi.com',frame=document.getElementById('hospital-wokwi');
 const label=document.getElementById('sensor-boot'),output=document.getElementById('sensor-serial');
 const instance=crypto.randomUUID(),commands=new Map();let port=null,id=0,ready=false,started=false,mode='embedded',serialBuffer='',eventChain=Promise.resolve(),lastAck='';
 const say=text=>{label.textContent=text;};
 function command(command,params={}){return new Promise((resolve,reject)=>{if(!port)return reject(Error('Wokwi embed is unavailable'));const key=String(++id),timer=setTimeout(()=>{commands.delete(key);reject(Error('Wokwi did not acknowledge '+command));},20000);commands.set(key,{resolve,reject,timer});port.postMessage({type:'command',command,params,id:key});});}
 async function status(){const r=await fetch('/api/rescue/status',{signal:AbortSignal.timeout(10000)});if(!r.ok)throw Error('Hospital bridge unavailable');return r.json();}
 async function configure(){try{
  const [firmware,diagram,state]=await Promise.all([fetch('/wokwi-main.py').then(r=>r.text()),fetch('/hospital-diagram.json').then(r=>r.text()),status()]);
  if(!state.topic)throw Error('Start the hospital bridge before loading the circuit');
  let code='INSTANCE = '+JSON.stringify(instance)+'\n'+firmware;
  code=code.replace(/TOPIC = "[^"]+"/,'TOPIC = '+JSON.stringify(state.topic));
  code=code.replaceAll("'device':'icu-esp32'","'instance':INSTANCE,'device':'icu-esp32'");
  code=code.replace("'codeblue-'+str(time.ticks_ms())","'codeblue-'+INSTANCE");
  code=code.replace("if data.get('command') == 'START':","if data.get('command') == 'START' and data.get('instance') == INSTANCE:");
  await command('serial-monitor:listen');await command('file:upload',{name:'main.py',text:code});await command('file:upload',{name:'diagram.json',text:diagram});
  ready=true;say('Hospital sensor ready to boot. Run starts the sensor and ns-3.');
 }catch(e){say('Sensor setup unavailable: '+e.message);}}
 window.addEventListener('message',event=>{if(event.origin!==origin||event.source!==frame.contentWindow||event.data?.type!=='init'||!event.data.port||port)return;
  port=event.data.port;port.onmessage=({data})=>{
   if(data.type==='hello')configure();
   if(data.type==='response'){const p=commands.get(data.id);if(p){clearTimeout(p.timer);commands.delete(data.id);data.error?p.reject(Error(data.result?.message||'Simulator command failed')):p.resolve(data.result);}}
   if(data.type==='event'&&data.event==='serial-monitor:data'){const text=new TextDecoder().decode(new Uint8Array(data.payload.bytes));output.textContent=(output.textContent==='No sensor execution yet.'?'':output.textContent)+text;output.textContent=output.textContent.slice(-20000);output.scrollTop=output.scrollHeight;
    if(mode==='embedded'){serialBuffer+=text;let end;while((end=serialBuffer.indexOf('\n'))>=0){const line=serialBuffer.slice(0,end).trim();serialBuffer=serialBuffer.slice(end+1);if(line.startsWith('HOSPITAL_EVENT ')){try{const event=JSON.parse(line.slice(15));if(event.instance===instance)eventChain=eventChain.then(async()=>{const r=await fetch('/api/rescue/sensor-event',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(event),signal:AbortSignal.timeout(10000)});if(!r.ok)throw Error('Sensor bridge rejected event');}).catch(e=>say(e.message));}catch{say('Malformed sensor serial event');}}}}
}
  };port.start();
 });
 return {get ready(){return ready;},instance,async start(source='embedded'){
  mode=source;serialBuffer='';lastAck='';
  if(mode==='embedded'){const r=await fetch('/hospital-serial.py');if(!r.ok)throw Error('Hospital firmware unavailable');await command('file:upload',{name:'main.py',text:(await r.text()).replace('__INSTANCE__',instance)});}
  else await configure();
  if(!ready)throw Error('Hospital sensor embed is not ready. See its connection status.');
  say('1/3 Booting hospital ESP32…');output.textContent='';
  if(started)await command('sim:restart',{pause:false});else {await command('sim:start',{firmware:'main.py',elf:'main.py'});started=true;}
  say(mode==='embedded'?'2/3 Waiting for hospital sensor serial heartbeat…':'2/3 Waiting for this sensor to connect through public MQTT…');
  const start=Date.now(),end=start+90000;let retried=false;
  while(Date.now()<end){if(mode==='wokwi'&&!retried&&Date.now()-start>35000){retried=true;say('Reconnecting the Wokwi public gateway (one retry)…');await command('sim:restart',{pause:false});}const s=await status();if(s.sensorConnected&&s.sensor?.instance===instance){say('3/3 Sensor connected. Starting ns-3 and sensor acquisition…');return instance;}await new Promise(r=>setTimeout(r,1000));}
  throw Error('Wokwi sensor heartbeat was not received within 90 seconds. No ns-3 run was started. Retry Run.');
 },async begin(run){if(mode==='embedded')await command('serial-monitor:write',{bytes:Array.from(new TextEncoder().encode(JSON.stringify({command:'START',runId:run.runId,instance})+'\n'))});},ack(data){const r=data.lastReceive,key=data.runId+':'+r?.seq;if(mode==='embedded'&&data.instance===instance&&r&&r.payloadVerified&&lastAck!==key){lastAck=key;command('serial-monitor:write',{bytes:Array.from(new TextEncoder().encode(JSON.stringify({command:'ACK',runId:data.runId,seq:r.seq,status:r.status,delayMs:r.delayMs})+'\n'))}).catch(e=>say(e.message));}},running(){say('Sensor and ns-3 are running. Serial acknowledgements come from the network receiver.');},async pause(){if(started){await command('sim:pause');say('Experiment complete. Sensor paused; Run restarts both simulators.');}},failed(e){say('Startup failed: '+e.message);}};
})();
