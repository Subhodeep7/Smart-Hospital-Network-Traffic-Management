'use strict';
const $ = id => document.getElementById(id);
let selectedId = null;
let available = false;
let busy = false;
let resultsLoaded = false;
let modelChecked = 0;
let savedResults = [];
let latestState = null;
let pollActive = false;
const modeNames = {NONE:"Baseline",STATIC:"Static QoS",ADAPTIVE:"Adaptive QoS"};
const modeHelp = {NONE:"Everyone shares one queue. Watch what happens to ICU delay when heavy downloads start.",STATIC:"Separate traffic classes reserve a 2 Mbps ICU share. Compare delay with the baseline under the same load.",ADAPTIVE:"Start with reserved shares, then let predictions adjust borrowing limits. Watch the decision history for an actual change."};
const fmt = (v, digits=1, suffix='') => Number.isFinite(v) ? v.toFixed(digits)+suffix : '—';
async function api(path, body) {
    const response = await fetch(path, body === undefined ? {signal:AbortSignal.timeout(10000)} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Request failed ('+response.status+')');
    return data;
}
function cell(row, text, className) {
    const td=document.createElement('td');td.textContent=text;
    if(className)td.className=className;row.append(td);
}
function svgElement(type, attrs, text) {
    const el=document.createElementNS('http://www.w3.org/2000/svg',type);
    for(const [key,value] of Object.entries(attrs))el.setAttribute(key,value);
    if(text!==undefined)el.textContent=text;return el;
}
function chart(id, records, field, multiplier=1, ceiling=null) {
    const svg=$(id);svg.replaceChildren();
    const values=records.map(r=>r[field]==null?null:r[field]*multiplier);
    const max=ceiling || Math.max(10,...values.filter(v=>v!=null))*1.15;
    for(let i=0;i<4;i++) {
        const y=15+i*47;
        svg.append(svgElement('line',{x1:45,y1:y,x2:585,y2:y,class:'grid'}));
        svg.append(svgElement('text',{x:2,y:y+4},(max*(1-i/3)).toFixed(0)));
    }
    if(!records.length){svg.append(svgElement('text',{x:190,y:90},'Run an experiment to collect measurements'));return;}
    let points=[];
    const flush=()=>{if(points.length)svg.append(svgElement('polyline',{points:points.join(' '),class:'series'}));points=[];};
    values.forEach((value,i)=>{if(value==null){flush();return;}points.push((45+i*540/Math.max(1,values.length-1))+','+(156-value/max*141));});flush();
    svg.append(svgElement('text',{x:45,y:183},new Date(records[0].windowStart).toLocaleTimeString()));
    svg.append(svgElement('text',{x:490,y:183},new Date(records.at(-1).windowStart).toLocaleTimeString()));
}
function devices(items) {
    $('devices').replaceChildren();
    $('device-count').textContent=busy?items.filter(i=>i.status==='ONLINE').length+' / 3 receiving':'Saved readings · generators stopped';
    for(const item of items) {
        const tr=document.createElement('tr');const r=item.latest;
        cell(tr,({'icu-01':'ICU pulse sensor','lab-01':'Lab temperature','room-01':'Guest room sensor'})[item.device.id]||item.device.id);cell(tr,!busy?'Stopped':item.status==='ONLINE'?'Receiving':'No recent reading',item.status==='ONLINE'?'online':'offline');
        cell(tr,r?fmt(r.sensorValue,2,' '+item.device.unit):'—');
        cell(tr,r?fmt(r.networkDelayMs,2,' ms'):'—');cell(tr,r?r.sequenceNumber:'—');$('devices').append(tr);
    }
}
function policy(data, events) {
    $('policy-state').textContent=busy?'LIVE NETWORK RULE':'NETWORK IDLE';$('policy-profile').textContent=({BASELINE:'One shared queue',STATIC_HTB:'Fixed bandwidth reservations',ADAPTIVE_RELAX:'Reserved shares · normal borrowing',ADAPTIVE_PROTECT:'ICU protection · guest borrowing limited'})[data.profile]||data.profile;
    $('link-state').textContent='Policy: '+data.profile;
    $('policy-error').textContent=data.lastError || '';
    $('allocations').replaceChildren();
    const baseline=data.profile==='BASELINE', protect=data.profile==='ADAPTIVE_PROTECT';
    $('policy-description').textContent=!data.actuatorEnabled?'Linux actuation is disabled. This backend cannot apply network QoS.':baseline?
        'One shared queue, capped at 10 Mbps. No departmental reservation.':protect?
        'Protection active: ICU can borrow up to 6 Mbps; guest borrowing is capped at 4 Mbps.':
        'Departmental reservations active. Spare bandwidth can be borrowed up to each ceiling.';
    if(!baseline)for(const [name,rate,ceil] of [['ICU',2,protect?6:4],['LAB',4,8],['GUEST',protect?.5:1,protect?4:10]]) {
        const row=document.createElement('div');row.className='allocation';
        for(const text of [name,rate+' Mbps reserved',ceil+' Mbps ceiling']){const span=document.createElement('span');span.textContent=text;row.append(span);}
        $('allocations').append(row);
    }
    $('events').replaceChildren();
    for(const event of events.filter(e=>!selectedId || e.experimentId===selectedId).slice(0,6)) {
        const p=document.createElement('p');p.textContent=new Date(event.appliedAt).toLocaleTimeString()+' · '+event.triggerReason+' → '+event.newProfile+(event.success?'':' · FAILED');
        const note=document.createElement('strong');note.className='event-note';note.textContent=!event.success?'Queue change failed — inspect the error':({EXPERIMENT_START:'Trial started: initial bandwidth rules installed.',EXPERIMENT_STOP:'Trial ended: the shared baseline queue was restored.',PREDICTED_CONGESTION:'High predicted risk persisted: ICU ceiling increased to 6 Mbps; guest ceiling reduced to 4 Mbps.',ML_UNAVAILABLE_STATIC_FALLBACK:'Prediction unavailable: fixed reservations provide fallback protection.'})[event.triggerReason]||'The controller updated the bandwidth policy.';p.prepend(note);if(!event.success)p.className='error';$('events').append(p);
    }
}
async function loadResults() {
    try {
        const rows=await api('/api/lab/results');savedResults=rows;$('results').replaceChildren();
        if(!selectedId && rows.length)selectedId=(rows.find(row=>row.completed)||rows[0]).experimentId;
        for(const row of rows.slice(0,12)) {
            const tr=document.createElement('tr');
            const td=document.createElement('td');const button=document.createElement('button');button.textContent='#'+row.experimentId;
            button.disabled=busy;button.title=busy?'Wait for the live run to finish':'Show this saved trial';button.addEventListener('click',()=>{selectedId=row.experimentId;tick();});td.append(button);tr.append(td);
            cell(tr,(modeNames[row.mode]||row.mode)+(row.completed?'':' (partial)'));cell(tr,row.seed);cell(tr,row.windows);
            cell(tr,fmt(row.medianWindowP95Ms,2,' ms'));cell(tr,fmt(row.p95OfWindowP95Ms,2,' ms'));
            cell(tr,row.meanLossRate==null?'—':fmt(row.meanLossRate*100,2,' %'));
            cell(tr,row.meanUtilization==null?'—':fmt(row.meanUtilization*100,1,' %'));$('results').append(tr);
        }
        if(!rows.length){const tr=document.createElement('tr');cell(tr,'No completed trials yet. Run one above.');$('results').append(tr);}
        resultsLoaded=true;
    } catch(error){$('feedback').textContent=error.message;}
}
async function tick() {
    if(pollActive)return;pollActive=true;
    try {
        const state=await api('/api/lab/status');latestState=state;const wasBusy=busy;
        available=state.available;busy=state.busy;
        $('runtime').textContent=available?'LINUX NETWORK LAB':'NETWORK AGENT OFFLINE';$('runtime').className='badge'+(available?' live':'');
        $('phase').textContent=state.phase;
        if(busy && state.mode){$('mode').value=state.mode;$('duration').value=String(state.duration);if(state.seed!=null)$('seed').value=state.seed;}
        $('run').disabled=$('compare').disabled=!available || busy;$('stop').disabled=!busy;
        for(const id of ['mode','duration','seed'])$(id).disabled=busy;
        document.querySelectorAll('#results button').forEach(button=>button.disabled=busy);
        updateModeHelp();
        $('progress-bar').style.width=(state.duration?Math.min(100,state.elapsed/state.duration*100):0)+'%';
        if(state.error){$('feedback').textContent=state.error;$('feedback').className='error';}
        else{$('feedback').className='';$('feedback').textContent=busy?
            state.mode+' · '+state.phase+' · '+Math.floor(state.elapsed)+' / '+state.duration+' seconds':
            available?'Ready. Choose a mode to run real traffic, or inspect a saved trial below.':'Start START_NETWORK_LAB.ps1 to connect the real Linux network.';}
        if(state.experimentId && (busy || !selectedId))selectedId=state.experimentId;
        if(available && (!resultsLoaded || (wasBusy && !busy)))await loadResults();
        if(Date.now()-modelChecked>15000){
            const model=await api('/api/lab/model');modelChecked=Date.now();
            const report=model.report, test=report?.results?.test;
            $('model-status').textContent=model.model_loaded?'TRAINED · '+model.model_version:'MODEL UNAVAILABLE · STATIC FALLBACK';
            $('model-details').textContent=test? 'Held-out test: '+test.samples+' windows · precision '+fmt(test.precision*100,1,'%')+' · recall '+fmt(test.recall*100,1,'%')+' · F1 '+fmt(test.f1,3)+'. Train trials: '+report.splitExperiments.train.join(', ')+'. Validation: '+report.splitExperiments.validation.join(', ')+'. Test: '+report.splitExperiments.test.join(', ')+'.':'Train and reload the model to enable predictive control. Fixed QoS remains available.';
        }
        const [qos,events]=await Promise.all([api('/api/qos/current'),api('/api/qos/events')]);policy(qos,events);
        if(selectedId) {
            $('experiment-label').textContent=(busy?'LIVE':'SAVED')+' · experiment #'+selectedId;
            const [records,items,predictions]=await Promise.all([api('/api/metrics/'+selectedId),api('/api/iot/devices?experimentId='+selectedId),api('/api/predictions/'+selectedId)]);
            const latest=records.at(-1);
            $('delay').textContent=fmt(latest?.icuDelayP95Ms,1,' ms');
            $('loss').textContent=latest?.icuLossRate==null?'—':fmt(latest.icuLossRate*100,2,' %');
            $('util').textContent=latest?.bottleneckUtilization==null?'—':fmt(latest.bottleneckUtilization*100,1,' %');
            const prediction=predictions[0];
            explainState(state,qos,records,prediction);$('risk').textContent=prediction?fmt(prediction.congestionRisk*100,0,' %'):'—';
            $('prediction-source').textContent=prediction?prediction.predictionSource+' · '+prediction.modelVersion:'No predictions for this mode yet';
            chart('delay-chart',records,'icuDelayP95Ms');chart('util-chart',records,'bottleneckUtilization',100,100);devices(items);
        } else {chart('delay-chart',[],'icuDelayP95Ms');chart('util-chart',[],'bottleneckUtilization');explainState(state,qos,[],null);}
        $('updated').textContent='Last checked '+new Date().toLocaleTimeString()+'. Saved trial charts retain their recorded values; policy card shows current network state.';
    } catch(error){$('feedback').textContent='Connection error: '+error.message;$('story-context').textContent='Connection interrupted';$('story-title').textContent='Live updates are unavailable';$('story-body').textContent='Displayed readings may be old. The dashboard will retry automatically; do not interpret them as current traffic.';} finally {pollActive=false;}
}
async function start(compare) {
    $('run').disabled=$('compare').disabled=true;
    try {
        const data=await api('/api/lab/'+(compare?'compare':'run'),{mode:$('mode').value,duration:Number($('duration').value),seed:Number($('seed').value),trials:1});
        resultsLoaded=false;selectedId=null;$('feedback').textContent='Starting the network experiment…';await tick();
    } catch(error){$('feedback').textContent=error.message;$('run').disabled=$('compare').disabled=!available || busy;}
}
$('run').addEventListener('click',()=>start(false));$('compare').addEventListener('click',()=>start(true));
$('stop').addEventListener('click',async()=>{try{await api('/api/lab/stop',{});$('feedback').textContent='Stopping traffic and restoring baseline…';}catch(error){$('feedback').textContent=error.message;}});
$('refresh-results').addEventListener('click',loadResults);
$('mode').addEventListener('change',updateModeHelp);updateModeHelp();loadReference();
async function poll(){await tick();setTimeout(poll,2000);}poll();

function updateModeHelp() {$('mode-help').textContent=modeHelp[$('mode').value];}
function explainState(state,qos,records,prediction) {
    const saved=savedResults.find(r=>r.experimentId===selectedId);
    const live=state.busy && state.phase!=='STARTING';
    const phase=live?state.phase:null;
    const mode=live?state.mode:saved?.mode;
    const last=records.at(-1);
    $('measurement-context').textContent=(live?'Live':'Saved')+(selectedId?' · trial #'+selectedId:' · no trial');
    $('story-context').textContent=state.busy?'LIVE DEMONSTRATION':selectedId?'SAVED TRIAL · NOT LIVE':'READY TO START';
    for(const [id,p] of [['step-low','LOW LOAD'],['step-high','OVERLOAD'],['step-recovery','RECOVERY']]) {
        $(id).classList.toggle('current',phase===p);
        if(phase===p)$(id).setAttribute('aria-current','step');else $(id).removeAttribute('aria-current');
    }
    $('flow-rule').textContent=live?(qos.profile==='BASELINE'?'One shared queue for everyone':qos.profile==='ADAPTIVE_PROTECT'?'ICU protected · guests limited':'Separate queues with reserved shares'):'Diagram of the shared path · no live traffic shown';
    let title,body,watch,speech;
    if(!state.available || state.error) {
        title='The network lab needs attention';body=state.error||'The network agent is offline. Start the lab using START_NETWORK_LAB.cmd.';watch='Saved results can still explain previous runs. Live measurements require the Linux network agent.';
    } else if(state.phase==='STARTING' && state.busy) {
        title='Preparing the network and sensors';body='Creating the traffic sources and installing the initial queue rules. Measurements will appear when packets arrive.';watch='Wait for Normal traffic. Any previous readings below are saved values, not this new trial.';
    } else if(!state.busy) {
        title=saved?(saved.completed?'Demonstration complete — explore what happened':'This trial was stopped before completion'):'Ready to see congestion happen?';
        const delay=saved?.overload?.medianWindowP95Ms;
        body=saved?`${modeNames[mode]||mode} · trial #${selectedId}. ${Number.isFinite(delay)?'Typical overload delay was '+fmt(delay,2,' ms')+'. ':''}The readings and charts below are saved. Sensors stop when a run ends.`:'Choose Baseline and start a run. It will add heavy downloads automatically, then reduce them so you can see recovery.';
        watch=saved?'Select another saved trial to compare, or run a different mode with the same seed and duration. The current network rule resets after a trial; the history preserves its decisions.':'First observe the shared queue, then try static and adaptive QoS. The link capacity stays 10 Mbps in every mode.';
    } else if(phase==='LOW LOAD') {
        title='Normal traffic: there is room on the link';body='The sensors are sending readings. Lab and guest transfers target 1 and 2 Mbps, leaving room on the shared 10 Mbps link.';watch='Check that sensor message numbers increase. This establishes the delay before heavy downloads begin.';
    } else if(phase==='OVERLOAD') {
        title=qos.profile==='ADAPTIVE_PROTECT'?'Heavy downloads: adaptive protection is active':'Heavy downloads: traffic is competing for space';body='Lab and guest transfers now target 6 and 20 Mbps. Their combined demand exceeds the 10 Mbps link, so queues form and actual throughput is limited.';
        watch=mode==='NONE'?'Watch ICU delay rise as packets wait in the shared queue. A busy link and a delayed packet are different measurements.':qos.profile==='ADAPTIVE_PROTECT'?'The controller increased the ICU borrowing ceiling to 6 Mbps and capped guest borrowing at 4 Mbps. Look for the successful decision below.':'Reserved ICU bandwidth can keep delay low even while the link is full. In adaptive mode, a change occurs only after sustained high predictions.';
    } else {
        title='Recovery: competing traffic has reduced';body='Lab and guest transfer targets return to 1 and 2 Mbps. Queued packets can drain and delay can fall.';watch=mode==='ADAPTIVE'?'Protection can remain active during recovery. Five low-risk predictions start a 30-second cooldown; a short run may end before it relaxes.':'Compare the delay curve before, during and after overload. Finishing the run saves these measurements.';
    }
    if(live && last?.bottleneckUtilization!=null)body+=' Measured link use: '+fmt(last.bottleneckUtilization*100,0,'%')+'.';
    speech=mode==='NONE'?'All traffic shares one queue. When bulk transfers fill it, important ICU packets can wait behind other traffic.':mode==='STATIC'?'We keep the same link capacity but reserve an ICU share using separate traffic classes. This is why a busy link need not mean high ICU delay.':'The predictor uses recent measurements to estimate congestion. Sustained high risk changes borrowing limits; static reservations provide protection if prediction is unavailable.';
    $('story-title').textContent=title;$('story-body').textContent=body;$('story-watch').textContent=watch;$('speaker-line').textContent=speech;
}
async function loadReference() {
    try {
        const data=await api('/reports/comparison.json');$('reference-cards').replaceChildren();
        for(const mode of ['NONE','STATIC','ADAPTIVE']) {
            const row=data[mode];if(!row)continue;
            const card=document.createElement('article');card.className='reference-card';
            const name=document.createElement('span');name.textContent=modeNames[mode];
            const value=document.createElement('strong');value.textContent=fmt(row.medianOverloadWindowP95Ms,2,' ms');
            const note=document.createElement('small');note.textContent=row.trials.length+' saved reference trials · overload delay';
            card.append(name,value,note);$('reference-cards').append(card);
        }
    } catch(error){$('reference-cards').textContent='Reference summary unavailable. Your saved trials are listed above.';}
}
