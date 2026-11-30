// Decode into the hidden Image, then hold both buffers until presentation ends.
"use strict";
const fs = require("node:fs"), path = require("node:path");
const ui = require("@irisview/osx/fusionui");
module.exports = function (images, send, root) {
  const data = process.env.FUSIONUI_APP_DATA_DIR;
  if (!data || !path.isAbsolute(data))
    throw Error("Private app data directory required");
  const slots = images.map((image) => ({ image, file: null }));
  const files = new Set();
  let active = false, busy = false, at = 0, key = "", serial = 0;
  let request, pending = null, displayed = null, front = -1, generation = 0;
  function cleanup() {
    const keep = new Set(slots.map((s) => s.file));
    if (pending) keep.add(pending.file);
    for (const file of files) if (!keep.has(file)) {
      try { fs.unlinkSync(file); files.delete(file); }
      catch (e) { console.log("CAMERA_ERROR cleanup " + e.message); }
    }
  }
  slots.forEach((slot) => slot.image.onDataCompletion.add((code) => {
    if (!pending || pending.slot !== slot || pending.phase !== "decode") return;
    if (code !== 0 || pending.generation !== generation || !active) {
      if (code !== 0) console.log("CAMERA_ERROR decode " + code);
      pending = null;
      key = "";
      cleanup();
      return;
    }
    slot.file = pending.file;
    pending.phase = "ready";
  }));
  return {
    // The ready frame's metadata is used to paint its matching brackets in the
    // very same root update as the image switch. No receipt is sent here.
    current() { return active && pending && pending.phase !== "decode" ? pending.frame : displayed; },
    resume() { active = true; },
    pause() {
      active = false;
      generation++;
      if (request) request.destroy();
      request = null;
      busy = false;
      key = "";
      if (pending && pending.phase === "ready") { pending = null; cleanup(); }
    },
    advance() {
      if (!pending || pending.phase !== "present") return false;
      const state = pending.fence.getState();
      if (state === ui.PresentationState.Pending) return true;
      const p = pending;
      pending = null;
      if (state === ui.PresentationState.Presented) {
        front = slots.indexOf(p.slot);
        displayed = p.frame;
        console.log("HUD_CAMERA " + p.frame.frame_id);
        if (active && p.generation === generation)
          send("/camera-displayed", { frame_id: p.frame.frame_id, source_ts: p.frame.source_ts, highlight_ids: p.ids });
      } else {
        key = "";
        slots.forEach((s, i) => s.image.setHidden(i !== front || !active));
        console.log("CAMERA_ERROR presentation failed");
      }
      cleanup();
      return false;
    },
    present(ids, visible) {
      const ready = active && visible && pending && pending.phase === "ready";
      slots.forEach((s, i) => s.image.setHidden(!visible || (ready ? s !== pending.slot : i !== front)));
      if (!ready) return;
      pending.ids = ids.slice();
      pending.phase = "present";
      pending.fence = root.requestPresentation();
    },
    poll() {
      if (!active || busy || pending || Date.now() - at < 500) return;
      busy = true;
      at = Date.now();
      const epoch = generation;
      request = send("/camera", undefined, (error, frame) => {
        if (epoch !== generation) return;
        busy = false;
        request = null;
        if (!active || error || !frame || !frame.png) return;
        // Async understanding may add/change boxes after this image arrived.
        // Present that metadata update even when the image id stays the same.
        const next = frame.frame_id + ":" + frame.received + ":" + JSON.stringify(frame.highlights || []);
        if (next === key) return;
        const slot = slots[front === 0 ? 1 : 0];
        try {
          const file = path.join(data, "camera-" + Date.now() + "-" + (++serial) + ".png");
          fs.writeFileSync(file, Buffer.from(frame.png, "base64"));
          files.add(file);
          pending = { slot, frame, file, generation: epoch, phase: "decode" };
          key = next;
          slot.image.setSource(file);
        } catch (e) {
          pending = null;
          key = "";
          cleanup();
          console.log("CAMERA_ERROR " + e.message);
        }
      });
    },
  };
};
