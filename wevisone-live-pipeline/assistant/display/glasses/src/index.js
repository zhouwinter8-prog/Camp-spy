"use strict";
const os = require("@irisview/osx/os"),
  ui = require("@irisview/osx/fusionui"),
  http = require("node:http");
const input = require("@irisview/osx/os/input");
const B = require("./hud/base"),
  C = require("./hud/config"),
  M = require("./hud/model");
let active = false,
  win,
  screen,
  worldImage,
  camera,
  timer,
  state = {},
  connected = false,
  busy = false,
  req,
  maxId = -1,
  accepted = {},
  selection = 0,
  keyboardUntil = 0,
  session = null,
  chunks = [],
  voiceState = null,
  voiceUntil = 0,
  voiceStarted = 0,
  voiceStarting = false;
function send(route, body, cb = () => {}) {
  const raw = Buffer.isBuffer(body),
    data =
      body === undefined
        ? null
        : raw
          ? body
          : Buffer.from(JSON.stringify(body));
  let done = false;
  const finish = (...args) => {
    if (!done) {
      done = true;
      cb(...args);
    }
  };
  const r = http.request(
    C.BRIDGE + route,
    {
      method: data ? "POST" : "GET",
      timeout: 2500,
      headers: data
        ? {
            "Content-Type": raw
              ? "application/octet-stream"
              : "application/json",
            "Content-Length": data.length,
          }
        : {},
    },
    (res) => {
      const bs = [];
      let size = 0;
      res.on("data", (b) => {
        size += b.length;
        if (size > 2000000) r.destroy(Error("large response"));
        else bs.push(b);
      });
      res.on("end", () => {
        try {
          finish(
            res.statusCode === 200 ? null : Error("HTTP " + res.statusCode),
            JSON.parse(Buffer.concat(bs).toString()),
          );
        } catch (e) {
          finish(e);
        }
      });
    },
  );
  r.on("error", (e) => finish(e));
  r.on("timeout", () => r.destroy(Error("timeout")));
  r.end(data);
  return r;
}
let cameraMode = null, bridgeSession = null, lastAlert = "";
function syncCameraMode(mode) {
  if (!camera || mode === cameraMode) return;
  cameraMode = mode;
  if (mode === "vision") camera.resume();
  else camera.pause();
}
function receive(s) {
  if (s.bridge_session && s.bridge_session !== bridgeSession) {
    bridgeSession = s.bridge_session;
    maxId = -1;
    accepted = {};
    selection = 0;
    if (session) session.cancel();
    session = null;
    chunks = [];
    voiceState = null;
    if (camera) camera.pause();
    cameraMode = null;
  }
  if (!s.agent && maxId <= 0) {
    state = s;
    return;
  }
  const a = s.agent || {},
    id = Number(a.request_id || 0);
  if (id >= maxId) {
    if (id > maxId) {
      selection = Number(a.selected_index || 0);
      if (a.source === "text" && (a.reply || a.status === "处理中"))
        keyboardUntil = Date.now() + 2000;
    }
    maxId = id;
    accepted = a;
  }
  s.agent = accepted;
  state = s;
  syncCameraMode((state.agent || {}).mode || "vision");
}
function failVoice(reason) {
  voiceState = "error";
  voiceUntil = Date.now() + 2000;
  console.log("HUD_VOICE_ERROR " + reason);
  send("/voice", Buffer.alloc(0));
}
function toggleVoice() {
  if (voiceStarting || (state.agent || {}).mode === "off") return;
  if (session) {
    session.finish();
    return;
  }
  chunks = [];
  voiceState = "pending";
  voiceUntil = Date.now() + 32000;
  voiceStarted = Date.now();
  voiceStarting = true;
  send("/voice/start", {}, (error) => {
    voiceStarting = false;
    if (!active || (state.agent || {}).mode === "off") {
      voiceState = null;
      return;
    }
    if (error) {
      failVoice(error.message);
      return;
    }
    if (!active || (state.agent || {}).mode === "off") return;
    try {
      session = input.requestVoiceInput({ mode: "audio" });
    } catch (e) {
      failVoice(e.code || e.message);
    }
  });
}
function inputs() {
  let action;
  for (let i = 0; i < 32 && (action = input.takeNavigationAction()); i++) {
    const opts = (state.agent || {}).options || [];
    if (action === "up" || action === "down") {
      if (opts.length)
        selection =
          (selection + (action === "up" ? -1 : 1) + opts.length) % opts.length;
    }
    if (action === "activate") {
      if (opts.length) {
        const o = opts[selection];
        send("/command", {
          text: typeof o === "string" ? o : o.value || o.label || o.text,
          source: "navigation",
          request_id: maxId,
        });
      } else toggleVoice();
    }
    if (action === "left" || action === "right") {
      const modes = ["off", "voice", "vision"];
      const current = (state.agent || {}).mode || "vision";
      const mode =
        modes[
          Math.max(
            0,
            Math.min(2, modes.indexOf(current) + (action === "left" ? -1 : 1)),
          )
        ];
      state.agent = { ...state.agent, mode };
      accepted = state.agent;
      syncCameraMode(mode);
      if (mode === "off") {
        if (session) session.cancel();
        chunks = [];
        voiceState = null;
      }
      send("/mode", { mode });
    }
  }
  let text;
  for (let i = 0; i < 8 && (text = input.takeTextInput()); i++) {
    keyboardUntil = Date.now() + 2000;
    send("/command", { text: text.text, source: "text" });
  }
  if (session) {
    let e;
    while ((e = session.takeEvent())) {
      if (e.type === "state")
        voiceState = e.state === "recording" ? "rec" : "pending";
      if (e.type === "audio") chunks.push(Buffer.from(e.data));
      if (e.type === "end") {
        session = null;
        if ((state.agent || {}).mode === "off") {
          chunks = [];
          voiceState = null;
          break;
        }
        if (e.status === "completed" && chunks.length) {
          voiceState = "asr";
          voiceUntil = Date.now() + 10000;
          send("/voice", Buffer.concat(chunks), (err, result) => {
            if (err || result.error)
              failVoice(err ? err.message : result.error);
            else {
              voiceState = "asr";
              voiceUntil = Date.now() + 2000;
            }
          });
        } else failVoice(e.reason);
        chunks = [];
        break;
      }
    }
    if (session && Date.now() - voiceStarted > 60000) session.finish();
  }
}
function tick() {
  if (!active) return;
  try {
    inputs();
  } catch (e) {
    if (session) {
      try {
        session.cancel();
      } catch (_) {}
    }
    chunks = [];
    failVoice(e.code || e.message);
  }
  // Do not replace a captured update while its presentation is pending.
  if (camera && camera.advance()) return;
  const frame = camera && camera.current ? camera.current() : null;
  const projected = frame ? {...state, highlights: frame.highlights || [], source_ts: frame.source_ts} : state;
  const m = M.model(projected, connected);
  if (Date.now() < keyboardUntil) m.input = "typing";
  if (voiceState && (session || Date.now() < voiceUntil)) m.input = voiceState;
  const ids = screen.render(m, Date.now() / 1000, selection) || [];
  if (camera) camera.present(ids, m.mode === "vision");
  const alert = state.alert;
  if (connected && alert && m.card && m.card.title === alert.text && alert.alert_id !== lastAlert) {
    lastAlert = alert.alert_id;
    send("/displayed", {alert_id: alert.alert_id, source_ts: projected.source_ts});
  }
}
function poll() {
  if (!active || busy) return;
  if (camera && ((state.agent || {}).mode || "vision") === "vision")
    camera.poll();
  busy = true;
  req = send("/state", undefined, (e, s) => {
    busy = false;
    if (!active) return;
    connected = !e;
    if (!e) receive(s);
    tick();
  });
}
function resume() {
  if (active || !win) return;
  active = true;
  cameraMode = null;
  syncCameraMode((state.agent || {}).mode || "vision");
  input.requestWindowFocus(win);
  poll();
  timer = setInterval(() => {
    tick();
    if (Date.now() % 500 < 100) poll();
  }, 100);
}
function pause() {
  active = false;
  if (camera) camera.pause();
  clearInterval(timer);
  if (req) req.destroy();
  busy = false;
  if (session) {
    session.cancel();
    let e;
    while ((e = session.takeEvent())) {
      if (e.type === "end") {
        session = null;
        if ((state.agent || {}).mode === "off") {
          chunks = [];
          voiceState = null;
          break;
        }
        break;
      }
    }
  }
  chunks = [];
}
function start() {
  if (win) return;
  const p = os.WindowProperty.create();
  p.setTitle("随行助手");
  p.setSize([0.64, 0.48, 0.01]);
  win = os.Window.create(p);
  const root = ui.FusionRoot.acquireFusionRootFromWindow(win);
  const board = B.node(root.getRootWidget(), 0, 0, 640, 480, "Board");
  B.ink(board, "void", false);
  worldImage = require("./hud/world")(board, C.WORLD_LAYER);
  if (worldImage) camera = require("./hud/camera")(worldImage, send, root);
  screen = require("./hud/screen")(board, worldImage ? worldImage.length : 0);
  console.log("LIVE_GLASS_READY");
  resume();
}
os.App.createApp((e) => {
  if (e === os.AppLifecycle.ON_CREATE) start();
  else if (
    e === os.AppLifecycle.ON_FOREGROUND ||
    e === os.AppLifecycle.ON_REOPEN
  )
    resume();
  else if (
    e === os.AppLifecycle.ON_BACKGROUND ||
    e === os.AppLifecycle.ON_DESTROY
  )
    pause();
});
