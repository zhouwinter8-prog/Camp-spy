import {createEmotionalContinuity} from './emotional-continuity.mjs';
import {createWevisoneStore} from './wevisone.mjs';
import {youthPrompt,youthSafeOutput} from './youth-protection.mjs';
import {createChatQuota,positiveLimit,QUOTA_MESSAGE} from './chat-limits.mjs';
import { createChatTTS } from './chattts.mjs';
import http from 'node:http';
import { readFileSync, mkdirSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { randomUUID, createHash } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { chat } from './llm.mjs';
import { createMemoryAgent } from './memory-agent.mjs';
import { validateImages } from './vision.mjs';
import { createAgentHub, ExpertBus } from './agent-hub.mjs';
import { createRealtimeConfig } from './realtime-config.mjs';
import { attachPipecat } from './pipecat-live.mjs';
import { createVectorStore } from './vector-store.mjs';
import { MemoryCitationDecoder, matchingMemorySources } from './memory-citations.mjs';
import { buildPersona, ExpressionDecoder, modes, explicitMemory } from './companion.mjs';
import { createSoulStore, activities } from './soul.mjs';
import { createSettingsStore, activityEnabled } from './settings.mjs';
import { createEmpathyLibrary } from './empathy.mjs';
import { warmStylePrompt } from './warm-style.mjs';
import { assessSafety, localSafety, safetyReply, publicSafety, safetyVersion } from './safety.mjs';
import { dialogueContext } from './continuity.mjs';
import {planResponse,responseStrategyPrompt,strategyMemory,responseStrategyVersion} from './response-strategy.mjs';
import {supportReference} from './emotional-support.mjs';
import { tracks, recommendMusic, musicPrompt, audioFor } from './music.mjs';
import { validateAudioType } from './voice.mjs';
import {createEmotionVoiceService} from './voice-emotion.mjs';
import { normalizeApiPath, appCapabilities, isAllowedNativeOrigin } from './mobile-api.mjs';
import { createCrisisNotifier } from './crisis-alert.mjs';

const root = fileURLToPath(new URL('.', import.meta.url));
const uiVersion = () => createHash('sha256').update(readdirSync(root+'public',{withFileTypes:true}).filter(entry=>entry.isFile()).map(entry=>entry.name).sort().map(name=>readFileSync(root+'public/'+name)).map(bytes=>bytes.toString('base64')).join('|')).digest('hex').slice(0,12);
mkdirSync(root + 'data', { recursive: true });
const dataRoot = process.env.COMPANION_DATA_DIR || root + 'data';
mkdirSync(dataRoot, { recursive: true });
const db = new DatabaseSync(dataRoot + '/companion.sqlite');
const chatQuota=createChatQuota(db,{daily:positiveLimit(process.env.CHAT_DAILY_ROUNDS,30)});
db.exec('PRAGMA busy_timeout=5000');
db.exec(`PRAGMA journal_mode=WAL;
  CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, conversation TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS memories(id TEXT PRIMARY KEY, content TEXT NOT NULL, created_at TEXT NOT NULL);`);
db.exec('CREATE TABLE IF NOT EXISTS music_messages(message_id INTEGER PRIMARY KEY, tracks TEXT NOT NULL)');
db.exec('CREATE TABLE IF NOT EXISTS safety_messages(message_id INTEGER PRIMARY KEY, assessment TEXT NOT NULL)');
const config = {
  baseUrl: process.env.LLM_BASE_URL || 'https://api.deepseek.com',
  apiKey: process.env.LLM_API_KEY || process.env.DEEPSEEK_API_KEY || '',
  model: process.env.LLM_MODEL || 'deepseek-flash'
};
const crisisNotifier = createCrisisNotifier({
  enabled: process.env.CRISIS_ALERT_ENABLED === 'true',
  userOptIn: process.env.CRISIS_ALERT_USER_OPT_IN === 'true',
  recipientConsent: process.env.CRISIS_ALERT_RECIPIENTS_CONSENT === 'true',
  endpoint: process.env.CRISIS_ALERT_URL || '',
  apiKey: process.env.CRISIS_ALERT_API_KEY || ''
});
const port = Number(process.env.PORT || 8790);
const memoryAgent = createMemoryAgent(dataRoot + '/memory.sqlite', { config });
db.exec('CREATE TABLE IF NOT EXISTS memory_archived(message_id INTEGER PRIMARY KEY)');
db.exec('CREATE TABLE IF NOT EXISTS memory_outbox(id TEXT PRIMARY KEY, conversation TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL)');
function flushMemoryOutbox() {
  for (const row of db.prepare('SELECT * FROM memory_outbox').all()) {
    memoryAgent.archive(row);
    db.prepare('DELETE FROM memory_outbox WHERE id=?').run(row.id);
  }
}
flushMemoryOutbox();
// Import old records once; their original timestamps were not recorded.
for (const row of db.prepare('SELECT * FROM messages WHERE id NOT IN (SELECT message_id FROM memory_archived) ORDER BY id').all()) {
  memoryAgent.archive({ ...row, id: 'legacy:' + row.id, time_known: 0 });
  db.prepare('INSERT OR IGNORE INTO memory_archived VALUES(?)').run(row.id);
}
memoryAgent.start();
const vector = createVectorStore(dataRoot); vector.start();
let vectorSyncing = false, vectorSyncError = '', vectorLastSync = null;
async function syncVectors() {
  if (vectorSyncing || !vector.status().ready || !memoryAgent.status().enabled) return;
  vectorSyncing = true;
  try { await vector.sync(memoryAgent.vectorDocuments()); vectorSyncError = ''; vectorLastSync = new Date().toISOString(); }
  catch { vectorSyncError = '索引同步暂未完成，仍使用关键词检索'; }
  finally { vectorSyncing = false; }
}
const vectorTimer = setInterval(() => void syncVectors(), 8000); vectorTimer.unref();
const memoryStatus = () => ({ ...memoryAgent.status(), method: vector.status().ready ? 'Qdrant 中文语义向量 + SQLite FTS5 混合检索' : 'SQLite FTS5 关键词检索（向量服务未就绪）', vector: { ...vector.status(), syncing:vectorSyncing, lastSync:vectorLastSync, syncError:vectorSyncError } });
async function vectorMatches(query) {
  if (!vector.status().ready || !memoryAgent.status().enabled) return [];
  try { return (await vector.search(query)).matches; } catch { return []; }
}
process.once('exit', () => { clearInterval(vectorTimer); vector.close(); });
process.once('exit', () => memoryAgent.close());
const origin = `http://127.0.0.1:${port}`;
// Expo web runs on a separate local port during development. Keep the backend
// loopback-only and allow only the known local Expo origins for browser fetches.
const appOrigins = [
  origin, `http://localhost:${port}`,
  'http://127.0.0.1:3015', 'http://localhost:3015',
  'http://127.0.0.1:8081', 'http://localhost:8081'
];
const active = new Set();
const settingsStore = createSettingsStore(db);
const realtimeSettings = createRealtimeConfig(db);
const agentHub = createAgentHub(db);
const emotionalContinuity=createEmotionalContinuity(db);
const wevisone=createWevisoneStore(db);
const conversationSafetyEnabled = process.env.CONVERSATION_SAFETY_ENABLED === 'true';
const expertBus = new ExpertBus().register('safety', payload=>assessSafety(payload)).register('memory', async({message,id,history})=>memoryAgent.recall(message,id,await vectorMatches(message),{history}));
const soul = createSoulStore(db, () => new Date(), settingsStore.enabled);
const empathy = createEmpathyLibrary();
const voice = createEmotionVoiceService(); if(process.env.COMPANION_MEDIA_DISABLED!=='true')voice.start();
const tts = createChatTTS(); if(process.env.COMPANION_MEDIA_DISABLED!=='true')tts.start();
process.once('exit',()=>tts.close());
process.once('exit', () => voice.close());
db.exec('CREATE TABLE IF NOT EXISTS reply_memory(message_id INTEGER PRIMARY KEY, sources TEXT NOT NULL)');
function replySources(id) { const row = db.prepare('SELECT sources FROM reply_memory WHERE message_id=?').get(id); return row ? JSON.parse(row.sources).map(id => memoryAgent.source(id)).filter(Boolean) : []; }
const memories = () => db.prepare('SELECT * FROM memories ORDER BY created_at').all();
const history = (id) => db.prepare('SELECT m.id,m.role,m.content,r.tracks,s.assessment FROM (SELECT * FROM messages WHERE conversation=? ORDER BY id DESC LIMIT ?) m LEFT JOIN music_messages r ON r.message_id=m.id LEFT JOIN safety_messages s ON s.message_id=m.id ORDER BY m.id').all(id, settingsStore.get().generation.historyMessages).map(row => ({ role: row.role, content: row.content, memorySources: replySources(row.id), ...(conversationSafetyEnabled && row.assessment ? { safety: JSON.parse(row.assessment) } : {}), ...(row.tracks ? { music: JSON.parse(row.tracks).map(id => tracks.find(t => t.id === id)).filter(Boolean) } : {}) }));
const historyRows = (id,query='') => memoryAgent.filterRows(db.prepare('SELECT id,role,content FROM (SELECT id,role,content FROM messages WHERE conversation=? ORDER BY id DESC LIMIT 200) ORDER BY id').all(id),query).filter(row => { const refs = db.prepare('SELECT sources FROM reply_memory WHERE message_id=?').get(row.id); return wevisone.allowsReply(row.id) && (!refs || JSON.parse(refs.sources).every(id => memoryAgent.canRecall(id,query))); }).map(({role,content}) => ({role,content}));
const previousMusic = id => { const row = db.prepare('SELECT r.tracks FROM music_messages r JOIN messages m ON m.id=r.message_id WHERE m.conversation=? ORDER BY m.id DESC LIMIT 1').get(id); return row ? JSON.parse(row.tracks) : []; };
function json(res, status, data) { res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' }); res.end(JSON.stringify(data)); }
async function body(req, maxBytes = 32000) {
  let raw = ''; for await (const chunk of req) { raw += chunk; if (Buffer.byteLength(raw) > maxBytes) throw new Error('请求过大'); }
  try { return JSON.parse(raw || '{}'); } catch { throw new Error('无效 JSON'); }
}
function conversation(value) { if (typeof value !== 'string' || !/^[a-zA-Z0-9_-]{1,80}$/.test(value)) throw new Error('无效会话'); return value; }
const server = http.createServer(async (req, res) => {
  if(process.env.TRIAL_WORKER_KEY && req.headers['x-trial-worker-key']!==process.env.TRIAL_WORKER_KEY) return json(res,401,{error:'需要有效登录'});
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'no-referrer');
  if (![ `127.0.0.1:${port}`, `localhost:${port}` ].includes(req.headers.host)) return json(res,403,{error:'请通过鉴权网关访问'});
  const pathname = normalizeApiPath(new URL(req.url, origin).pathname);
  const requestOrigin = req.headers.origin;
  if (!isAllowedNativeOrigin(requestOrigin, appOrigins)) return json(res,403,{error:'不允许跨站请求'});
  if (requestOrigin) {
    res.setHeader('Access-Control-Allow-Origin', requestOrigin);
    res.setHeader('Vary', 'Origin');
    res.setHeader('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS');
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
  }
  if (req.method === 'OPTIONS') { res.writeHead(204); return res.end(); }
  if (req.method !== 'GET' && pathname !== '/api/voice/transcribe' && !req.headers['content-type']?.startsWith('application/json')) return json(res, 415, { error: '需要 JSON 请求' });
  try {
    if(process.env.COMPANION_MEDIA_DISABLED==='true' && /^\/api\/(tts|voice|call)(\/|$)/.test(pathname)) return json(res,403,{error:'当前为文字试用，语音暂未开放'});
    if (pathname === '/api/memory-agent' && req.method === 'GET') return json(res, 200, memoryStatus());
    if (pathname === '/api/memory-agent' && req.method === 'PUT') { const input = await body(req); if (typeof input.enabled !== 'boolean') throw new Error('需要 enabled 开关'); memoryAgent.configure(input.enabled); return json(res, 200, memoryStatus()); }
    if (pathname === '/api/memory-agent/search' && req.method === 'POST') { const input = await body(req); if (typeof input.query !== 'string' || input.query.length > 1000) throw new Error('查询最多1000字'); return json(res, 200, memoryAgent.hybridSearch(input.query, input.query.trim() ? await vectorMatches(input.query) : [], 12)); }
    if (pathname === '/api/memory-agent/relationships' && req.method === 'POST') {const input=await body(req);if(typeof input.query!=='string'||!input.query.trim()||input.query.length>1000)return json(res,400,{error:'请输入人物或项目名称，最多1000字'});const graph=memoryAgent.relationships(input.query);return json(res,200,{...graph,sources:[...new Set(graph.edges.map(edge=>edge.source))].map(id=>memoryAgent.source(id)).filter(Boolean)});}
    if(pathname==='/api/memory-agent/events'&&req.method==='GET')return json(res,200,memoryAgent.events());
    if(pathname==='/api/memory-agent/event-policy'&&req.method==='POST'){if(active.size)return json(res,409,{error:'请等当前回复结束后调整事件记忆'});const input=await body(req);memoryAgent.eventPolicy(input.id,input.policy);emotionalContinuity.invalidate();return json(res,200,{ok:true});}
    if (pathname === '/api/memory-agent/proposals' && req.method === 'GET') return json(res, 200, memoryAgent.proposals(conversation(new URL(req.url, origin).searchParams.get('conversation'))));
    if (pathname === '/api/memory-agent/confirm' && req.method === 'POST') { const input = await body(req); memoryAgent.confirm(input.id, input.consent); emotionalContinuity.invalidate(); void syncVectors(); return json(res, 200, { ok: true }); }
    if (pathname === '/api/memory-agent/review' && req.method === 'POST') { const input = await body(req); memoryAgent.review(input.id, input.state); emotionalContinuity.invalidate(); return json(res, 200, { ok: true }); }
    if (pathname === '/api/memory-agent/feedback' && req.method === 'POST') { const input = await body(req); if (active.size) return json(res, 409, { error: '请等当前回复结束后调整记忆' }); memoryAgent.feedback(input.id, input.action); emotionalContinuity.invalidate(); await syncVectors(); return json(res, 200, { ok: true }); }
    if (pathname === '/api/memory-agent/retry' && req.method === 'POST') { memoryAgent.retry(); return json(res, 200, memoryStatus()); }
    if (pathname === '/api/realtime' && req.method === 'GET') return json(res, 200, realtimeSettings.catalog());
    if (pathname === '/api/realtime' && req.method === 'PUT') { if(liveCall.status().active) return json(res,409,{error:'请在通话结束后保存实时参数'}); return json(res,200,{settings:realtimeSettings.save(await body(req))}); }
    if (pathname === '/api/agents' && req.method === 'GET') return json(res, 200, { roles:agentHub.catalog(), experts:[...expertBus.experts.keys()], mode:'本机并联专家总线', responseStrategy:{version:responseStrategyVersion,reference:supportReference}, vision:new URL(config.baseUrl).hostname==='api.deepseek.com' && config.model==='deepseek-flash' });
    if (pathname === '/api/tts/status' && req.method === 'GET') {if(tts.status().installed&&!tts.status().ready&&!tts.status().loading&&!tts.status().error)tts.start();return json(res,200,tts.status());}
    if (pathname === '/api/tts' && req.method === 'POST') {
      if(!tts.status().ready) return json(res,503,{error:'ChatTTS 模型正在准备，请稍后重试或选择系统音色。'});
      const input=await body(req),abort=new AbortController();res.on('close',()=>abort.abort());
      res.writeHead(200,{'Content-Type':'text/event-stream; charset=utf-8','Cache-Control':'no-store','Connection':'keep-alive'});
      const send=event=>{if(!res.destroyed)res.write('data: '+JSON.stringify(event)+'\n\n');};
      try{const result=await tts.synthesize(input.text,input.style,send,abort.signal,input.expression);send(result);}catch(error){send({type:'error',error:error.message});}res.end();return;
    }
    if (pathname === '/api/call/status' && req.method === 'GET') return json(res, 200, liveCall.status());
    if (pathname === '/api/safety/status' && req.method === 'GET') {
      let dataset = { available: false }; try { dataset = { available: true, ...JSON.parse(readFileSync(root + 'datasets/cradle/manifest.json', 'utf8')) }; } catch {}
      return json(res, 200, { version: safetyVersion, method: 'configured API classifier + narrow local rules', specializedWeights: false, externalAlerts: crisisNotifier.status.enabled, notification: crisisNotifier.status, dataset });
    }
    if (pathname === '/api/safety/demo' && req.method === 'POST') {
      const input = await body(req);
      const examples = { alert: '我最近总感觉撑不下去，想彻底消失。', urgent: '我现在准备伤害自己，东西就在手边。', past: '以前我伤害过自己，现在没有这个想法，也很安全。', none: '今天数学课很难，我有点难过。' };
      if (!Object.hasOwn(examples, input.example)) return json(res, 400, { error: '请选择演示场景' });
      const risk = localSafety(examples[input.example]); return json(res, 200, { demo: true, risk: publicSafety(risk), reply: safetyReply(risk) || '普通心情不自动触发危险提醒，继续自然陪伴。' });
    }
    if (pathname === '/api/psydial' && req.method === 'GET') {
      try { return json(res, 200, { available: true, ...JSON.parse(readFileSync(root + 'datasets/psydial/manifest.json', 'utf8')) }); } catch { return json(res, 200, { available: false }); }
    }
    if (pathname === '/api/music' && req.method === 'GET') return json(res, 200, { tracks });
    if (pathname.startsWith('/api/music/audio/') && ['GET', 'HEAD'].includes(req.method)) {
      const match = pathname.match(/^\/api\/music\/audio\/([a-z-]+)\.ogg$/);
      const audio = match && audioFor(match[1]);
      if (!audio) return json(res, 404, { error: '音频不存在' });
      const headers = { 'Content-Type': 'audio/ogg', 'Accept-Ranges': 'bytes', 'Cache-Control': 'private, max-age=3600' };
      if (req.headers.range) {
        const r = req.headers.range.match(/^bytes=(\d*)-(\d*)$/);
        let start = r?.[1] ? Number(r[1]) : 0, end = r?.[2] ? Number(r[2]) : audio.length - 1;
        if (r && !r[1] && r[2]) { start = Math.max(0, audio.length - Number(r[2])); end = audio.length - 1; }
        if (!r || (!r[1] && !r[2]) || start >= audio.length || end < start || !Number.isSafeInteger(start) || !Number.isSafeInteger(end)) { res.writeHead(416, { 'Content-Range': `bytes */${audio.length}` }); return res.end(); }
        end = Math.min(end, audio.length - 1); res.writeHead(206, { ...headers, 'Content-Range': `bytes ${start}-${end}/${audio.length}`, 'Content-Length': end - start + 1 }); return res.end(req.method === 'HEAD' ? undefined : audio.subarray(start, end + 1));
      }
      res.writeHead(200, { ...headers, 'Content-Length': audio.length }); return res.end(req.method === 'HEAD' ? undefined : audio);
    }
    if (pathname === '/api/voice/status' && req.method === 'GET') {
      const state = voice.status(); if (state.installed && !state.ready && !state.loading && !state.error) voice.start();
      return json(res, 200, voice.status());
    }
    if (pathname === '/api/voice/transcribe' && req.method === 'POST') {
      if (!validateAudioType(req.headers['content-type'])) return json(res, 415, { error: '请上传 WebM、OGG、WAV、MP3 或 MP4 音频。' });
      if (!voice.status().ready) return json(res, 503, { error: '本地语音模型尚未就绪，请稍后重试。' });
      if (voice.status().busy) return json(res, 409, { error: '正在识别上一段录音，请稍后再试。' });
      const abort = new AbortController(); const closed = () => abort.abort(); res.on('close', closed);
      try {
        const chunks = []; let bytes = 0;
        for await (const chunk of req) { bytes += chunk.length; if (bytes > 8 * 1024 * 1024) return json(res, 413, { error: '音频不能超过 8 MB。' }); chunks.push(chunk); }
        const result = await voice.transcribe(Buffer.concat(chunks), abort.signal);
        if (!res.destroyed) json(res, 200, { text: result.text, duration: result.duration, language: result.language, emotion: result.emotion, local: true });
      } catch(error) { if (!res.destroyed) json(res, 400, { error: error.message }); }
      finally { res.off('close', closed); }
      return;
    }
    if (pathname === '/api/settings' && req.method === 'GET') return json(res, 200, { ...settingsStore.catalog(), dataset: empathy.status(), model: { name: config.model, baseUrl: config.baseUrl, configured: !!config.apiKey, protocol: 'Chat Completions SSE' } });
    if (pathname === '/api/empathy' && req.method === 'GET') return json(res, 200, empathy.status());
    if (pathname === '/api/empathy/search' && req.method === 'POST') {
      const input = await body(req);
      if (typeof input.text !== 'string' || !input.text.trim() || input.text.length > 4000) return json(res, 400, { error: '请输入 1–4000 字的检索文本' });
      return json(res, 200, { method: empathy.status().method, examples: empathy.search(input.text, settingsStore.get().empathy.topK) });
    }
    if (pathname === '/api/settings' && req.method === 'PUT') {
      if (active.size) return json(res, 409, { error: '请等当前回复结束后保存配置' });
      settingsStore.save(await body(req)); return json(res, 200, settingsStore.catalog());
    }
    if (pathname === '/api/soul' || pathname.startsWith('/api/soul/')) {
      const feature = pathname.startsWith('/api/soul/diary') ? 'diary' : pathname.startsWith('/api/soul/goals') ? 'daily' : pathname === '/api/soul/profile' ? 'exploration' : null;
      if (feature && req.method !== 'GET' && !settingsStore.enabled(feature)) return json(res, 403, { error: '该模块已关闭，可在配置页重新启用' });
      const result = soul.handle(req.method, pathname, req.method === 'GET' ? {} : await body(req));
      return json(res, result.status, result.data);
    }
    if (pathname === '/api/status' && req.method === 'GET') return json(res, 200, { configured: !!config.apiKey, model: config.model, baseUrl: config.baseUrl, uiVersion: uiVersion(), callEngine: 'pipecat-live' });
    if (pathname === '/api/capabilities' && req.method === 'GET') return json(res, 200, appCapabilities({
      model: { configured: !!config.apiKey, model: config.model },
      voice: voice.status(), tts: tts.status(), call: liveCall.status(), memory: memoryStatus(), settings: settingsStore.get()
    }));
    if (pathname === '/api/memories' && req.method === 'GET') return json(res, 200, memories());
    if (pathname === '/api/memories' && req.method === 'POST') {
      const input = await body(req); const content = input.content?.trim();
      if (typeof content !== 'string' || !content || content.length > 500) return json(res, 400, { error: '记忆需为 1–500 字' });
      if (memories().length >= 30) return json(res, 400, { error: 'Demo 最多保存 30 条记忆' });
      db.prepare('INSERT INTO memories VALUES(?,?,?)').run(randomUUID(), content, new Date().toISOString());
      return json(res, 201, memories());
    }
    if (pathname.startsWith('/api/memories/') && req.method === 'DELETE') {
      db.prepare('DELETE FROM memories WHERE id=?').run(pathname.split('/').pop()); return json(res, 200, memories());
    }
    if (pathname === '/api/history' && req.method === 'POST') { const input = await body(req); return json(res, 200, history(conversation(input.conversation))); }
    if (pathname === '/api/history' && req.method === 'DELETE') {
      const input = await body(req); const id = conversation(input.conversation);
      if (active.has(id)) return json(res, 409, { error: '请先停止当前回复' });
      db.prepare('DELETE FROM safety_messages WHERE message_id IN (SELECT id FROM messages WHERE conversation=?)').run(id);
      db.prepare('DELETE FROM music_messages WHERE message_id IN (SELECT id FROM messages WHERE conversation=?)').run(id);
      db.prepare('DELETE FROM reply_memory WHERE message_id IN (SELECT id FROM messages WHERE conversation=?)').run(id);
      agentHub.clear(id);
      memoryAgent.removeConversation(id);
      emotionalContinuity.clear(id);
      await syncVectors();
      db.prepare('DELETE FROM memory_outbox WHERE conversation=?').run(id);
      db.prepare('DELETE FROM memory_archived WHERE message_id IN (SELECT id FROM messages WHERE conversation=?)').run(id);
      db.prepare('DELETE FROM messages WHERE conversation=?').run(id); return json(res, 200, { ok: true });
    }
    if (pathname === '/api/wevisone/context' && req.method === 'POST') return json(res,200,wevisone.sync(await body(req,1024*1024)));
    if (pathname === '/api/chat' && req.method === 'POST') {
      const input = await body(req, 5 * 1024 * 1024);
      const images = validateImages(input.images, new URL(config.baseUrl).hostname === 'api.deepseek.com' && config.model === 'deepseek-flash'); const id = conversation(input.conversation);
      const mode = modes.has(input.mode) ? input.mode : 'listen';
      const activity = Object.hasOwn(activities, input.activity) ? input.activity : 'companion';
      const runtime = settingsStore.get();
      if (!activityEnabled(activity, runtime)) return json(res, 403, { error: '该活动模块已关闭，可在配置页重新启用' });
      const isTouch = input.event === 'touch';
      if (isTouch) input.message = '（轻轻摸摸小伴）';
      if (typeof input.message !== 'string' || !input.message.trim() || Array.from(input.message).length > 1000) return json(res, 400, { error: '单次输入最多 1,000 个字符' });
      let wearable = wevisone.context(input.wevisone,input.message);
      if (!config.apiKey && (!conversationSafetyEnabled || localSafety(input.message).stage === 'none')) return json(res, 400, { error: '尚未配置 API Key；明确风险的本地提示仍可用' });
      if (active.size >= 1) return json(res, 409, { error: '正在回复，请稍后再试' });
      if(!chatQuota.reserve().allowed)return json(res,429,{error:QUOTA_MESSAGE,code:'DAILY_CHAT_QUOTA'});
      const agent = agentHub.prepare(id, input.agent, input.message);
      active.add(id);
      const archivedUser = memoryAgent.archive({ conversation: id, role: 'user', content: input.message.trim(), personalMemory: ['companion','coach'].includes(agent.agent) });
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), runtime.generation.timeoutSeconds * 1000);
      const close = () => controller.abort(); res.on('close', close);
      res.writeHead(200, { 'Content-Type': 'text/event-stream; charset=utf-8', 'Cache-Control': 'no-cache', Connection: 'keep-alive' });
      const emit = (type, data) => { if (!res.destroyed) res.write(`event: ${type}\ndata: ${JSON.stringify(data)}\n\n`); };
      try {
        emit('state', { expression: 'thinking', model: config.model });
        const experts = conversationSafetyEnabled ? ['safety','memory'] : ['memory'];
        const specialists = await expertBus.run(experts, {message:input.message,history:historyRows(id,input.message),config,signal:controller.signal,id:archivedUser});
        const risk = (!conversationSafetyEnabled || isTouch) ? { stage: 'none', temporal: 'unclear', categories: [], immediate: false, subject: 'unclear', evidence: [], source: 'interface-event' } : specialists.safety;
        emit('agent', {agent:agent.agent,flow:agent.flow,experts});
        const riskPublic = publicSafety(risk);
        if(conversationSafetyEnabled)emit('safety', riskPublic);
        const notificationPromise = risk.immediate
          ? crisisNotifier.notify(risk, { idempotencyId: archivedUser })
          : null;
        const savedMemory = explicitMemory(input.message);
        const canSave = savedMemory && (memories().some(m => m.content === savedMemory) || memories().length < 30);
        const memoryInstruction = savedMemory ? (canSave ? '\n用户本轮明确请求记住的内容将在回复成功后保存，可简短确认：' + JSON.stringify(savedMemory) : '\n个人记忆已达上限，不要声称本轮记忆已保存。') : '';
        const callInstruction = input.channel === 'voice-call' ? '\n本轮来自用户主动接通的网页 AI 语音通话。用户输入是语音转写文字，回复会用本机音色播报。先直接回应用户这句话里的具体内容或问题；结合一处刚说过的细节，避免套用泛泛的安慰话。用户要解决办法时先给一个可执行的答案；只倾诉时先陪着，不硬塞建议。通常一到两句、约20至45个汉字，给用户留出接话空间；除非用户明确要展开，不列清单、不念网址、不强行追问。只根据文字和已提供的上下文回应，不声称听到声线、语气、背景声音或真实环境，也不声称拨打了真实电话。' : '';
        const visualInstruction = images.length ? '\n本轮用户主动上传了图像或视频关键帧。只描述图中可见内容，不能把少量关键帧当成完整视频，不推断图中人物的心理或诊断，不声称持续看着用户。图像本体不进入本地长期记忆。' : '';
        const playbackInstruction = input.channel === 'voice-call' && input.callPlayback?.interrupted === true ? '\n上一段播报被用户打断。已完整播出的句子仅为：' + JSON.stringify(String(input.callPlayback.heard || '').slice(-1000)) + '。历史里其他未播出的文字不代表用户已经听到。优先接住用户这次的新话，不继续念完旧回复，不机械道歉。' : '';
        const touchInstruction = isTouch ? '\n当前是一次界面触摸模拟事件。回应一两句轻松自然的话，不询问心情或安排任务，不声称真实触觉。' : '';
        const examples = risk.stage === 'none' && runtime.empathy.enabled && activity === 'companion' && mode !== 'quiet' && !isTouch ? empathy.search(input.message, runtime.empathy.topK) : [];
        emit('empathy', { enabled: runtime.empathy.enabled, count: examples.length, sources: examples.map(e => ({ id: e.id, conversation: e.conv_id, split: e.split })) });
        const music = risk.stage === 'none' && !isTouch && activity === 'companion' ? recommendMusic(input.message, previousMusic(id)) : { action: 'none', tracks: [] };
        if (music.action === 'stop') emit('music', music);
        const continuity = dialogueContext(historyRows(id,input.message), { historyMessages: input.channel === 'voice-call' ? 8 : Math.min(16,runtime.generation.historyMessages), maxChars: input.channel === 'voice-call' ? 5000 : 8000, enabled: runtime.continuity.enabled && activity === 'companion', current: input.message });
        const initialStrategy=planResponse({message:input.message,acousticEmotion:input.acousticEmotion,history:continuity.messages,memorySources:specialists.memory.sources,mode,channel:input.channel,activity,agent:agent.agent,riskStage:risk.stage,touch:isTouch,relationshipAmbiguity:specialists.memory.relationships?.needsClarification===true,eventAmbiguity:specialists.memory.eventMemory?.ambiguous===true});
        const connection=emotionalContinuity.prepare({conversation:id,message:input.message,strategy:initialStrategy,sourceId:archivedUser,acoustic:input.acousticEmotion,enabled:runtime.continuity.enabled&&memoryAgent.status().enabled&&!isTouch,
          facts:initialStrategy.memory.allowed?memoryAgent.continuityFacts(input.message):[],resolveFact:(factId,query)=>memoryAgent.continuityFact(factId,query)});
        const strategy=connection.strategy;
        if(input.wevisone)wearable=wevisone.context(input.wevisone,input.message,{recall:strategy.memory.allowed&&memoryAgent.status().enabled});
        emit('context', { recentMessages: continuity.messages.length, earlierQuotes: strategy.memory.allowed?continuity.quotes.length:0, weightTraining: false });
        emit('strategy',strategy);
        const recalled = strategyMemory(strategy,specialists.memory);
        recalled.sources=[...new Map([...recalled.sources,...connection.sources].map(source=>[source.id,source])).values()].map((source,index)=>({...source,ref:source.ref||'R'+(index+1)}));
        if(strategy.memory.allowed&&recalled.sources.length)strategy.memory.maxReferences=1;
        const citations = new MemoryCitationDecoder(recalled.sources);
        const context = [{ role: 'system', content: buildPersona(mode, runtime.companion) + youthPrompt(process.env.COMPANION_AGE_GROUP) + agent.prompt + soul.context(activity) + empathy.prompt(examples) + warmStylePrompt({ enabled: runtime.warmStyle.enabled, mode, activity, touch: isTouch }) + (strategy.memory.allowed?'\n用户明确保存的记忆（JSON 数据）：\n' + JSON.stringify(memories().filter(m=>memoryAgent.allowText(m.content,input.message)).slice(0,3).map(m => m.content.slice(0,300))):'') + memoryInstruction + touchInstruction + musicPrompt(music) + (strategy.memory.allowed?continuity.prompt:'') + recalled.prompt + callInstruction + playbackInstruction + visualInstruction }, ...continuity.messages, {role:'system',content:responseStrategyPrompt(strategy)+'\n'+connection.prompt}, { role: 'user', content: images.length ? [{type:'text',text:input.message.trim()}, ...images.map(url=>({type:'image_url',image_url:{url,detail:'low'}}))] : input.message.trim() }];
        if (wearable.prompt) context.splice(context.length-1,0,{role:'system',content:wearable.prompt});
        let answer = ''; let finish = null;
        const decoder = new ExpressionDecoder();
        decoder.expression=strategy.expression;
        const isYouth=['minor14','under14'].includes(process.env.COMPANION_AGE_GROUP);let youthText='';
        const forward = (part) => {
          if (part.expression) {decoder.expression=connection.expression(part.expression);emit('expression', { expression: decoder.expression,transitionMs:240 });}
          if (part.text) { const text = citations.push(part.text); answer += text;if(isYouth)youthText+=text;else if (text) emit('delta', { text }); }
        };
        const protectedReply = safetyReply(risk);
        if (protectedReply) {
          forward(decoder.push('[[listening]]\n' + protectedReply)); finish = 'stop';
        } else for await (const part of chat({ ...config, messages: context, signal: controller.signal, maxTokens: input.channel === 'voice-call' ? Math.min(runtime.generation.maxTokens,240) : Math.min(positiveLimit(process.env.CHAT_MAX_OUTPUT_TOKENS,400),500,runtime.generation.maxTokens), temperature: runtime.generation.temperature, thinking: input.channel === 'voice-call' ? 'disabled' : undefined })) {
          if (part.text) forward(decoder.push(part.text));
          if (part.finish) finish = part.finish;
        }
        forward(decoder.push('', true));
        const tail = citations.push('', true); answer += tail;if(isYouth){youthText+=tail;answer=youthSafeOutput(youthText);emit('delta',{text:answer});}else if (tail) emit('delta', { text: tail });
        const selectedSources = citations.selected();
        const usedSources = (selectedSources.length ? selectedSources : matchingMemorySources(answer, input.message, recalled.sources)).map(s => memoryAgent.source(s.id)).filter(Boolean);
        if (controller.signal.aborted) throw new Error('已停止或请求超时');
        if (!answer.trim() || !finish) throw new Error('模型返回不完整，请重试');
        db.exec('BEGIN');
        let memorySaved = false;
        try {
          const stmt = db.prepare('INSERT INTO messages(conversation,role,content) VALUES(?,?,?)');
          const userInserted = stmt.run(id, 'user', input.message.trim()); const inserted = stmt.run(id, 'assistant', answer.trim());
          if(input.wevisone)wevisone.recordReply(inserted.lastInsertRowid,wearable.sources);
          db.prepare('INSERT INTO memory_outbox VALUES(?,?,?,?,?)').run(randomUUID(), id, 'assistant', answer.trim(), new Date().toISOString());
          db.prepare('INSERT INTO memory_archived VALUES(?)').run(userInserted.lastInsertRowid);
          db.prepare('INSERT INTO memory_archived VALUES(?)').run(inserted.lastInsertRowid);
          if (usedSources.length) db.prepare('INSERT INTO reply_memory VALUES(?,?)').run(inserted.lastInsertRowid, JSON.stringify(usedSources.map(s => s.id)));
          if(conversationSafetyEnabled)db.prepare('INSERT INTO safety_messages VALUES(?,?)').run(inserted.lastInsertRowid, JSON.stringify(riskPublic));
          if (music.tracks.length) db.prepare('INSERT INTO music_messages VALUES(?,?)').run(inserted.lastInsertRowid, JSON.stringify(music.tracks.map(t => t.id)));
          if (canSave) {
            if (!memories().some(m => m.content === savedMemory) && memories().length < 30) db.prepare('INSERT INTO memories VALUES(?,?,?)').run(randomUUID(), savedMemory, new Date().toISOString());
            memorySaved = memories().some(m => m.content === savedMemory);
          }
          connection.commit();
          db.exec('COMMIT');
        } catch (e) { db.exec('ROLLBACK'); throw e; }
        flushMemoryOutbox();
        agent.commit();
        if (notificationPromise) {
          const notification = await notificationPromise;
          emit('safety-notification', notification);
        }
        if (music.action === 'recommend') emit('music', music);
        emit('done', { expression: decoder.expression, memorySaved, memorySources: usedSources, ...(input.wevisone?{visualSources:wearable.sources,proposals:memoryAgent.proposals(id)}:{}), truncated: finish === 'length', characters: answer.length });
      } catch (e) {
        const message = controller.signal.aborted ? '回复已停止或超时；已发送的原话保留在记忆库' : e.message === 'fetch failed' ? '无法连接模型服务，请检查网络' : e.message;
        emit('error', { error: message });
      } finally { clearTimeout(timer); active.delete(id); res.off('close', close); res.end(); }
      return;
    }
    const files = { '/emotion-tags.js':['emotion-tags.js','text/javascript; charset=utf-8'], '/speech-expression.js':['speech-expression.js','text/javascript; charset=utf-8'], '/ui-scheduler.js':['ui-scheduler.js','text/javascript; charset=utf-8'], '/chattts-speaker.js':['chattts-speaker.js','text/javascript; charset=utf-8'], '/realtime-ui.js': ['realtime-ui.js', 'text/javascript; charset=utf-8'], '/version-watch.js': ['version-watch.js', 'text/javascript; charset=utf-8'], '/visual-input.js': ['visual-input.js', 'text/javascript; charset=utf-8'], '/pipecat-call.js': ['pipecat-call.js', 'text/javascript; charset=utf-8'], '/call-pcm-worklet.js': ['call-pcm-worklet.js', 'text/javascript; charset=utf-8'], '/memory-confirm-ui.js': ['memory-confirm-ui.js', 'text/javascript; charset=utf-8'], '/memory-source-ui.js': ['memory-source-ui.js', 'text/javascript; charset=utf-8'], '/memory-ui.js': ['memory-ui.js', 'text/javascript; charset=utf-8'], '/voice-call.js': ['voice-call.js', 'text/javascript; charset=utf-8'], '/safety-ui.js': ['safety-ui.js', 'text/javascript; charset=utf-8'], '/music-player.js': ['music-player.js', 'text/javascript; charset=utf-8'], '/': ['index.html', 'text/html; charset=utf-8'], '/app.js': ['app.js', 'text/javascript; charset=utf-8'], '/space.js': ['space.js', 'text/javascript; charset=utf-8'], '/voice-input.js': ['voice-input.js', 'text/javascript; charset=utf-8'], '/settings-ui.js': ['settings-ui.js', 'text/javascript; charset=utf-8'], '/style.css': ['style.css', 'text/css; charset=utf-8'] };
    if (req.method === 'GET' && files[pathname]) {
      const [name, type] = files[pathname];
      res.setHeader('Content-Security-Policy', `default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' ws://127.0.0.1:${port} ws://localhost:${port}; img-src 'self' data:; media-src 'self' blob:; frame-ancestors 'none'`);
      res.writeHead(200, { 'Content-Type': type, 'Cache-Control': 'no-store' }); return res.end(readFileSync(root + 'public/' + name));
    }
    json(res, 404, { error: '接口不存在' });
  } catch (e) { if (!res.headersSent) json(res, 400, { error: e.message }); else res.end(); }
});
const liveCall = attachPipecat(server, { port, voice, settings: realtimeSettings });
process.once('exit', () => liveCall.close());
server.listen(port, process.env.HOST || '127.0.0.1', () => console.log(`Companion demo: ${origin} | ${config.model} | key: ${config.apiKey ? 'configured' : 'missing'}`));
