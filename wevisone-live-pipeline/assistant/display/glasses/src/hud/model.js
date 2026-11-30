"use strict";
const status = (s) =>
  ({
    待命: "standby",
    处理中: "busy",
    待确认: "ask",
    完成: "done",
    异常: "error",
    寻找中: "seek",
    已找到: "found",
    已完成: "found",
    已暂停: "miss",
    放弃: "miss",
  })[s] || s;
function model(s, connected = true) {
  const a = s.agent || {},
    mode = a.mode || "vision",
    tasks = s.tasks || [];
  const offline = !connected || s.connected === false;
  const states = tasks.map((t) =>
    t.status === "待确认" ? "maybe" : status(t.status),
  );
  const task =
    ["maybe", "found", "seek", "miss"].find((k) => states.includes(k)) ||
    (tasks.length ? "seek" : null);
  const voice = s.voice || {};
  const input =
    {
      recording: "rec",
      recognizing: "asr",
      error: "error",
      pending: "pending",
    }[voice.state] || null;
  const boxes = (s.highlights || []).map((h) => {
    const b = h.box || h.bbox;
    if (!b) return h;
    // Existing bridge boxes are 960x540 xyxy; fixture boxes are 640x480 xywh.
    const box =
      h.coordinate_space === "hud" || s.coordinate_space === "hud"
        ? b
        : [
            Math.max(0, (b[0] * 2) / 3),
            Math.max(60, (b[1] * 2) / 3 + 60),
            Math.max(3, ((b[2] - b[0]) * 2) / 3),
            Math.max(3, ((b[3] - b[1]) * 2) / 3),
          ];
    return {
      ...h,
      box,
      state:
        h.state ||
        (Number(s.source_ts) !== Number(h.source_ts)
          ? "stale"
          : h.stage === "confirm"
            ? "found"
            : "maybe"),
    };
  });
  const pageIndex = Math.floor(Math.max(0, Date.now() / 1000 - Number(s.reply_at || Date.now() / 1000)) / 2);
  const options = (a.options || []).map((option) => {
    const value = typeof option === "string" ? option : option.value || option.label || option.text || "";
    const chunks = Array.from(value).slice(0, 36).join("").match(/.{1,12}/gu) || [""];
    return { value, label: chunks[pageIndex % chunks.length] };
  });
  const reply = (a.pages && a.pages.length ? a.pages[Math.floor(Math.max(0, Date.now() / 1000 - Number(s.reply_at || Date.now() / 1000)) / 2) % a.pages.length] : a.reply) || (!s.agent ? s.reply : "") || "";
  let card = options.length
    ? { title: reply || "请确认", opts: options }
    : reply
      ? {
          title: reply,
          hero: a.emphasis === "hero" ? reply : null,
          dim: a.dim,
          icon: { text: "kbd", voice: "mic", task: "task" }[a.source] || null,
        }
      : s.alert
        ? { title: s.alert.text, icon: "task" }
        : null;
  if (s.alert && !options.length && Number(s.alert.created || 0) > Number(s.reply_at || 0))
    card = {title: s.alert.text, icon: "task"};
  if (
    card &&
    !options.length &&
    boxes.some(
      (h) =>
        h.state === "found" &&
        h.label &&
        (card.title === h.label || card.title === "找到" + h.label),
    )
  )
    card = null;
  if (offline) card = { title: "连接中断" };
  return {
    mode,
    persona: mode === "off" ? "off" : mode === "voice" ? "voice" : "eye",
    eye: offline ? "error" : a.companion && !options.length
      ? ({gentle:"standby",happy:"done",listening:"standby",sleepy:"miss",curious:"ask",concerned:"ask"}[a.expression] || "standby")
      : status(a.status) || "standby",
    input: s.keyboard_active ? "typing" : input,
    task: offline && tasks.length ? "miss" : task,
    demo: s.input_source === "demo",
    boxes,
    card,
    hint: !tasks.length && !reply ? "想找什么？" : null,
  };
}
module.exports = { model, status };
