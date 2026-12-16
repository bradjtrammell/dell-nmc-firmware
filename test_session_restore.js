'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const script = fs.readFileSync(__dirname + '/source/ui-auth.js', 'utf8');

function createSession(storage, valid = true, health = {status:200, body:'live'}) {
  let started = 0, prompts = 0;
  const app = { innerHTML: '' };
  const inputs = { focus() {}, addEventListener() {} };
  const status = {}, button = {}; let healthChecks = 0, retry;
  const U = {
    config: { saving: '', values: {}, loaded: false }, power: { busy: false },
    data: {}, events: [], history: [], updated: 0, identity: {}, timer: 0,
    ico: () => '', esc: s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'), startApp: () => { started++; },
    brandLogo:'data:image/svg+xml,logo',rackImage:'data:image/webp;base64,rack',
    xml: body => { if(body!=='live')throw Error('Invalid XML');return {'UPS.PowerSummary.PercentLoad':'59'}; }
  };
  const sessionStorage = {
    getItem: key => storage.has(key) ? storage.get(key) : null,
    setItem: (key, val) => { storage.set(key, val); },
    removeItem: key => { storage.delete(key); }
  };
  const ctx = vm.createContext({
    U, document: { getElementById: id => id === 'app' ? app : id === 'signin-health' ? (app.innerHTML.includes('id="signin-health"')?status:null) : id==='signin-button'?button:inputs },
    location: { hostname: '192.168.0.174' },
    sessionStorage, console, AbortController, setTimeout: (fn,ms)=>{if(fn===U.checkSigninHealth){retry=fn;return 0;}return setTimeout(fn,ms);}, clearTimeout, setInterval, clearInterval,
    btoa: s => Buffer.from(s, 'binary').toString('base64'),
    unescape, encodeURIComponent,
    fetch: (_path, options) => {
      assert.equal(options.credentials, 'omit');
      assert.equal(options.redirect, 'error');
      if(_path==='/get_object.xml'){healthChecks++;assert.equal(options.headers.Authorization,undefined);assert.equal(options.body,'objectName=UPS.*');return health.offline?Promise.reject(new TypeError('offline')):Promise.resolve({status:health.status,ok:health.status===200,text:async()=>health.body});}
      if(_path==='/default.htm'){assert.equal(options.headers,undefined);return health.web?Promise.resolve({status:200}):Promise.reject(new TypeError('offline'));}
      assert.match(options.headers.Authorization, /^Basic /);
      if (options.headers.Authorization === 'Basic Ym9ndXM6Ym9ndXM=') return Promise.resolve({status: 401, ok: false});
      prompts++;
      return Promise.resolve({status: valid ? 200 : 401, ok: valid});
    }
  });
  vm.runInContext(script, ctx);
  U.startApp = () => { started++; };
  return {U, storage, app, status, button, get healthChecks(){return healthChecks;}, retry:()=>retry(), get started() {return started;}, get checks() {return prompts;}};
}
const tick = async () => {await Promise.resolve();await new Promise(setImmediate);};
(async () => {
  const storage = new Map();
  const initial = createSession(storage);
  initial.U.auth.name = 'admin';
  initial.U.auth.header = 'Basic ' + Buffer.from('admin:admin').toString('base64');
  initial.U.remember();
  assert.equal(storage.size, 1);
  const reloaded = createSession(storage);
  reloaded.U.login();
  await tick();
  assert.equal(reloaded.started, 1, 'reload must reopen dashboard');
  assert.equal(reloaded.U.auth.header, initial.U.auth.header);
  assert.equal(reloaded.checks, 1, 'reload must revalidate credentials exactly once');
  reloaded.U.lockInterface();
  assert.equal(storage.size, 0, 'Lock must clear cached tab credentials');
  assert.equal(reloaded.U.auth.header, '');
  const next = createSession(storage);
  next.U.login();
  assert.equal(next.started, 0, 'Lock must prevent restore after reload');
  initial.U.remember();
  const rejected = createSession(storage, false);
  rejected.U.login();
  await tick();
  assert.equal(rejected.started, 0);
  assert.equal(storage.size, 0, 'Rejected session must be discarded');
  const health={status:503,body:''};
  const boot=createSession(new Map(),true,health);
  boot.U.login();
  assert.equal(boot.healthChecks,1,'check before submitting credentials');
  assert.equal(boot.button.disabled,true);
  await tick();
  assert.equal(boot.U.signinHealth,'starting');
  assert.equal(boot.status.className,'signin-health starting');
  assert.equal(boot.button.disabled,true);
  assert.match(boot.app.innerHTML,/data:image\/svg\+xml,logo/);
  assert.match(boot.app.innerHTML,/data:image\/webp;base64,rack/);
  health.status=200;health.body='invalid';
  boot.retry();await tick();assert.equal(boot.U.signinHealth,'starting');
  health.offline=true;
  boot.retry();await tick();assert.equal(boot.U.signinHealth,'offline');assert.equal(boot.status.className,'signin-health offline');
  health.web=true;boot.retry();await tick();assert.equal(boot.U.signinHealth,'starting');
  health.offline=false;health.status=401;
  boot.retry();await tick();assert.equal(boot.U.signinHealth,'protected');assert.equal(boot.button.disabled,false);
  health.status=200;health.body='live';
  boot.retry();await tick();assert.equal(boot.U.signinHealth,'ready');assert.equal(boot.status.className,'signin-health ready');assert.equal(boot.button.disabled,false);
  assert.equal(boot.checks,0,'no authentication attempts during health polling');
  console.log('PASS: login artwork, immediate readiness probe, boot/invalid XML/offline/protected/ready states, automatic recovery');
  console.log('PASS: same-tab restore, authenticated revalidation, Lock wipe, rejected-session wipe');
})().catch(err => {console.error(err);process.exitCode = 1;});
