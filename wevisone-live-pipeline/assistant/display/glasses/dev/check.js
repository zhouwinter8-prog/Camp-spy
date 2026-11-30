"use strict";
const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  vm = require("node:vm"),
  path = require("node:path");
const I = require("../src/hud/icons"),
  scenes = require("./scenes");
const source = fs.readFileSync(
  path.join(__dirname, "../SPEC/design-source.html"),
  "utf8",
);
const ctx = {};
vm.runInNewContext(
  source.slice(
    source.indexOf("  function step("),
    source.indexOf("  var live ="),
  ) + ";this.authority=ICONS;",
  ctx,
);
const nodes = [];
function node(parent, x, y, w, h, kind = "View") {
  const n = {
    kind,
    parent,
    pos: [x, y, 0],
    size: [w, h, 0],
    setParent(v) {
      assert.fail("pooled widgets must never be reparented");
    },
    setHidden(v) {
      this.hidden = v;
    },
    setPosition(v) {
      this.pos = v;
    },
    setSize(v) {
      this.size = v;
    },
    getLocalStyle() {
      return { setTextFont() {}, setImageOpacity(v) { n.opacity = v; } };
    },
  };
  nodes.push(n);
  return n;
}
const B = {
  node,
  text: (p, x, y, w, h) => node(p, x, y, w, h, "Text"),
  words(n, s) {
    n.text = s;
  },
  ink(n, k) {
    n.ink = k;
  },
};
const sandbox = {
  module: { exports: {} },
  console: { log() {} },
  require(p) {
    if (p === "./base") return B;
    if (p === "./tokens")
      return {
        font() {
          return {};
        },
      };
    if (p === "./icons") return I;
    throw Error(p);
  },
};
vm.runInNewContext(
  fs.readFileSync(path.join(__dirname, "../src/hud/screen.js"), "utf8"),
  sandbox,
);
const screen = sandbox.module.exports;
function raster(rs) {
  const out = {};
  for (const [x, y, w, h, l] of rs)
    for (let a = x; a < x + w; a++)
      for (let b = y; b < y + h; b++) out[a + "," + b] = l;
  return JSON.stringify(Object.entries(out).sort());
}
for (const kind of Object.keys(I.ICONS))
  for (const state of [
    "off",
    "standby",
    "busy",
    "ask",
    "done",
    "error",
    "pending",
    "rec",
    "asr",
    "idle",
    "typing",
    "seek",
    "maybe",
    "found",
    "miss",
  ])
    for (let n = 0; n < 100; n++) {
      const t = n / 10,
        rs = I.ICONS[kind].draw(state, t);
      assert.equal(
        JSON.stringify(rs),
        JSON.stringify(ctx.authority[kind].draw(state, t)),
      );
      for (const [x, y, w, h, l] of rs) {
        assert.ok(
          [x, y, w, h].every(Number.isFinite) &&
            x >= 0 &&
            y >= 0 &&
            w > 0 &&
            h > 0,
        );
        assert.ok(["peak", "high", "mid", "low", "ghost"].includes(l));
      }
      assert.equal(raster(screen.compact(rs)), raster(rs));
    }
const worldBox={module:{exports:{}},require(p){if(p==='./base')return B;if(p==='./tokens')return {G:{worldY:60,w:640,worldH:360},WORLD_OPACITY:.25};throw Error(p);}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/hud/world.js'),'utf8'),worldBox);
const root=node(null,0,0,640,480), world=worldBox.module.exports(root,true), hud=screen(root,2);
assert.equal(world.length,2);
for (const image of world) {
  assert.equal(image.kind,'Image');assert.equal(image.opacity,.25);
  assert.equal(image.pos[1],60);assert.equal(image.size[1],360);assert.equal(image.hidden,true);
}
assert.equal(worldBox.module.exports(root,false),null);

for (const s of scenes) {
  const m = {
    ...s,
    mode:
      s.persona === "off" ? "off" : s.persona === "voice" ? "voice" : "vision",
    persona: s.persona || "eye",
    input: (s.right || []).find((r) => r.icon === "mic" || r.icon === "kbd")
      ?.st,
    task: ["maybe", "found", "seek", "miss"].find((k) =>
      (s.tasks || []).some((t) => t[2] === k),
    ),
    demo: (s.right || []).some((r) => r.icon === "demo"),
    boxes: (s.boxes || []).map((b) => ({
      box: b[0],
      label: b[1],
      state: b[2],
    })),
  };
  for (let n = 0; n < 50; n++) hud.render(m, n / 10, s.card?.sel || 0);
}
assert.ok(nodes.length + 1 <= 64, "Widget ceiling: " + (nodes.length + 1));
for (const group of hud.groups)
  assert.ok(!nodes.some((n) => n.parent === group && n.kind === "Text"));
assert.equal(hud.groups.length, 4);
assert.equal(
  nodes.filter((n) => n.kind === "Text").length,
  6,
  "one question, two option rows and three target labels",
);
// The confirmation question and each option have distinct native Text rows.
const confirmation = scenes[9];
hud.render(
  {
    mode: "vision",
    persona: "eye",
    eye: "ask",
    demo: true,
    boxes: [],
    card: confirmation.card,
  },
  1,
  1,
);
const visibleText = nodes.filter(
  (n) => n.kind === "Text" && !n.hidden && n.text,
);
const question = visibleText.find((n) => n.text === "全部清空？");
assert.ok(question);
assert.equal(hud.options[0].text.trim(), "确认");
assert.equal(hud.options[1].text, "›  只停咖啡");
assert.ok(
  question.pos[1] < hud.options[0].pos[1] &&
    hud.options[0].pos[1] < hud.options[1].pos[1],
);
assert.ok(!question.text.includes("确认"));
assert.ok(
  nodes.indexOf(world[1]) < nodes.indexOf(hud.groups[0].nodes[0]),
  "camera mounts below HUD",
);
const model = require("../src/hud/model").model;
assert.equal(
  model({ tasks: [{ status: "found" }, { status: "maybe" }] }).task,
  "maybe",
);
assert.equal(
  model({ tasks: [{ status: "found" }, { status: "seek" }] }).task,
  "found",
);
console.log(
  "PASS: authoritative animation, pixel-identical compaction, no status Text, one task slot, question and separate option rows; widgets=" +
    (nodes.length + 1),
);
const crowded = {
  mode: "vision",
  persona: "eye",
  eye: "ask",
  input: "typing",
  task: "found",
  demo: true,
  boxes: Array.from({ length: 3 }, (_, i) => ({
    box: [32 + i * 160, 100, 120, 80],
    label: "目标",
    state: "found",
  })),
  card: { title: "清空全部任务？", icon: "mic", opts: ["确认", "取消"] },
  keyboard: true,
};
for (let i = 0; i < 30; i++) hud.render(crowded, i / 10);
assert.ok(nodes.length + 1 <= 64, "crowded frame remains within budget");
const indexSource = fs.readFileSync(
  path.join(__dirname, "../src/index.js"),
  "utf8",
);
const appContext = {
  Buffer,
  console: { log() {} },
  setInterval() {},
  clearInterval() {},
  setTimeout() {},
  require(p) {
    if (p === "@irisview/osx/os")
      return { App: { createApp() {} }, AppLifecycle: {} };
    return {};
  },
};
vm.createContext(appContext);
vm.runInContext(indexSource, appContext);
vm.runInContext(
  "receive({agent:{request_id:20,reply:'新的回复'}});receive({agent:{request_id:19,reply:'过期回复'}});",
  appContext,
);
assert.equal(vm.runInContext("state.agent.reply", appContext), "新的回复");
assert.equal(
  model({ tasks: [{ status: "待确认" }, { status: "已找到" }] }).task,
  "maybe",
);
assert.equal(
  model({
    source_ts: 10,
    highlights: [{ box: [150, 60, 300, 180], stage: "confirm", source_ts: 10 }],
  }).boxes[0].box.join(","),
  "100,100,100,80",
);
console.log(
  "PASS: request_id stale response, legacy coordinates/statuses, dense scene widgets=" +
    (nodes.length + 1),
);

// Visit every valid icon state, including both sides of the standby blink,
// while mixing optional groups. Allocation must remain fixed for all frames.
const allocated = nodes.length;
for (const persona of ['eye','voice','off'])
  for (const eye of ['standby','busy','ask','done','error'])
    for (const input of [null,'typing','pending','rec','asr','error'])
      for (const task of [null,'seek','maybe','found','miss'])
        for (const t of [0,2.31,2.43,4.8])
          hud.render({...crowded,persona,eye,input,task},t);
assert.equal(nodes.length,allocated,'no allocation during state transitions');
console.log('PASS: fixed group pools through blink/error/mode transitions; widgets='+(nodes.length+1));
require('./camera-check');
// A pending camera fence must gate every HUD mutation. Once ready, the image
// and bracket projection consume the same frame metadata before presentation.
let rendered = null, presented = null, pendingFence = true;
appContext.presentationCamera = {
  advance() { return pendingFence; },
  current() { return {frame_id: 25,source_ts: 12.5,highlights: [{track_id:'same-frame'}]}; },
  present(ids,visible) { presented={ids,visible}; },
};
appContext.fixtureScreen = {render(m) { rendered=m;return ['same-frame']; }};
appContext.fixtureModel = (s) => ({...s,mode:'vision'});
vm.runInContext("active=true;inputs=()=>{};camera=presentationCamera;screen=fixtureScreen;M.model=fixtureModel;state={source_ts:99,highlights:[{track_id:'future'}]};tick();",appContext);
assert.equal(rendered,null);assert.equal(presented,null);
pendingFence=false;
vm.runInContext('tick()',appContext);
assert.equal(rendered.source_ts,12.5);
assert.equal(rendered.highlights[0].track_id,'same-frame');
assert.equal(presented.ids.join(','),'same-frame');assert.equal(presented.visible,true);
console.log('PASS: pending presentation gates HUD; brackets and camera use the same frame');
