// 我的徽章墙：纯展示，无点击
var store = require('../../utils/store.js');

Page({
  data: {
    countText: '',
    total: 0,
    badges: [],
  },

  onLoad: function () {
    var self = this;
    this.unsubscribe = store.subscribeStore(function () {
      self.refresh();
    });
    this.refresh();
  },

  onUnload: function () {
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
  },

  refresh: function () {
    var raw = store.getStore().badges || [];
    var earnedCount = 0;

    var badges = raw.map(function (b) {
      if (b.earned) earnedCount++;
      return {
        key: b.key,
        name: b.name,
        desc: b.desc,
        icon: b.earned ? b.emoji : '🔒',
        circleBg: b.earned ? '#f3ecd8' : '#ecead9',
        iconFilter: b.earned ? 'none' : 'grayscale(1)',
        pillBg: b.earned ? 'rgba(90, 122, 60, 0.12)' : 'rgba(138, 143, 126, 0.12)',
        pillColor: b.earned ? '#5a7a3c' : '#8a8f7e',
        pillText: b.earned ? '已获得' : '未解锁',
      };
    });

    this.setData({
      countText: '已获得 ' + earnedCount + ' / ' + raw.length + ' 枚',
      total: raw.length,
      badges: badges,
    });
  },
});
