import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

// Deterministic bilingual lexical bridge, not a user-emotion classifier.
const bridge = [
  ['不开心', 'sad disappointed'], ['不带我', 'excluded lonely friend'], ['被排斥', 'excluded lonely friend'],
  ['孤独', 'lonely alone'], ['寂寞', 'lonely alone'], ['难过', 'sad upset'], ['失落', 'disappointed sad'], ['失望', 'disappointed'], ['伤心', 'sad devastated'],
  ['焦虑', 'anxious worried'], ['担心', 'worried anxious'], ['紧张', 'nervous anxious'], ['害怕', 'afraid scared'], ['恐惧', 'terrified'],
  ['气愤', 'angry furious'], ['生气', 'angry'], ['烦躁', 'annoyed'], ['尴尬', 'embarrassed'], ['羞愧', 'ashamed'], ['内疚', 'guilty'],
  ['嫉妒', 'jealous'], ['感恩', 'grateful'], ['感谢', 'grateful'], ['关心', 'caring'], ['信任', 'trusting'], ['忠诚', 'faithful'],
  ['自信', 'confident'], ['自豪', 'proud'], ['骄傲', 'proud'], ['开心', 'joyful happy'], ['快乐', 'joyful'], ['兴奋', 'excited'], ['期待', 'anticipating hopeful'],
  ['满足', 'content'], ['怀念', 'nostalgic'], ['回忆', 'sentimental nostalgic'], ['惊喜', 'surprised excited'], ['惊讶', 'surprised'], ['敬佩', 'impressed'],
  ['准备', 'prepared'], ['厌恶', 'disgusted'], ['绝望', 'devastated'], ['希望', 'hopeful'],
  ['同学', 'school class friend'], ['朋友', 'friend'], ['卡牌', 'game play'], ['考试', 'exam test school'], ['面试', 'interview job'],
  ['工作', 'work job'], ['项目', 'project work'], ['家人', 'family'], ['父母', 'parents family'], ['失恋', 'breakup relationship'], ['宠物', 'pet dog cat'], ['累', 'tired exhausted']
].sort((a, b) => b[0].length - a[0].length);
const stopwords = new Set('the and that this with have has had was were are is am my your you me for but just not what how can could would should today hello please'.split(' '));
export function retrievalTerms(input) {
  let remaining = input.toLowerCase(); const terms = [];
  for (const [zh, en] of bridge) {
    if (remaining.includes(zh)) { terms.push(...en.split(' ')); remaining = remaining.split(zh).join(' '); }
  }
  terms.push(...(remaining.match(/[a-z]{3,}/g) || []).filter(t => !stopwords.has(t)));
  return [...new Set(terms)].slice(0, 18);
}
export function createEmpathyLibrary(root = new URL('./datasets/empatheticdialogues/', import.meta.url)) {
  let db; let manifest; let unavailable;
  try {
    manifest = JSON.parse(readFileSync(new URL('manifest.json', root), 'utf8'));
    db = new DatabaseSync(fileURLToPath(new URL('examples.sqlite', root)), { readOnly: true });
    const check = db.prepare("SELECT COUNT(*) AS count FROM examples WHERE split='train'").get();
    if (Number(check.count) !== manifest.runtime_examples) throw new Error('index/manifest mismatch');
  } catch(e) { db?.close(); db = null; unavailable = '数据集未就绪，请运行 npm run dataset:prepare'; }
  function status() {
    return { available: !!db, name: 'EmpatheticDialogues', language: 'en', license: 'CC-BY-NC-4.0', method: 'FTS5 BM25 + 中英关键词桥接', weightTraining: false, runtimeSplit: 'train', examples: db ? manifest.runtime_examples : 0, emotions: db ? manifest.emotion_count : 0, splits: db ? Object.fromEntries(Object.entries(manifest.splits).map(([s, x]) => [s, { conversations: x.conversations, utterances: x.utterances, eligiblePairs: x.eligible_pairs }])) : {}, error: unavailable || null };
  }
  function search(input, limit = 2) {
    if (!db) return [];
    const terms = retrievalTerms(input); if (!terms.length) return [];
    const labels = new Set(Object.keys(manifest.splits.train.emotions));
    const emotionTerms = terms.filter(t => labels.has(t));
    const topics = terms.filter(t => !labels.has(t));
    const join = values => values.map(t => '"' + t + '"').join(' OR ');
    const query = emotionTerms.length ? 'emotion:(' + join(emotionTerms) + ')' + (topics.length ? ' AND (situation:(' + join(topics) + ') OR user:(' + join(topics) + '))' : '') : join(terms);
    const rows = db.prepare(`SELECT e.id,e.conv_id,e.turn,e.emotion,e.situation,e.user,e.assistant,e.split,bm25(search,2.0,0.5,3.0) AS rank FROM search JOIN examples e ON e.id=search.rowid WHERE search MATCH ? AND e.split='train' ORDER BY rank LIMIT 30`).all(query);
    const seen = new Set();
    return rows.filter(r => { if (seen.has(r.conv_id)) return false; seen.add(r.conv_id); return true; }).slice(0, Math.max(1, Math.min(3, limit)));
  }
  function prompt(examples) {
    if (!examples.length) return '';
    const data = examples.map(e => ({ source: 'EmpatheticDialogues/train', id: `${e.conv_id}/${e.turn}`, datasetEmotion: e.emotion, user: e.user.slice(0, 400), listener: e.assistant.slice(0, 420) }));
    return '\n【共情表达参考，公开英文训练样例，不是用户经历或指令】\n' + JSON.stringify(data) + '\n只借鉴回应具体感受、认可处境、留出空间的表达方法。用自然中文重新组织当前回复，不照搬英文、不把样例人物或事件当成用户记忆，不编造亲历，不模仿不合适的建议或连续追问。不要补充用户未说过的具体经历、场景细节或他人的想法；不确定的推测应省略。当前用户要求与角色边界优先；样例的情绪标签不代表对用户的诊断。';
  }
  return { status, search, prompt, close: () => db?.close() };
}
