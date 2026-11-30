// 3-4 呼吸练习：吸 3 秒 / 呼 4 秒，满 3 轮授予徽章
var store = require('../../utils/store.js');

Page({
  data: {
    phaseText: '吸 ——',
    rounds: 0,
  },

  onLoad: function () {
    var self = this;
    // 本页只写入 store（徽章 / 陪伴天数），无展示数据需要刷新
    this.unsubscribe = store.subscribeStore(function () {});
    this._phase = 'in';
    this.schedule();
  },

  onUnload: function () {
    if (this._timer) {
      clearTimeout(this._timer);
      this._timer = null;
    }
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
  },

  // 吸呼时长不同，用递归 setTimeout 按 phase 切换
  schedule: function () {
    var self = this;
    var next = this._phase === 'in' ? 'out' : 'in';
    var duration = (this._phase === 'in' ? 3 : 4) * 1000;
    this._timer = setTimeout(function () {
      if (next === 'in') {
        var rounds = self.data.rounds + 1;
        self.setData({ rounds: rounds });
        if (rounds >= 3) {
          store.awardBadge('b_breath');
          store.touchCompanion();
        }
      }
      self._phase = next;
      self.setData({ phaseText: next === 'in' ? '吸 ——' : '呼 ——' });
      self.schedule();
    }, duration);
  },

  quit: function () {
    wx.navigateBack();
  },
});
