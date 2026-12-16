/* H910P sign-in: validates credentials against Dell's protected HTTP resource.
 * Client-side screen is UX only; the NMC's native HTTP authorization remains
 * the security boundary. Credentials stay in RAM and are never persisted.
 */
U.auth={header:'',name:'',pending:false};
U.sessionKey='h910p.auth.tab';
U.forget=function(){try{sessionStorage.removeItem(U.sessionKey)}catch(e){}};
U.remember=function(){try{sessionStorage.setItem(U.sessionKey,JSON.stringify([U.auth.name,U.auth.header]))}catch(e){}};
U.probe=function(url,opt,header){var c=new AbortController(),t=setTimeout(function(){c.abort()},10000);return fetch(url,{method:opt.method||'GET',body:opt.body,mode:'same-origin',credentials:'omit',redirect:'error',cache:'no-store',headers:Object.assign({Authorization:header},opt.headers),signal:c.signal}).then(function(r){return r.status}).finally(function(){clearTimeout(t)})};
U.probes=[['/app_upload.htm',{}],['/get_object.xml',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'objectName=UPS.PowerSummary.PercentLoad'}]];
/* A resource only proves a login if a deliberately wrong login is refused by it first. */
U.checkAuth=function(header){var step=function(i){if(i>=U.probes.length)throw Error('The card does not enforce authentication, so this sign-in cannot be verified.');var p=U.probes[i];return U.probe(p[0],p[1],'Basic Ym9ndXM6Ym9ndXM=').then(function(bad){if(bad!==401&&bad!==403)return step(i+1);return U.probe(p[0],p[1],header).then(function(r){if(r===401||r===403)throw Error('The username or password was not accepted.');if(r<200||r>=300)throw Error('The card returned HTTP '+r+'. Please try again.')})})};return step(0)};

U.authLogo=U.brandLogo||'';
U.signInScreen=function(error){
 var app=document.getElementById('app');
 app.innerHTML='<div class="signin-page"><section class="signin-panel" aria-labelledby="signin-title"><div class="signin-brand"><img class="signin-logo" alt="Dell" src="'+U.authLogo+'"><span>UPS management</span></div><div class="signin-status">'+U.ico('shield')+' Management card sign-in</div><h1 id="signin-title">Sign in to your UPS</h1><p>Use the username and password configured on your network management card.</p><form id="signin-form"><label for="signin-user">Username</label><input id="signin-user" name="username" autocomplete="username" maxlength="80" required value="'+U.esc(U.auth.name)+'"><label for="signin-pass">Password</label><input id="signin-pass" name="password" type="password" autocomplete="current-password" required><div id="signin-error" class="signin-error" role="alert" '+(error?'':'hidden')+'>'+U.esc(error||'')+'</div><button type="submit" class="signin-submit" id="signin-button" '+(U.auth.pending?'disabled':'')+'>'+U.ico('lock')+' Sign in</button></form><div class="signin-foot">Connected to '+U.esc(location.hostname||'your UPS')+'<span> · </span> Management stays on this device</div></section></div>';
 document.getElementById('signin-form').addEventListener('submit',U.authSubmit);
 (error?document.getElementById('signin-pass'):document.getElementById('signin-user')).focus();
};
U.authSubmit=function(e){
 e.preventDefault();if(U.auth.pending)return;
 var name=document.getElementById('signin-user').value.trim(),pass=document.getElementById('signin-pass').value;
 var msg=document.getElementById('signin-error'),button=document.getElementById('signin-button');
 if(!name||!pass||name.indexOf(':')>=0){msg.textContent='Enter a valid username and password.';msg.hidden=false;return}
 U.auth.pending=true;button.disabled=true;button.textContent='Signing in…';msg.hidden=true;
 /* HTTP Basic is native to Dell's OEM card; use its existing permission check. */
 var header='Basic '+btoa(unescape(encodeURIComponent(name+':'+pass)));U.auth.name=name;
 U.checkAuth(header).then(function(){U.auth.header=header;U.auth.name=name;U.auth.pending=false;U.remember();U.startApp()}).catch(function(err){U.auth.header='';U.auth.pending=false;U.signInScreen(err.name==='AbortError'?'Sign-in timed out. The management card did not finish authentication.':err.name==='TypeError'?'Could not reach the management card.':err.message)});
};
U.lockInterface=function(msg,force){
 if(!force&&(U.config.saving||U.power.busy))return;
 U.forget();U.auth.header='';U.auth.name=force?U.auth.name:'';U.data={};U.events=[];U.history=[];U.updated=0;U.config.values={};U.config.groups=[];U.config.loaded=false;U.config.saving='';U.power.groups=[];U.power.busy=false;U.identity={};U.editor=null;U.recipientDraft=null;U.smtpDraft=null;U.smtpChanges=null;
 if(U.bridge){U.bridge.token='';U.bridge.ready=false;U.bridge.destinations=[]}
 var d=document.getElementById('setting-dialog');if(d&&d.open)d.close();
 clearInterval(U.timer);U.timer=0;U.signInScreen(typeof msg==='string'?msg:'');
};
/* Any 401 after sign-in means the card no longer accepts this login (password changed, card restarted). */
U.authLost=function(){if(!U.auth.header)return;var m=U.credentialChange?'Credentials updated. Sign in with the new login.':'Your session is no longer valid. Sign in again.';U.credentialChange=false;U.lockInterface(m,true)};
U.startApp=function(){
 U.render(true);if(U.loadPageData)U.loadPageData();U.poll();U.loadEvents();
 clearInterval(U.timer);
 U.timer=setInterval(function(){if(document.visibilityState==='visible'&&U.auth.header)U.poll()},15000);
};
U.login=function(){
 var cached;try{cached=JSON.parse(sessionStorage.getItem(U.sessionKey)||'null')}catch(e){}
 if(!Array.isArray(cached)||typeof cached[0]!=='string'||typeof cached[1]!=='string'||cached[0].length>80||!/^Basic [A-Za-z0-9+/=]{4,512}$/.test(cached[1])){U.forget();U.signInScreen('');return}
 U.auth.name=cached[0];U.auth.pending=true;
 document.getElementById('app').innerHTML='<div class="signin-page"><section class="signin-panel" role="status"><h1>Reconnecting to your UPS</h1><p>Restoring your session…</p></section></div>';
 U.checkAuth(cached[1]).then(function(){U.auth.header=cached[1];U.auth.pending=false;U.startApp()}).catch(function(e){U.auth.pending=false;U.auth.header='';if(e.message==='The username or password was not accepted.')U.forget();U.signInScreen(e.name==='AbortError'?'Connection timed out; sign in to try again.':e.message)});
};
