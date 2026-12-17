/* Overview: local telemetry only, no invented hardware readings or time ranges. */
U.dashboardHistory=function(){
 var data=U.history,first=data[0],last=data[data.length-1];
 if(data.length<2)return '<div class="empty-spark">'+U.ico('chart')+'<span>History appears after the next reading.</span></div>';
 var span=Math.max(1,last.at-first.at),grid='',lines='';
 for(var i=0;i<=4;i++){var y=12+i*28;grid+='<path d="M40 '+y+'H590"/><text x="32" y="'+(y+3)+'" text-anchor="end">'+(100-i*25)+'%</text>'}
 ['l','b'].forEach(function(k){var path='',open=false;data.forEach(function(d){if(d[k]===null){open=false;return}var x=40+550*(d.at-first.at)/span,y=124-112*Math.min(100,Math.max(0,d[k]))/100;path+=(open?'L':'M')+x.toFixed(1)+' '+y.toFixed(1);open=true});if(path)lines+='<path class="history-'+k+'" d="'+path+'"/>'});
 return '<svg class="history-chart" viewBox="0 0 600 140" role="img" aria-label="Recent load and battery percentage readings"><g class="history-grid">'+grid+'</g>'+lines+'</svg><div class="chart-foot"><time>'+U.esc(new Date(first.at).toLocaleTimeString())+'</time><time>'+U.esc(new Date(last.at).toLocaleTimeString())+'</time></div><div class="history-key"><span><i></i>Load</span><span><i></i>Battery charge</span></div>';
};
U.dashboardEvents=function(){
 var rows=U.events.slice(0,5).map(function(raw){var m=String(raw).match(/^([^,]+),(.+)$/),msg=m?m[2].trim():raw,dt=m?m[1].trim():'',severity=/fail|critical|alarm|low battery|fault/i.test(msg)?'critical':/warning|utility power lost|on battery|discharging|shutdown|disconnect/i.test(msg)?'warning':'information';return '<div class="activity-line"><span class="event-symbol '+severity+'">'+U.ico(severity==='information'?'info':'alert')+'</span><strong>'+U.esc(msg)+'</strong><span class="event-level '+severity+'">'+(severity==='critical'?'Critical':severity==='warning'?'Warning':'Info')+'</span><time>'+U.esc(dt||'Recorded event')+'</time></div>'}).join('');
 return rows||'<div class="activity-empty" role="status">'+U.ico('info')+' '+U.esc(U.eventsBusy?'Loading recent events…':U.eventsError?'Event history could not be loaded.':'No recent events were reported.')+'</div>';
};
U.dashboardOutlets=function(){
 var rows='';
 for(var i=1;i<=3;i++){var key='UPS.OutletSystem.Outlet['+i+']',name=U.get(key+'.iName')||'Output group '+i,state=U.get(key+'.PresentStatus.SwitchOnOff');rows+='<tr><td>'+U.ico('plug')+' '+U.esc(name)+'</td><td>Group '+i+'</td><td>'+U.mark(state==='1'?'ON':state==='0'?'OFF':state===''?'UNREPORTED':'UNKNOWN',state==='1')+'</td></tr>'}
 return '<div class="table-scroll"><table class="overview-outlets"><thead><tr><th>Output</th><th>Segment</th><th>Status</th></tr></thead><tbody>'+rows+'</tbody></table></div>';
};
U.overview=function(){
 var status=U.stateText(),model=U.deviceName(),charge=U.present('discharging')?'Discharging':U.present('charging')?'Charging':U.get('charging')?'Standby':'Not reported';
 return '<div class="page-head overview-head"><div><h1 tabindex="-1">UPS overview</h1><p>'+U.esc(model)+'</p></div></div>'+U.warning()+
 '<section class="panel overview-hero" aria-label="Live UPS status"><div class="overview-hero-grid"><div class="overview-device">'+(/1920/.test(model)?'<img class="ups-rack-image" alt="Dell 1920R line-interactive rack UPS illustration" width="320" height="64" src="'+U.esc(U.rackImage||'')+'">':'')+U.powerPath()+'</div><div class="overview-instruments"><div class="dials">'+U.gauge(U.val('load'),'Load','blue')+U.gauge(U.val('battery'),'Battery','green')+'</div><div class="overview-metrics">'+U.metric('clock','Remaining runtime',U.runtime(),'At present load')+U.metric('zap','Delivered power',U.money(U.val('watts'),' W'),'Real output power')+'</div></div></div><div class="overview-status '+status[1]+'">'+U.ico(status[1]==='good'?'check':'info')+'<strong>'+U.esc(status[0])+'</strong><span>Battery: '+U.esc(charge)+'</span><span>Frequency: '+U.money(U.val('frequency'),' Hz')+'</span></div></section>'+
 '<div class="overview-lower"><section class="panel"><div class="section-title"><h2>'+U.ico('chart')+' Power history</h2><span class="history-label">Recent readings</span></div>'+U.dashboardHistory()+'</section><section class="panel"><div class="section-title"><h2>'+U.ico('calendar')+' Recent events</h2><button type="button" class="btn btn-quiet" data-page="events">View all '+U.ico('arrow')+'</button></div>'+U.dashboardEvents()+'</section></div>'+
 '<section class="panel overview-output"><div class="section-title"><h2>'+U.ico('plug')+' Output groups</h2><button type="button" class="btn btn-quiet" data-page="outlets">Manage outputs '+U.ico('arrow')+'</button></div>'+U.dashboardOutlets()+'</section>';
};
U.firmwareView=function(){return U.heading('MAINTENANCE','Software updates','Check releases and install a compatible device firmware image.')+U.warning()+
 '<div class="maintenance-band"><div>'+U.ico('shield')+'<span>Management interface</span><strong>v'+U.uiVersion+'</strong></div><div>'+U.ico('server')+'<span>Device firmware</span><strong>01.18.0005</strong></div></div>'+U.updaterView();
};
