import {createLatestRenderer} from './ui-scheduler.js';
import { initRealtimeSettings } from './realtime-ui.js';
import { initVersionWatch } from './version-watch.js';
import { initVisualInput } from './visual-input.js';
import { initMemoryConfirmations } from './memory-confirm-ui.js';
import { renderMemorySources } from './memory-source-ui.js';
import { initMemoryLibrary } from './memory-ui.js';
import { initPipecatCall } from './pipecat-call.js';
import { renderSafety, updateSafetyNotification, initSafetyDemo, showSafetyModal } from './safety-ui.js';
import { renderMusic, stopMusic } from './music-player.js';
import { initSpace } from './space.js';
import { initSettings } from './settings-ui.js';
import { initVoiceInput } from './voice-input.js';
const $ = (id) => document.getElementById(id);
let conversation = localStorage.getItem('companion-conversation') || crypto.randomUUID();
localStorage.setItem('companion-conversation', conversation);
let controller = null;
let connected = false;
let voiceActive = false;
let voiceInput;
import {emotionCaption} from './emotion-tags.js';
let visualInput;
let voiceCall;
let callActive = false;
let companionName = '小伴';
let mode = ['listen', 'quiet', 'solve'].includes(localStorage.getItem('companion-mode')) ? localStorage.getItem('companion-mode') : 'listen';
const labels = { idle: '安静地陪着你', listening: '嗯，我在听', thinking: '认真想想怎么回应你…', happy: '这个开心，也分我一点', sleepy: '不着急，慢慢来', gentle: '我在这里', curious: '这件事，我想听听', concerned: '认真接住你的感受' };
function setMode(value) {
  mode = value; localStorage.setItem('companion-mode', value);
  document.querySelectorAll('[data-mode]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === value)));
  const notes = { listen: '不用想好说什么，再来找我。', quiet: '可以不说话，把这一小会儿留给自己。', solve: '我们只看眼前的一小步。' };
  $('presence-note').textContent = notes[value];
}
function expression(value) {
  $('pet').dataset.expression = value; $('pet-state').textContent = labels[value] || labels.idle;
  document.querySelectorAll('[data-eye]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.eye === value)));
}
function notice(text, error = false) { $('notice').textContent = text; $('notice').classList.toggle('error', error); }
async function api(path, method = 'GET', input) {
  const r = await fetch(path, { method, headers: { 'Content-Type': 'application/json' }, ...(input ? { body: JSON.stringify(input) } : {}) });
  const d = await r.json(); if (!r.ok) throw new Error(d.error || '请求失败'); return d;
}
function bubble(role, text) {
  const el = document.createElement('div'); el.className = 'message ' + role;
  const who = document.createElement('div'); who.className = 'who'; who.textContent = role === 'user' ? '你' : companionName;
  const content = document.createElement('div'); content.className = 'bubble'; content.textContent = text;
  el.append(who, content); if (role === 'assistant' && text) renderReply(content, text);
  $('messages').append(el); scroll(); return { el, content };
}
function renderReply(content, text) {
  if (!content.classList.contains('bubble-stack')) content.replaceChildren();
  content.className = 'bubble-stack';
  const paragraphs = text.trim().split(/\n\s*\n/).filter(Boolean);
  while (content.children.length > paragraphs.length) content.lastElementChild.remove();
  paragraphs.forEach((p, i) => {
    let node = content.children[i];
    if (!node) { node = document.createElement('div'); node.className = 'bubble'; content.append(node); }
    if(node.textContent!==p)node.textContent = p;
  });
}
let scrollFrame=null;
function scroll() { if(scrollFrame!==null)return;scrollFrame=requestAnimationFrame(()=>{scrollFrame=null;const node=$('messages');node.scrollTop=node.scrollHeight;}); }
function busy(value) {
  $('send').disabled = value || voiceActive || callActive || !connected; $('stop').hidden = !value; $('clear').disabled = value || voiceActive || callActive;
  $('pet').dataset.speaking = String(value);
  document.querySelectorAll('[data-prompt], #touch, #sit, [data-mode]').forEach(b => b.disabled = value || voiceActive || callActive || !connected);
  voiceInput?.setDisabled(value || callActive);
  visualInput?.setDisabled(value || callActive || voiceActive);
  voiceCall?.setBusy(value);
  $('activity').disabled = value || voiceActive || callActive; $('agent-role').disabled = value || callActive;
  $('message').readOnly = voiceActive || callActive;
}
function showMemorySources(el, sources) { renderMemorySources(el, sources, { api, draft: text => { $('message').value = text; if (!callActive) $('message').focus(); }, notify: notice }); }
function welcome() { bubble('assistant', '你来啦。\n\n想说说今天，还是先一起待一会儿？'); }
async function loadMemories() {
  const items = await api('/api/memories'); $('memories').replaceChildren();
  if (!items.length) { const p = document.createElement('p'); p.className = 'empty'; p.textContent = '还没有保存的记忆。\n从一个称呼、一个小偏好开始。'; $('memories').append(p); }
  for (const item of items) {
    const row = document.createElement('div'); row.className = 'memory-item';
    const p = document.createElement('p'); p.textContent = item.content;
    const b = document.createElement('button'); b.textContent = '×'; b.setAttribute('aria-label', '删除记忆：' + item.content);
    b.onclick = async () => { b.disabled = true; try { await api('/api/memories/' + item.id, 'DELETE'); await loadMemories(); notice('这条个人记忆已删除。原始对话仍需单独清空。'); } catch(e) { notice(e.message, true); b.disabled = false; } };
    row.append(p, b); $('memories').append(row);
  }
}
async function send(message, event, options = {}) {
  const images = options.fromCall ? [] : (visualInput?.images() || []);
  if (!message.trim() && images.length) message = '陪我看看这张图片或这些视频关键帧。';
  if (controller || voiceActive || (callActive && !options.fromCall) || !message.trim() || !connected) return;
  const acousticEmotion = document.getElementById('use-voice-emotion')?.checked ? (options.fromCall ? options.acousticEmotion : voiceInput?.takeEmotion(message)) : null;
  controller = new AbortController(); busy(true);if(!options.fromCall)expression('thinking'); if (!options.fromCall) $('message').value = '';
  const user = bubble('user', message); const reply = bubble('assistant', '');
  if(acousticEmotion){const tag=document.createElement('small');tag.className='emotion-tag';tag.textContent=emotionCaption(acousticEmotion);user.el.append(tag);}
  reply.content.classList.add('typing'); reply.content.setAttribute('aria-label', '小伴正在组织回复');
  let answer = ''; let done = false; let empathyCount = 0;
  const replyView=createLatestRenderer(text=>{reply.content.removeAttribute('aria-label');renderReply(reply.content,text);scroll();});
  notice('小伴正在回应…');
  try {
    const r = await fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: controller.signal, body: JSON.stringify({ conversation, message, acousticEmotion, mode, event, agent: $('agent-role').value, ...(images.length ? {images} : {}), ...(options.fromCall ? { channel: 'voice-call', callPlayback: options.playback } : {}), activity: options.fromCall ? 'companion' : $('activity').value }) });
    if (!r.ok) { const data = await r.json(); throw new Error(data.error); }
    if (images.length) visualInput?.clear();
    const reader = r.body.getReader(); const decoder = new TextDecoder(); let buffer = '';
    while (true) {
      const part = await reader.read(); if (part.done) break;
      buffer += decoder.decode(part.value, { stream: true }).replace(/\r\n/g, '\n');
      let end;
      while ((end = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, end); buffer = buffer.slice(end + 2);
        const event = block.split('\n').find(l => l.startsWith('event:'))?.slice(6).trim();
        const line = block.split('\n').find(l => l.startsWith('data:')); if (!line) continue;
        const data = JSON.parse(line.slice(5));
        if (event === 'agent') $('agent-flow').textContent = data.flow ? `第 ${data.flow.step + 1} / ${data.flow.total} 步 · ${data.flow.label} · 可说“返回”或“重新开始”` : '';
        if (event === 'error') throw new Error(data.error);
        if (event === 'expression') {if(options.fromCall)options.onExpression?.(data.expression);else expression(data.expression);}
        if (event === 'empathy') empathyCount = data.count;
        if (event === 'safety') { if (data.stage !== 'none' && data.temporal !== 'past') stopMusic(); renderSafety(reply.el, data, { draft: text => { $('message').value = text; $('message').focus(); } }); if (data.immediate === true) showSafetyModal(); scroll(); }
        if (event === 'safety-notification') updateSafetyNotification(reply.el, data);
        if (event === 'music') { if (data.action === 'stop') stopMusic(); else renderMusic(reply.el, data.tracks, () => expression('sleepy')); scroll(); }
        if (event === 'delta') { options.onDelta?.(data.text); answer += data.text; replyView.push(answer); if (/有没有伤害自己的打算|已经做了让自己受伤|付诸行动/.test(answer)) showSafetyModal(); }
        if (event === 'done') {
          replyView.flush();done = true;if(options.fromCall)options.onExpression?.(data.expression);else expression(data.expression);
          showMemorySources(reply.el, data.memorySources); scroll();
          notice(data.memorySaved ? '这件小事记下了，你随时可以在右侧删除。' : data.truncated ? '本轮达到回复长度上限，可继续追问。' : mode === 'quiet' ? '安静陪伴中 · 随时可以继续说话' : '小伴 · AI 伙伴 · 对话保存在本机');
          if (empathyCount) $('notice').textContent += ' · 参考 ' + empathyCount + ' 组共情示例';
          if (data.memorySaved) await loadMemories();
        }
      }
    }
    if (!done) throw new Error('连接中断；已发送原话保留在记忆库，请重试');
  } catch(e) {
    replyView.flush();const error = e.name === 'AbortError' ? '已停止；已发送原话保留在记忆库。' : e.message;
    if (!answer) renderReply(reply.content, error);
    reply.el.classList.add('failed'); user.el.classList.add('failed'); notice(error, true);if(!options.fromCall)expression('idle');
  } finally { replyView.flush();controller = null; busy(false); if (!options.fromCall) $('message').focus(); }
  return { ok: done, text: done ? answer : '' };
}
$('chat-form').onsubmit = e => { e.preventDefault(); send($('message').value); };
$('message').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send($('message').value); } };
$('stop').onclick = () => controller?.abort();
document.querySelectorAll('[data-eye]').forEach(b => b.onclick = () => expression(b.dataset.eye));
document.querySelectorAll('[data-mode]').forEach(b => b.onclick = () => { setMode(b.dataset.mode); expression(mode === 'quiet' ? 'sleepy' : 'listening'); });
document.querySelectorAll('[data-prompt]').forEach(b => b.onclick = () => { setMode(b.dataset.forMode); send(b.dataset.prompt); });
$('touch').onclick = () => { expression('happy'); send('（轻轻摸摸小伴）', 'touch'); };
$('sit').onclick = () => { setMode('quiet'); send('陪我安静坐一会儿，不用问我问题。'); };
$('message').addEventListener('input', () => { if (!controller) expression($('message').value.trim() ? 'listening' : 'idle'); });
$('clear').onclick = async () => {
  if (!confirm('清空当前对话及其记忆库原话、标签？手动个人记忆会保留。')) return;
  try { await api('/api/history', 'DELETE', { conversation }); stopMusic(); $('messages').replaceChildren(); welcome(); notice('当前对话已清空'); } catch(e) { notice(e.message, true); }
};
$('memory-form').onsubmit = async e => {
  e.preventDefault(); const b = e.currentTarget.querySelector('button'); b.disabled = true;
  try { await api('/api/memories', 'POST', { content: $('memory').value }); $('memory').value = ''; await loadMemories(); notice('记忆已保存，将用于之后的回复'); } catch(e) { notice(e.message, true); } finally { b.disabled = false; }
};
async function init() {
  setMode(mode);
  busy(false);
  try {
    const status = await api('/api/status'); connected = true;
    initVersionWatch({api,initial:status.uiVersion,isBusy:()=>!!controller||callActive||voiceActive});
    $('connection').textContent = status.configured ? 'API 凭据已配置' : '本地安全提示可用';
    $('connection').parentElement.classList.toggle('ready', connected);
    $('model-label').textContent = status.model + ' · 服务端接入';
    const messages = await api('/api/history', 'POST', { conversation });
    if (messages.length) messages.forEach(m => { const item = bubble(m.role, m.content); showMemorySources(item.el, m.memorySources); if (m.music) renderMusic(item.el, m.music, () => expression('sleepy')); if (m.safety) renderSafety(item.el, m.safety, { draft: text => { $('message').value = text; $('message').focus(); } }); }); else welcome();
    try { const saved=JSON.parse(sessionStorage.getItem('companion-update-draft')||'null'); if(saved){ $('message').value=saved.message||''; $('memory').value=saved.memory||''; if([...$('activity').options].some(o=>o.value===saved.activity)) $('activity').value=saved.activity; sessionStorage.removeItem('companion-update-draft'); } } catch {}
    await loadMemories(); if (!status.configured) notice('尚未配置大模型 API；明确风险的本地提示仍可用。');
  } catch(e) { notice(e.message, true); } finally { busy(false); }
}
init();
const space = initSpace({ api, onDiscuss: (activity, message) => { $('activity').value = activity; setMode('listen'); send(message); } });
initSettings({ api, onChange: async settings => {
  companionName = settings.companion.name;
  document.querySelector('.brand').firstChild.textContent = companionName;
  document.querySelector('.chat-heading h2').textContent = '和' + companionName + '聊聊';
  document.querySelectorAll('.message.assistant .who').forEach(who => who.textContent = companionName);
  const cards = { diary: $('diary-form'), emotionAnalysis: $('emotion-stats'), daily: $('goal-form'), exploration: $('profile-form') };
  for (const [feature, node] of Object.entries(cards)) node.closest('.space-card').hidden = !settings.modules[feature];
  await space.refresh();
} });
voiceInput = initVoiceInput({ onState: state => {
  const changed = voiceActive !== ['permission', 'recording', 'transcribing'].includes(state);
  if (['permission', 'recording'].includes(state)) stopMusic();
  voiceActive = ['permission', 'recording', 'transcribing'].includes(state);
  // Do not recursively call busy(): it also updates voice controls.
  $('send').disabled = !!controller || voiceActive || callActive || !connected;
  $('clear').disabled = !!controller || voiceActive || callActive;
  document.querySelectorAll('[data-prompt], #touch, #sit, [data-mode]').forEach(b => b.disabled = !!controller || voiceActive || callActive || !connected);
  voiceCall?.setDisabled(voiceActive);
  $('message').readOnly = voiceActive || callActive;
  $('activity').disabled = !!controller || voiceActive || callActive;
  if (!controller && (changed || state === 'recording')) expression(voiceActive ? 'listening' : 'idle');
} });

initSafetyDemo({ api });

voiceCall = initPipecatCall({
  onTurn: (text, callbacks = {}) => send(text, undefined, { fromCall: true, ...callbacks }),
  onStop: () => controller?.abort(),
  beforeStart: () => { voiceInput?.cancel(); stopMusic(); },
  onActive: active => { callActive = active; busy(!!controller); },
  onExpression: expression
});

initMemoryLibrary({ api });

initMemoryConfirmations({ api, conversation });

visualInput = initVisualInput({ notify: notice });

initRealtimeSettings({api});

const useVoiceEmotion = document.getElementById('use-voice-emotion');
useVoiceEmotion.checked = localStorage.getItem('companion-use-voice-emotion') !== 'off';
useVoiceEmotion.addEventListener('change',()=>localStorage.setItem('companion-use-voice-emotion',useVoiceEmotion.checked?'on':'off'));
