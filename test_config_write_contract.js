'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const field={name:'System.Network.HostName',type:'String:49',restart:true,wo:true};
const elements={};
for(const id of ['editor-apply','editor-back','editor-cancel','editor-error','setting-dialog'])
 elements[id]={disabled:false,hidden:true,open:true,textContent:'',focus(){},setAttribute(){},close(){this.open=false}};
const context=vm.createContext({atob,btoa,document:{getElementById:id=>elements[id]||null},console,AbortController,setTimeout,clearTimeout,Promise,fetch:async()=>({status:400,ok:false})});
context.window=context;
for(const f of ['ui-data.js','ui-state.js','ui-config.js','ui-console.js'])vm.runInContext(fs.readFileSync(__dirname+'/source/'+f,'utf8'),context);
const U=context.U;U.auth={header:'Basic dGVzdDp0ZXN0'};U.render=()=>{};
async function scenario(status,actual,f=field,accepted=false){
 let writes=0,reads=0,locks=0,checks=0;
 Object.assign(U.config,{saving:'',error:'',message:'',values:{[f.name]:'ups169'}});
 U.auth.header='Basic dGVzdDp0ZXN0';
 for(const el of Object.values(elements)){el.disabled=false;el.hidden=true;el.open=true;el.textContent=''}
 U.editor={field:f,step:'review',index:0,value:'masterups'};
 U.setObject=async()=>{writes++;if(status!==200){const e=Error('The card returned HTTP '+status+' for /Forms/set_obj_2.');e.httpStatus=status;throw e}};
 U.readXML=async()=>{reads++;return 'mock'};
 U.xml=()=>({[f.name]:actual});
 U.lockInterface=()=>{locks++;U.auth.header=''};
 U.checkAuth=async header=>{checks++;assert.equal(header,'Basic '+btoa(f.name==='System.Login'?'masterups:test':'test:masterups'));if(!accepted)throw Error('Not accepted')};
 await U.commitEdit();
 return {writes,reads,locks,checks};
}
(async()=>{
 await assert.rejects(U.request('/Forms/set_obj_2',{}),e=>e.httpStatus===400&&!e.message.includes('out of range'));
 assert.deepEqual(await scenario(400,'ups169'),{writes:1,reads:1,locks:0,checks:0});
 assert.equal(U.editor.step,'failed');assert.equal(U.editor.value,'masterups');assert.equal(elements['setting-dialog'].open,true);
 assert.equal(elements['editor-apply'].disabled,true);assert.equal(elements['editor-back'].disabled,false);
 assert.match(elements['editor-error'].textContent,/Network Host Name.*HTTP 400.*not verified/);
 assert.equal(U.config.values[field.name],'ups169');
 assert.deepEqual(await scenario(400,'masterups'),{writes:1,reads:1,locks:0,checks:0});
 assert.equal(U.editor,null);assert.equal(U.config.values[field.name],'masterups');assert.match(U.config.message,/confirmed/);
 await scenario(200,'ups169');assert.match(U.config.message,/not verified/);assert.equal(U.config.values[field.name],'ups169');
 await scenario(200,'masterups');assert.match(U.config.message,/confirmed/);
 const login={name:'System.Login',type:'String:10'};
 assert.deepEqual(await scenario(400,'masterups',login),{writes:1,reads:0,locks:0,checks:1});
 assert.equal(U.editor.step,'failed');
 assert.deepEqual(await scenario(200,'masterups',login,true),{writes:1,reads:0,locks:1,checks:1});
 assert.deepEqual(await scenario(400,'masterups',login,true),{writes:1,reads:0,locks:1,checks:1});
 const password={name:'System.Password',type:'Password:10'};
 assert.deepEqual(await scenario(200,'masterups',password,true),{writes:1,reads:0,locks:1,checks:1});
 assert.deepEqual(await scenario(400,'masterups',password),{writes:1,reads:0,locks:0,checks:1});
 assert.deepEqual(await scenario(200,'masterups',password),{writes:1,reads:0,locks:0,checks:1});
 assert.match(elements['editor-error'].textContent,/not accepted during verification/);
 console.log('PASS: exact HTTP 400, one write, independent readback, retained editor, truthful deferred status, credential rejection and reauthentication');
})().catch(e=>{console.error(e);process.exitCode=1});
