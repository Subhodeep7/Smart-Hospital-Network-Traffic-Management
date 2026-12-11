// Live end-to-end check. Starts real ns-3 runs through the page; never mocks predictions.
const {chromium}=require('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1116-1220-0_26.1116.1220.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
 const page=await browser.newPage({viewport:{width:1366,height:900}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:8084/ns3.html');
 await page.getByRole('button',{name:'Run Test'}).click({timeout:30000});
 console.log('Clicked Run Test in live portal');
 await page.waitForFunction(()=>document.querySelector('#message').textContent.includes('NetAnim is playing'),{},{timeout:240000});
 assert.equal(await page.locator('#results').isVisible(),false);
 const opened=await (await page.request.get('http://127.0.0.1:8084/api/ns3/status')).json();
 assert.equal(opened.replay.status,'OPEN');assert.equal(opened.replay.autoplay,true);
 console.log(JSON.stringify({phase:'NetAnim open',runId:opened.runId,replay:opened.replay}));
 fs.writeFileSync(path.join(__dirname,'active-browser-run.json'),JSON.stringify(opened,null,2));
 await page.screenshot({path:path.join(__dirname,'minimal-playing.png'),fullPage:true});
 await page.waitForSelector('#results:not([hidden])',{timeout:600000});
 const finished=await (await page.request.get('http://127.0.0.1:8084/api/ns3/status')).json();
 assert.ok(['FINISHED','CLOSED'].includes(finished.replay.status),JSON.stringify(finished));
 assert.equal(finished.runId,opened.runId);
 const results=await (await page.request.get('http://127.0.0.1:8084/api/ns3/results?run='+finished.runId)).json();
 const ml=results.modes['ml-adaptive'];
 const calls=ml.decisions.filter(d=>d.source==='ML_SERVICE'&&d.request_status==='OK');
 assert.equal(calls.length,52);assert.equal(ml.decisions.filter(d=>d.fallback).length,0);
 const changes=calls.filter(d=>d.old_weights!==d.new_weights);
 assert.ok(changes.length>0);
 for(const d of calls)assert.ok(ml.policies.some(p=>Number(p.time_s)===Number(d.time_s)&&p.new_weights===d.new_weights&&p.reason===d.selected_action));
 assert.equal(await page.locator('#flows tr').count(),9);
 assert.match(await page.locator('#model').innerText(),/52 predictions · 52 controller acknowledgements · 0 fallbacks/);
 await page.screenshot({path:path.join(__dirname,'minimal-results-verified.png'),fullPage:true});
 await page.setViewportSize({width:390,height:844});
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 await page.screenshot({path:path.join(__dirname,'minimal-mobile-verified.png'),fullPage:true});
 const audit=await page.request.get(new URL(await page.locator('#evidence').getAttribute('href'),page.url()).href);
 assert.equal(audit.status(),200);assert.ok((await audit.text()).includes('PREDICTED_CONGESTION'));
 assert.deepEqual(errors,[]);
 const report={passed:true,runId:finished.runId,replay:finished.replay,livePredictorCalls:calls.length,changes:changes.map(d=>({time:d.time_s,risk:d.congestion_risk,weights:d.new_weights})),jsErrors:errors,checks:['live button starts ns-3','native exact-trace acknowledgement','autoplay','results hidden during playback','results appear after replay','52 live predictions and controller acknowledgements','nine comparison rows','audit download','desktop and mobile layout']};
 fs.writeFileSync(path.join(__dirname,'browser-verification.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
