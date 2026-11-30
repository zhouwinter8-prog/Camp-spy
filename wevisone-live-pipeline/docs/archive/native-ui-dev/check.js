// Exercises bracket lifecycle and presentation acknowledgements without the SDK.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let now = 10000;
let raf;
const nodes = [];
function node() {
  const style = { opacity: 1 };
  const n = { style, getLocalStyle: () => new Proxy(style, { get(o, k) {
    if (k.startsWith('set')) return v => { o[k.slice(3)] = v; if (k === 'setOpacity') o.opacity = v; };
    return o[k];
  } }), setPosition(v) { this.position = v; }, setSize(v) { this.size = v; },
  setHidden(v) { this.hidden = v; }, setText(v) { this.text = v; },
  setParent() {}, setIgnoreLayout() {}, setLongMode() {} };
  nodes.push(n);
  return n;
}
const ui = { View: { create: node }, Text: { create: node, LongMode: { LONG_DOT_END: 1 } },
  Color: { fromRGB8: (...v) => v }, Font: { getCachedFont: () => null }, TextAlign: { TOP_LEFT: 0 } };
const os = { requestAnimationFrame(fn) { raf = fn; return 1; }, cancelAnimationFrame() {} };
const cache = {};
function load(name) {
  if (cache[name]) return cache[name];
  const module = { exports: {} };
  const sandbox = { module, console, Date: { now: () => now }, require(id) {
    if (id.includes('fusionui')) return ui;
    if (id.includes('/os')) return os;
    return load(id.replace('./', ''));
  } };
  vm.runInNewContext(fs.readFileSync('src/hud/' + name + '.js', 'utf8'), sandbox);
  cache[name] = module.exports;
  return module.exports;
}
const bracket = load('bracket')(node());
const frame = (id, stage = 'confirm', box = [240, 120, 270, 150]) => ({ source_ts: 10, highlights: [{ track_id: id, stage, box, source_ts: 10, label: '目标' }] });
bracket.update(frame('a'), false, now);
const slot = bracket.slots[0];
assert.equal(slot.group.style.opacity, 1);
assert.equal(slot.edges[0].size[0], 6);
assert.ok(slot.title.position[0] >= 176, 'label avoids left rail');
for (const box of [[0, 0, 960, 540], [900, 500, 960, 540], [0, 0, 1, 1]]) {
  bracket.update(frame('a', 'hint', box), false, now += 500);
  const [x, y] = slot.title.position;
  assert.ok(x >= 32 && x + 240 <= 608 && y >= 24 && y + 28 <= 456);
}
bracket.update(frame('a', 'hint', [172.65, 135, 248.7, 208.8]), false, now += 500);
assert.ok(slot.title.position[0] >= 176, 'two-candidate label stays clear after right/above attempts');
bracket.update(frame('a'), false, now += 500);
bracket.update({ highlights: [] }, false, now += 500);
assert.equal(slot.title._ink, 'low');
assert.ok(slot.edges.every(edge => edge._ink === 'low'));
bracket.update({ highlights: [] }, false, now += 600);
now += 450;
raf();
assert.equal(slot.group.style.opacity, 0);
bracket.update(frame('a'), false, now);
assert.equal(slot.group.style.opacity, 1, 'return during fade restores opacity');
bracket.update({ highlights: [] }, false, now += 500);
bracket.update({ highlights: [] }, false, now += 600);
now += 450;
raf();
bracket.update({ highlights: [] }, false, now);
assert.equal(slot.group.hidden, true);
bracket.update(frame('b'), false, now += 500);
assert.equal(slot.group.style.opacity, 1, 'reused slot restores opacity');
const pulse = load('pulse')(node());
pulse.update('answer', true);
const dot = nodes.at(-1);
now += 1250;
raf();
assert.equal(dot.style.opacity, 1, 'alert pulse finishes visible');
const source = fs.readFileSync('src/index.js', 'utf8');
const ackSource = source.slice(source.indexOf('function ack()'), source.indexOf('function render()'));
const sent = [];
const context = vm.createContext({ pendingAck: null, ackTimer: null, attemptedAlerts: new Set(),
  Date: { now: () => now }, clearTimeout() {}, console, send(route, body, cb) { sent.push(body); cb(null, null, 200); } });
vm.runInContext(ackSource, context);
for (const [id, state, age, expected] of [['ok', 1, 0, 'fence'], ['fail', 2, 0, 'fallback-failed'], ['timeout', 0, 1000, 'fallback-timeout'], ['wait', 0, 999, null], ['missing', null, 0, 'fallback-failed']]) {
  context.pendingAck = { id, started: now - age, fence: state === null ? null : { getState: () => state } };
  const count = sent.length;
  context.ack();
  assert.equal(sent.length, count + (expected ? 1 : 0));
  if (expected) {
    assert.equal(sent.at(-1).presentation, expected);
    context.pendingAck = { id, started: now, fence: { getState: () => 1 } };
    context.ack();
    assert.equal(sent.length, count + 1, 'one send per alert_id');
  }
}
console.log('PASS: bracket geometry, stale ink, fade recovery, pulse completion, fence/failed/timeout and dedup');
