// 性格小测（MBTI）：12 题 × 4 维度（E/I、S/N、T/F、J/P），每维度 3 题
// 结果：四字母类型 + 昵称 + 维度倾向条 + 逐题回顾报告
var store = require('../../utils/store.js');

var QUESTIONS = [
  // E / I 外向-内向
  { q: '参加聚会一会儿之后，你通常？', a: ['越玩越有劲', '想找地方安静会儿'], dim: 0 },
  { q: '遇到开心的事，你会？', a: ['马上想告诉别人', '自己先回味很久'], dim: 0 },
  { q: '长假更愿意怎么过？', a: ['约朋友到处走走', '在家做喜欢的事'], dim: 0 },
  // S / N 实感-直觉
  { q: '回忆一段旅行，你更容易想起？', a: ['具体的画面和细节', '当时的感觉和联想'], dim: 1 },
  { q: '学习新东西，你偏好？', a: ['按步骤一步步来', '先看整体再自己琢磨'], dim: 1 },
  { q: '别人更可能说你？', a: ['脚踏实地', '脑洞很大'], dim: 1 },
  // T / F 思考-情感
  { q: '朋友向你倾诉烦恼，你的第一反应？', a: ['帮忙分析解决办法', '先安慰他的心情'], dim: 2 },
  { q: '做决定时你更看重？', a: ['逻辑和利弊', '感受和价值观'], dim: 2 },
  { q: '看到争论，你更容易站在？', a: ['讲道理的一方', '讲情面的一方'], dim: 2 },
  // J / P 判断-知觉
  { q: '出门旅行前，你会？', a: ['做好详细计划', '随兴所至'], dim: 3 },
  { q: '待办清单上的事，你通常？', a: ['提前完成才安心', '到跟前才动手'], dim: 3 },
  { q: '面对突然的行程变化，你？', a: ['会有点不安', '觉得挺刺激'], dim: 3 },
];

// 每个维度：两个字母（选项 A / B 各对应一个）
var DIMS = [
  { left: 'E', right: 'I', name: '外向 / 内向', leftDesc: '你从人和事里充电，热闹是你的燃料。', rightDesc: '你从安静里充电，独处是你的整理时间。' },
  { left: 'S', right: 'N', name: '实感 / 直觉', leftDesc: '你相信看得见摸得着的信息。', rightDesc: '你更喜欢联想和可能性。' },
  { left: 'T', right: 'F', name: '思考 / 情感', leftDesc: '你习惯先讲道理，再谈感情。', rightDesc: '你会先照顾感受，再解决问题。' },
  { left: 'J', right: 'P', name: '判断 / 知觉', leftDesc: '你喜欢把事情安排妥当，心里才踏实。', rightDesc: '你喜欢留有余地，惊喜常在计划外。' },
];

var TYPE_NAMES = {
  ISTJ: '严谨的检查者', ISFJ: '温暖的守护者', INFJ: '理想的引路人', INTJ: '独立的战略家',
  ISTP: '冷静的工匠', ISFP: '敏感的艺术家', INFP: '忠实的调停者', INTP: '好奇的思想家',
  ESTP: '灵活的冒险家', ESFP: '热情的表演者', ENFP: '奔放的启发者', ENTP: '机智的辩论家',
  ESTJ: '果断的管理者', ESFJ: '热心的东道主', ENFJ: '温暖的引导者', ENTJ: '天生的指挥官',
};

function buildOptions(question) {
  return question.a.map(function (label) { return { label: label }; });
}

function makeProgress(idx) {
  return '第 ' + (idx + 1) + ' / ' + QUESTIONS.length + ' 题';
}

Page({
  data: {
    done: false,
    idx: 0,
    answers: [], // { q, pick, pole }
    progressText: makeProgress(0),
    questionText: QUESTIONS[0].q,
    options: buildOptions(QUESTIONS[0]),
    // 结果
    resultType: '',
    resultName: '',
    resultDesc: '',
    dimBars: [],   // { name, left, right, leftCount, rightCount, leftPercent }
    reviews: [],   // { idx, q, pick, pole, poleDesc }
  },

  onLoad: function () {
    var self = this;
    this.unsubscribe = store.subscribeStore(function () {});
  },

  onUnload: function () {
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
  },

  pick: function (e) {
    var label = e.currentTarget.dataset.label;
    var idx = this.data.idx;
    var question = QUESTIONS[idx];
    var dim = DIMS[question.dim];
    var pole = label === question.a[0] ? dim.left : dim.right;
    var poleDesc = pole === dim.left ? dim.leftDesc : dim.rightDesc;

    var answers = this.data.answers.concat([{ q: question.q, pick: label, pole: pole, poleDesc: poleDesc }]);
    store.touchCompanion();
    if (idx === 0) store.awardBadge('b_mirror');

    var next = idx + 1;
    if (next >= QUESTIONS.length) {
      this.setData({ answers: answers });
      this.showReport(answers);
    } else {
      this.setData({
        answers: answers,
        idx: next,
        progressText: makeProgress(next),
        questionText: QUESTIONS[next].q,
        options: buildOptions(QUESTIONS[next]),
      });
    }
  },

  showReport: function (answers) {
    // 四字母类型：每维度取 3 题中占多的字母
    var counts = DIMS.map(function (dim, di) {
      var left = 0;
      answers.forEach(function (a, ai) {
        if (QUESTIONS[ai].dim === di && a.pole === dim.left) left++;
      });
      return { left: left, right: 3 - left };
    });
    var type = counts.map(function (c, i) {
      return c.left >= c.right ? DIMS[i].left : DIMS[i].right;
    }).join('');
    var typeName = TYPE_NAMES[type] || '';

    var dimBars = DIMS.map(function (dim, i) {
      var left = counts[i].left;
      return {
        name: dim.name,
        left: dim.left, right: dim.right,
        leftCount: left, rightCount: 3 - left,
        leftPercent: Math.round((left / 3) * 100),
        leftStrong: left > 1, rightStrong: left < 2,
      };
    });

    var reviews = answers.map(function (a, i) {
      return { idx: i + 1, q: a.q, pick: a.pick, pole: a.pole, poleDesc: a.poleDesc };
    });

    this.setData({
      done: true,
      resultType: type,
      resultName: typeName,
      dimBars: dimBars,
      reviews: reviews,
    });
  },

  restart: function () {
    this.setData({
      done: false,
      idx: 0,
      answers: [],
      progressText: makeProgress(0),
      questionText: QUESTIONS[0].q,
      options: buildOptions(QUESTIONS[0]),
      resultType: '', resultName: '', dimBars: [], reviews: [],
    });
  },

  back: function () {
    wx.navigateBack();
  },
});
