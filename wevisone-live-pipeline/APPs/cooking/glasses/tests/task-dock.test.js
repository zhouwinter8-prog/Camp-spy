'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const { dockModel, createTaskDock } = require('../src/task-dock');

const keys = ['prep', 'cut_pepper', 'cut_meat', 'oil', 'pepper', 'meat', 'season', 'finish'];
function state(index = 0, recipeKeys = keys) {
  const steps = recipeKeys.map((key, i) => ({ id: '0-' + key, dish: '辣椒炒肉', status: i < index ? 'done' : i === index ? 'active' : 'pending' }));
  return { meal: { dishes: ['辣椒炒肉'] }, steps, current_step: steps[index] || null, recipe_version: recipeKeys === keys ? 2 : 1 };
}

test('empty dock has no inferred task, completion or motion', () => {
  const model = dockModel({}, 1234, { connected: true });
  assert.equal(model.dish, null);
  assert.equal(model.animated, false);
  assert.ok(model.chips.every(chip => chip.status === 'unavailable' && chip.frame === 0));
  assert.equal(model.agent.label, '待开始');
});

test('actual steps advance four groups and undo immediately removes their checks', () => {
  for (const [index, statuses] of [[0, ['active', 'pending', 'pending', 'pending']],
    [3, ['done', 'active', 'pending', 'pending']], [6, ['done', 'done', 'active', 'pending']],
    [7, ['done', 'done', 'done', 'active']], [8, ['done', 'done', 'done', 'done']]]) {
    assert.deepEqual(dockModel(state(index), 0, { connected: true }).chips.map(chip => chip.status), statuses);
  }
  const undone = dockModel(state(6), 0, { connected: true });
  assert.equal(undone.chips[2].status, 'active');
  assert.equal(undone.chips[3].status, 'pending');
  const partial = state(3); partial.steps[1].status = 'pending';
  assert.equal(dockModel(partial, 0).chips[0].status, 'pending', 'a boundary alone cannot manufacture completion');
});

test('clock only animates active icon and never advances authoritative progress', () => {
  const actual = state(3), before = JSON.stringify(actual);
  const first = dockModel(actual, 0, { connected: true }), later = dockModel(actual, 125, { connected: true });
  assert.notEqual(first.chips[1].frame, later.chips[1].frame);
  assert.equal(first.chips[0].frame, later.chips[0].frame);
  assert.deepEqual(first.chips.map(x => x.status), later.chips.map(x => x.status));
  assert.equal(JSON.stringify(actual), before);
});

test('preview, question, proposal, processing and offline freeze actual cooking motion', () => {
  for (const [extra, flags] of [[{ response: { kind: 'recipe', recipe: { name: '紫菜蛋花汤' } } }, {}],
    [{ response: { kind: 'clarification' } }, {}], [{ proposal: { id: 'p' } }, {}],
    [{ status: 'processing' }, {}], [{}, { processing: true }], [{}, { connected: false }]]) {
    const actual = { ...state(3), ...extra };
    const a = dockModel(actual, 0, flags), b = dockModel(actual, 375, flags);
    assert.equal(a.animated, false);
    assert.equal(a.dish, '辣椒炒肉');
    assert.deepEqual(a.chips, b.chips);
    assert.equal(a.chips[1].status, 'active');
  }
  const offline = dockModel(state(3), 0, { connected: false });
  const online = dockModel(state(3), 0, { connected: true });
  assert.ok(offline.chips[1].opacity < online.chips[1].opacity);
  assert.equal(offline.agent.label, '已离线');
});

test('agent status describes capture and pending response without implying observation', () => {
  assert.equal(dockModel(state(), 0, { capture: true }).agent.label, '语音输入');
  assert.equal(dockModel(state(), 0, { capture: { started: 0 } }).agent.label, '待授权');
  assert.equal(dockModel(state(), 0, { capture: { started: 10 } }).agent.label, '录音中');
  assert.equal(dockModel(state(), 0, { capture: { started: 10, finishing: true } }).agent.label, '收尾中');
  assert.equal(dockModel(state(), 0, { capture: { discard: true } }).agent.label, '取消中');
  assert.equal(dockModel(state(), 0, { processing: true }).agent.label, '理解中');
  assert.equal(dockModel({ ...state(), proposal: { id: 'p' } }, 0).agent.label, '待确认');
  assert.equal(dockModel({ ...state(), response: { kind: 'clarification' } }, 0).agent.label, '待补充');
});

test('legacy four-step recipes never imply a distinct seasoning confirmation', () => {
  const legacy = state(4, ['prep', 'pepper', 'meat', 'finish']);
  const model = dockModel(legacy, 0, { connected: true });
  assert.deepEqual(model.chips.map(chip => chip.status), ['done', 'done', 'unavailable', 'done']);
  const unknown = { meal: { dishes: ['未知菜'] }, steps: [{ id: '0-mystery', dish: '未知菜', status: 'active' }] };
  assert.ok(dockModel(unknown, 0).chips.every(chip => chip.status === 'unavailable'));
});

function harness(autoComplete = false) {
  const images = [], labels = [];
  const node = () => ({ setParent() {}, setIgnoreLayout() {}, setPosition() {}, setSize() {},
    setText(text) { this.text = text; }, getLocalStyle() { return { setTextColor() {}, setTextFont() {}, setTextAlign() {} }; } });
  const ui = { Image: { create() {
    const listeners = [];
    const image = { ...node(), source: null, grid: null, frame: null, opacity: 0,
      onDataCompletion: { add(callback) { listeners.push(callback); } },
      setSource(source) { assert.ok(listeners.length, 'register load callback before setting source'); this.source = source; if (autoComplete) this.complete(); },
      resetSource() { this.source=null; },
      setSpriteGrid(...grid) { this.grid = grid; }, setSpriteFrame(frame) { this.frame = frame; },
      getLocalStyle() { return { setOpacity: value => { this.opacity = value; } }; },
      complete(code = 0, source = this.source) { for (const listener of listeners) listener(code, source); },
    };
    images.push(image); return image;
  } }, Text: { create() { const label = node(); labels.push(label); return label; } },
  Color: { fromRGB8() {} }, Font: { getCachedFont() {} }, TextAlign: { TOP_LEFT: 1 } };
  return { ...createTaskDock(ui, {}, '/dock-assets'), images, labels };
}

test('native dock needs every atlas loaded and propagates failure/recovery/version', () => {
  const h = harness();
  assert.equal(h.status().ready, false);
  assert.equal(h.draw(state(3), 125, { connected: true }).ready, false);
  assert.equal(h.images.length, 4);
  assert.ok(h.images.every(image => image.grid[0] === 4 && image.grid[1] === 1));
  for (const image of h.images.slice(0, 3)) image.complete();
  assert.equal(h.status().ready, false);
  h.images[3].complete(0, '/unrelated-source.png');
  assert.equal(h.status().ready, false);
  h.images[3].complete();
  assert.equal(h.status().ready, true);
  const loadedVersion = h.status().version;
  h.images[0].complete(1);
  assert.equal(h.status().ready, false);
  assert.match(h.status().error, /加载失败/);
  assert.ok(h.status().version > loadedVersion);
  h.images[0].complete();
  assert.equal(h.status().ready, true);
  assert.equal(h.status().error, null);
  assert.deepEqual(h.status().assets, ['dock/cut.png', 'dock/fry.png', 'dock/season.png', 'dock/serve.png']);
});

test('native sprites follow the model frames and labels show only real completion checks', () => {
  const h = harness(true);
  assert.equal(h.draw(state(3), 125, { connected: true }).ready, true);
  assert.deepEqual(h.images.map(image => image.frame), [3, 1, 0, 0]);
  assert.ok(h.labels.some(label => label.text === '备菜✓'));
  assert.ok(h.labels.every(label => label.text !== '下锅✓'));
  h.draw(state(0), 0, { connected: true });
  assert.ok(h.labels.every(label => !label.text.includes('✓')));
  const version = h.status().version;
  h.hide();
  assert.ok(h.images.every(image => image.opacity === 0));
  assert.ok(h.labels.every(label => label.text === ''));
  assert.deepEqual(h.status().assets, []);
  assert.equal(h.status().ready, false);
  assert.ok(h.images.every(image=>image.source===null));
  assert.equal(h.draw(state(0), 0, { connected: true }).ready, true);
  assert.ok(h.status().version > version, 'showing released atlases requires a fresh decode');
});

test('original green-only RGBA sprite atlases match metadata and fit decoded bitmap limit', () => {
  const directory = path.join(__dirname, '../src/assets/dock'), metadata = require('../src/assets/dock/manifest.json');
  assert.equal(metadata.columns, 4); assert.equal(metadata.rows, 1); assert.equal(metadata.fps, 8);
  const digests = [];
  let nativeBytes = 0;
  for (const icon of Object.values(metadata.icons)) {
    const png = fs.readFileSync(path.join(directory, icon.file));
    const width = png.readUInt32BE(16), height = png.readUInt32BE(20);
    assert.equal(width, metadata.frameWidth * metadata.columns);
    assert.equal(height, metadata.frameHeight);
    assert.ok(width * height * 4 < 262144);
    nativeBytes += width * height * 2;
    const idat = [];
    for (let cursor = 8; cursor < png.length;) {
      const length = png.readUInt32BE(cursor), type = png.toString('ascii', cursor + 4, cursor + 8);
      if (type === 'IDAT') idat.push(png.subarray(cursor + 8, cursor + 8 + length));
      cursor += 12 + length;
    }
    const raw = zlib.inflateSync(Buffer.concat(idat));
    let transparent = 0, visible = 0;
    for (let y = 0; y < height; y++) {
      const offset = y * (width * 4 + 1); assert.equal(raw[offset], 0);
      for (let x = 0; x < width; x++) {
        const pixel = offset + 1 + x * 4;
        assert.equal(raw[pixel], 0); assert.equal(raw[pixel + 2], 0);
        if (raw[pixel + 3]) visible++; else transparent++;
      }
    }
    assert.ok(transparent > 0 && visible > 0);
    digests.push(raw.toString('base64'));
  }
  assert.equal(new Set(digests).size, 4, 'each task has distinct original pixels');
  // All atlases stay resident. Leave room for glyphs and texture retirement
  // during step changes; the previous 96KiB Dock exhausted the real pool.
  assert.ok(nativeBytes <= 32768, 'resident Dock atlases must fit the 32KiB allocation');
});
