/* H910P sign-in: validates credentials against Dell's protected HTTP resource.
 * Client-side screen is UX only; the NMC's native HTTP authorization remains
 * the security boundary. Credentials stay in RAM and are never persisted.
 */
U.auth={header:'',name:'',pending:false};
U.signinHealth='checking';U.healthTimer=0;U.healthBusy=false;U.pendingHeader='';
U.sessionKey='h910p.auth.tab';
U.forget=function(){try{sessionStorage.removeItem(U.sessionKey)}catch(e){}};
U.remember=function(){try{sessionStorage.setItem(U.sessionKey,JSON.stringify([U.auth.name,U.auth.header]))}catch(e){}};
U.probe=function(url,opt,header){var c=new AbortController(),t=setTimeout(function(){c.abort()},10000);return fetch(url,{method:opt.method||'GET',body:opt.body,mode:'same-origin',credentials:'omit',redirect:'error',cache:'no-store',headers:Object.assign({Authorization:header},opt.headers),signal:c.signal}).then(function(r){return r.status}).finally(function(){clearTimeout(t)})};
U.probes=[['/app_upload.htm',{}],['/Forms/set_obj_2',{}]];
/* A resource only proves a login if a deliberately wrong login is refused by it first. */
U.checkAuth=function(header){var step=function(i){if(i>=U.probes.length)throw Error('The card does not enforce authentication, so this sign-in cannot be verified.');var p=U.probes[i];return U.probe(p[0],p[1],'Basic Ym9ndXM6Ym9ndXM=').then(function(bad){if(bad!==401)return step(i+1);return U.probe(p[0],p[1],header).then(function(r){if(r===401||r===403)throw Error('The username or password was not accepted.');if(r<200||r>=300)throw Error('The card returned HTTP '+r+'. Please try again.')})})};return step(0)};

/* A static login page alone does not establish that the UPS XML service is ready. */
U.healthMessages={checking:'Checking management card…',ready:'UPS management service responding.',protected:'Web interface reachable. Sign in to verify UPS status.',starting:'Web interface responding; UPS management service unavailable. The card may be starting or resetting. Retrying automatically.',offline:'Management card not responding. It may be restarting or disconnected. Retrying automatically.'};
U.showSigninHealth=function(state){
 var waiting=U.signinHealth!=='ready'&&U.signinHealth!=='protected';U.signinHealth=state;var status=document.getElementById('signin-health'),button=document.getElementById('signin-button');
 if(status){status.textContent=U.healthMessages[state];status.className='signin-health '+state;document.getElementById('signin-title').textContent=state==='ready'||state==='protected'?'Sign in':'Connecting to your UPS'}
 if(button){button.disabled=U.auth.pending||(state!=='ready'&&state!=='protected');if(waiting&&!button.disabled)document.getElementById(U.auth.name?'signin-pass':'signin-user').focus()}
};
U.checkSigninHealth=function(){
 clearTimeout(U.healthTimer);if(U.healthBusy||U.auth.pending||U.auth.header||!document.getElementById('signin-health'))return;
 U.healthBusy=true;document.getElementById('signin-button').disabled=true;
 var c=new AbortController(),t=setTimeout(function(){c.abort()},5000),state='offline',data,header=U.pendingHeader,headers={'Content-Type':'application/x-www-form-urlencoded'};
 if(header)headers.Authorization=header;
 fetch('/get_object.xml',{method:'POST',body:'objectName=UPS.*',headers:headers,credentials:'omit',redirect:'error',cache:'no-store',signal:c.signal}).then(function(r){
  state='starting';if(r.status===401||r.status===403){state='protected';return}
  if(!r.ok)return;
  return r.text().then(function(body){var d=U.xml(body);if(['UPS.PowerSummary.PercentLoad','UPS.PowerSummary.RemainingCapacity','UPS.PowerConverter.Output.Voltage'].some(function(k){return d[k]!=null&&d[k]!==''&&Number.isFinite(Number(d[k]))})){state='ready';data=d}});
 }).catch(function(){
  if(state!=='offline')return;
  clearTimeout(t);c=new AbortController();t=setTimeout(function(){c.abort()},3000);
  return fetch('/default.htm',{credentials:'omit',redirect:'error',cache:'no-store',signal:c.signal}).then(function(){state='starting'}).catch(function(){});
 }).finally(function(){
  clearTimeout(t);U.healthBusy=false;if(U.auth.pending||U.auth.header||!document.getElementById('signin-health'))return;
  if(header&&state==='ready'){U.pendingHeader='';U.auth.header=header;U.data=data;U.updated=Date.now();U.error='';U.pollFailures=0;U.remember();U.startApp();return}
  if(header&&state==='protected'){U.pendingHeader='';U.forget();U.signInScreen('The management service rejected the session. Sign in again.');return}
  U.showSigninHealth(state);U.healthTimer=setTimeout(U.checkSigninHealth,10000)
 });
};
U.authMasthead=function(){return '<header class="signin-brand"><img class="signin-logo" alt="Dell" src="'+U.esc(U.brandLogo||'')+'"><strong>Power Management</strong><small>H910P</small></header>'};
U.signInScreen=function(error){
 var app=document.getElementById('app');
 U.signinHealth='checking';
 app.innerHTML='<div class="signin-page">'+U.authMasthead()+'<main class="signin-layout"><section class="signin-device"><img src="'+U.esc(U.rackImage||'')+'" alt="Dell 1920R line-interactive rack UPS reference illustration"><h2>UPS management</h2><p>H910P network management card · UI v'+U.esc(U.uiVersion||'')+'</p><div class="signin-address">'+U.ico('network')+' '+U.esc(location.hostname||'Local management')+'</div></section><section class="signin-panel" aria-labelledby="signin-title"><h1 id="signin-title">Connecting to your UPS</h1><div id="signin-health" class="signin-health checking" role="status" aria-live="polite">'+U.healthMessages.checking+'</div><form id="signin-form"><p>Enter your management card credentials.</p><label for="signin-user">Username</label><input id="signin-user" name="username" autocomplete="username" maxlength="80" required value="'+U.esc(U.auth.name)+'"><label for="signin-pass">Password</label><input id="signin-pass" name="password" type="password" autocomplete="current-password" required><div id="signin-error" class="signin-error" role="alert" '+(error?'':'hidden')+'>'+U.esc(error||'')+'</div><button type="submit" class="signin-submit" id="signin-button" disabled>'+U.ico('lock')+' Sign in</button></form></section></main></div>';
 document.getElementById('signin-form').addEventListener('submit',U.authSubmit);
 U.checkSigninHealth();
};
U.authSubmit=function(e){
 e.preventDefault();if(U.healthBusy||U.auth.pending||(U.signinHealth!=='ready'&&U.signinHealth!=='protected'))return;
 var name=document.getElementById('signin-user').value.trim(),pass=document.getElementById('signin-pass').value;
 var msg=document.getElementById('signin-error'),button=document.getElementById('signin-button');
 if(!name||!pass||name.indexOf(':')>=0){msg.textContent='Enter a valid username and password.';msg.hidden=false;return}
 clearTimeout(U.healthTimer);U.auth.pending=true;button.disabled=true;button.textContent='Signing in…';msg.hidden=true;
 /* HTTP Basic is native to Dell's OEM card; use its existing permission check. */
 var header='Basic '+btoa(unescape(encodeURIComponent(name+':'+pass)));U.auth.name=name;
 U.checkAuth(header).then(function(){U.pendingHeader=header;U.auth.pending=false;U.signInScreen('')}).catch(function(err){U.auth.header='';U.auth.pending=false;U.signInScreen(err.name==='AbortError'?'Sign-in timed out. The management card did not finish authentication.':err.name==='TypeError'?'Could not reach the management card.':err.message)});
};
U.lockInterface=function(msg,force){
 if(!force&&(U.config.saving||U.power.busy))return;
 U.forget();U.auth.header='';U.pendingHeader='';U.auth.name=force?U.auth.name:'';U.data={};U.events=[];U.history=[];U.updated=0;U.config.values={};U.config.groups=[];U.config.loaded=false;U.config.saving='';U.power.groups=[];U.power.busy=false;U.identity={};U.editor=null;U.recipientDraft=null;U.smtpDraft=null;U.smtpChanges=null;
 if(U.bridge){U.bridge.token='';U.bridge.ready=false;U.bridge.destinations=[]}
 var d=document.getElementById('setting-dialog');if(d&&d.open)d.close();
 clearInterval(U.timer);U.timer=0;U.signInScreen(typeof msg==='string'?msg:'');
};
/* Any 401 after sign-in means the card no longer accepts this login (password changed, card restarted). */
U.authLost=function(){if(!U.auth.header)return;var m='Your session is no longer valid. Sign in again.';U.credentialChange=false;U.lockInterface(m,true)};
U.startApp=function(){
 U.render(true);if(U.loadPageData)U.loadPageData();if(!U.updated)U.poll();U.loadEvents();
 clearInterval(U.timer);
 U.timer=setInterval(function(){if(document.visibilityState==='visible'&&U.auth.header)U.poll()},15000);
};
U.login=function(){
 var cached;try{cached=JSON.parse(sessionStorage.getItem(U.sessionKey)||'null')}catch(e){}
 if(!Array.isArray(cached)||typeof cached[0]!=='string'||typeof cached[1]!=='string'||cached[0].length>80||!/^Basic [A-Za-z0-9+/=]{4,512}$/.test(cached[1])){U.forget();U.signInScreen('');return}
 U.auth.name=cached[0];U.auth.pending=true;
 document.getElementById('app').innerHTML='<div class="signin-page">'+U.authMasthead()+'<main class="signin-layout"><section class="signin-panel" role="status"><h1>Reconnecting to your UPS</h1><div class="signin-health checking">Restoring your session…</div></section></main></div>';
 U.checkAuth(cached[1]).then(function(){U.pendingHeader=cached[1];U.auth.pending=false;U.signInScreen('')}).catch(function(e){U.auth.pending=false;U.auth.header='';if(e.message==='The username or password was not accepted.')U.forget();U.signInScreen(e.name==='AbortError'?'Connection timed out; sign in to try again.':e.message)});
};
