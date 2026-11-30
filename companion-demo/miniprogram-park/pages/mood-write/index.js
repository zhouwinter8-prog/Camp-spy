// 写日记页：心情手记纸（原生实现）
var store = require('../../utils/store.js');

var WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];

function makeDateLine() {
  var d = new Date();
  return (d.getMonth() + 1) + '月' + d.getDate() + '日 · 星期' + WEEKDAYS[d.getDay()];
}

// 选中态的配色在 JS 里算好，WXML 只做绑定
function buildMoods(moodKey) {
  return store.MOOD_OPTIONS.map(function (m) {
    var active = moodKey === m.key;
    return {
      key: m.key,
      emoji: m.emoji,
      label: m.label,
      active: active,
      bg: active ? m.color : '#f6f3e4',
      fg: active ? '#fdfbee' : '#8a8f7e',
      border: active ? m.color : '#e4e2cd',
    };
  });
}

Page({
  data: {
    dateLine: makeDateLine(),
    location: '',
    weather: '',
    title: '',
    content: '',
    contentLength: 0,
    moodKey: '',
    contentPlaceholder: '此刻你在想什么？',
    moods: buildMoods(''),
  },

  onLoad: function () {
    var self = this;
    this.refresh();
    this.unsubscribe = store.subscribeStore(function () {
      self.refresh();
    });
  },

  onUnload: function () {
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
  },

  refresh: function () {
    var s = store.getStore();
    this.setData({
      location: s.location || '',
      weather: s.weather || '',
    });
  },

  // 标题 / 心情变化会同时影响正文 placeholder、字数与胶囊选中态
  syncDerived: function () {
    var d = this.data;
    this.setData({
      moods: buildMoods(d.moodKey),
      contentLength: d.content.length,
      contentPlaceholder: (d.title || d.moodKey) ? '写下今天的感受…' : '此刻你在想什么？',
    });
  },

  onTitleInput: function (e) {
    this.setData({ title: e.detail.value });
    this.syncDerived();
  },

  onContentInput: function (e) {
    this.setData({ content: e.detail.value });
    this.syncDerived();
  },

  onMoodTap: function (e) {
    var key = e.currentTarget.dataset.key;
    var next = this.data.moodKey === key ? '' : key;
    this.setData({ moodKey: next });
    this.syncDerived();
  },

  submit: function () {
    var moodKey = this.data.moodKey;
    var content = this.data.content || '';
    var title = this.data.title || '';
    if (!moodKey && !content.trim()) {
      wx.showToast({ title: '选个心情或写两句吧', icon: 'none' });
      return;
    }
    store.addDiary(moodKey, content.trim(), title);
    wx.showToast({ title: '记好啦', icon: 'success' });
    setTimeout(function () {
      wx.navigateBack();
    }, 600);
  },
});
