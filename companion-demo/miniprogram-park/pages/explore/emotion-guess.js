// 情绪词猜猜：给场景找心情，5 题计分，测完生成逐题报告
var store = require('../../utils/store.js');

var QUESTIONS = [
  { scene: '周五下班前，老板临时加了一个活儿。', answer: 'angry' },
  { scene: '朋友悄悄给你塞了一块小蛋糕。', answer: 'wow' },
  { scene: '周末早晨，阳光洒在窗台上。', answer: 'calm' },
  { scene: '连续加班一周后的第一个清晨。', answer: 'tired' },
  { scene: '和好久不见的人聊到深夜。', answer: 'sunny' },
];

// 选中后：正确答案主色、错误选项 destructive 色，class 在 JS 算好
function buildOptions(question, picked) {
  return store.MOOD_OPTIONS.map(function (m) {
    var isPicked = picked === m.key;
    var isAnswer = !!picked && m.key === question.answer;
    var cls = isAnswer ? 'guess-pill-answer' : isPicked ? 'guess-pill-wrong' : 'guess-pill-normal';
    return { key: m.key, emoji: m.emoji, label: m.label, cls: cls };
  });
}

function moodOf(key) {
  var list = store.MOOD_OPTIONS;
  for (var i = 0; i < list.length; i++) {
    if (list[i].key === key) return list[i];
  }
  return null;
}

Page({
  data: {
    done: false,
    idx: 0,
    picked: null,
    score: 0,
    progressText: '第 1 / 5 题',
    sceneText: QUESTIONS[0].scene,
    scoreText: '',
    options: buildOptions(QUESTIONS[0], null),
    report: [], // { idx, scene, pickedText, answerText, correct }
  },

  onLoad: function () {
    var self = this;
    this.unsubscribe = store.subscribeStore(function () {});
  },

  onUnload: function () {
    if (this._timer) {
      clearTimeout(this._timer);
      this._timer = null;
    }
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
  },

  pick: function (e) {
    if (this.data.picked) return;
    var key = e.currentTarget.dataset.key;
    var idx = this.data.idx;
    var question = QUESTIONS[idx];
    var score = this.data.score + (key === question.answer ? 1 : 0);

    // 记录本题作答，供报告使用
    var pickedMood = moodOf(key);
    var answerMood = moodOf(question.answer);
    this._answers = (this._answers || []).concat([{
      scene: question.scene,
      pickedText: pickedMood ? pickedMood.emoji + ' ' + pickedMood.label : key,
      answerText: answerMood ? answerMood.emoji + ' ' + answerMood.label : question.answer,
      correct: key === question.answer,
    }]);

    this.setData({
      picked: key,
      score: score,
      options: buildOptions(question, key),
    });
    store.touchCompanion();

    var self = this;
    this._timer = setTimeout(function () {
      var next = self.data.idx + 1;
      if (next >= QUESTIONS.length) {
        var report = self._answers.map(function (a, i) {
          return { idx: i + 1, scene: a.scene, pickedText: a.pickedText, answerText: a.answerText, correct: a.correct };
        });
        self.setData({
          done: true,
          scoreText: '猜对 ' + score + '/' + QUESTIONS.length,
          report: report,
        });
      } else {
        self.setData({
          idx: next,
          picked: null,
          progressText: '第 ' + (next + 1) + ' / ' + QUESTIONS.length + ' 题',
          sceneText: QUESTIONS[next].scene,
          options: buildOptions(QUESTIONS[next], null),
        });
      }
    }, 700);
  },

  restart: function () {
    this._answers = [];
    this.setData({
      done: false,
      idx: 0,
      picked: null,
      score: 0,
      progressText: '第 1 / 5 题',
      sceneText: QUESTIONS[0].scene,
      scoreText: '',
      options: buildOptions(QUESTIONS[0], null),
      report: [],
    });
  },

  back: function () {
    wx.navigateBack();
  },
});
