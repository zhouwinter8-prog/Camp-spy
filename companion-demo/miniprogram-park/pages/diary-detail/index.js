// 日记详情页：查看 / 编辑 / 删除某一篇日记
var store = require('../../utils/store.js');
var dialog = require('../../utils/dialog.js');

// 选中态配色在 JS 里算好，WXML 只做绑定（与 mood-write 一致）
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

function moodOf(key) {
  var list = store.MOOD_OPTIONS;
  for (var i = 0; i < list.length; i++) {
    if (list[i].key === key) return list[i];
  }
  return null;
}

Page({
  data: {
    diaryId: '',
    notFound: false,
    editing: false,
    confirmDelete: false,
    // 查看态
    dateText: '',
    viewMoodKey: '',
    moodEmoji: '',
    moodLabel: '',
    title: '',
    content: '',
    // 编辑态
    moods: buildMoods(''),
    editTitle: '',
    editContent: '',
    editContentLength: 0,
    editMoodKey: '',
  },

  onLoad: function (options) {
    var self = this;
    this.setData({ diaryId: options.id || '' });
    this.unsubscribe = store.subscribeStore(function () {
      self.refresh();
    });
    this.refresh();
  },

  onUnload: function () {
    if (this._confirmTimer) clearTimeout(this._confirmTimer);
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
  },

  refresh: function () {
    var s = store.getStore();
    var diaries = s.diaries || [];
    var id = this.data.diaryId;
    var found = null;
    for (var i = 0; i < diaries.length; i++) {
      if (diaries[i].id === id) { found = diaries[i]; break; }
    }
    if (!found) {
      this.setData({ notFound: true });
      return;
    }
    var mood = moodOf(found.moodKey);
    this.setData({
      notFound: false,
      dateText: found.date + ' 的日记',
      viewMoodKey: found.moodKey || '',
      moodEmoji: mood ? mood.emoji : '🍃',
      moodLabel: mood ? mood.label : '已记录',
      title: found.title || '',
      content: found.content || '',
    });
  },

  openEdit: function () {
    var d = this.data;
    if (this._confirmTimer) { clearTimeout(this._confirmTimer); this._confirmTimer = null; }
    this.setData({
      confirmDelete: false,
      editing: true,
      editTitle: d.title || '',
      editContent: d.content || '',
      editMoodKey: d.viewMoodKey || '',
    });
    this.syncEditDerived();
  },

  cancelEdit: function () {
    this.setData({ editing: false });
  },

  syncEditDerived: function () {
    this.setData({
      moods: buildMoods(this.data.editMoodKey),
      editContentLength: (this.data.editContent || '').length,
    });
  },

  onMoodTap: function (e) {
    var key = e.currentTarget.dataset.key;
    this.setData({ editMoodKey: this.data.editMoodKey === key ? '' : key });
    this.syncEditDerived();
  },

  onTitleInput: function (e) {
    this.setData({ editTitle: e.detail.value });
  },

  onContentInput: function (e) {
    this.setData({ editContent: e.detail.value });
    this.syncEditDerived();
  },

  save: function () {
    var moodKey = this.data.editMoodKey;
    var content = (this.data.editContent || '').trim();
    var title = (this.data.editTitle || '').trim();
    if (!moodKey && !content) {
      wx.showToast({ title: '选个心情或写两句吧', icon: 'none' });
      return;
    }
    var id = this.data.diaryId;
    var s = store.getStore();
    var next = (s.diaries || []).map(function (d) {
      if (d.id !== id) return d;
      return Object.assign({}, d, {
        moodKey: moodKey || '',
        title: title ? title : undefined,
        content: content,
      });
    });
    store.patchStore({ diaries: next });
    wx.showToast({ title: '已保存', icon: 'success' });
    this.setData({ editing: false });
    this.refresh();
  },

  remove: function () {
    var self = this;
    var id = this.data.diaryId;
    var doDelete = function () {
      store.deleteDiaries([id]);
      wx.showToast({ title: '已删除', icon: 'success' });
      setTimeout(function () { wx.navigateBack(); }, 400);
    };
    // 无原生弹窗（模拟器降级环境）：页面内二次确认
    var fallback = function () {
      if (!self.data.confirmDelete) {
        self.setData({ confirmDelete: true });
        wx.showToast({ title: '再点一次「删除」确认', icon: 'none' });
        if (self._confirmTimer) clearTimeout(self._confirmTimer);
        self._confirmTimer = setTimeout(function () {
          self.setData({ confirmDelete: false });
        }, 3000);
        return;
      }
      if (self._confirmTimer) { clearTimeout(self._confirmTimer); self._confirmTimer = null; }
      doDelete();
    };
    // 真机：微信原生确认弹窗
    dialog.confirmDelete({
      title: '确认删除',
      content: '删除这篇日记后无法恢复。',
      confirmText: '删除',
      onConfirm: doDelete,
      onFallback: fallback,
    });
  },
});
