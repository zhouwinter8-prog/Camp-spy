"use strict";
const B = require("./base"),
  T = require("./tokens"),
  I = require("./icons");
// All symbols, including badges, are native rectangular Views. No status Text.
const badges = {
  "?": [
    [0, 0, 3, 1],
    [2, 1, 1, 1],
    [1, 2, 2, 1],
    [1, 4, 1, 1],
  ],
  "✓": [
    [0, 2, 1, 1],
    [1, 3, 1, 1],
    [2, 1, 1, 2],
    [3, 0, 1, 1],
  ],
  "×": [
    [0, 0, 1, 1],
    [2, 0, 1, 1],
    [1, 1, 1, 1],
    [0, 2, 1, 1],
    [2, 2, 1, 1],
  ],
  "！": [
    [1, 0, 1, 3],
    [1, 4, 1, 1],
  ],
};
function compact(rs) {
  const out = rs.map((r) => r.slice());
  for (let i = 0; i < out.length; i++)
    for (let j = i + 1; j < out.length; j++) {
      const a = out[i],
        b = out[j];
      if (a[4] !== b[4]) continue;
      const x = Math.min(a[0], b[0]),
        y = Math.min(a[1], b[1]),
        w = Math.max(a[0] + a[2], b[0] + b[2]) - x,
        h = Math.max(a[1] + a[3], b[1] + b[3]) - y;
      const overlap =
        Math.max(0, Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0])) *
        Math.max(0, Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]));
      if (w * h === a[2] * a[3] + b[2] * b[3] - overlap) {
        out[i] = [x, y, w, h, a[4]];
        out.splice(j, 1);
        i = -1;
        break;
      }
    }
  return out;
}
function changed(n, key, value, method) {
  if (JSON.stringify(n[key]) !== JSON.stringify(value)) {
    n[method](value);
    n[key] = value;
  }
}
function pool(parent, capacity) {
  const nodes = Array.from({ length: capacity }, () => {
    const n = B.node(parent, 0, 0, 1, 1);
    n.setHidden(true);
    n._hidden = true;
    return n;
  });
  return {
    nodes,
    paint(rs) {
      if (rs.length > nodes.length) throw Error("HUD pool capacity exceeded");
      nodes.forEach((n, i) => {
        const r = rs[i];
        changed(n, "_hidden", !r, "setHidden");
        if (!r) return;
        changed(n, "_position", [r[0], r[1], 0], "setPosition");
        changed(n, "_size", [r[2], r[3], 0], "setSize");
        B.ink(n, r[4], false);
      });
    },
  };
}
function symbol(kind, state, t, x, y, unit = 3, badge = true) {
  const def = I.ICONS[kind],
    rs = compact(def.draw(state, t)).map((r) => [
      x + r[0] * unit,
      y + r[1] * unit,
      r[2] * unit,
      r[3] * unit,
      r[4],
    ]);
  const b = (
    kind === "mic"
      ? I.MICBADGE
      : kind === "kbd" || kind === "off"
        ? {}
        : I.BADGE
  )[state];
  if (badge && b)
    for (const r of badges[b[0]] || [])
      rs.push([
        x + def.size[0] * unit + 1 + r[0] * 2,
        y - unit + r[1] * 2,
        r[2] * 2,
        r[3] * 2,
        b[1],
      ]);
  return rs;
}
module.exports = function (parent, extraWidgets = 0) {
  // Pools own nodes for their entire lifetime. All mount directly on the board;
  // an optional input/task must never move a neighbour into a different parent.
  // These capacities cover all model states (including error badges).
  const groups = [13, 14, 14, 3].map((capacity) => pool(parent, capacity));
  const overlayCapacity = 10 - extraWidgets;
  const overlays = pool(parent, overlayCapacity);
  const line = B.node(parent, 32, 402, 576, 2);
  B.ink(line, "low", false);
  const card = B.text(parent, 32, 416, 576, 48, "title", "high");
  const selected = B.node(parent, 24, 0, 584, 34);
  B.ink(selected, "ghost", false);
  const options = Array.from({ length: 2 }, () =>
    B.text(parent, 32, 0, 576, 34, "body", "mid"),
  );
  const labels = Array.from({ length: 3 }, () =>
    B.text(parent, 0, 0, 240, 30, "label", "mid"),
  );
  let lastCount = 0;
  return {
    render(m, t, selection = 0) {
      const entries = [
        [m.persona, m.eye],
        m.mode !== "off" && m.input ? [m.input === "typing" ? "kbd" : "mic", m.input] : null,
        m.mode !== "off" && m.task ? ["task", m.task] : null,
        m.mode !== "off" && m.demo ? ["demo", "x"] : null,
      ];
      let right = 595;
      const rs = [];
      groups.forEach((g, i) => {
        const e = entries[i];
        if (!e) { g.paint([]); return; }
        const size = I.ICONS[e[0]].size;
        right -= size[0] * 3;
        g.paint(symbol(e[0], e[1], t, right, 22 + (36 - size[1] * 3) / 2));
        right -= 31;
      });
      let labelCount = 0;
      const displayedIds = [];
      const c = m.mode === "off" ? null : m.card;
      const choices = (c && c.opts) || [];
      const visibleChoices = Math.min(2, choices.length);
      const firstChoice = Math.max(0, selection - 1);
      const cardHeight = c && c.hero ? 52 : c ? 40 : 28,
        cardY =
          456 - cardHeight - (visibleChoices ? visibleChoices * 34 + 6 : 0);
      let cardIcon =
        c && c.icon && !entries.some(e => e && e[0] === c.icon)
          ? symbol(
              c.icon,
              c.icon === "task" ? "found" : "idle",
              1,
              32,
              cardY +
                (cardHeight - I.ICONS[c.icon].size[1] * (c.hero ? 4 : 3)) / 2,
              c.hero ? 4 : 3,
              false,
            )
          : [];
      // Keep one complete target bracket ahead of a decorative card icon.
      // The question remains text even when no icon fits the fixed budget.
      if (cardIcon.length + (m.boxes.length ? 4 : 0) > overlayCapacity) cardIcon = [];
      if (m.mode !== "off")
        for (const h of m.boxes.slice(0, 3)) {
          const b = h.box || h.bbox;
          if (!b) continue;
          if ((h.state || h.status) === "stale") continue;
          const [x, y, w, hh] = b,
            st = h.state || h.status || "found",
            a = Math.max(
              4,
              Math.min(
                st === "found" ? 20 : 8,
                Math.floor(Math.min(w, hh) / 3),
              ),
            ),
            n = 3,
            L =
              st === "stale"
                ? "low"
                : st === "found"
                  ? t % 4 < 0.24
                    ? "peak"
                    : "high"
                  : "mid";
          if (![x,y,w,hh].every(Number.isFinite) || w<=0 || hh<=0) continue;
          const thickness=Math.min(n,w,hh);
          // Four native edges keep the box on the video and allow two targets
          // within the existing widget budget. Candidates use shorter corners.
          const edges=st === "found" ? [
            [x,y,w,thickness], [x,y,thickness,hh],
            [x,y+hh-thickness,w,thickness], [x+w-thickness,y,thickness,hh],
          ] : [
            [x,y,a,thickness], [x,y,thickness,a],
            [x+w-a,y,a,thickness], [x+w-thickness,y,thickness,a],
            [x,y+hh-thickness,a,thickness], [x,y+hh-a,thickness,a],
            [x+w-a,y+hh-thickness,a,thickness], [x+w-thickness,y+hh-a,thickness,a],
          ];
          if (rs.length + edges.length > overlayCapacity) break;
          if (rs.length + edges.length + cardIcon.length > overlayCapacity) cardIcon=[];
          rs.push(
            ...edges.map((r) => r.concat(L)),
          );
          displayedIds.push(h.track_id);
          const label = labels[labelCount++];
          const name = h.label || h.name || "";
          B.words(label, name);
          B.ink(
            label,
            st === "stale" ? "low" : st === "found" ? "high" : "mid",
          );
          changed(label, "_hidden", !name, "setHidden");
          changed(label, "_position", [Math.max(0,Math.min(400,x)), Math.max(60,Math.min(386,y+hh+8)), 0], "setPosition");
        }
      labels.forEach((label, i) => {
        if (i >= labelCount) changed(label, "_hidden", true, "setHidden");
      });
      const hint = m.mode !== "off" && m.hint;
      let text = c ? c.hero || c.title || "" : hint || "";
      let x = 32;
      if (c && c.icon && cardIcon.length) {
        rs.push(...cardIcon);
        x += I.ICONS[c.icon].size[0] * (c.hero ? 4 : 3) + 12;
      }
      options.forEach((row, i) => {
        const index = firstChoice + i,
          option = choices[index];
        changed(row, "_hidden", !c || option === undefined, "setHidden");
        if (option === undefined) return;
        B.words(
          row,
          (index === selection ? "›  " : "   ") +
            (typeof option === "string"
              ? option
              : option.label || option.text || ""),
        );
        B.ink(row, index === selection ? "high" : "mid");
        changed(row, "_position", [32, cardY + 46 + i * 34, 0], "setPosition");
      });
      changed(selected, "_hidden", !visibleChoices, "setHidden");
      changed(
        selected,
        "_position",
        [24, cardY + 46 + (selection - firstChoice) * 34, 0],
        "setPosition",
      );
      B.words(card, text.replace(/[\r\n]+/g, " "));
      changed(card, "_position", [x, cardY, 0], "setPosition");
      changed(card, "_size", [608 - x, cardHeight, 0], "setSize");
      B.ink(card, c && !c.dim ? "high" : "mid");
      const type = c && c.hero ? "hero" : c ? "title" : "label";
      if (card._type !== type) {
        card.getLocalStyle().setTextFont(T.font(type));
        card._type = type;
      }
      changed(line, "_position", [32, cardY - 14, 0], "setPosition");
      changed(line, "_hidden", !c, "setHidden");
      overlays.paint(rs);
      const count = 2 + groups.reduce((n, g) => n + g.nodes.length, 0) + overlays.nodes.length + 8 + extraWidgets;
      if (count > 64) throw Error("HUD widget budget exceeded: " + count);
      if (count !== lastCount) {
        console.log("HUD_WIDGETS " + count);
        lastCount = count;
      }
      return displayedIds.filter(Boolean);
    },
    groups,
    options,
  };
};
module.exports.symbol = symbol;
module.exports.compact = compact;
