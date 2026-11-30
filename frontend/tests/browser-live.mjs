// Opt-in live portfolio acceptance. Credentials are read only from an ignored
// private manifest. Screenshots use only the labelled synthetic demo account.
import {spawn} from 'node:child_process';
import {readFile,mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {waitForCondition} from './browser-readiness.mjs';

if(process.env.SALONPULSE_LIVE_ACCEPTANCE!=='1')throw Error('Explicit live acceptance opt-in required');
const root=resolve(import.meta.dirname,'../..');
const state=JSON.parse(await readFile(resolve(root,process.env.SALONPULSE_DEMO_STATE??'.neon-setup/cloud/day10-demo.private.json'),'utf8'));
if(state.synthetic!==true||state.label!=='Gulberg Studio (Synthetic Portfolio Demo)')throw Error('Synthetic demo manifest required');
const screenshotsOnly=process.env.SALONPULSE_SCREENSHOTS_ONLY==='1';
const origin='https://salonpulse-omega.vercel.app',api='https://salonpulse-api.onrender.com';
const profile=resolve(root,'.neon-setup/day10-browser-'+Date.now());await mkdir(profile,{recursive:true});
const images=resolve(root,'docs/images');await mkdir(images,{recursive:true});
const child=spawn(process.env.CHROME_PATH??'C:/Program Files/Google/Chrome/Application/chrome.exe',[
 '--headless=new','--disable-gpu','--disable-quic','--disable-http2','--disable-background-timer-throttling',
 '--disable-renderer-backgrounding','--no-first-run','--no-default-browser-check','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));let socket;let seq=0;const pending=new Map();const errors=[];let checks=0;let interceptor=null;let bearer=null;let coldChecked=false;const screenshots=[];const calls=[];const statuses=[];
const check=(value,label)=>{if(!value)throw Error(label);checks++;};
async function command(method,params={}){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>{pending.delete(id);reject(Error('Browser command timed out: '+method));},45000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await command('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error('Browser evaluation failed (private details suppressed)');return r.result.value;}
async function wait(expression,label){for(let i=0;i<150;i++){if(await evaluate(expression))return;await sleep(250);}const alert=await evaluate('document.querySelector("[role=alert]")?.textContent??"no alert"');console.error(JSON.stringify({failed:label,alert,statuses:statuses.slice(-15)}));throw Error('Readiness failed: '+label);}
async function click(label,scope='document'){const expression=`[...${scope}.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(label)}&&!b.disabled)`;await wait('!!('+expression+')','button '+label);await evaluate(expression+'.click()');}
async function fill(values){await evaluate('('+((values)=>{for(const [name,value]of Object.entries(values)){const e=document.querySelector('[name="'+name+'"]');if(!e)throw Error('Field unavailable');const proto=e.tagName==='SELECT'?HTMLSelectElement.prototype:HTMLInputElement.prototype;Object.getOwnPropertyDescriptor(proto,'value').set.call(e,value);e.dispatchEvent(new Event(e.tagName==='SELECT'?'change':'input',{bubbles:true}));}}).toString()+')('+JSON.stringify(values)+')');}
async function login(record){await evaluate('location.hash="login"');await wait('!!document.querySelector("input[name=email]")','login fields');await fill({email:record.email,password:record.password});if(process.env.SALONPULSE_EXPECT_COLD_UI==='1'&&!coldChecked){
 let paused=0;interceptor=async params=>{if(params.request.method==='POST'){paused++;await sleep(5200);}await command('Fetch.continueRequest',{requestId:params.requestId});};
 await command('Fetch.enable',{patterns:[{urlPattern:'*onrender.com/api/auth/login',requestStage:'Request'}]});
 await evaluate('document.querySelector(".auth-form").requestSubmit()');
 await wait('document.querySelector(".auth-notice")?.textContent.includes("minute to wake up")','cold-start feedback');
 check(await evaluate('document.querySelector(".auth-form fieldset").disabled'),'Slow auth disables duplicate submissions');
 await wait('!!document.querySelector(".app-shell[data-workspace-ready=true]")','authenticated data');
 check(paused===1,'Slow auth uses one request');await command('Fetch.disable');interceptor=null;coldChecked=true;
 }else{await evaluate('document.querySelector(".auth-form").requestSubmit()');await wait('!!document.querySelector(".app-shell[data-workspace-ready=true]")','authenticated data');}}
const selectors={dashboard:'.dashboard-status-summary',appointments:'.appointments-page',customers:'.customer-layout',staff:'.staff-grid',services:'.service-filters',analytics:'[data-revenue-ready=true]',audit:'[data-audit-ready=true]'};
async function route(page){await evaluate('location.hash='+JSON.stringify(page));await wait('!!document.querySelector('+JSON.stringify(selectors[page])+')&&!!document.querySelector(".app-shell[data-workspace-ready=true]")','screen '+page);if(page==='dashboard')await wait('!!document.querySelector("[data-revenue-ready=true]")','dashboard financial data');await sleep(150);}
async function fits(label){const dimensions=await evaluate('({width:innerWidth,scroll:document.documentElement.scrollWidth,dialogs:[...document.querySelectorAll("dialog[open]")].every(d=>d.scrollWidth<=d.clientWidth+1&&d.getBoundingClientRect().left>=-1&&d.getBoundingClientRect().right<=innerWidth+1)})');check(dimensions.scroll<=dimensions.width+1,label+' document overflow');check(dimensions.dialogs,label+' dialog overflow');}
async function capture(name){const result=await command('Page.captureScreenshot',{format:'png'});await writeFile(resolve(images,name+'.png'),Buffer.from(result.data,'base64'));screenshots.push(name+'.png');}
async function apiRequest(path){const r=await fetch(api+path,{headers:{Authorization:bearer}});check(r.ok,'Private oracle read');return r.json();}
try{
 let port;for(let i=0;i<100;i++){try{port=Number((await readFile(profile+'/DevToolsActivePort','utf8')).split('\n')[0]);break;}catch{await sleep(200);}}
 if(!port)throw Error('Chrome readiness failed');
 const page=await(await fetch(`http://127.0.0.1:${port}/json/new?about:blank`,{method:'PUT'})).json();socket=new WebSocket(page.webSocketDebuggerUrl);await new Promise((r,j)=>{socket.onopen=r;socket.onerror=j;});
 socket.onmessage=event=>{const m=JSON.parse(event.data);if(m.id){const p=pending.get(m.id);if(p){clearTimeout(p.timer);pending.delete(m.id);m.error?p.reject(Error('CDP '+m.error.code)):p.resolve(m.result);}}
  if(m.method==='Network.responseReceived'&&m.params.response.url.startsWith(api))statuses.push([new URL(m.params.response.url).pathname,m.params.response.status]);
  if(m.method==='Runtime.exceptionThrown')errors.push('Uncaught browser exception');
  if(m.method==='Log.entryAdded'&&m.params.entry.level==='error')errors.push(m.params.entry.text);
  if(m.method==='Network.requestWillBeSent'&&m.params.request.url.startsWith(api+'/api/')){const h=m.params.request.headers;bearer=h.Authorization??h.authorization??bearer;calls.push(new URL(m.params.request.url).pathname);}
  if(m.method==='Fetch.requestPaused'&&interceptor)interceptor(m.params).catch(()=>{});
 };
 for(const method of ['Runtime.enable','Page.enable','Network.enable','Log.enable','Page.bringToFront'])await command(method);
 await command('Emulation.setDeviceMetricsOverride',{width:1280,height:900,deviceScaleFactor:1,mobile:false});await command('Page.navigate',{url:origin});await wait('!!document.querySelector(".auth-form")','initial auth');await login(state.owner);
 for(const width of (screenshotsOnly?[1280,390]:[1280,390,320,768])){
  await command('Emulation.setDeviceMetricsOverride',{width,height:width===1280?900:844,deviceScaleFactor:1,mobile:width<768});
  for(const page of (screenshotsOnly?['dashboard']:Object.keys(selectors))){
   await route(page);await fits(page+' '+width);
   if(width===1280)await capture(page+'-desktop');
   if(width===390&&page==='dashboard')await capture('dashboard-mobile');
  }
  if(screenshotsOnly)continue;
  for(const [page,label]of [['customers','Add customer'],['staff','Add employee'],['services','Add service']]){
   await route(page);await click(label);await wait('!!document.querySelector("[data-catalog-editor]")','directory editor');await fits(page+' editor '+width);await click('Cancel','document.querySelector("[data-catalog-editor]")');
  }
  await click('New appointment');await wait('!!document.querySelector("dialog[open]")','booking dialog');await fits('booking '+width);await click('+ Add customer');await wait('!!document.querySelector("dialog .customer-editor")','quick add');await fits('quick add '+width);await evaluate('document.querySelector("dialog[open] .booking-heading button").click()');
  await route('appointments');await click('Record payment');await wait('!!document.querySelector("[data-payment-dialog][open]")&&!document.querySelector("[data-payment-dialog]").textContent.includes("Loading payments...")','payment editor');await fits('payment '+width);
  if(width===390)await capture('payment-mobile');await evaluate('document.querySelector("dialog[open] .booking-heading button").click()');
 }
 if(!screenshotsOnly){
 // Lose the real committed response, then reload and recover with the same actor.
 await command('Emulation.setDeviceMetricsOverride',{width:1280,height:900,deviceScaleFactor:1,mobile:false});await route('appointments');
 let booking;for(const candidate of state.fixtures.appointments.slice(-5)){const summary=await apiRequest('/api/appointments/'+candidate+'/payment-summary');const active=await apiRequest('/api/appointments/'+candidate+'/payment-intents/active');if(Number(summary.balance_due)>=125&&!active){booking=candidate;break;}}if(!booking)throw Error('No unused synthetic payment fixture remains; review demo history');const selector='[data-appointment-id="'+booking+'"]';
 // Search by the synthetic customer, then select the known fixture's date if needed.
 await evaluate('location.hash="appointments"');
 const row=await evaluate('!!document.querySelector('+JSON.stringify(selector)+')');
 if(!row){const selected=await apiRequest('/api/appointments/'+booking);const day=selected.starts_at.slice(0,10);await evaluate('(()=>{const e=document.querySelector("input[type=date]");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(e,'+JSON.stringify(day)+');e.dispatchEvent(new Event("input",{bubbles:true}));})()');await wait('!!document.querySelector('+JSON.stringify(selector)+')','recovery fixture visible');}
 await click('Record payment','document.querySelector('+JSON.stringify(selector)+')');
 await wait('!!document.querySelector("[data-payment-dialog]")&&!document.querySelector("[data-payment-dialog]").textContent.includes("Loading payments...")&&(!!document.querySelector("input[name=payment_amount]")||[...document.querySelectorAll("[data-payment-dialog] button")].some(b=>b.textContent.trim()==="Record another payment"))','existing recovery reviewed');
 if(await evaluate('[...document.querySelectorAll("[data-payment-dialog] button")].some(b=>b.textContent.trim()==="Record another payment")'))await click('Record another payment','document.querySelector("[data-payment-dialog]")');
 await wait('!!document.querySelector("input[name=payment_amount]")&&!document.querySelector(".payment-form button[type=submit]").disabled','ready payment');
 const before=await apiRequest('/api/appointments/'+booking+'/payments');
 await fill({payment_amount:'125.00',payment_method:'easypaisa',payment_reference:'Synthetic portfolio recovery walkthrough'});
 let dropped=false;
 interceptor=async params=>{if(params.request.method==='POST'&&/\/(confirm|reconcile)$/.test(params.request.url)){if(params.request.url.endsWith('/confirm'))dropped=true;await command('Fetch.failRequest',{requestId:params.requestId,errorReason:'ConnectionClosed'});}else await command('Fetch.continueRequest',{requestId:params.requestId});};
 await command('Fetch.enable',{patterns:[{urlPattern:'*onrender.com/api/appointments/*/payment-intents/*',requestStage:'Response'}]});
 await click('Save payment','document.querySelector(".payment-form")');for(let i=0;i<200&&!dropped;i++)await sleep(100);if(!dropped)console.error(JSON.stringify({paymentError:await evaluate('document.querySelector(".payment-form [role=alert]")?.textContent??"no payment error"'),statuses:statuses.slice(-12)}));check(dropped,'Committed payment response intercepted');await wait('!!document.querySelector(".payment-form [role=alert]")||!!document.querySelector("[data-payment-dialog]>.booking-error")','lost response feedback');
 check(await evaluate('Object.keys(localStorage).some(k=>k.startsWith("salonpulse.payment-recovery.v1:"))'),'Opaque recovery pointer stored');
 await command('Fetch.disable');interceptor=null;await command('Page.navigate',{url:origin+'/?acceptance=refresh'});await wait('!!document.querySelector(".auth-form")','refresh ends session');await login(state.owner);await route('appointments');
 if(!await evaluate('!!document.querySelector('+JSON.stringify(selector)+')')){const selected=await apiRequest('/api/appointments/'+booking);await evaluate('(()=>{const e=document.querySelector("input[type=date]");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(e,'+JSON.stringify(selected.starts_at.slice(0,10))+');e.dispatchEvent(new Event("input",{bubbles:true}));})()');await wait('!!document.querySelector('+JSON.stringify(selector)+')','recovered fixture visible');}
 await click('Record payment','document.querySelector('+JSON.stringify(selector)+')');await wait('document.querySelector("[data-payment-dialog]")?.textContent.includes("Payment recorded.")','durable recovery after refresh');
 const after=await apiRequest('/api/appointments/'+booking+'/payments');check(after.total===before.total+1,'Exactly one receipt after lost response');check(Number(after.summary.total_paid)===Number(before.summary.total_paid)+125,'Recovered total correct');
 await evaluate('document.querySelector("dialog[open] .booking-heading button").click()');await click('Log out');await login(state.staff_login);
 check(!await evaluate('!!document.querySelector("nav a[href=\\"#audit\\"]")'),'Staff audit navigation hidden');check(!await evaluate('!!document.querySelector("nav a[href=\\"#analytics\\"]")'),'Staff analytics navigation hidden');
 await route('staff');check(!await evaluate('[...document.querySelectorAll("button")].some(b=>b.textContent.trim()==="Add employee")'),'Staff cannot change roster');await route('services');check(!await evaluate('[...document.querySelectorAll("button")].some(b=>b.textContent.trim()==="Add service")'),'Staff cannot change catalog');
 check(await evaluate('Object.values(localStorage).every(v=>!v.startsWith("eyJ"))'),'No JWT in browser storage');
 const unexpected=errors.filter(x=>!x.includes('net::ERR_CONNECTION_CLOSED')&&!x.includes('net::ERR_FAILED'));
 check(unexpected.length===0,'No unexpected browser/CSP errors');
 await writeFile(resolve(root,'docs/browser-acceptance-results.json'),JSON.stringify({status:'passed',checks_passed:checks,viewports:[1280,390,320,768],screens:Object.keys(selectors),screenshots,live_payment_response_loss:true,refresh_recovery:true,staff_permissions:true,cold_start_feedback:coldChecked,console_errors:unexpected,api_requests:calls.length},null,2));
 console.log(JSON.stringify({status:'passed',checks,screenshots:screenshots.length,live_recovery:true,staff_permissions:true,unexpected_console_errors:unexpected.length}));
 }else console.log(JSON.stringify({screenshots_only:true,checks,screenshots}));
 const browser=await(await fetch(`http://127.0.0.1:${port}/json/version`)).json();const close=new WebSocket(browser.webSocketDebuggerUrl);await new Promise(r=>close.onopen=r);close.send(JSON.stringify({id:1,method:'Browser.close'}));close.close();
}finally{if(socket)socket.close();child.kill();}
