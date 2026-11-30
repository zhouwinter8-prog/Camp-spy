// 首页：问候语 / 今日状态 / 三列数据 / 写日记 / 2x2 探索卡片
const store = require('../../utils/store.js');

const DEFAULT_AVATAR = store.DEFAULT_AVATAR;

Page({
  data: {
    nickname: '',
    avatar: DEFAULT_AVATAR,
    wearing: '',
    companionDays: 0,
    monthCount: 0,
    moodText: '—',
    exploreItems: store.EXPLORE_ITEMS,
  },

  onLoad: function () {
    const self = this;
    // 数据层变化（含云端同步）时自动刷新
    this.unsubscribe = store.subscribeStore(function () {
      self.refresh();
    });
    this.refresh();
  },

  onShow: function () {
    this.refresh();
  },

  onUnload: function () {
    if (typeof this.unsubscribe === 'function') {
      this.unsubscribe();
    }
  },

  refresh: function () {
    const stats = store.homeStats();
    const s = store.getStore();
    this.setData({
      // WXML 不支持 ||，兜底文案在 JS 里算好
      nickname: s.nickname || '未命名旅人',
      avatar: s.avatar || DEFAULT_AVATAR,
      wearing: s.wearing || '',
      companionDays: stats.companionDays,
      monthCount: stats.monthCount,
      moodText: stats.moodLabel === '还没记心情' ? '—' : stats.moodLabel,
    });
  },

  goProfile: function () {
    wx.navigateTo({ url: '/pages/profile/index' });
  },

  goMoodWrite: function () {
    wx.navigateTo({ url: '/pages/mood-write/index' });
  },

  goExplore: function (e) {
    const path = e.currentTarget.dataset.path;
    if (path) {
      wx.navigateTo({ url: path });
    }
  },
});
