// 成长数据按阿里云账号隔离保存在当前设备；聊天历史由云端保存。
// 与原 Taro 工程 app-store.ts 逻辑一致，常量数据完全相同。
const cloudApi = require('./cloud.js');

const api = require('./xiaoj-api');
let KEY = 'xiaoli_store_v2:' + ((api.session() || {}).user || {}).id;
if (!api.session()) KEY = 'xiaoli_store_v2:guest';

const DEFAULT_STATE = {
  nickname: '',
  avatar: '',
  location: '布兰博森林',
  weather: '今日晴间多云',
  companionDays: 0,
  diaries: [],
  whispers: [],
  memories: [
    {
      id: 'm1',
      title: '这周你有 3 天提到朋友',
      desc: '小棘发现「朋友」是你最近日记里出现最多的词，要不要给 TA 发条消息？',
      collected: false,
    },
  ],
  todos: [],
  levels: {},
  badges: [
    { key: 'b_first_mood', name: '第一笔心情', desc: '记录第一条心情', earned: false, emoji: '🌱' },
    { key: 'b_week', name: '陪伴一周', desc: '连续陪伴 7 天', earned: false, emoji: '🕯️' },
    { key: 'b_month10', name: '月度十篇', desc: '本月写满 10 篇日记', earned: false, emoji: '📔' },
    { key: 'b_wugu', name: '雾凇谷之星', desc: '通关雾凇谷全部关卡', earned: false, emoji: '❄️' },
    { key: 'b_yinghuo', name: '萤火溪之光', desc: '通关萤火溪全部关卡', earned: false, emoji: '✨' },
    { key: 'b_xinghu', name: '星湖湾之友', desc: '通关星湖湾协作关卡', earned: false, emoji: '🌌' },
    { key: 'b_breath', name: '呼吸大师', desc: '完成 3-4 呼吸练习', earned: false, emoji: '🫧' },
    { key: 'b_mirror', name: '认识自己', desc: '完成一次性格小测', earned: false, emoji: '🪞' },
  ],
  wearing: '苔藓绿外套 · 草编遮阳帽',
};

let cache = null;

function read() {
  const session = api.session();
  const expectedKey = 'xiaoli_store_v2:' + (session ? session.user.id : 'guest');
  if (KEY !== expectedKey) { KEY = expectedKey; cache = null; }
  if (cache) return cache;
  try {
    const raw = wx.getStorageSync(KEY);
    const state = raw && typeof raw === 'object'
      ? Object.assign({}, JSON.parse(JSON.stringify(DEFAULT_STATE)), raw)
      : JSON.parse(JSON.stringify(DEFAULT_STATE));
    if (state.nickname === 'Test') state.nickname = '';
    cache = state;
  } catch (e) {
    cache = JSON.parse(JSON.stringify(DEFAULT_STATE));
  }
  return cache;
}

let applyingRemote = false;
let syncReady = false;
let currentUserId = null;
let pushTimer = null;
const PUSH_DEBOUNCE_MS = 800;

function isCloudSyncActive() {
  return !!(cloudApi.cloud && syncReady && currentUserId);
}

function scheduleCloudPush() {
  if (!isCloudSyncActive()) return;
  if (pushTimer) clearTimeout(pushTimer);
  pushTimer = setTimeout(function () {
    pushTimer = null;
    cloudApi.dbUpsert(read()).catch(function () {});
  }, PUSH_DEBOUNCE_MS);
}

function write(next) {
  cache = next;
  try {
    wx.setStorageSync(KEY, next);
  } catch (e) {}
  if (!applyingRemote && isCloudSyncActive()) scheduleCloudPush();
  listeners.forEach(function (fn) { try { fn(); } catch (e) {} });
}

function applyRemoteState(remote) {
  applyingRemote = true;
  try {
    const merged = Object.assign({}, DEFAULT_STATE, remote || {});
    if (merged.nickname === 'Test') merged.nickname = '';
    write(merged);
  } finally {
    applyingRemote = false;
  }
}

function hasLocalData(s) {
  return !!(s.nickname || s.avatar || (s.diaries && s.diaries.length) ||
    (s.whispers && s.whispers.length) || (s.todos && s.todos.length) ||
    (s.levels && Object.keys(s.levels).length) || s.companionDays);
}

function pullFromCloud(uid) {
  if (!cloudApi.cloud || !uid) return;
  syncReady = false;
  cloudApi.dbPull().then(function (remote) {
    if (remote && typeof remote === 'object' && Object.keys(remote).length > 0) {
      applyRemoteState(remote);
    } else {
      const local = read();
      if (hasLocalData(local)) cloudApi.dbUpsert(local).catch(function () {});
    }
  }).catch(function () {}).then(function () {
    syncReady = true;
  });
}

/** App 启动时调用一次：订阅登录态，按用户拉取/切换云端数据 */
let syncInitialized = false;
function initUserDataSync() {
  if (syncInitialized) return;
  syncInitialized = true;
  cloudApi.subscribeAuthState(function (user) {
    const uid = user && (user.id || user.sub) ? (user.id || user.sub) : null;
    if (uid === currentUserId) {
      if (uid) syncReady = true;
      return;
    }
    currentUserId = uid;
    KEY = 'xiaoli_store_v2:' + (uid || 'guest');
    cache = null;
    listeners.forEach(function(fn){try{fn();}catch(e){}});
    if (pushTimer) { clearTimeout(pushTimer); pushTimer = null; }
    if (uid) {
      pullFromCloud(uid);
    } else {
      syncReady = false;
    }
  });
}

const listeners = [];
function subscribeStore(fn) {
  listeners.push(fn);
  return function () {
    const i = listeners.indexOf(fn);
    if (i >= 0) listeners.splice(i, 1);
  };
}

function getStore() { return read(); }

function patchStore(partial) {
  const next = Object.assign({}, read(), partial);
  if (next.nickname === 'Test') next.nickname = '';
  write(next);
}

const MOOD_OPTIONS = [
  { key: 'sunny', emoji: '☀️', label: '开心', color: '#e2b93b' },
  { key: 'calm', emoji: '🍃', label: '平静', color: '#7fa05a' },
  { key: 'tired', emoji: '🌙', label: '疲惫', color: '#8f7a99' },
  { key: 'blue', emoji: '🌧️', label: '有点丧', color: '#7ba3b0' },
  { key: 'angry', emoji: '🌋', label: '生气', color: '#cf6b5c' },
  { key: 'wow', emoji: '🎈', label: '惊喜', color: '#d98fb3' },
];

function todayStr() {
  const d = new Date();
  const m = ('0' + (d.getMonth() + 1)).slice(-2);
  const day = ('0' + d.getDate()).slice(-2);
  return d.getFullYear() + '-' + m + '-' + day;
}

function monthDiaryCount() {
  const prefix = todayStr().slice(0, 7);
  return read().diaries.filter(function (d) { return d.date.indexOf(prefix) === 0; }).length;
}

function todayMood() {
  const t = todayStr();
  const list = read().diaries.filter(function (d) { return d.date === t; });
  if (!list.length) return null;
  const last = list[list.length - 1];
  for (let i = 0; i < MOOD_OPTIONS.length; i++) {
    if (MOOD_OPTIONS[i].key === last.moodKey) return MOOD_OPTIONS[i];
  }
  return null;
}

function homeStats() {
  const s = read();
  const mood = todayMood();
  return {
    companionDays: s.companionDays,
    monthCount: monthDiaryCount(),
    moodLabel: mood ? mood.label : '还没记心情',
  };
}

function touchCompanion() {
  const s = read();
  const t = todayStr();
  let last = '';
  try { last = wx.getStorageSync('xiaoli_last_day') || ''; } catch (e) {}
  if (last === t) return;
  let days = s.companionDays + 1;
  if (last) {
    const diff = (new Date(t).getTime() - new Date(last).getTime()) / 86400000;
    if (diff > 1) days = 1;
  }
  try { wx.setStorageSync('xiaoli_last_day', t); } catch (e) {}
  patchStore({ companionDays: days });
  if (days >= 7) awardBadge('b_week');
}

function awardBadge(key) {
  const s = read();
  if (s.badges.some(function (b) { return b.key === key && b.earned; })) return;
  patchStore({
    badges: s.badges.map(function (b) { return b.key === key ? Object.assign({}, b, { earned: true }) : b; }),
  });
}

function addDiary(moodKey, content, title) {
  const s = read();
  const entry = {
    id: 'd_' + Date.now(),
    date: todayStr(),
    moodKey: moodKey || '',
    title: title && title.trim() ? title.trim() : undefined,
    content: content,
    createdAt: Date.now(),
  };
  patchStore({ diaries: s.diaries.concat([entry]) });
  awardBadge('b_first_mood');
  if (monthDiaryCount() >= 10) {
    awardBadge('b_month10');
    patchStore({ wearing: '星光斗篷 · 松果小帽' });
  }
  touchCompanion();
  return entry;
}

function deleteDiaries(ids) {
  if (!ids.length) return;
  const s = read();
  patchStore({ diaries: s.diaries.filter(function (d) { return ids.indexOf(d.id) < 0; }) });
}

function addWhisper(content) {
  const s = read();
  const item = {
    id: 'w_' + Date.now(),
    date: todayStr(),
    content: content,
    createdAt: Date.now(),
  };
  patchStore({ whispers: s.whispers.concat([item]) });
  touchCompanion();
}

function toggleMemory(id) {
  const s = read();
  patchStore({
    memories: s.memories.map(function (m) {
      return m.id === id ? Object.assign({}, m, { collected: !m.collected }) : m;
    }),
  });
}

function advanceLevel(zoneKey, levelKey) {
  const s = read();
  const cur = Math.min((s.levels[levelKey] || 0) + 1, 3);
  const levels = Object.assign({}, s.levels);
  levels[levelKey] = cur;
  patchStore({ levels: levels });
  checkZoneBadge(zoneKey, levels);
  touchCompanion();
  return cur;
}

function checkZoneBadge(zoneKey, levels) {
  const zone = ZONES.find(function (z) { return z.key === zoneKey; });
  if (!zone) return;
  const allDone = zone.levels.every(function (l) { return (levels[l.key] || 0) >= 3; });
  if (!allDone) return;
  const map = { wusong: 'b_wugu', firefly: 'b_yinghuo', starlake: 'b_xinghu' };
  if (map[zoneKey]) awardBadge(map[zoneKey]);
}

const EXPLORE_ITEMS = [
  { key: 'breath', image: '/images/icon-bubbles.png', emoji: '🫧', title: '3-4 呼吸练习', subtitle: '三秒进，四秒出', path: '/pages/explore/breath' },
  { key: 'emotion', image: '/images/icon-masks.png', emoji: '🎭', title: '情绪词猜猜', subtitle: '给场景找心情', path: '/pages/explore/emotion-guess' },
  { key: 'personality', image: '/images/icon-mirror.png', emoji: '🪞', title: '性格小测', subtitle: 'MBTI 12 题快测', path: '/pages/explore/personality' },
  { key: 'psy', image: '/images/icon-crystalball.png', emoji: '🔮', title: '趣味心理小测', subtitle: '像小游戏一样认识自己', path: '/pages/explore/psy-game' },
];

const CABIN_IMAGE = '/images/home-cabin-scene.png';
const HEDGEHOG_AVATAR = '/images/hedgehog-avatar.png';
const DEFAULT_AVATAR = '/images/ios-avatar-circle.png';

const ZONES = [
  {
    key: 'wusong', title: '雾凇谷 · 情绪识别', subtitle: '学会叫出情绪的名字', tone: 'ice',
    levels: [
      { key: 'l_face_station', name: '表情气象站', kind: 'solo', progress: 0 },
      { key: 'l_grid_puzzle', name: '九宫格心情拼图', kind: 'solo', progress: 0 },
      { key: 'l_thermo', name: '情绪温度计', kind: 'solo', progress: 0 },
    ],
  },
  {
    key: 'firefly', title: '萤火溪 · 好习惯', subtitle: '把小事变成节奏', tone: 'moss',
    levels: [
      { key: 'l_morning3', name: '晨间三件事', kind: 'solo', progress: 0 },
      { key: 'l_water', name: '喝水提醒大作战', kind: 'solo', progress: 0 },
      { key: 'l_weather_team', name: '情绪天气站（组队）', kind: 'team', progress: 0 },
    ],
  },
  {
    key: 'starlake', title: '星湖湾 · 协作力', subtitle: '一起完成才叫通关', tone: 'lilac',
    levels: [
      { key: 'l_forest_team', name: '合力拼森林', kind: 'team', progress: 0 },
      { key: 'l_relay', name: '星光接力赛', kind: 'solo', progress: 0 },
    ],
  },
];

function zonesWithProgress() {
  const levels = read().levels;
  return ZONES.map(function (z) {
    return Object.assign({}, z, {
      levels: z.levels.map(function (l) {
        return Object.assign({}, l, { progress: levels[l.key] || 0 });
      }),
    });
  });
}

module.exports = {
  getStore, patchStore, subscribeStore, applyRemoteState, initUserDataSync,
  MOOD_OPTIONS, todayStr, monthDiaryCount, todayMood, homeStats,
  touchCompanion, awardBadge, addDiary, deleteDiaries, addWhisper,
  toggleMemory, advanceLevel, EXPLORE_ITEMS, ZONES, zonesWithProgress,
  CABIN_IMAGE, HEDGEHOG_AVATAR, DEFAULT_AVATAR,
};
