// Defines HUD brightness, typography, geometry, and timing.
'use strict';
const ui = require('@irisview/osx/fusionui');
const LUM = { peak: 255, high: 212, mid: 160, low: 112, ghost: 56, void: 0 };
const TYPE = { hero: 44, title: 32, body: 26, label: 22, caption: 20 };
const MS = { quick: 120, standard: 240, gentle: 400, think: 1200, breath: 2400, hold: 8000, stale: 1500, honest: 3000, expire: 600, found: 3000 };
const G = { w: 640, h: 480, safe: 32, top: 24, right: 608, bottom: 456, railY: 72, railW: 144, railStep: 72, cardY: 304, worldY: 60, worldH: 360, stroke: 3, arm: 20, tick: 8 };
const EASE = { enter: [.2, 0, 0, 1], exit: [.4, 0, 1, 1], lock: [.3, 1, .5, 1], breath: [.45, 0, .55, 1] };
module.exports = { LUM, TYPE, MS, G, EASE, color: k => ui.Color.fromRGB8(0, LUM[k], 0), font: k => ui.Font.getCachedFont('', TYPE[k], 0, 0), WORLD_OPACITY: .25 };
