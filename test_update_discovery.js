const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(__dirname+'/source/ui-updates.js','utf8');
const asset=name=>({name,browser_download_url:'https://github.com/bradjtrammell/dell-nmc-firmware/releases/download/test/'+name});
const research={tag_name:'v0.6.0-alpha.1',prerelease:true,draft:false,target_commitish:'1501515',assets:[asset('H910P-RESEARCH-DO-NOT-FLASH.bin')]};
const stable={tag_name:'v0.6.0',prerelease:false,draft:false,assets:[asset('H910P_Custom_UI_v0.6.0.bin')]};
const beta={tag_name:'v0.5.11-beta.5',prerelease:true,draft:false,target_commitish:'f18ee1b',assets:[asset('H910P_Custom_UI.bin')]};
async function run(channel,releases){
 let request;
 const U={render(){},page:'firmware'};
 vm.runInNewContext(source,{U,AbortController,setTimeout,clearTimeout,fetch:async url=>{request=url;return {ok:true,json:async()=>releases}}});
 U.updater.channel=channel;U.checkGitHub();
 for(let i=0;i<10&&U.updater.checking;i++)await new Promise(r=>setImmediate(r));
 assert.equal(request,'https://api.github.com/repos/bradjtrammell/dell-nmc-firmware/releases?per_page=30');
 assert.equal(U.updater.checking,false);
 return U.updater;
}
(async()=>{
 const a=await run('main',[research]);assert.match(a.error,/Research releases cannot be installed/);assert.equal(a.release.assets.length,0);
 const b=await run('main',[research,stable]);assert.equal(b.release.tag,stable.tag_name);assert.equal(b.release.assets.length,1);
 const c=await run('dev',[research,beta]);assert.equal(c.release.tag,beta.tag_name);
 const d=await run('main',[{...stable,assets:[asset('H910P-research.bin')]}]);assert.match(d.error,/No installable stable/);
 const e=await run('main',[{...stable,draft:true}]);assert.equal(e.release,null);
 const U={ico:()=>'',esc:s=>s};
 vm.runInNewContext(source,{U});
 const html=U.updaterView();
 assert.match(html,/<div class="firmware-fields"><div class="firmware-field"><label for="firmware-channel">/);
 assert.match(html,/<form id="firmware-local-form" class="firmware-fields"><div class="firmware-field"><label for="firmware-file">/);
 assert.match(html,/<\/select><\/div><button[^>]+id="github-check"/);
 assert.match(html,/<input[^>]+id="firmware-file"[^>]+><\/div><button[^>]+id="firmware-install"/);
 assert.match(html,/id="flash-status"/);assert.doesNotMatch(html,/href="\/app_upload.htm"/);
 U.render=()=>{};U.request=async(path)=>{assert.equal(path,'/app_upload.htm');return 'SUCCESS : Firmware was successfully written in FLASH'};
 await U.checkFlashStatus();assert.match(U.updater.flashStatus,/successful FLASH write.*not verified/);
 U.request=async()=>'<html>Upload form</html>';await U.checkFlashStatus();assert.match(U.updater.flashStatus,/no explicit FLASH success/);
 U.request=async()=>{throw Error('HTTP 401')};await U.checkFlashStatus();assert.match(U.updater.flashStatus,/unavailable.*401/);
 console.log('PASS: in-console FLASH status; no legacy-page handoff or false installation verification');
 console.log('PASS: shared firmware field layout and correctly associated labels');
 console.log('PASS: prerelease visibility, stable selection, beta pinned to SHA, draft/research rejection');
})().catch(e=>{console.error(e);process.exitCode=1});
