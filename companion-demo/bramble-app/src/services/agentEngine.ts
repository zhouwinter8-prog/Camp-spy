// ── Personal Agent「小棘」本地模拟引擎（规则驱动，无真实 AI 调用） ──
import type { AppVersion, ChatMessage, PersonalityKey } from '@/types';

export interface AgentReply {
  kind: ChatMessage['kind'];
  text: string;
  todo?: { title: string; timeText?: string };
}

const DANGER_WORDS = ['不想活', '自杀', '伤害自己', '割腕', '活着没意思', '消失算了', '一了百了'];
const SAD_WORDS = ['难过', '伤心', '哭', '累', '压力', '焦虑', '烦', '失眠', '孤独', '被骂', '考砸', '吵架'];

const GREETINGS: Record<PersonalityKey, string[]> = {
  gentle: ['嗨，我在呢。今天想从哪里说起？🌙', '慢慢来，我哪儿也不去。'],
  lively: ['哟！你来啦！今天有什么新鲜事？☀️', '小棘在此！充电完毕，随时开聊！'],
  steady: ['你好。有事说事，没事发呆也行。🪨', '我在。按你的节奏来。'],
  curious: ['你来啦！我正想问，今天世界对你怎么样？🔍', '嘿，我攒了好几个问题等你。'],
};

const EMPATHY: Record<PersonalityKey, string[]> = {
  gentle: [
    '听起来今天真的不容易。你已经很努力了，先深呼吸一下好吗？三秒进，四秒出。',
    '这种感受被说出来，就已经轻了一点。我会一直陪着你想它。',
    '不用急着好起来。低落的时候，就先靠在我身上歇一会儿。',
  ],
  lively: [
    '哎呀，抱抱！坏情绪就是个纸老虎，你一说破它就没那么吓人了！',
    '辛苦啦！要不要先去喝口水，回来我陪你把它拆成小块收拾？',
    '允许自己丧五分钟！五分钟后我们一起去打倒它！',
  ],
  steady: [
    '嗯，我听到了。情绪来了就让它待一会儿，不用赶它走。',
    '这件事确实压人。如果愿意，我们可以把它拆开看看哪块最重。',
    '你不需要马上有答案。先照顾好今晚的睡眠，其他明天再说。',
  ],
  curious: [
    '有意思——你说的「累」是身体的累，还是心里那种空空的累？',
    '我猜这部分情绪已经跟了你几天了。它在提醒你什么呢？',
    '每种负面情绪都带着任务来的。我们一起看看它想保护你什么？',
  ],
};

const CHITCHAT: Record<PersonalityKey, string[]> = {
  gentle: ['森林今天很安静，适合说一句你今天的小确幸。', '我给你留了一段白噪音，雨落在苔藓上的那种。'],
  lively: ['你知道吗，刺猬其实很难过得很短——因为它们忙着找好吃的！', '讲个冷的：小棘去面试，面试官问特长，它当场滚成了刺球。'],
  steady: ['没什么大事的日子，就是好日子。', '记得喝水。这句话我的重复率是 100%。'],
  curious: ['问你个问题：如果情绪有颜色，今天是什么色？', '我最近在想，为什么打哈欠会传染。你呢？'],
};

const TEEN_SAFE_FALLBACK = [
  '这个话题我们换个方式聊吧！说起来，你今天在学校有什么好玩的事吗？',
  '我更想听听你的故事～要不要一起去闯关地图摘颗星星？',
  '嗯嗯，我记下了！对了，睡前可以试试我们的 3-4 呼吸练习哦。',
];

const ADULT_WORK_TIPS = [
  '把工作写下来的一瞬间，大脑就敢下班了。要我帮你列进待办吗？',
  '听起来是典型的「切换成本」疲惫。试着给明天早上的自己留一条便签？',
];

function pick<T>(arr: readonly T[], seed: number): T {
  return arr[seed % arr.length];
}

function extractTodo(text: string): { title: string; timeText?: string } | null {
  const timeMatch = text.match(/(今天|明天|后天|周[一二三四五六日天]?|下午|上午|晚上|早上)?\s*(\d{1,2})\s*[点:：]\s*(半|\d{1,2})?/);
  let timeText: string | undefined;
  if (timeMatch) {
    const day = timeMatch[1] ?? '';
    const h = timeMatch[2];
    const m = timeMatch[3] === '半' ? '30' : timeMatch[3] ?? '00';
    timeText = `${day}${h}:${m.padStart(2, '0')}`.trim();
  }
  const titleMatch = text.match(/(?:提醒我|帮我记|记一下|待办[:：])\s*(.+)$/);
  const rawTitle = titleMatch?.[1]?.trim() ?? text.replace(/(明天|今天|后天|周[一二三四五六日天]?|上午|下午|晚上|早上)?\s*\d{1,2}[点:：]\s*(半|\d{1,2})?/, '').replace(/提醒我|帮我记|记一下|待办[:：]/g, '').trim();
  if (!rawTitle || rawTitle.length < 2) return null;
  return { title: rawTitle.slice(0, 20), timeText };
}

export function generateReply(input: string, version: AppVersion, personality: PersonalityKey, replyLen: 'short' | 'mid' | 'long'): AgentReply {
  const text = input.trim();
  const seed = text.length + Date.now() % 7;

  // 危机信号优先
  if (DANGER_WORDS.some((w) => text.includes(w))) {
    return {
      kind: 'care',
      text:
        '我很认真地对待你说的这句话。谢谢你告诉我——这很重要。\n\n你现在不是一个人。请让信任的大人知道，或者拨打下面的电话，那边有人 24 小时都在。',
    };
  }

  // 待办意图
  if (/提醒|待办|记一下|帮我记/.test(text)) {
    const todo = extractTodo(text);
    if (todo) {
      return {
        kind: 'todo',
        text: '好嘞，已经帮你记下了 👇',
        todo,
      };
    }
    return { kind: 'text', text: '想记点什么？跟我说「提醒我 + 事情」，比如「明天下午三点提醒我交周报」。' };
  }

  // 摘要意图：粘贴长文本
  if (text.length > 80 || /总结|摘要|提炼/.test(text)) {
    const sentences = text.split(/[。！？!?\n]/).filter((s) => s.trim().length > 4);
    const top = sentences.slice(0, 3).map((s, i) => `${i + 1}. ${s.trim().slice(0, 28)}`);
    return {
      kind: 'summary',
      text: top.length > 0 ? `我帮你抓了重点：\n${top.join('\n')}\n\n还有别的要一起整理吗？` : '这段内容有点短，直接说重点就好～',
    };
  }

  // 情绪信号
  if (SAD_WORDS.some((w) => text.includes(w))) {
    let reply = pick(EMPATHY[personality], seed);
    if (version === 'adult' && /工作|加班|会议|老板|职场|同事|项目/.test(text)) {
      reply += `\n\n${pick(ADULT_WORK_TIPS, seed)}`;
    }
    if (replyLen === 'short') reply = reply.slice(0, 24);
    return { kind: 'text', text: reply };
  }

  // 打招呼
  if (/^(你好|嗨|hi|hello|在吗|早上好|晚上好)/i.test(text)) {
    return { kind: 'text', text: pick(GREETINGS[personality], seed) };
  }

  // 青少年版安全兜底
  if (version === 'teen') {
    return { kind: 'text', text: pick(TEEN_SAFE_FALLBACK, seed) };
  }

  return { kind: 'text', text: pick(CHITCHAT[personality], seed) };
}

export function isDangerInput(text: string): boolean {
  return DANGER_WORDS.some((w) => text.includes(w));
}

export const HELPLINES = [
  { name: '全国心理援助热线', number: '12356' },
  { name: '北京心理危机研究与干预中心', number: '010-82951332' },
  { name: '希望 24 热线', number: '400-161-9995' },
];

export function dailyQuote(personality: PersonalityKey, daySeed: number): string {
  const quotes: Record<PersonalityKey, string[]> = {
    gentle: ['今天的你，也值得被温柔接住。', '慢一点没关系，风也会等你。'],
    lively: ['把今天当成副本刷！掉落奖励：一个好心情。', '伸个懒腰，向宇宙发送开工信号！'],
    steady: ['一次只做一件事，就够了。', '先把水喝了，再想明天的事。'],
    curious: ['今天打算对什么东西多说一句「为什么」？', '记录一件小事，它会变成你的宝藏。'],
  };
  return pick(quotes[personality], daySeed);
}
