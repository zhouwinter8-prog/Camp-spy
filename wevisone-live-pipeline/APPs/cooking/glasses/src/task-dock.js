'use strict';

const path = require('node:path');
const manifest = require('./assets/dock/manifest.json');

const GROUPS = { prep: 'cut', cut_pepper: 'cut', cut_meat: 'cut', oil: 'fry', pepper: 'fry',
  meat: 'fry', eggs: 'fry', tomato: 'fry', boil: 'fry', season: 'season', finish: 'serve' };
const DISHES = new Set(['辣椒炒肉', '番茄炒蛋', '紫菜蛋花汤']);

function group(step) {
  if (!step || !DISHES.has(step.dish)) return null;
  return GROUPS[step.guidance && step.guidance.stage || String(step.id || '').replace(/^\d+-/, '')] || null;
}

/** A clock may move pixels; only authoritative step statuses can add a check. */
function dockModel(state = {}, nowMs = 0, flags = {}) {
  const connected = flags.connected !== false;
  const steps = Array.isArray(state.steps) ? state.steps : [];
  const current = state.current_step;
  const dish = current && current.dish || steps[0] && steps[0].dish || null;
  const actual = steps.filter(step => step.dish === dish);
  const response = state.response && state.response.kind;
  const question = response === 'clarification' || state.status === 'confirm';
  const processing = Boolean(flags.processing || state.status === 'processing');
  const preview = response === 'recipe';
  const animated = connected && Boolean(group(current)) && !question && !state.proposal && !processing && !preview;
  const time = Number.isFinite(nowMs) ? Math.max(0, nowMs) : 0;
  const recording = flags.capture;
  const captureLabel = recording && typeof recording === 'object'
    ? recording.discard ? '取消中' : recording.finishing ? '收尾中' : recording.started ? '录音中' : '待授权'
    : '语音输入';
  const agent = !connected ? { status: 'offline', label: '已离线' }
    : recording ? { status: 'recording', label: captureLabel }
    : processing ? { status: 'processing', label: '理解中' }
    : state.proposal ? { status: 'proposal', label: '待确认' }
    : question ? { status: 'question', label: response === 'clarification' ? '待补充' : '请查看' }
    : preview ? { status: 'preview', label: '看菜谱' }
    : { status: 'ready', label: dish ? '待指令' : '待开始' };
  const chips = Object.entries(manifest.icons).map(([key, icon]) => {
    const members = actual.filter(step => group(step) === key);
    const status = group(current) === key ? 'active'
      : members.length && members.every(step => step.status === 'done') ? 'done'
      : members.length ? 'pending' : 'unavailable';
    return { key, label: icon.label, status,
      frame: status === 'done' ? 3 : status === 'active' && animated ? Math.floor(time * manifest.fps / 1000) % manifest.columns : 0,
      opacity: !connected ? 0.3 : status === 'active' ? 1 : status === 'done' ? 0.8 : 0.38,
      green: !connected ? 78 : status === 'active' ? 245 : status === 'done' ? 175 : 100 };
  });
  return { dish, connected, animated, agent, chips };
}

/** Four atlas images plus native labels; no per-pixel Boards or runtime progress. */
function createTaskDock(ui, parent, assetDirectory) {
  let version = 0, drawn = false, visible = false;
  function text(x, width, size) {
    const node = ui.Text.create(); node.setParent(parent); node.setIgnoreLayout(true);
    node.setPosition([x, 16, 0]); node.setSize([width, 30, 0]);
    const style = node.getLocalStyle();
    style.setTextFont(ui.Font.getCachedFont('', size, 0, 0));
    style.setTextAlign(ui.TextAlign.TOP_LEFT);
    return node;
  }
  const layers = Object.entries(manifest.icons).map(([key, icon], index) => {
    const image = ui.Image.create(); image.setParent(parent); image.setIgnoreLayout(true);
    image.setPosition([28 + index * 112, 19, 0]); image.setSize([32, 24, 0]);
    image.setSpriteGrid(manifest.columns, manifest.rows);
    image.getLocalStyle().setOpacity(0);
    const item = { key, image, file: path.join(assetDirectory, icon.file), source: null, loaded: false, error: null,
      label: text(64 + index * 112, 76, 22) };
    image.onDataCompletion.add((code, source) => {
      if (source !== item.source) return;
      item.loaded = code === 0; item.error = code === 0 ? null : '任务图标加载失败'; version++;
    });
    return item;
  });
  const agentLabel = text(484, 128, 17);

  function status() {
    return { ready: visible && layers.every(item => item.loaded),
      error: visible ? layers.find(item => item.error)?.error || null : null, version,
      assets: visible ? layers.map(item => 'dock/' + path.basename(item.source)) : [] };
  }
  function draw(state, nowMs, flags) {
    const model = dockModel(state, nowMs, flags);
    visible = true;
    if (!drawn) {
      drawn = true;
      // Register every completion listener before starting any source decode.
      for (const item of layers) { item.source=item.file;item.image.setSource(item.source); version++; }
    }
    for (let index = 0; index < layers.length; index++) {
      const item = layers[index], chip = model.chips[index];
      item.image.setSpriteFrame(chip.frame);
      item.image.getLocalStyle().setOpacity(chip.opacity);
      item.label.setText(chip.label + (chip.status === 'done' ? '✓' : ''));
      item.label.getLocalStyle().setTextColor(ui.Color.fromRGB8(0, chip.green, 0));
    }
    agentLabel.setText((model.agent.status === 'processing' ? '⋯ ' : '• ') + model.agent.label);
    agentLabel.getLocalStyle().setTextColor(ui.Color.fromRGB8(0, model.connected ? 155 : 78, 0));
    return status();
  }
  function hide() {
    visible = false;drawn=false;
    for (const item of layers) {
      item.image.getLocalStyle().setOpacity(0); item.label.setText('');
      if(item.source) { item.source=null;item.loaded=false;item.error=null;item.image.resetSource();version++; }
    }
    agentLabel.setText('');
  }
  return { draw, status, hide };
}

module.exports = { dockModel, createTaskDock };
