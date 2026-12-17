/* H910P v0.5: local, desktop-first management surfaces; OEM XML is transport, never UI.
 * No network fetches except explicit same-origin NMC endpoints. No CDN.
 */
U.uiVersion='0.6.0';
U.config.loaded=false;
U.config.search='';
U.eventSearch='';
U.eventLevel='all';
U.editor=null;
U.consoleMeta={
 network:['Network configuration','Addressing and name resolution','network','Saving a network change may end this session.'],
 notification:['Notification delivery','Email and event recipients','mail','Manage notification destinations.'],
 schedule:['Weekly schedule','Scheduled UPS operations','calendar','Times are set in 30-minute steps.'],
 shutdown:['Shutdown parameters','Grace periods and timing','sliders','These settings affect the power-down sequence.'],
 clients:['Shutdown clients','Network shutdown coordination','users','Depends on configured shutdown agents.'],
 access:['Access & security','Login and management access','lock','One web administrator. Username and password: maximum 10 characters each. Changes may need a card restart.'],
 snmp:['SNMP management','Agents and trap destinations','signal','Keep monitoring reachable.'],
 time:['Time & synchronization','Clock and NTP','clock','Affects event timestamps.']
};
U.pretty=function(name){if(name==='System.Login')return 'Manager username';if(name==='System.Password')return 'Manager password';return String(name||'').replace(/^System\./,'').replace(/\[([0-9]+)\]/g,' $1 ').replace(/([A-Za-z])([0-9]+)/g,'$1 $2').replace(/([A-Z]+)([A-Z][a-z])/g,'$1 $2').replace(/([a-z0-9])([A-Z])/g,'$1 $2').replace(/[._]/g,' ').replace(/\s+/g,' ').trim().replace(/\b(Dhcp|Dns|Smtp|Snmp|Ntp|Ip|Mac|Ups|Url|Id)\b/g,function(s){return s.toUpperCase()})};
U.groupPage=function(g,n){
 if(/^System\.Network\.SmtpServer\./.test(n)||/^Email\./.test(g))return 'notification';
 if(/^System\.Network\.SNMP\./.test(n)||/^NetworkManagementSystem/.test(g))return 'snmp';
 return {Network:'network',Time:'time',Schedule:'schedule',ClientCfg:'clients',Access:'access',System:'system'}[g]||(/^Shutdown\./.test(g)?'shutdown':/^Environment/.test(g)?'system':'');
};
U.fieldCategory=function(name,group){return U.groupPage(group,name)||'system'};
U.configFor=function(page){return (U.config.groups||[]).map(function(g){return {
 name:g.name,fields:g.fields.filter(function(f){return U.fieldCategory(f.name,g.name)===page})
 }}).filter(function(g){return g.fields.length})};
U.fieldHelp=function(f){if(f.name==='System.Login')return 'Rename the existing web administrator (not an additional account).';if(f.name==='System.Password')return 'Choose a password of 1–10 characters; confirm it below.';var n=f.name.toLowerCase();
 if(/pass(word|phrase)|token|community|secret/.test(n))return 'Sensitive value, never shown.';
 if(/dns|gateway|mask|ntp|smtp/.test(n))return 'Network address or server setting.';
 if(f.restart)return 'Saving may restart the NMC network service.';
 return 'This setting is managed by the device.';
};
U.fieldMasked=function(f){return /pass(word|phrase)|community|secret|token|credential|privatekey/i.test(f.name)};
U.fieldValue=function(f){if(f.name==='System.Login'&&U.auth&&U.auth.name)return U.auth.name;if(f.name==='System.Password')return 'Hidden';var raw=U.config.values[f.name];if(U.fieldMasked(f))return raw?'Configured — hidden':'Not reported';if(raw===undefined||raw===null||raw==='')return 'Not reported';if(f.type==='Boolean')return String(raw)==='1'?'Enabled':String(raw)==='0'?'Disabled':String(raw);var t=U.typeParts(f.type);if(t.kind==='Time'&&t.hi===86399)return U.tod(raw);return String(raw)+(f.unit?' '+f.unit:'')};
U.tod=function(v){v=+v;return v<0?'Not scheduled':('0'+Math.floor(v/3600)).slice(-2)+':'+('0'+Math.floor(v%3600/60)).slice(-2)};
U.fieldInput=function(f,value){var type=f.type||'',kind=type.split(':')[0];var label=U.pretty(f.name),v=value==null?'':String(value),attrs='id="editor-value" name="editor-value" aria-label="'+U.esc(label)+'" required';
 if(kind==='Boolean')return '<select '+attrs+'><option value="1" '+(v==='1'?'selected':'')+'>Enabled</option><option value="0" '+(v==='0'?'selected':'')+'>Disabled</option></select>';
 var t=U.typeParts(type);
 if(kind==='Time'&&t.hi===86399&&t.step>=60){var o='';for(var x=t.lo<0?-1:0;x<=86399;x+=x<0?1:t.step)o+='<option value="'+x+'" '+(String(x)===v?'selected':'')+'>'+U.tod(x)+'</option>';return '<select '+attrs+'>'+o+'</select>'}
 if(kind==='List')return '<select '+attrs+'>'+t.rest.split(',').map(function(x){return '<option value="'+U.esc(x)+'" '+(x===v?'selected':'')+'>'+U.esc(U.pretty(x))+'</option>'}).join('')+'</select>';
 var secret=U.fieldMasked(f),inputType=secret?'password':kind==='Email'||/\.Email|MailAddress/i.test(f.name)?'email':'text';
 return '<input '+attrs+' type="'+inputType+'" value="'+U.esc(secret?'':v)+'" '+(secret?'autocomplete="new-password"':'autocomplete="off"')+' spellcheck="false" inputmode="'+(kind==='Integer'||kind==='Time'?'numeric':'text')+'">';
};
U.configToolbar=function(){return '<div class="settings-toolbar"><label class="search-field">'+U.ico('chart')+'<span class="sr-only">Search settings</span><input id="settings-search" type="search" placeholder="Search available device settings" value="'+U.esc(U.config.search)+'" autocomplete="off" aria-label="Search available device settings"></label><button id="load-config" type="button" class="btn btn-quiet" '+(U.config.busy?'disabled':'')+'>'+U.ico('refresh')+(U.config.busy?'Reading card…':'Refresh settings')+'</button></div>'};
U.configView=function(page){if(page==='notification')return U.notificationView();var meta=U.consoleMeta[page]||['Device settings','Available settings','sliders',''],groups=U.configFor(page),count=0;
 U.configFieldMap={};
 var head=U.heading('MANAGEMENT / '+page.toUpperCase(),meta[0],meta[1])+U.warning();
 var info='<div class="section-lead">'+U.ico(meta[2])+'<p>'+U.esc(meta[3])+'</p></div>';
 var notice=(U.config.warning?'<div class="notice info" role="status">'+U.ico('info')+'<span>'+U.esc(U.config.warning)+'</span></div>':'')+(U.config.error?'<div class="notice error" role="alert">'+U.ico('alert')+'<span>'+U.esc(U.config.error)+'</span></div>':'')+(U.config.message?'<div class="notice info" role="status">'+U.ico('check')+'<span>'+U.esc(U.config.message)+'</span></div>':'');
 var content='';
 if(U.config.busy&&!U.config.loaded)content='<div class="loading-lines" role="status">'+U.ico('refresh')+'<strong>Reading configuration from the NMC…</strong><p>Discovering supported controls.</p></div>';
 else if(!U.config.loaded)content='<div class="empty-state">'+U.ico('network')+'<strong>Waiting for device settings</strong><p>Select Refresh settings to retry.</p></div>';
 else if(!groups.length)content='<div class="empty-state">'+U.ico('info')+'<strong>No settings available for this section</strong><p>The card provided none for this section. Try Refresh settings.</p></div>';
 else content=groups.map(function(g){return '<section class="setting-section" aria-label="'+U.esc(U.pretty(g.name))+'"><div class="setting-section-head"><h2>'+U.esc(U.pretty(g.name))+'</h2><span>'+g.fields.length+' settings</span></div>'+g.fields.map(function(f){var id=count++;U.configFieldMap[id]=f;var label=U.pretty(f.name);return '<div class="setting-row" data-search="'+U.esc((label+' '+g.name+' '+U.fieldValue(f)).toLowerCase())+'"><div class="setting-copy"><strong>'+U.esc(label)+'</strong><p>'+U.esc(U.fieldHelp(f))+'</p></div><div class="setting-actions"><span class="setting-current" title="Current NMC value">'+U.esc(U.fieldValue(f))+'</span><button type="button" class="btn btn-quiet" data-edit="'+id+'" '+(U.config.saving?'disabled':'')+' aria-label="Edit '+U.esc(label)+'">Edit '+U.ico('arrow')+'</button></div></div>'}).join('')+'</section>'}).join('');
 var desc='<div class="inline-summary"><strong>'+count+'</strong><span>editable settings discovered</span><i></i><span>Review each change before applying</span></div>';
 return head+info+notice+U.configToolbar()+(page==='network'&&U.config.loaded?'<div class="section-actions"><button type="button" class="btn btn-primary" id="ipv4-open" '+(U.config.saving?'disabled':'')+'>'+U.ico('network')+' Static IP / DHCP</button></div>':'')+desc+content;
};
U.editorBody=function(f,index){return '<div class="editor-top">'+U.ico('sliders')+'<div><span>MANAGEMENT SETTING</span><h2 id="editor-title">'+U.esc(U.pretty(f.name))+'</h2></div></div><p class="editor-help">'+U.esc(U.fieldHelp(f))+'</p><div class="editor-current"><span>Current value</span><strong>'+U.esc(U.fieldValue(f))+'</strong></div><form id="editor-form"><label for="editor-value">New value</label>'+U.fieldInput(f,U.fieldMasked(f)?'':f.name==='System.Login'&&U.auth?U.auth.name:U.config.values[f.name])+(f.name==='System.Password'?'<label for="editor-confirm">Confirm new password</label><input id="editor-confirm" type="password" autocomplete="new-password" required>':'')+'<small>'+U.esc(/^System\.(Login|Password)$/.test(f.name)?'Maximum 10 characters':f.type)+(f.restart?' · Card restart may be required':'')+'</small><p class="editor-error" role="alert" id="editor-error" hidden></p><div class="editor-footer"><button type="button" class="btn btn-quiet" id="editor-cancel">Cancel</button><button type="submit" class="btn btn-primary" id="editor-next">Review change '+U.ico('arrow')+'</button></div></form>'};
U.editSetting=function(index,draft){var f=U.configFieldMap[index],dialog=document.getElementById('setting-dialog');if(!f||!dialog||U.config.saving)return;if(!U.config.valuesLive){U.config.error='Editing needs live values from the card. Nothing was submitted.';U.render(false);return}
 U.editor={field:f,index:index,step:'edit',value:''};dialog.innerHTML=U.editorBody(f,index);if(!dialog.open)dialog.showModal();var input=document.getElementById('editor-value');if(draft!==undefined)input.value=draft;input.focus();};
U.reviewEdit=function(){if(!U.editor)return;var f=U.editor.field,input=document.getElementById('editor-value'),error=document.getElementById('editor-error'),value=input&&input.value;
 try{U.configValidate(f,value);if(f.name==='System.Password'&&document.getElementById('editor-confirm').value!==value)throw Error('Passwords do not match.')}catch(e){error.hidden=false;error.textContent=e.message;input.focus();return}
 if(!U.fieldMasked(f)&&String(f.name==='System.Login'&&U.auth?U.auth.name:U.config.values[f.name])===value){error.hidden=false;error.textContent='This value is already configured.';return}
 U.editor.value=value;U.editor.step='review';var box=document.getElementById('setting-dialog');box.innerHTML='<div class="editor-top">'+U.ico('shield')+'<div><span>REVIEW BEFORE APPLYING</span><h2 id="editor-title">Confirm device change</h2></div></div><p class="editor-help">'+(f.restart?'This setting may restart the management card and disconnect your browser. ':'')+''+(/^System\.(Login|Password)$/.test(f.name)?'Keep your previous credentials until the new sign-in is verified. The card may require a restart.':'The change is written to the NMC and read back where possible.')+'</p><div class="review-line"><span>Setting</span><strong>'+U.esc(U.pretty(f.name))+'</strong></div><div class="review-line"><span>Current</span><strong>'+U.esc(U.fieldValue(f))+'</strong></div><div class="review-line"><span>Requested</span><strong>'+U.esc(U.fieldMasked(f)?'Hidden credential':value)+'</strong></div><p class="editor-error" role="alert" id="editor-error" hidden></p><div class="editor-footer"><button type="button" class="btn btn-quiet" id="editor-cancel">Cancel</button><button type="button" class="btn btn-quiet" id="editor-back">Back</button><button type="button" class="btn btn-primary" id="editor-apply">Apply to NMC '+U.ico('check')+'</button></div>';document.getElementById('editor-apply').focus();
};
U.managerHeader=function(f,value){
 var bytes=atob(U.auth.header.slice(6)),i=bytes.indexOf(':'),next=unescape(encodeURIComponent(value));
 if(i<1)throw Error('Sign in again before changing credentials.');
 return 'Basic '+btoa(f.name==='System.Login'?next+bytes.slice(i):bytes.slice(0,i+1)+next);
};
U.commitEdit=function(){var ed=U.editor;if(!ed||ed.step!=='review'||U.config.saving)return;var f=ed.field,value=ed.value,deferred=f.restart||f.wo,credential=/^System\.(Login|Password)$/.test(f.name),failure,candidate;
 U.config.saving=f.name;U.config.error='';U.config.message='';
 var apply=document.getElementById('editor-apply'),back=document.getElementById('editor-back'),cancel=document.getElementById('editor-cancel');
 if(apply){apply.disabled=true;apply.textContent='Applying…'}if(back)back.disabled=true;if(cancel)cancel.disabled=true;
 U.credentialChange=credential;
 var read=function(){return U.readXML('/get_object.xml',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'objectName='+encodeURIComponent(f.name)},10000).then(function(body){return U.xml(body)[f.name]})};
 return Promise.resolve().then(function(){
  if(credential){candidate=U.managerHeader(f,value);if(candidate===U.auth.header)throw Error('This credential is already in use. Nothing was submitted.')}
  return U.setObject(f.name,value);
 }).catch(function(e){
  if(e.httpStatus!==400||(!credential&&U.fieldMasked(f)))throw e;
  failure=e; // A rejected response is not proof the card made no change.
 }).then(function(){
  if(credential)return U.checkAuth(candidate).then(function(){
   if(f.name==='System.Login')U.auth.name=value;
   U.lockInterface('New credentials verified by the card. Sign in again.',true);
  },function(){throw Error((failure?failure.message+' ':'')+'New credentials were not accepted during verification. The card may require a restart.');});
  if(U.fieldMasked(f)){U.config.message='Credential submitted; readback is masked. Verify the service before leaving.';return}
  return read().then(function(actual){
   if(String(actual)===value){U.config.values[f.name]=actual;U.config.message=U.pretty(f.name)+' updated. The device confirmed the change.';return}
   if(failure)throw failure;
   if(deferred){U.config.message=U.pretty(f.name)+' submitted, but not verified. Refresh settings after the card reconnects.';return}
   throw Error('Readback differs from the requested value; change not verified');
  },function(e){if(failure)throw failure;if(deferred&&U.auth.header){U.config.message=U.pretty(f.name)+' submitted, but readback is unavailable. Refresh settings after reconnecting.';return}throw e});
 }).catch(function(e){
  if(!U.auth.header)return;
  var error=document.getElementById('editor-error');
  if(error){error.hidden=false;error.textContent=U.pretty(f.name)+': '+e.message+' Change not verified. No automatic retry. '+(credential?'The previous login may still work.':'Refresh settings and review the requested value.');error.setAttribute('tabindex','-1');error.focus();}
  if(apply){apply.textContent='Not verified';apply.disabled=true}ed.step='failed';
 }).finally(function(){
  U.credentialChange=false;U.config.saving='';
  if(ed.step==='failed'&&U.auth.header){if(back)back.disabled=false;if(cancel)cancel.disabled=false;return}
  U.editor=null;var dialog=document.getElementById('setting-dialog');if(dialog&&dialog.open)dialog.close();U.render(false);
 });
};
/* Static addressing is a coordinated change: DHCP, address, mask and gateway are validated together, and DHCP is switched last. */
U.ipn=function(s){return s.split('.').reduce(function(a,b){return a*256+ +b},0)};
U.ipFields=function(){var m={};(U.config.groups||[]).forEach(function(g){g.fields.forEach(function(f){m[f.name]=f})});return m};
U.openIPv4=function(){var d=document.getElementById('setting-dialog'),v=U.config.values,m=U.ipFields(),n='System.Network.',st=v[n+'DHCP']!=='1';
 if(!d||U.config.saving)return;
 if(!U.config.valuesLive||!m[n+'DHCP']||!m[n+'IPAddress']||!m[n+'IPMask']||!m[n+'IPGateway']){U.config.error='IPv4 settings need live values for DHCP, address, mask and gateway from the card. Refresh settings and try again.';U.render(false);return}
 var inp=function(id,label,k){return '<label for="'+id+'">'+label+'</label><input id="'+id+'" value="'+U.esc(v[n+k]||'')+'" '+(st?'':'disabled')+' autocomplete="off" inputmode="decimal" spellcheck="false">'};
 U.editor={step:'ip'};d.innerHTML='<div class="editor-top">'+U.ico('network')+'<div><span>NETWORK</span><h2 id="editor-title">IPv4 address</h2></div></div><p class="editor-help">Applies after the card restarts.</p><form id="ip-form"><label for="ip-mode">Addressing</label><select id="ip-mode"><option value="0" '+(st?'selected':'')+'>Static address</option><option value="1" '+(st?'':'selected')+'>DHCP (automatic)</option></select>'+inp('ip-addr','IP address','IPAddress')+inp('ip-mask','Subnet mask','IPMask')+inp('ip-gw','Gateway (0.0.0.0 for none)','IPGateway')+'<p class="editor-error" role="alert" id="editor-error" hidden></p><div class="editor-footer"><button type="button" class="btn btn-quiet" id="editor-cancel">Cancel</button><button type="submit" class="btn btn-primary">Review change '+U.ico('arrow')+'</button></div></form>';d.showModal();document.getElementById('ip-mode').focus();
};
U.ipReview=function(){var n='System.Network.',m=U.ipFields(),g=function(id){return document.getElementById(id).value.trim()},err=document.getElementById('editor-error'),plan,url;
 try{
  if(g('ip-mode')==='1'){plan=[[n+'DHCP','1']];url='the address your DHCP server assigns'}
  else{
   var ip=g('ip-addr'),mk=g('ip-mask'),gw=g('ip-gw');
   [['IPAddress',ip],['IPMask',mk],['IPGateway',gw]].forEach(function(x){try{U.configValidate(m[n+x[0]],x[1])}catch(e){throw Error(U.pretty(n+x[0])+': '+e.message)}});
   var a=U.ipn(ip),k=U.ipn(mk),w=U.ipn(gw),inv=(~k)>>>0;
   if(!k||(inv&(inv+1))!==0||inv<3)throw Error('Subnet mask is not a valid contiguous mask (largest usable prefix is /30).');
   if(!a||ip.split('.')[0]==='127'||+ip.split('.')[0]>223||(a&k)>>>0===a||((a|inv)>>>0)===a)throw Error('IP address cannot be a network, broadcast, loopback or multicast address.');
   if(w){if(w===a)throw Error('Gateway cannot be the card’s own address.');if(((w&k)>>>0)!==((a&k)>>>0))throw Error('Gateway must be inside the same subnet as the IP address.')}
   plan=[[n+'IPMask',mk],[n+'IPGateway',gw],[n+'IPAddress',ip],[n+'DHCP','0']];url='http://'+ip+'/default.htm';
  }
 }catch(e){err.hidden=false;err.textContent=e.message;return}
 U.editor={step:'ip-review',plan:plan,url:url};
 document.getElementById('setting-dialog').innerHTML='<div class="editor-top">'+U.ico('shield')+'<div><span>REVIEW BEFORE APPLYING</span><h2 id="editor-title">Confirm network change</h2></div></div><p class="editor-help">Your browser will lose contact with this address. Afterwards open '+U.esc(url)+'; the serial Settings port is the recovery path.</p>'+plan.map(function(x){return '<div class="review-line"><span>'+U.esc(U.pretty(x[0]))+'</span><strong>'+U.esc(x[1]==='1'&&/DHCP/.test(x[0])?'Enabled':x[1]==='0'&&/DHCP/.test(x[0])?'Disabled':x[1])+'</strong></div>'}).join('')+'<p class="editor-error" role="alert" id="editor-error" hidden></p><div class="editor-footer"><button type="button" class="btn btn-quiet" id="ip-back">Back</button><button type="button" class="btn btn-primary" id="ip-apply">Apply to NMC '+U.ico('check')+'</button></div>';
};
U.ipCommit=function(){var ed=U.editor;if(!ed||ed.step!=='ip-review'||U.config.saving)return;var done=0,b=document.getElementById('ip-apply');if(b){b.disabled=true;b.textContent='Applying…'}
 U.config.saving='ip';U.config.error='';U.config.message='';
 ed.plan.reduce(function(p,x){return p.then(function(){return U.setObject(x[0],x[1]).then(function(){done++}).catch(function(e){throw Error(U.pretty(x[0])+' was refused: '+e.message)})})},Promise.resolve())
 .then(function(){U.config.message='Network settings submitted ('+done+'). They apply when the card restarts; then open '+ed.url+'. If a restart is needed, use the card’s Settings port; remote management-card restart is not yet verified.'})
 .catch(function(e){if(U.auth.header)U.config.error=e.message+(done?' '+done+' earlier value(s) were already submitted; review the Network page before leaving it.':'')})
 .finally(function(){U.config.saving='';U.editor=null;var d=document.getElementById('setting-dialog');if(d)d.close();U.render(false)});
};
U.searchSettings=function(text){U.config.search=text;var rows=Array.from(document.querySelectorAll('.setting-row'));var q=text.toLowerCase().trim();rows.forEach(function(row){row.hidden=!!q&&!row.dataset.search.includes(q)});document.querySelectorAll('.setting-section').forEach(function(group){group.hidden=!Array.from(group.querySelectorAll('.setting-row')).some(function(r){return !r.hidden})});};
U.eventsView=function(){var has=U.events.length;
 var rows=U.events.map(function(raw,i){var entry=String(raw),severity=/fail|critical|alarm|low battery|fault/i.test(entry)?'critical':/warning|battery|shutdown|disconnect/i.test(entry)?'warning':'information';var m=entry.match(/^([^,]+),(.+)$/),time=m?m[1].replace(/^"|"$/g,'').trim():'',detail=m?m[2].trim():entry;
 return '<tr class="event-table-row" data-event="'+U.esc(entry.toLowerCase())+'" data-level="'+severity+'"><td><span class="event-level '+severity+'">'+U.esc(severity)+'</span></td><td class="event-detail">'+U.esc(detail)+'</td><td>'+U.esc(time||'NMC log')+'</td><td class="event-count">'+(i+1)+'</td></tr>'}).join('');
 return U.heading('EVENTS / HISTORY','Event history','Events recorded by the card.')+U.warning()+
 '<div class="event-summary"><div>'+U.ico('activity')+'<span><strong>'+has+'</strong> recent events</span></div><span>'+U.esc(U.eventsBusy?'Loading from card…':U.eventsError||'Sourced from the NMC event log')+'</span></div><section class="panel wide"><div class="section-title"><div><h2>Recorded activity</h2><p>Severity inferred from message text</p></div><button type="button" class="btn btn-quiet" id="load-events" '+(U.eventsBusy?'disabled':'')+'>'+U.ico('refresh')+'Refresh log</button></div>'+
 '<div class="event-tools"><label class="search-field">'+U.ico('chart')+'<span class="sr-only">Search event messages</span><input id="event-search" type="search" placeholder="Search event messages" value="'+U.esc(U.eventSearch)+'"></label><label class="sr-only" for="event-level">Severity filter</label><select id="event-level"><option value="all">All severity</option><option value="critical" '+(U.eventLevel==='critical'?'selected':'')+'>Critical</option><option value="warning" '+(U.eventLevel==='warning'?'selected':'')+'>Warning</option><option value="information" '+(U.eventLevel==='information'?'selected':'')+'>Information</option></select></div>'+
 (has?'<div class="table-scroll"><table class="events-table"><thead><tr><th>Level</th><th>Event</th><th>Recorded</th><th>#</th></tr></thead><tbody>'+rows+'</tbody></table></div>':'<div class="empty-state">'+U.ico('calendar')+'<strong>'+U.esc(U.eventsBusy?'Reading event history…':U.eventsError?'Unable to read event history':'No events returned')+'</strong><p>'+U.esc(U.eventsError||'Use Refresh log to query the device again.')+'</p></div>')+'</section><div class="section-actions"><button type="button" class="btn btn-quiet" id="export-events">'+U.ico('upload')+'Download event CSV</button></div>';
};
U.exportEvents=function(){
 if(U.eventsExportBusy)return;
 U.eventsExportBusy=true;U.eventsError='';U.render(false);
 U.request('/logevent.csv',{},12000).then(function(body){
  if(!body||body.length>1048576||/^\s*</.test(body))throw Error('The NMC did not return an event CSV');
  var objectUrl=URL.createObjectURL(new Blob([body],{type:'text/csv;charset=utf-8'}));
  var link=document.createElement('a');link.href=objectUrl;link.download='H910P-events-'+new Date().toISOString().slice(0,10)+'.csv';
  document.body.appendChild(link);link.click();link.remove();setTimeout(function(){URL.revokeObjectURL(objectUrl)},30000);
 }).catch(function(err){U.eventsError='Event export failed: '+err.message}).finally(function(){U.eventsExportBusy=false;U.render(false)});
};
U.filterEvents=function(){var q=U.eventSearch.toLowerCase().trim(),l=U.eventLevel;Array.from(document.querySelectorAll('.event-table-row')).forEach(function(r){r.hidden=!!q&&!r.dataset.event.includes(q)||l!=='all'&&r.dataset.level!==l})};
/* Keep branded logo inside the self-hosted UI package. Caller owns the image. */
U.embedLogo=function(uri){
 U.brandLogo=uri;
 var old=U.chrome;
 U.chrome=function(){
  return old()
   .replace('<span class="brand-mark">DELL<span class="brand-slash">/</span></span>',
    '<img class="dell-brand-logo" src="'+uri+'" width="150" height="48" alt="Dell">')
   .replace('</div></header>', '<button type="button" class="lock-action" id="lock-interface" title="Lock this management screen">'+U.ico('lock')+' Lock</button></div></header>')
   .replace('Firmware 01.18.0005','Firmware 01.18.0005 · UI v'+U.uiVersion)
   +'<dialog class="setting-dialog" id="setting-dialog" aria-labelledby="editor-title"></dialog>';
 };
};
U.management=function(){return U.page==='firmware'?U.firmwareView():U.configView(U.page)};
U.onConsoleClick=function(e){if(e.target.closest('#export-events')){U.exportEvents();return true}if(e.target.closest('#lock-interface')){U.lockInterface();return true}var edit=e.target.closest('[data-edit]');if(edit){U.editSetting(Number(edit.dataset.edit));return true}
 if(e.target.closest('#editor-cancel')){if(U.config.saving)return true;document.getElementById('setting-dialog').close();U.editor=null;return true}
 if(e.target.closest('#editor-back')){if(!U.config.saving&&U.editor)U.editSetting(U.editor.index,U.editor.value);return true}
 if(e.target.closest('#editor-apply')){U.commitEdit();return true}
 if(e.target.closest('#ipv4-open')||e.target.closest('#ip-back')){U.openIPv4();return true}
 if(e.target.closest('#ip-apply')){U.ipCommit();return true}
 return false;};
U.onConsoleInput=function(e){if(e.target.id==='settings-search')U.searchSettings(e.target.value);if(e.target.id==='event-search'){U.eventSearch=e.target.value;U.filterEvents()}};
U.onConsoleChange=function(e){if(e.target.id==='ip-mode')['ip-addr','ip-mask','ip-gw'].forEach(function(i){document.getElementById(i).disabled=e.target.value==='1'});if(e.target.id==='event-level'){U.eventLevel=e.target.value;U.filterEvents()}};
U.onConsoleSubmit=function(e){if(e.target.id==='ip-form'){e.preventDefault();U.ipReview();return}if(e.target.id==='editor-form'){e.preventDefault();U.reviewEdit()}};
U.installConsole=function(){
 var oldRender=U.render;U.render=function(navigate){oldRender(navigate);var dialog=document.getElementById('setting-dialog');if(dialog&&!dialog.__guarded){dialog.__guarded=true;dialog.addEventListener('cancel',function(e){if(U.config.saving)e.preventDefault()})}if(U.page==='events')U.filterEvents();if(U.config.search)U.searchSettings(U.config.search)};
 U.clearPageFeedback=function(){U.config.message='';U.config.error='';U.config.search=''};var nav=U.navto;U.navto=function(page){if(U.config.saving)return;if(U.page!==page)U.clearPageFeedback();nav(page);U.loadPageData()};
 U.loadPageData=function(){if(U.page==='events'&&!U.events.length&&!U.eventsBusy)U.loadEvents();else if(U.consoleMeta[U.page]||U.page==='controls'){if(!U.config.loaded&&!U.config.busy)U.loadConfig()}else if(U.page==='system'){if(!Object.keys(U.identity).length&&!U.identityBusy)U.loadIdentity();if(!U.config.loaded&&!U.config.busy)U.loadConfig()}};
 /* The authentication gate starts data loads after a successful sign-in. */
};
