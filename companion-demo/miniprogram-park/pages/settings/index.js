// 设置页：昵称内联编辑 + 只读信息行 + 返回
var store = require('../../utils/store.js');

Page({
  data: {
    nickname: '未设置',
    editing: false,
    draft: '',
    aboutValue: '有心理学量表打底，仅供趣味探索',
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
    var name = store.getStore().nickname || '';
    this.setData({
      nickname: name || '未设置',
      // 编辑中保留草稿，避免外部同步覆盖输入
      draft: this.data.editing ? this.data.draft : name,
    });
  },

  startEdit: function () {
    this.setData({
      editing: true,
      draft: store.getStore().nickname || '',
    });
  },

  onDraftInput: function (e) {
    this.setData({ draft: e.detail.value });
  },

  saveName: function () {
    var value = (this.data.draft || '').trim();
    if (value) store.patchStore({ nickname: value });
    this.setData({ editing: false });
  },

  goBack: function () {
    wx.navigateBack();
  },
});
