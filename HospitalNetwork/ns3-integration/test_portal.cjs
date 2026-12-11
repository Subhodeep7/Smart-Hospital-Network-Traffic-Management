// Offline browser-controller contract test. Fixtures are not simulation evidence.
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const elements={};
function element(){return {hidden:false,disabled:false,textContent:'',children:[],append(x){this.children.push(x)},replaceChildren(){this.children=[]}}}
const document={getElementById(id){return elements[id]??=element()},createElement:element};
let status={phase:'READY',busy:false,replay:{status:'IDLE'}},post=null,resultFetches=0;
const flow={class:'ICU',rx_packets:'10',tx_packets:'12',lost_packets:'2',mean_delay_ms:'5',mean_jitter_ms:'2',throughput_mbps:'1'};
const decision={time_s:'45',source:'ML_SERVICE',request_status:'OK',api_response:'{}',old_weights:'1:1:1',new_weights:'7:2:1',selected_action:'PREDICTED_CONGESTION',fallback:''};
const data={runId:'test',modes:Object.fromEntries(['baseline','static','ml-adaptive'].map(m=>[m,{flows:['ICU','Lab','Guest'].map(c=>({...flow,class:c})),decisions:m==='ml-adaptive'?[decision]:[],policies:[{time_s:'45',new_weights:'7:2:1',reason:'PREDICTED_CONGESTION'}]}]))};
const context=vm.createContext({document,URLSearchParams,setInterval(){},fetch:async(url,options)=>({ok:true,json:async()=>{
 if(options?.method==='POST'){post=JSON.parse(options.body);status={phase:'RUNNING',busy:true,runId:'test',replay:{status:'WAITING'}};return status}
 if(url.includes('results?')){resultFetches++;return data}return structuredClone(status);
}})});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../backend/src/main/resources/static/js/ns3.js'),'utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 await tick();assert.equal(elements.run.disabled,false);
 await elements.run.onclick();assert.equal(post.openNetAnim,true);assert.equal(post.mode,'all');assert.equal(elements.results.hidden,true);
 status={phase:'COMPLETE',busy:false,runId:'test',replay:{status:'OPEN'}};
 await vm.runInContext('refresh()',context);assert.equal(resultFetches,0);assert.equal(elements.run.disabled,true);
 status.replay.status='FINISHED';await vm.runInContext('refresh()',context);
 assert.equal(elements.results.hidden,false);assert.equal(elements.flows.children.length,9);
 assert.match(elements.model.textContent,/1 predictions · 1 controller acknowledgements · 0 fallbacks/);
 assert.match(elements.policy.textContent,/45 s: 1:1:1 → 7:2:1/);
 assert.equal(elements.run.disabled,false);
 const metrics=vm.runInContext('aggregate([{class:"ICU",rx_packets:10,tx_packets:12,lost_packets:2,mean_delay_ms:5,mean_jitter_ms:2,throughput_mbps:1},{class:"ICU",rx_packets:20,tx_packets:20,lost_packets:0,mean_delay_ms:8,mean_jitter_ms:4,throughput_mbps:2}],"ICU")',context);
 assert.equal(metrics[0],7);assert.equal(metrics[1],94/28);assert.equal(metrics[2],3);assert.equal(metrics[3],6.25);
 status={phase:'READY',busy:false};await vm.runInContext('refresh()',context);assert.equal(elements.run.disabled,true);
 console.log('PASS: run request, replay gating, nine rows, ML acknowledgement, weighted metrics, legacy-worker guard');
})().catch(e=>{console.error(e);process.exitCode=1});
