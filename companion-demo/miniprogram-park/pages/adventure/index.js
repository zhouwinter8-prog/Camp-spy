// 闯关地图页：三个主题区横幅 + 关卡卡片网格
var store = require('../../utils/store.js');

var TONE_BG = {
  ice: '#7ba3b0',
  moss: '#7fa05a',
  lilac: '#8f7a99',
};

// 三颗进度点，已完成的点亮
function buildDots(progress) {
  var dots = [];
  for (var i = 0; i < 3; i++) {
    dots.push({ key: 'd' + i, color: i < progress ? '#55743a' : '#ddd8c4' });
  }
  return dots;
}

Page({
  data: {
    zones: [],
  },

  onLoad: function () {
    var self = this;
    this.unsubscribe = store.subscribeStore(function () {
      self.refresh();
    });
    this.refresh();
  },

  onShow: function () {
    this.refresh();
  },

  onUnload: function () {
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
  },

  refresh: function () {
    var zones = store.zonesWithProgress().map(function (z) {
      var toneBg = TONE_BG[z.tone] || TONE_BG.ice;
      return {
        key: z.key,
        title: z.title,
        subtitle: z.subtitle,
        toneBg: toneBg,
        levels: (z.levels || []).map(function (l) {
          return {
            key: l.key,
            name: l.name,
            icon: l.kind === 'solo' ? '🌲' : '👥',
            borderColor: toneBg,
            dots: buildDots(l.progress || 0),
          };
        }),
      };
    });
    this.setData({ zones: zones });
  },

  // 关卡卡点击 → 进入关卡详情
  goLevel: function (e) {
    var zone = e.currentTarget.dataset.zone;
    var level = e.currentTarget.dataset.level;
    wx.navigateTo({
      url: '/pages/level/index?zone=' + zone + '&level=' + level,
    });
  },
});
