// Offline layout smoke test only: no simulator or predictor is called.
const {chromium}=require('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1116-1220-0_26.1116.1220.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
 const page=await browser.newPage({viewport:{width:1366,height:900}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 let state={phase:'READY',busy:false,replay:{status:'IDLE'}};
 const modes=Object.fromEntries(['baseline','static','ml-adaptive'].map(mode=>[mode,{flows:['ICU','Lab','Guest'].map(c=>({class:c,rx_packets:100,tx_packets:102,lost_packets:2,mean_delay_ms:12,mean_jitter_ms:1,throughput_mbps:2})),decisions:[],policies:[]}]));
 await page.route('http://portal.test/**',async route=>{
  const url=new URL(route.request().url());
  if(url.pathname==='/api/ns3/run'){state={phase:'COMPLETE',busy:false,runId:'fixture',replay:{status:'OPEN'}};return route.fulfill({json:state})}
  if(url.pathname==='/api/ns3/status')return route.fulfill({json:state});
  if(url.pathname==='/api/ns3/results')return route.fulfill({json:{runId:'fixture',modes}});
  const rel={'/ns3.html':'ns3.html','/js/ns3.js':'js/ns3.js','/css/ns3.css':'css/ns3.css'}[url.pathname];
  if(!rel)return route.abort();
  return route.fulfill({path:path.join(__dirname,'../backend/src/main/resources/static',rel),contentType:rel.endsWith('.js')?'text/javascript':rel.endsWith('.css')?'text/css':'text/html'});
 });
 await page.goto('http://portal.test/ns3.html');await page.getByRole('button',{name:'Run Test'}).click();
 await page.waitForFunction(()=>document.querySelector('#message').textContent.includes('NetAnim is playing'));
 assert.equal(await page.locator('#results').isVisible(),false);
 state.replay.status='FINISHED';await page.waitForSelector('#results:not([hidden])');
 assert.equal(await page.locator('#flows tr').count(),9);
 assert.match(await page.locator('#model').innerText(),/ML not verified/);
 await page.screenshot({path:path.join(__dirname,'minimal-layout-fixture.png'),fullPage:true});
 await page.setViewportSize({width:390,height:844});
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 await page.screenshot({path:path.join(__dirname,'minimal-mobile-fixture.png'),fullPage:true});
 assert.deepEqual(errors,[]);console.log('PASS: browser replay gating, results, desktop/mobile layout; synthetic fixture only');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
