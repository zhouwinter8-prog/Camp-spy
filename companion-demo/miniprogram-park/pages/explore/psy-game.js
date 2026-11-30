// 趣味心理小测：4 个情景关，测完生成逐题报告
var store = require('../../utils/store.js');

var SCENES = [
  { q: '走进一间房间，你先注意到？', opts: ['光线的颜色', '有没有人', '桌上的东西'], result: ['视觉型', '社交型', '细节型'], desc: ['你最先捕捉环境氛围', '你最在意场里的人', '你对物件和细节敏锐'] },
  { q: '如果今天是一首歌，它是？', opts: ['轻快的', '安静的', '有点吵的'], result: ['活力满满', '内心平和', '思绪翻涌'], desc: ['今天能量充足', '今天心很静', '今天想法很多'] },
  { q: '捡到一张空白纸条，你会？', opts: ['写点什么', '折成小方块收好', '原地放回去'], result: ['表达型', '收藏型', '随缘型'], desc: ['你想留下痕迹', '你珍惜小东西', '你顺其自然'] },
  { q: '路上遇到一只猫，你会？', opts: ['蹲下来打招呼', '拍张照记下来', '让它先走'], result: ['亲近型', '记录型', '距离感型'], desc: ['你主动又温和', '你爱留存瞬间', '你尊重边界'] },
];

function buildOptions(scene) {
  return scene.opts.map(function (label, i) {
    return { label: label, result: scene.result[i] };
  });
}

function makeProgress(idx) {
  return '第 ' + (idx + 1) + ' / ' + SCENES.length + ' 关';
}

Page({
  data: {
    done: false,
    idx: 0,
    progressText: makeProgress(0),
    questionText: SCENES[0].q,
    options: buildOptions(SCENES[0]),
    resultSummary: '',
    report: [], // { idx, q, pick, result, desc }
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
    var result = e.currentTarget.dataset.result;
    var idx = this.data.idx;
    var scene = SCENES[idx];
    var descIdx = -1;
    for (var i = 0; i < scene.opts.length; i++) {
      if (scene.opts[i] === label) { descIdx = i; break; }
    }

    this._picks = (this._picks || []).concat([{
      q: scene.q,
      pick: label,
      result: result,
      desc: descIdx >= 0 ? scene.desc[descIdx] : '',
    }]);
    store.touchCompanion();

    var next = idx + 1;
    if (next >= SCENES.length) {
      var report = this._picks.map(function (p, i) {
        return { idx: i + 1, q: p.q, pick: p.pick, result: p.result, desc: p.desc };
      });
      var summary = this._picks.map(function (p) { return p.result; }).join(' · ');
      this.setData({
        done: true,
        report: report,
        resultSummary: summary,
      });
    } else {
      this.setData({
        idx: next,
        progressText: makeProgress(next),
        questionText: SCENES[next].q,
        options: buildOptions(SCENES[next]),
      });
    }
  },

  restart: function () {
    this._picks = [];
    this.setData({
      done: false,
      idx: 0,
      progressText: makeProgress(0),
      questionText: SCENES[0].q,
      options: buildOptions(SCENES[0]),
      resultSummary: '',
      report: [],
    });
  },

  back: function () {
    wx.navigateBack();
  },
});
