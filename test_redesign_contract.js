'use strict';
/* No card, browser, secrets, or vendor archive required. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const ctx=vm.createContext({document:{getElementById:()=>null},location:{hostname:'nmc.test',host:'nmc.test'},console,AbortController,setTimeout,clearTimeout,setInterval,clearInterval,DOMParser:function(){},URLSearchParams,Promise});
ctx.window=ctx;
for(const name of ['ui-data.js','ui-state.js','ui-view.js','ui-pages.js','ui-config.js','ui-nav.js','ui-console.js','ui-notifications.js','ui-notification-bridge.js','ui-dashboard.js','ui-updates.js','ui-auth.js']){
 vm.runInContext(fs.readFileSync(__dirname+'/source/'+name,'utf8'),ctx,{filename:name});
}
const U=ctx.U;
assert.equal(U.uiVersion,'0.6.0');
const logo='data:image/svg+xml,'+encodeURIComponent(fs.readFileSync(__dirname+'/source/dell-white.svg','utf8'));
U.rackImage='data:image/webp;base64,'+fs.readFileSync(__dirname+'/source/ups-rack.webp').toString('base64');
U.embedLogo(logo);U.installConsole();
assert.equal(U.pages.length,15);
const shell=U.chrome();
assert.match(shell,/<header class="topbar">[\s\S]*<img class="dell-brand-logo"/);
assert.equal((shell.match(/data-page="/g)||[]).length,15);
assert.match(shell,/id="lock-interface"/);
assert.match(shell,/id="setting-dialog"/);
assert.match(shell,/id="refresh"/);
assert.match(shell,/aria-controls="sidebar"/);
const unavailable=U.overview();
assert.match(unavailable,/Connecting to NMC/);
assert.match(unavailable,/UNREPORTED/);
assert.match(unavailable,/UPS model not reported/);
assert.doesNotMatch(unavailable,/ups-rack-image/);
assert.doesNotMatch(unavailable,/Utility power healthy/);
assert.doesNotMatch(unavailable,/stroke-dasharray="100 100"/);
assert.match(unavailable,/History appears after the next reading/);
U.data={
 [U.keys.model]:'UPS LI R 1920',[U.keys.load]:'59',[U.keys.battery]:'94',[U.keys.runtime]:'682',[U.keys.source]:'1',
 [U.keys.charging]:'1',[U.keys.input]:'120',[U.keys.output]:'121',[U.keys.watts]:'1116',[U.keys.frequency]:'60',
 'UPS.OutletSystem.Outlet[1].PresentStatus.SwitchOnOff':'1',
 'UPS.OutletSystem.Outlet[2].PresentStatus.SwitchOnOff':'0',
 'UPS.OutletSystem.Outlet[1].iName':'<script>bad</script>'
};
U.updated=Date.now();
U.history=[{l:40,b:95,at:U.updated-15000},{l:59,b:94,at:U.updated}];
U.events=['2026-12-16,Utility power restored','2026-12-16,<img src=x onerror=alert(1)>'];
let overview=U.overview();
for(const literal of ['59%','94%','11m 22s','1,116 W','120 V','121 V','60 Hz','ON','OFF','UNREPORTED','history-l','history-b','Utility power restored','data:image/webp;base64,'])assert.ok(overview.includes(literal),literal);
assert.ok(overview.includes('&lt;script&gt;bad&lt;/script&gt;'));
assert.ok(overview.includes('&lt;img src=x onerror=alert(1)&gt;'));
assert.doesNotMatch(overview,/<script>bad/);
U.data[U.keys.model]='UPS 1000R';assert.doesNotMatch(U.overview(),/ups-rack-image/);U.data[U.keys.model]='UPS LI R 1920';
U.data[U.keys.discharging]='1';
assert.match(U.overview(),/Running on battery/);
U.error='Disconnected';
assert.match(U.overview(),/Unable to update measurements/);
assert.match(U.overview(),/Connection interrupted/);
U.error='';
const routes={overview:U.overview,electrical:U.electrical,outlets:U.outlets,events:U.eventsView,system:U.systemView,controls:U.controlsView};
for(const [route] of U.pages){U.page=route;const result=(routes[route]||U.management)();assert.match(result,/<h1[\s>]/,route);assert.doesNotMatch(result,/href="\/[^"]+\.htm"|Open original Dell page/i,route)}
console.log('PASS: all 15 management views, original logo, lock, telemetry, empty and connection states, output state, HTML escaping, local history');
