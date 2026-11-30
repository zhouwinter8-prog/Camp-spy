"use strict";
const assert = require("node:assert/strict"), fs = require("node:fs"), vm = require("node:vm"), path = require("node:path");
let now = 1000, reply, requests = 0, fenceState = 0, fences = 0;
const receipts = [], files = new Set(), deleted = [], sources = [];
const images = [0, 1].map((id) => ({
  hidden: true,
  onDataCompletion: { add(fn) { images[id].decode = fn; } },
  setHidden(v) { this.hidden = v; },
  setSource(file) { assert.ok(this.hidden, 'decode only into hidden image'); this.source=file; sources.push({id,file}); },
}));
const box = {
  module: {exports: {}}, Buffer, Date: {now: () => now}, console: {log() {}},
  process: {env: {FUSIONUI_APP_DATA_DIR: '/private/test'}},
  require(p) {
    if (p === 'node:path') return path;
    if (p === '@irisview/osx/fusionui') return {PresentationState: {Pending: 0, Presented: 1, Failed: 2}};
    if (p === 'node:fs') return {
      writeFileSync(file) { files.add(file); },
      unlinkSync(file) { assert.ok(!images.some(image => image.source===file && !image.hidden), 'visible source retained'); files.delete(file); deleted.push(file); },
    };
    throw Error(p);
  },
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/hud/camera.js'),'utf8'), box);
const camera = box.module.exports(images, (route, body, cb) => {
  if (route === '/camera') { requests++;reply=cb;return {destroy() {}}; }
  receipts.push({route,body});
}, {requestPresentation() { fences++; return {getState: () => fenceState}; }});
const frame = (n) => ({frame_id:n,received:n,source_ts:n*.5,png:'AA==',highlights:[{track_id:'target-'+n}]});
function load(n) { now+=500;camera.poll();reply(null,frame(n)); }
function present(id) { camera.present(['target-'+id],true); }
camera.resume();load(1);
assert.equal(camera.current(),null);
camera.poll();assert.equal(requests,1,'decode applies backpressure');
images[0].decode(0);
assert.equal(camera.current().frame_id,1,'matching metadata available before composition');
assert.equal(receipts.length,0,'decode is not display');
present(1);assert.equal(images[0].hidden,false);assert.equal(images[1].hidden,true);
assert.equal(fences,1);assert.equal(camera.advance(),true);assert.equal(receipts.length,0);
now+=2000;camera.poll();assert.equal(requests,1,'presentation applies backpressure');
fenceState=1;assert.equal(camera.advance(),false);
assert.equal(receipts[0].body.frame_id,1);assert.equal(receipts[0].body.highlight_ids.join(','),'target-1');
load(2);assert.equal(sources.at(-1).id,1);assert.equal(images[0].hidden,false);
images[1].decode(0);fenceState=0;present(2);
assert.equal(files.size,2);assert.equal(deleted.length,0);
fenceState=1;camera.advance();assert.equal(receipts.length,2);
load(3);images[0].decode(0);fenceState=0;present(3);
assert.equal(files.size,3,'previous resources held until presentation ends');
fenceState=1;camera.advance();assert.equal(files.size,2);assert.equal(deleted.length,1);
// A failed update never acknowledges a frame or deletes the visible buffer.
load(4);images[1].decode(0);fenceState=0;present(4);
fenceState=2;camera.advance();assert.equal(receipts.length,3);assert.equal(images[0].hidden,false);
load(5);images[1].decode(8);assert.equal(receipts.length,3);
// Pausing during either decode or presentation suppresses stale receipts.
load(6);camera.pause();camera.resume();images[1].decode(0);
assert.equal(camera.current().frame_id,3);assert.equal(receipts.length,3);
load(7);images[1].decode(0);fenceState=0;present(7);camera.pause();
fenceState=1;camera.advance();assert.equal(receipts.length,3);
camera.present([],false);assert.ok(images.every(i=>i.hidden));
// A cancelled HTTP request may finish after resume; it must not fill a slot.
camera.resume();now+=500;camera.poll();const late=reply;
camera.pause();camera.resume();late(null,frame(8));
assert.equal(camera.current().frame_id,7);
console.log('PASS: hidden-buffer decode, presentation receipts/backpressure, retained files, failure and pause retirement');
// An async result can change the overlay while the input image is unchanged.
load(9);images[0].decode(0);fenceState=1;camera.present(['target-9'],true);camera.advance();
const beforeRefresh=sources.length;
now+=500;camera.poll();
reply(null,{...frame(9),highlights:[{track_id:'target-9',label:'confirmed'}]});
assert.equal(sources.length,beforeRefresh+1,'same image must accept newer overlay metadata');
images[1].decode(0);
assert.equal(camera.current().highlights[0].label,'confirmed');
camera.present(['target-9'],true);camera.advance();
console.log('PASS: same-frame async overlay refresh is presented');
