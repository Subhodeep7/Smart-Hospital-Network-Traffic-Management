'use strict';
const $=id=>document.getElementById(id);
const labels={baseline:'Baseline FIFO',static:'Static QoS','ml-adaptive':'ML adaptive'};
const number=x=>Number.isFinite(Number(x))?Number(x):0;
let loadedRun='',polling=false,submitting=false;
async function api(path,body){
 const response=await fetch('/api/ns3/'+path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 const data=await response.json();if(!response.ok)throw Error(data.error||'Request failed');return data;
}
function aggregate(flows,traffic){
 const rows=flows.filter(f=>f.class===traffic);if(!rows.length)return null;
 const sum=key=>rows.reduce((n,r)=>n+number(r[key]),0);
 const received=sum('rx_packets'),pairs=rows.reduce((n,r)=>n+Math.max(0,number(r.rx_packets)-1),0),sent=sum('tx_packets');
 return [received?rows.reduce((n,r)=>n+number(r.mean_delay_ms)*number(r.rx_packets),0)/received:null,
 pairs?rows.reduce((n,r)=>n+number(r.mean_jitter_ms)*Math.max(0,number(r.rx_packets)-1),0)/pairs:null,
 sum('throughput_mbps'),sent?100*sum('lost_packets')/sent:null];
}
function render(data,replay){
 $('flows').replaceChildren();
 for(const [mode,label] of Object.entries(labels)){
  const d=data.modes[mode];if(!d)continue;
  for(const traffic of ['ICU','Lab','Guest']){
   const values=aggregate(d.flows||[],traffic);if(!values)continue;
   const tr=document.createElement('tr');if(mode==='ml-adaptive')tr.className='ml';
   for(const value of [label,traffic,...values.map(v=>v===null?'—':v.toFixed(3))]){const td=document.createElement('td');td.textContent=value;tr.append(td)}
   $('flows').append(tr);
  }
 }
 const ml=data.modes['ml-adaptive']||{},decisions=ml.decisions||[],policies=ml.policies||[];
 const successful=decisions.filter(d=>d.source==='ML_SERVICE'&&d.request_status==='OK'&&d.api_response);
 const fallbacks=decisions.filter(d=>d.source==='STATIC_FALLBACK'||d.fallback);
 const confirmed=successful.filter(d=>policies.some(p=>Math.abs(number(p.time_s)-number(d.time_s))<.001&&p.new_weights===d.new_weights&&p.reason===d.selected_action));
 $('model').textContent=successful.length?`ML: ${successful.length} predictions · ${confirmed.length} controller acknowledgements · ${fallbacks.length} fallbacks`:'ML not verified: no successful predictor responses recorded.';
 const changes=confirmed.filter(d=>d.old_weights!==d.new_weights);
 $('policy').textContent=changes.length?changes.map(d=>`Policy changed at ${number(d.time_s)} s: ${d.old_weights} → ${d.new_weights}`).join(' · '):'No confirmed ML policy change in this run.';
 $('replay').textContent=({FINISHED:'NetAnim replay finished',CLOSED:'NetAnim window closed',FAILED:'NetAnim failed',DISABLED:'NetAnim not launched'})[replay.status]||'Replay not verified';
 $('evidence').hidden=!decisions.length;
 $('evidence').href='/api/ns3/artifact?'+new URLSearchParams({run:data.runId,mode:'ml-adaptive',file:'ml_decisions.csv'});
 $('evidence').download='ml_decisions.csv';$('results').hidden=false;
}
async function refresh(){
 if(polling||submitting)return;polling=true;
 try{
  const s=await api('status'),r=s.replay;
  if(!r){$('run').disabled=true;$('message').textContent='Automatic NetAnim launch needs the updated simulation service.';return}
  const active=s.busy||['WAITING','OPENING','OPEN'].includes(r.status);
  $('run').disabled=active;
  if(active){$('results').hidden=true;$('message').textContent=r.status==='OPEN'?'NetAnim is playing. Finish playback or close its window to see results.':s.phase==='OPENING_REPLAY'?'Opening NetAnim…':'Running test…';return}
  $('message').textContent=s.error||r.error||(s.phase==='COMPLETE'?'Test complete.':'Ready to run.');
  if(s.phase==='COMPLETE'&&s.runId&&['FINISHED','CLOSED','FAILED','DISABLED'].includes(r.status)&&loadedRun!==s.runId){
   const data=await api('results?'+new URLSearchParams({run:s.runId}));render(data,r);loadedRun=s.runId;
  }
 }catch(error){$('message').textContent='Simulation service unavailable. '+error.message;$('run').disabled=true}
 finally{polling=false}
}
$('run').onclick=async()=>{
 if(submitting)return;submitting=true;$('run').disabled=true;$('results').hidden=true;$('message').textContent='Starting test…';
 try{await api('run',{mode:'all',duration:60,scenario:'hospital-phases',openNetAnim:true});loadedRun=''}
 catch(error){$('message').textContent=error.message;$('run').disabled=false;return}
 finally{submitting=false}
 await refresh();
};
refresh();setInterval(refresh,1500);
