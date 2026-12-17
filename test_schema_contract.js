'use strict';
/* Checks the UI's validation and page routing against the card's real configuration schema
 * (docs/v06-oem-capability-inventory.json: 24 groups, 302 fields captured from an H910P). */
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const ctx = vm.createContext({window: {}, document: {getElementById: () => null}, location: {hostname: 'x'}, console,
  AbortController, setTimeout, clearTimeout, setInterval, clearInterval, DOMParser: function () {}, Promise});
ctx.window = ctx;
for (const f of ['ui-data.js', 'ui-state.js', 'ui-config.js', 'ui-console.js'])
  vm.runInContext(fs.readFileSync(__dirname + '/source/' + f, 'utf8'), ctx, {filename: f});
const U = ctx.U;
const inv = JSON.parse(fs.readFileSync(__dirname + '/docs/v06-oem-capability-inventory.json', 'utf8'));
let checked = 0;
const valid = f => {
  const t = U.typeParts(f.type);
  switch (t.kind) {
    case 'Boolean': return '1';
    case 'IPv4': return '192.168.1.5';
    case 'List': return t.rest.split(',')[0];
    case 'Email': return 'ops@example.com';
    case 'Integer': case 'Time': case 'Float': {
      const lo = t.lo === null ? 0 : t.lo; return String(t.step > 1 && lo >= 0 ? Math.ceil(lo / t.step) * t.step : lo);
    }
    default: return 'x';
  }
};
for (const g of inv.configurationGroups) {
  const hidden = /^Control\.Outlet/.test(g.id);
  for (const it of g.items) {
    if (it.access === 'RO') continue;
    const f = {name: it.name, type: it.type, wo: it.access === 'WO'};
    assert.doesNotThrow(() => U.configValidate(f, valid(f)), `${it.name} ${it.type} rejects a valid value`);
    const t = U.typeParts(it.type);
    if (t.hi !== null && t.hi < 4294967296 && ['Integer', 'Time'].includes(t.kind))
      assert.throws(() => U.configValidate(f, String(t.hi + 1)), `${it.name} accepts ${t.hi + 1}`);
    if (t.kind === 'Time' && t.step > 1) assert.throws(() => U.configValidate(f, String((t.lo < 0 ? 0 : t.lo) + 1)), `${it.name} accepts a non-multiple of ${t.step}`);
    if (!hidden) assert.ok(U.fieldCategory(it.name, g.id), `${it.name} has no page`);
    checked++;
  }
}
assert.ok(checked >= 290);
// Conditional-type grammar from the card
assert.deepEqual([U.typeParts('List:C,F:$TUnit').rest, U.typeParts('Integer:$TLow..70:$THigh').hi, U.typeParts('Time:-1..86399/1800').lo], ['C,F', 70, -1]);
assert.doesNotThrow(() => U.configValidate({type: 'List:C,F:$TUnit'}, 'F'));
assert.doesNotThrow(() => U.configValidate({type: 'Time:-1..86399/1800'}, '-1'));
// Write-only fields must be reachable so a static IP can be set
for (const [n, page] of [['System.Network.IPAddress', 'network'], ['System.Network.HostName', 'network'], ['System.TimeSync', 'time'], ['System.TimeDaylight', 'time'],
  ['System.certificateMode', 'access'], ['System.Login', 'access'], ['System.Network.SNMP.snmpPort', 'snmp'], ['Environment.Temperature.HighNotify', 'system'],
  ['System.Schedule[0].Off', 'schedule'], ['System.ClientCfg.ShutdownTimer', 'clients'], ['System.Network.SmtpServer.HostName', 'notification']]) {
  const g = inv.configurationGroups.find(x => x.items.some(i => i.name === n));
  assert.equal(U.fieldCategory(n, g.id), page, n);
}
assert.ok(inv.configurationGroups.find(g => g.id === 'Network').items.filter(i => i.access === 'WO').length === 2);
console.log(`PASS: ${checked} real card fields validate and route to a page`);
