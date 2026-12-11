'use strict';
const $=id=>document.getElementById(id);
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const fmt=(v,suffix='',digits=1)=>finite(v)?v.toFixed(digits)+suffix:'—';
const node=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
let current={},pending=false,polling=false,frame=null;
async function api(path,body){const response=await fetch('/api/rescue/'+path,{method:body===undefined?'GET':'POST',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(10000)});const data=await response.json();if(!response.ok)throw Error(data.error||'Request failed');return data;}
function pill(id,text,kind=''){$(id).textContent=text;$(id).className='pill '+kind;}
function buttons(){$('open-netanim').disabled=pending||!current.available||current.busy||!current.runId||['LOADING','OPEN'].includes(current.netanim?.status);$('auto-netanim').disabled=!!current.busy||pending;const running=current.busy,source=$('source').value;$('run').disabled=pending||running||!current.available||(source!=='local'&&!window.HospitalSensor?.ready);$('protect').disabled=pending||!running||current.enabledAt!=null||!current.queue||current.queue.time<12.5;$('stop').disabled=pending||!running;$('source').disabled=$('duration').disabled=!!running||pending;}
function svg(tag,attrs,text){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;return n;}
function chart(data){const chart=$('delay-chart');chart.replaceChildren();const packets=(data.readings||[]).filter(r=>finite(r.delayMs)),max=Math.max(70,...packets.map(p=>p.delayMs))*1.1,duration=data.duration||120;
 for(let i=0;i<4;i++){const y=20+i*48;chart.append(svg('line',{x1:45,y1:y,x2:740,y2:y,stroke:'#263640'}),svg('text',{x:0,y:y+4},fmt(max*(1-i/3),'',0)));}
 const deadlineY=164-50/max*144;chart.append(svg('line',{x1:45,y1:deadlineY,x2:740,y2:deadlineY,stroke:'#d6a768','stroke-dasharray':'5 5'}),svg('text',{x:655,y:deadlineY-7},'50 ms limit'));
 if(data.enabledAt!=null){const x=45+data.enabledAt/duration*695;chart.append(svg('line',{x1:x,y1:15,x2:x,y2:170,stroke:'#71d6b3','stroke-dasharray':'3 5'}),svg('text',{x:Math.min(x+5,640),y:12},'QoS enabled'));}
 for(const p of packets){const x=45+p.receivedSimMs/(duration*1000)*695,y=164-p.delayMs/max*144;const dot=svg('circle',{cx:x,cy:y,r:3.6,fill:p.delayMs<=50?'#71d6b3':'#ed8e89'});dot.append(svg('title',{},'#'+p.seq+' · '+fmt(p.delayMs,' ms',3)));chart.append(dot);}
 chart.append(svg('text',{x:45,y:197},'0 s'),svg('text',{x:680,y:197},duration+' s'));
 if(!packets.length)chart.append(svg('text',{x:250,y:95},'Waiting for real receiver events'));
}
function render(data){const replay=data.netanim||{};$('netanim-status').textContent=replay.error?'NetAnim: '+replay.error:replay.status==='LOADING'?'NetAnim is parsing this run’s recorded trace…':replay.status==='OPEN'?'NetAnim opened this run’s trace · recorded replay':replay.status==='FINISHED'?'NetAnim replay finished':data.busy?'Live simulation running. NetAnim opens after the trace is complete.':'NetAnim: '+(replay.status||'not loaded')+' · recorded replay';const wasRunning=current.busy;current=data;if(wasRunning&&!data.busy&&data.source!=='local')window.HospitalSensor?.pause().catch(e=>window.HospitalSensor.failed(e));buttons();window.HospitalSensor?.ack(data);$('transport-path').textContent=(data.busy?data.source:$('source').value)==='embedded'?'Wokwi → serial bridge → ns-3 → hospital monitor':(data.busy?data.source:$('source').value)==='local'?'Local synthetic sensor → ns-3 → hospital monitor':'Wokwi → public MQTT → ns-3 → hospital monitor';const q=data.queue||{},source=data.latestSource,received=data.lastReceive,good=data.lastGood,sim=q.time||0,live=!!data.busy;
 const thisSensor=data.sensorConnected&&data.sensor?.instance===window.HospitalSensor?.instance;
 $('online').textContent=!data.available?'OFFLINE · no generated results':data.brokerConnected?'MQTT bridge online'+(thisSensor?' · hospital sensor connected':' · hospital sensor stopped / connecting'):'MQTT disconnected';
 if(live){$('source').value=data.source;$('duration').value=String(data.duration);}
 const missing=!source||live&&sim-(source.sentSimMs||0)/1000>3;
 const stale=!received||live&&sim-(received.receivedSimMs||0)/1000>3;
 const late=received?.delayMs>50;
 pill('source-status',!live?'SAVED / IDLE':missing?'NO RECENT DATA':'SENDING',!live?'':missing?'warn':'good');
 $('source-temp').textContent=fmt(source?.temperature,'',1);
 $('source-detail').textContent=source?fmt(source.humidity,'% humidity',1)+' · '+(data.source!=='local'?'Wokwi DHT22 · '+(data.source==='embedded'?'serial':'MQTT'):'local synthetic source'):'ESP32 + DHT22 · synthetic conditions';
 $('source-seq').textContent=source?'Sequence #'+source.seq+' · '+(data.source==='wokwi'?'received at MQTT bridge':data.source==='embedded'?'received at serial bridge':'received at local bridge'):'No source reading received';
 const result=!live?'SAVED / IDLE':stale?'STALE':late?'LATE':'ON TIME';
 pill('receiver-status',result,!live?'':stale||late?'bad':'good');$('monitor').classList.toggle('bad',live&&(stale||late));
 $('receiver-temp').textContent=fmt(good?.temperature,'',1);
 $('receiver-detail').textContent=received?'Latest packet #'+received.seq+' arrived in '+fmt(received.delayMs,' ms',2)+(received.payloadVerified?' · payload matched':''):'Waiting for a packet to cross ns-3.';
 $('receiver-seq').textContent=good?'Displaying accepted #'+good.seq+' · '+(live?fmt(Math.max(0,sim-good.receivedSimMs/1000),' s ago',1):'recorded reading'):'No reading has met the 50 ms demonstration deadline.';
 pill('network-status',!live?'SAVED / IDLE':q.enabled?'QOS ACTIVE':sim>=12.5?'CONGESTED':'BASELINE',!live?'':q.enabled?'good':sim>=12.5?'warn':'');
 $('queue-strip').replaceChildren();(q.classes||[null,null,null]).forEach((v,i)=>$('queue-strip').append(node('span',(q.enabled?['ICU','Lab','Guest'][i]:['Shared FIFO','Unused','Unused'][i])+' '+fmt(v,'',0))));
 $('queue-info').textContent=fmt(q.backlogPackets,' packets queued',0)+' · '+fmt(q.drops,' total qdisc drops',0);
 $('clock').textContent=fmt(sim,' / '+(data.duration||'—')+' s',0)+(live?'':' · saved');$('progress').value=data.duration?Math.min(100,sim/data.duration*100):0;
 let step='01 / READY',title='One sensor. One congested link. Visible evidence.',story='Run boots the embedded hospital sensor, waits for its sensor heartbeat, then starts ns-3 and acquisition.';
 if(pending&&!live){step='STARTING THE EXPERIMENT';title='Booting the sensor before starting ns-3';story='The embedded circuit must connect to the bridge before the network run begins. Previous results below remain labeled saved.';}
 else if(!data.available){title='The rescue bridge is offline';story=data.error||'Start the project launcher. No sample values are substituted.';}
 else if(data.error){step='RUN NEEDS ATTENTION';title='The experiment could not complete';story=data.error;}
 else if(!live&&data.runId){step='04 / EXPERIMENT COMPLETE';title='Inspect what the network actually delivered';story='These are saved measurements. Run again for live traffic. Before/after is an interactive demonstration, not a matched causal comparison.';}
 else if(live&&missing){step='WAITING FOR SENSOR';title='The network is running; source readings are missing';story='Check the Wokwi circuit and MQTT connection. QoS inside ns-3 cannot repair an upstream broker or sensor outage.';}
 else if(live&&sim<12.5){step='01 / NORMAL TRAFFIC';title='The sensor and hospital are communicating';story='Readings cross the ICU node and shared link. At 12.5 simulation seconds, lab and guest traffic increase; the 10 Mbps link stays unchanged.';}
 else if(live&&data.enabledAt==null){step='02 / CONGESTION';title=late||stale?'The sensor still works. Timely delivery is failing.':'Competing traffic is filling the shared link';story='The lab and guest senders now target 6 and 20 Mbps. Red dots are measured deadline misses. Apply adaptive QoS to enable class isolation and the existing predictive controller.';}
 else if(live){step='03 / PROTECTION ENABLED';title=!late&&!stale?'New readings are arriving on time':'Protection is enabled; waiting for delivery to recover';story='Background load is still high. Queue readback confirms what was installed. Class isolation can restore delivery before any additional ML weight change; the chart tells us whether recovery happened.';}
 $('step').textContent=step;$('headline').textContent=title;$('narration').textContent=story;
 $('before').textContent=fmt(data.before?.p95Ms,' ms',2);$('after').textContent=fmt(data.after?.p95Ms,' ms',2);
 $('before-note').textContent=(data.before?.received||0)+' received · '+(data.before?.late||0)+' late · p95';
 $('after-note').textContent=(data.after?.received||0)+' received · '+(data.after?.late||0)+' late · after 2 s transition';
 $('late').textContent=(data.summary?.late??'—')+' / '+(data.summary?.received??'—');$('pending').textContent=(data.summary?.unreceivedOver1s??'—')+' unreceived after 1 s; not confirmed drops';
 const predictions=data.predictions||[],p=predictions.at(-1),isModel=p?.source==='ML_SERVICE';
 $('risk').textContent=isModel?fmt(Number(p.congestion_risk)*100,'%',0):'—';$('weights').textContent=q.enabled?(q.weights||[]).join(' : '):'Shared FIFO';
 $('model-title').textContent=p?.source==='STATIC_FALLBACK'?'Model unavailable · static fallback':isModel?'Random Forest · '+p.model_version:'Model warming up';
 $('model-note').textContent=p?(q.enabled?'Actuation enabled. ':'Observe only; no QoS actuation. ')+p.selected_action+' · '+p.source+'. Weights shown are read from the simulator, not the requested policy.':'Waiting for 10 contiguous one-second telemetry windows.';
 try{$('features').textContent=p?.input_json?JSON.stringify(JSON.parse(p.input_json),null,2):'No complete model input window yet.';}catch{$('features').textContent='Input evidence unavailable.';}
 $('provenance').textContent=(data.runId||'No run')+' · '+(data.clock||'No timing evidence')+'. Queue wait is not measured. Source values are synthetic; payload equality is checked at the receiver.';
 $('packets').replaceChildren();for(const r of [...(data.readings||[])].reverse().slice(0,100)){const tr=node('tr');for(const value of ['#'+r.seq,fmt(r.temperature,' °C'),fmt(r.sentSimMs,'',3),fmt(r.receivedSimMs,'',3),fmt(r.delayMs,' ms',3),r.status])tr.append(node('td',value));$('packets').append(tr);}
 $('audit').replaceChildren();for(const e of [...(data.events||[])].reverse().slice(0,35))$('audit').append(node('p',e.type==='enabled'?'QoS enabled: native acknowledgement at '+fmt(e.time,' s',3):'#'+e.seq+' · '+e.type+' · '+(e.status||'injected into ICU node')+(e.delayMs!=null?' · '+fmt(e.delayMs,' ms',3):'')));
 $('replay').disabled=!received;chart(data);
 $('freshness').textContent=(live?'LIVE':'SAVED / IDLE')+' · checked '+new Date().toLocaleTimeString()+(live?' · simulator lag '+fmt(data.simulatorLagMs,' ms',0):'');
 $('chart-caption').textContent='ns-3 one-way delay, not RTT. Sensor-to-bridge transit is excluded.'+(data.simulatorLagMs>250?' The simulator is behind wall time; sensor pacing may be affected.':'');
 if(!pending){$('message').classList.toggle('error',!!data.error);$('message').textContent=data.error||(!data.available?'Start the project launcher.':data.source==='local'&&live?'Local synthetic source selected explicitly; Wokwi is not supplying this run.':!data.sensorConnected&&!live?'Run boots the hospital sensor and connects it to ns-3. Open the circuit panel to watch startup.':'Synthetic data only. Sensor-to-bridge transport is excluded from measured ns-3 delay.');}
}
async function tick(){if(polling)return;polling=true;try{render(await api('status'));}catch(error){current={available:false,busy:false};buttons();$('online').textContent='OFFLINE · connection lost';$('freshness').textContent='STALE DISPLAY · not live';$('message').textContent=error.message;$('message').classList.add('error');}finally{polling=false;}}
async function action(path,body={}){pending=true;buttons();try{await api(path,body);await tick();}catch(error){$('message').textContent=error.message;$('message').classList.add('error');}finally{pending=false;buttons();}}
$('run').onclick=async()=>{
 if($('source').value==='local')return action('run',{source:'local',duration:Number($('duration').value),openNetAnim:$('auto-netanim').checked});
 pending=true;buttons();try{const source=$('source').value;const instance=await window.HospitalSensor.start(source);const run=await api('run',{source,duration:Number($('duration').value),instance,openNetAnim:$('auto-netanim').checked});await window.HospitalSensor.begin(run);window.HospitalSensor.running();await tick();}
 catch(error){$('message').textContent=error.message;$('message').classList.add('error');await window.HospitalSensor.pause().catch(()=>{});window.HospitalSensor.failed(error);}
 finally{pending=false;buttons();}
};$('protect').onclick=()=>action('enable');$('stop').onclick=()=>action('stop');$('source').onchange=buttons;
$('replay').onclick=()=>{const p=current.lastReceive;if(!p)return;if(frame)cancelAnimationFrame(frame);$('replay-note').textContent='Recorded #'+p.seq+' · '+fmt(p.delayMs,' ms',3)+' at 1×; hop positions schematic.';if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;const path=$('transit-path'),start=performance.now(),length=path.getTotalLength();function animate(now){const t=Math.min(1,(now-start)/Math.max(.001,p.delayMs)),point=path.getPointAtLength(t*length);$('packet').setAttribute('cx',point.x);$('packet').setAttribute('cy',point.y);$('packet').setAttribute('visibility',t<1?'visible':'hidden');if(t<1)frame=requestAnimationFrame(animate);}animate(start);};
chart({});async function poll(){await tick();setTimeout(poll,1000);}poll();

$('open-netanim').onclick=()=>action('netanim');
