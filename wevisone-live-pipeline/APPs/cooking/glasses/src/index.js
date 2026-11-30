'use strict';

const os = require('@irisview/osx/os');
const input = require('@irisview/osx/os/input');
const ui = require('@irisview/osx/fusionui');
const http = require('node:http');
const { randomUUID } = require('node:crypto');
const path = require('node:path');
const { wrap, model } = require('./format');
const { sceneModel, pepperInventory } = require('./scene-model');
const { createKitchenScene, createTutorialScene } = require('./kitchen-scene');
const { createTaskDock } = require('./task-dock');

const endpoint = 'http://127.0.0.1:18776';
const view = {}, requests = new Set(), receipts = new Map(), acknowledged = new Set();
let active = false, destroyed = false, generation = 0, tickTimer, pollTimer;
let state = null, polling = false, pendingFence = null, rendered = '';
let kitchen = null, tutorial = null, tutorialMetadata = null, dock = null, showingTutorial = false, processingSequence = null;
let presentedControls = null, controlEpoch = 0;
let lastTranscript = '', localStatus = '', connectionStatus = '', connected = false, selected = 0, capture = null, inputSequence = 0;
const sessionId = randomUUID();
let readyPresentedAt = 0, readySentAt = 0, readySending = false, readyRetryAt = 0, readyRevision = 0;

function send(route, body, callback, timeout = 2500) {
  const bytes = body === undefined ? null : Buffer.from(JSON.stringify(body));
  let called = false;
  const done = (error, data, status) => {
    if (called) return; called = true; requests.delete(req); callback(error, data, status);
  };
  const req = http.request(endpoint + route, {
    method: bytes ? 'POST' : 'GET', timeout,
    headers: bytes ? { 'Content-Type': 'application/json', 'Content-Length': bytes.length } : {},
  }, res => {
    const chunks = []; let size = 0;
    res.on('data', chunk => {
      size += chunk.length;
      if (size > 1024 * 1024) req.destroy(Error('服务响应过大'));
      else chunks.push(chunk);
    });
    res.on('error', error => done(error));
    res.on('aborted', () => done(Error('服务连接中断')));
    res.on('end', () => {
      try { done(null, JSON.parse(Buffer.concat(chunks).toString('utf8')), res.statusCode); }
      catch (_) { done(Error('服务响应格式异常')); }
    });
  });
  requests.add(req);
  req.on('error', error => done(error));
  req.on('timeout', () => req.destroy(Error('服务连接超时')));
  req.end(bytes);
  return req;
}

function accept(value) {
  if (!value || value.schema_version !== 1 || !Number.isSafeInteger(value.revision)) return false;
  if (state && value.revision < state.revision) return false;
  state = value; return true;
}

function identity() {
  return state ? `${state.revision}:${state.last_command && state.last_command.request_id || ''}` : '';
}

// These definitions describe the controls in a frame, including their label semantics.
// Selection may move immediately, but activation must use this presented action set.
function proposalReviewBlocked() {
  const summary=String(state?.proposal?.summary || '');
  return Boolean(state?.proposal) && wrap(summary,52,4).replace(/\n/g,'') !== summary.replace(/[\r\t]/g,' ').replace(/\n/g,'');
}
function controlContext() {
  const proposalId = state && state.proposal && state.proposal.id || null;
  const recipe = Boolean(state && state.response && state.response.kind === 'recipe');
  const focus = Boolean(state && state.layout === 'focus');
  const actions = proposalId
    ? [{ kind: proposalReviewBlocked() ? 'review' : 'proposal', label: proposalReviewBlocked() ? '控制台确认' : '确认调整', decision: 'confirm' }, { kind: 'proposal', label: '取消建议', decision: 'cancel' }]
    : [{ kind: capture ? 'finishCapture' : 'startCapture', label: capture ? '结束录音' : '开始录音' },
      { kind: 'command', label: recipe ? '回到做饭' : focus ? '总览' : '专注', text: recipe || focus ? '总览模式' : '专注模式' }];
  return { epoch: controlEpoch, revision: state && state.revision, proposalId,
    mode: recipe ? 'recipe' : focus ? 'focus' : 'overview', captureId: capture && capture.requestId || null,
    captureFinishing: Boolean(capture && (capture.finishing || capture.discard)), actions };
}

function activateControl() {
  const controls = presentedControls;
  if (!connected || !controls || JSON.stringify(controls) !== JSON.stringify(controlContext())) {
    localStatus = '画面更新中 · 请等新按钮显示后重试'; return;
  }
  const action = controls.actions[selected];
  if(action.kind==='review') { localStatus='请在控制台查看完整调整，再明确确认';return; }
  // Consume this binding so repeated Enter cannot repeat a request before the next frame.
  presentedControls = null; controlEpoch++; rendered = '';
  if (action.kind === 'proposal') {
    cancelCapture();
    submit('/proposal', { proposal_id: controls.proposalId, decision: action.decision,
      base_revision: controls.revision, request_id: randomUUID(), source: 'text' }, ++inputSequence);
  } else if (action.kind === 'startCapture') startCapture();
  else if (action.kind === 'finishCapture') finishCapture();
  else command(action.text);
}

function poll() {
  if (!active || polling) return;
  polling = true;
  const epoch = generation;
  send('/state', undefined, (error, data, status) => {
    if (epoch !== generation || !active) return;
    polling = false;
    connected = !error && status === 200 && data && data.schema_version === 1 && Number.isSafeInteger(data.revision);
    if (connected) accept(data);
    connectionStatus = connected ? '' : error ? error.message : '服务暂不可用';
  });
}

function submit(route, body, sequence) {
  const epoch = generation;
  processingSequence = sequence;
  localStatus = route === '/audio' ? '本地语音识别中…' : '正在理解安排 · 请稍候…';
  send(route, body, (error, data, code) => {
    if (!active || epoch !== generation || sequence !== inputSequence) return;
    processingSequence = null;
    if (error) { localStatus = error.message + ' · 请重新提交'; return; }
    if (typeof data.transcript === 'string' && data.transcript.trim()) lastTranscript = data.transcript;
    if (code !== 200) {
      localStatus = code === 409 ? '状态已更新 · 请重新说或输入' : wrap(data.error || data.message || '处理失败', 54, 1);
      poll(); return;
    }
    if (!accept(data)) { localStatus = '已忽略过期结果'; return; }
    connected = true; localStatus = ''; poll();
  }, 90000);
}

function cancelCapture(message = '录音已取消') {
  if (!capture) return;
  capture.discard = true; capture.chunks = [];
  capture.session.cancel(); localStatus = message;
}

function command(text) {
  const value = text.trim();
  if (!value) return;
  if (value === '/录音') { startCapture(); return; }
  if (value === '/停止录音') { finishCapture(); return; }
  if (value === '/取消录音') { cancelCapture(); return; }
  if (!connected || !state) { localStatus = '等待连接后再输入'; return; }
  cancelCapture('文字已接管 · 录音取消');
  lastTranscript = '';
  const sequence = ++inputSequence;
  submit('/command', { text: value, proposal_id: state.proposal && state.proposal.id || null, source: 'text', base_revision: state.revision, request_id: randomUUID() }, sequence);
}

function startCapture() {
  if (capture) { localStatus = '请等待上一段录音结束'; return; }
  if (!state || !connected) { localStatus = '等待连接后再录音'; return; }
  try {
    const availability = input.getVoiceInputAvailability('audio');
    if (!availability.canRequest) { localStatus = '麦克风不可用 · ' + availability.reason; return; }
    const session = input.requestVoiceInput({ mode: 'audio' });
    lastTranscript = '';
    capture = {
      session, revision: state.revision, proposalId: state.proposal && state.proposal.id || null, requestId: randomUUID(), sequence: ++inputSequence,
      chunks: [], samples: 0, nextSequence: 0, started: 0, discard: false, finishing: false,
    };
    localStatus = '请在 Client 中允许麦克风';
  } catch (error) { localStatus = '录音不可用 · ' + (error.code || error.message); }
}

function finishCapture() {
  if (!capture || capture.finishing || capture.discard) return;
  capture.finishing = true; capture.session.finish(); localStatus = '录音收尾中…';
}

function drainCapture() {
  if (!capture) return;
  // Keep draining cancellation through authoritative end even while backgrounded.
  const recording = capture;
  let event;
  while ((event = recording.session.takeEvent()) !== null) {
    if (event.type === 'state' && !recording.discard) {
      if (event.state === 'recording') {
        recording.started = Date.now(); localStatus = '正在录音 · 再次确认结束 / 返回取消';
      }
    } else if (event.type === 'audio' && !recording.discard) {
      if (event.sampleRate !== 16000 || event.channels !== 1 || event.format !== 's16le' ||
          event.sequence !== recording.nextSequence || event.sampleOffset !== recording.samples ||
          event.data.byteLength !== event.sampleCount * 2 || event.sampleCount <= 0 ||
          recording.samples + event.sampleCount > 480000) {
        cancelCapture('音频不连续或超过 30 秒 · 请重新录音'); continue;
      }
      recording.chunks.push(Buffer.from(event.data));
      recording.samples += event.sampleCount; recording.nextSequence++;
      if (recording.samples === 480000) finishCapture();
    } else if (event.type === 'end') {
      capture = null;
      if (!recording.discard && active && event.status === 'completed' && recording.samples > 0) {
        submit('/audio', {
          pcm_base64: Buffer.concat(recording.chunks).toString('base64'), sample_rate: 16000,
          base_revision: recording.revision, proposal_id: recording.proposalId, request_id: recording.requestId,
        }, recording.sequence);
      } else if (!recording.discard) {
        localStatus = event.status === 'completed' ? '未收到声音 · 请重试' : '录音结束 · ' + event.reason;
      }
      recording.chunks = [];
      if (!active && tickTimer) { clearInterval(tickTimer); tickTimer = null; }
      return;
    }
  }
  if (!recording.discard && recording.started && Date.now() - recording.started >= 29500) finishCapture();
}

function label(x, y, width, height, fontSize, green) {
  const node = ui.Text.create(); node.setParent(view.board); node.setIgnoreLayout(true);
  node.setPosition([x, y, 0]); node.setSize([width, height, 0]);
  const style = node.getLocalStyle();
  style.setTextColor(ui.Color.fromRGB8(0, green, 0));
  style.setTextFont(ui.Font.getCachedFont('', fontSize, 0, 0));
  style.setTextAlign(ui.TextAlign.TOP_LEFT);
  return node;
}

function rule(x, y, width, green = 100) {
  // A one-pixel Board causes program-projection failure in this native SDK.
  // Font strokes preserve the thin visual separator on the supported Text path.
  const node = label(x, y - 6, width, 14, 12, green);
  node.setText('─'.repeat(Math.floor(width / 12)));
  return node;
}

function position(node, x, y, width, height, text) {
  node.setPosition([x, y, 0]); node.setSize([width, height, 0]); node.setText(text);
}

function currentSceneStatus() {
  const nav = kitchen.status();
  if (!showingTutorial) return nav;
  const main = tutorial.status(), top = dock.status();
  return {ready:nav.ready && main.ready && top.ready,error:main.error || nav.error || top.error,
    version:`${nav.version}:${main.version}:${top.version}`,assets:[...main.assets,...nav.assets,...top.assets]};
}

function render() {
  if (!active || !view.root || pendingFence) return;
  const now = Date.now(), m = model(state || {}, now / 1000), focus = m.focus;
  const detailed = m.recall || m.proposal || m.clarification;
  const controls = controlContext();
  const visual = sceneModel(state || {}, now, connected);
  if(visual.tutorial !== showingTutorial) kitchen.reset();
  showingTutorial = visual.tutorial;
  if (showingTutorial) {
    dock.draw(state || {},now,{connected,capture:capture && {started:capture.started,finishing:capture.finishing,discard:capture.discard},processing:processingSequence!==null});
    tutorial.draw(visual,now,{x:28,y:93,width:420,height:182});
    kitchen.draw({...visual,phase:visual.navigationPhase,mini:true,focus},now,{x:464,y:100,width:146,height:63});
  } else {
    dock.hide();
    tutorial.hide();
    kitchen.draw(visual,now,detailed
      ? { x: 110, y: 84, width: 420, height: 182 }
      : { x: 20, y: 80, width: 600, height: 260 });
  }
  const sceneStatus = currentSceneStatus();
  const asr = state && state.capabilities && state.capabilities.asr;
  const importantStatus=Boolean(sceneStatus.error || localStatus || !connected || state.status==='error' || state.status==='processing');
  const status = sceneStatus.error || localStatus || (!connected ? connectionStatus || '等待本地服务' :
    state.status === 'error' ? state.message : state.status==='processing' ? '处理中' : m.question ? '' : state.status === 'confirm' ? state.message :
      !sceneStatus.ready ? '厨房画面加载中…' :
      visual.tutorial && state.status!=='processing' && !m.question && !m.proposal && state.current_step && m.speechHint
        ? asr?.available ? '等待你完成 · 可说：'+m.speechHint : '等待你确认完成 · 语音未就绪，文字可用'
        : ({ idle: '待开始', processing: '处理中', done: '已更新' }[state.status] || '准备就绪') +
      (asr && !asr.available ? ' · 本地语音未就绪，文字可用' : ' · 本地语音'));
  const display = JSON.stringify([m, {...visual,motionFrame:0}, sceneStatus.version, status, lastTranscript, selected, controls, identity(), showingTutorial?0:Math.floor(now / 1200) % 2]);
  if (rendered === display) return;
  const pulse = Math.floor(now / 1200) % 2 ? '·' : '•';
  view.brand.setText(showingTutorial ? '' : focus ? `${pulse} 专注做饭` : `${pulse} 灶边`);
  view.condition.setText(showingTutorial || focus ? '' : m.header);
  position(view.dishes,28,showingTutorial?58:42,584,28,wrap(showingTutorial ? `${m.dishes} · ${visual.servings}人 · ${visual.progress.completed}/${visual.progress.total}已确认` : lastTranscript ? '听到：' + lastTranscript : m.recipe ? '当前做饭：' + m.dishes : m.dishes,48,1));
  const progress = visual.progress.total ? `${visual.progress.completed} / ${visual.progress.total} 已确认` : '告诉我今晚吃什么';
  const burner = visual.activeBurner ? ` · 灶位 ${visual.activeBurner}` : '';
  position(view.eyebrow, showingTutorial?464:28, showingTutorial?166:72, showingTutorial?146:584, showingTutorial?35:21, showingTutorial ? '' : m.proposal ? '建议调整 · 确认后才改变厨房' : m.clarification ? '需要你补充 · 当前任务未改变' : m.recipe ? `仅查看菜谱 · 共 ${m.recipeSteps} 步 · 进度未变` : m.recall ? '最近确认记录 · 场景保持当前进度' :
    '步骤示意 · ' + progress + burner);
  const review=showingTutorial && (m.proposal || m.recall),prep=showingTutorial && visual.phase==='prep' && !review;
  const actionSize=showingTutorial && !review ? focus?30:28 : review?21:24;
  view.action.getLocalStyle().setTextFont(ui.Font.getCachedFont(showingTutorial && !review?'Bold':'',showingTutorial?actionSize:detailed?21:focus?23:21,showingTutorial && !review?1:0,0));
  position(view.action,28,review?274:prep?348:showingTutorial?316:detailed?274:337,584,review?100:showingTutorial?36:detailed?100:51,
    wrap(review?m.action:showingTutorial?m.tutorialAction:m.action,review?52:showingTutorial?40:52,review?4:showingTutorial?1:detailed?4:2));
  view.ingredients.getLocalStyle().setTextFont(ui.Font.getCachedFont(prep?'Medium':'',prep?24:21,0,0));
  position(view.ingredients,28,prep?275:285,584,prep?70:27,showingTutorial && !review ? prep?m.prepLines.filter(Boolean).join('\n'):m.plannedIngredients?wrap('计划用量 · '+m.plannedIngredients,54,1):'':'');
  const inventory = visual.pepperInventory && pepperInventory(visual.pepperInventory.quantity,visual.phase,Boolean(tutorialMetadata.props?.halfPepper));
  position(view.inventory,prep?464:28,prep?175:264,prep?146:420,20,showingTutorial && !review && tutorialMetadata.quantityQueue?.[visual.phase] && inventory ? prep?inventory.extraQuantity?`另${inventory.extraQuantity}个未画出`:'':wrap(inventory.label,60,1) : '');
  view.question.getLocalStyle().setTextFont(ui.Font.getCachedFont('',16,0,0));
  position(view.question,28,prep?388:367,584,48,showingTutorial && m.question && !importantStatus ? m.tutorialQuestion : '');
  position(view.next,28,375,584,21,review && !m.question ? wrap(m.recall?'仅回忆已确认记录 · 当前做饭未改变':proposalReviewBlocked()?'请在控制台查看完整调整 · 此处仅可取消':'建议待确认 · 确认后才改变当前做饭',74,1):'');
  position(view.confirmed,showingTutorial && m.question?464:28,showingTutorial && m.question?286:393,
    showingTutorial && m.question?146:584,showingTutorial && m.question?70:20,
    showingTutorial && m.confirmedIngredients ? wrap('已确认加入'+(m.question?'\n':' · ')+m.confirmedIngredients.replace(/、/g,m.question?'\n':'、'),showingTutorial && m.question?20:78,showingTutorial && m.question?4:1) : '');
  position(view.separator,28,showingTutorial?410:381,584,14,showingTutorial?'':'─'.repeat(48));
  for (let i = 0; i < 2; i++) {
    const x = showingTutorial ? 464 : 28 + i * 310;
    view.timerValues[i].getLocalStyle().setTextFont(ui.Font.getCachedFont('',showingTutorial?18:22,0,0));
    position(view.timerLabels[i], x, showingTutorial?204+i*39:393, showingTutorial?146:260, 18,m.timers[i].active?wrap(m.timers[i].label,showingTutorial?20:34,1):'');
    position(view.timerValues[i], x, showingTutorial?221+i*39:411, showingTutorial?146:260, 25,m.timers[i].active?m.timers[i].value:'');
  }
  position(view.status,28,showingTutorial?418:439,584,20,wrap(status,60,1));
  view.controls.setPosition([28,showingTutorial?450:462,0]);
  view.controls.setText(`${selected === 0 ? '›' : ' '} ${controls.actions[0].label}    ${selected === 1 ? '›' : ' '} ${controls.actions[1].label}    Client ←/→选择 · 确认执行`);
  rendered = display;
  try {
    pendingFence = { fence: view.root.requestPresentation(), controls, key: identity(), revision: state && state.revision,
      startedAt:now,
      requestId: state && state.last_command && state.last_command.request_id || null,
      sceneReady: sceneStatus.ready, sceneVersion: sceneStatus.version,
      scene: { dish: visual.dishKey, phase: visual.phase, motion: visual.motion, animated: visual.animated,
        preview: visual.preview, assets: sceneStatus.assets } };
  } catch (_) { rendered = ''; localStatus = '显示暂不可用'; }
}

function drainFence() {
  if (!pendingFence) return;
  const pending = pendingFence, result = pending.fence.getState();
  if(result===ui.PresentationState.Pending) {if(Date.now()-pending.startedAt>=5000) {pendingFence=null;rendered='';localStatus='显示准备超时 · 请检查连接';}return;}
  pendingFence = null;
  if (result !== ui.PresentationState.Presented) { rendered = ''; return; }
  if (pending.controls.epoch === controlEpoch) presentedControls = pending.controls;
  if (!pending.sceneReady || pending.sceneVersion !== currentSceneStatus().version) { rendered = ''; return; }
  readyPresentedAt = Date.now();
  readyRevision = pending.revision === null ? 0 : pending.revision;
  if (pending.requestId && pending.key && !acknowledged.has(pending.key) && !receipts.has(pending.key)) {
    receipts.set(pending.key, { revision: pending.revision, request_id: pending.requestId, presented_at: Date.now() / 1000,
      scene: pending.scene, retryAt: 0, sending: false });
    // Bound retained receipts during a long service outage.
    if (receipts.size > 64) receipts.delete(receipts.keys().next().value);
  }
}

function flushReceipts() {
  if (!active) return;
  if (readyPresentedAt > readySentAt && !readySending && Date.now() >= readyRetryAt &&
      (!readySentAt || Date.now() - readySentAt >= 2000)) {
    readySending = true;
    const presentedAt = readyPresentedAt;
    send('/ready', { app_id: 'iris.personal.cookingcopilot', revision: readyRevision,
      session_id: sessionId, presented_at: presentedAt / 1000 }, (error, data, code) => {
      readySending = false;
      if (!error && code === 200) readySentAt = presentedAt;
      else readyRetryAt = Date.now() + 2000;
    });
  }
  for (const [key, receipt] of receipts) {
    if (receipt.sending || receipt.retryAt > Date.now()) continue;
    receipt.sending = true;
    const { revision, request_id, presented_at, scene } = receipt;
    send('/displayed', { revision, request_id, presented_at, scene }, (error, data, code) => {
      receipt.sending = false;
      if (!error && code === 200) {
        receipts.delete(key); acknowledged.add(key);
        if (acknowledged.size > 128) acknowledged.delete(acknowledged.values().next().value);
        console.log('COOKING_PRESENTED ' + JSON.stringify({ revision, request_id, presented_at, scene }));
      } else if (code === 409 || code === 400) receipts.delete(key);
      else receipt.retryAt = Date.now() + 2000;
    });
    break;
  }
}

function tick() {
  drainCapture();
  if (!active) return;
  // Only pose the last installed widgets. Accepted destinations own immutable
  // updates; state, resources and controls continue through the Presented fence.
  if(!pendingFence || pendingFence.fence.isAccepted()) {kitchen?.advanceMotion(Date.now());tutorial?.advanceMotion(Date.now());}
  else {kitchen?.holdMotion(Date.now());tutorial?.holdMotion(Date.now());}
  drainFence();
  let text, action;
  for (let i = 0; i < 16 && (text = input.takeTextInput()); i++) command(text.text);
  for (let i = 0; i < 16 && (action = input.takeNavigationAction()); i++) {
    if (action === 'left' || action === 'up') selected = 0;
    else if (action === 'right' || action === 'down') selected = 1;
    else if (action === 'back') cancelCapture();
    else if (action === 'activate') activateControl();
  }
  render(); flushReceipts();
}

function resume() {
  if (active || destroyed || !view.root) return;
  active = true; generation++; polling = false; connected = false; rendered = '';
  input.requestWindowFocus(view.window);
  if (!tickTimer) tickTimer = setInterval(tick, 40);
  poll(); pollTimer = setInterval(poll, 450);
}

function pause() {
  active = false; generation++; inputSequence++; polling = false;
  presentedControls = null; pendingFence = null; controlEpoch++; rendered = '';
  processingSequence = null;
  kitchen?.pause();tutorial?.pause();
  clearInterval(pollTimer); pollTimer = null;
  cancelCapture('录音已取消 · 应用离开前台');
  for (const req of requests) req.destroy();
  for (const receipt of receipts.values()) receipt.sending = false;
  if (!capture) { clearInterval(tickTimer); tickTimer = null; }
}

function start() {
  if (view.window || destroyed) return;
  const property = os.WindowProperty.create(); property.setTitle('灶边'); property.setSize([0.64, 0.48, 0.01]);
  view.window = os.Window.create(property); view.root = ui.FusionRoot.acquireFusionRootFromWindow(view.window);
  view.board = ui.Board.create(); view.board.setParent(view.root.getRootWidget()); view.board.setIgnoreLayout(true);
  view.board.setSize([640, 480, 0]); view.board.getLocalStyle().setBackgroundColor(ui.Color.fromRGB8(0, 0, 0));
  kitchen = createKitchenScene(ui, view.board, path.join(__dirname, 'assets/kitchen'));
  tutorialMetadata=require(path.join(__dirname,'assets/tutorial/manifest.json'));
  tutorial = createTutorialScene(ui,view.board,path.join(__dirname,'assets/tutorial'),tutorialMetadata);
  dock = createTaskDock(ui,view.board,path.join(__dirname,'assets/dock'));
  view.brand = label(28, 10, 195, 27, 21, 215); view.condition = label(240, 14, 372, 23, 17, 170);
  view.dishes = label(28, 42, 584, 28, 22, 245);
  view.eyebrow = label(28, 72, 584, 21, 15, 150); view.action = label(28, 337, 584, 51, 21, 255);
  view.separator = rule(28, 387, 584, 80);
  view.ingredients=label(28,285,584,27,21,245); view.question=label(28,367,584,46,17,220);
  view.inventory=label(28,264,420,20,14,220);
  view.next=label(28,370,584,21,15,170); view.confirmed=label(28,393,584,20,14,160);
  view.timerLabels = [label(28, 393, 260, 18, 13, 150), label(338, 393, 260, 18, 13, 150)];
  view.timerValues = [label(28, 411, 260, 25, 22, 230), label(338, 411, 260, 25, 22, 230)];
  view.status = label(28, 439, 584, 20, 14, 175);
  view.controls = label(28, 462, 584, 17, 13, 130);
  console.log('COOKING_HUD_READY'); resume();
}

os.App.createApp(event => {
  if (event === os.AppLifecycle.ON_CREATE) start();
  else if (event === os.AppLifecycle.ON_FOREGROUND || event === os.AppLifecycle.ON_REOPEN) resume();
  else if (event === os.AppLifecycle.ON_BACKGROUND) pause();
  else if (event === os.AppLifecycle.ON_DESTROY) {
    pause(); destroyed = true; pendingFence = null; receipts.clear();
    if (view.board) view.board.dispose(true);
    if (view.window) view.window.close();
    for (const key of Object.keys(view)) delete view[key];
  }
});
