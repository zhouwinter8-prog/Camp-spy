// 编辑资料：头像（轻点头像用微信头像）+ 昵称（微信昵称快捷填充）+ 保存
var store = require('../../utils/store.js');
var cloudApi = require('../../utils/cloud.js');

var DEFAULT_AVATAR = store.DEFAULT_AVATAR;

Page({
  data: {
    avatar: DEFAULT_AVATAR,
    nickname: '',
    isWechat: false, // 已绑定微信才能使用微信头像/昵称能力
  },

  onLoad: function () {
    this.applyStore();
    var self = this;
    this.unsubscribe = store.subscribeStore(function () {
      // 用户已开始编辑时不覆盖草稿，避免云端同步把输入重置
      if (!self.dirty) self.applyStore();
    });
    this.unsubscribeAuth = cloudApi.subscribeAuthState(function (user) {
      self.setData({ isWechat: !!(user && (user.id || user.sub)) });
    });
  },

  onUnload: function () {
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
    if (typeof this.unsubscribeAuth === 'function') this.unsubscribeAuth();
  },

  applyStore: function () {
    var s = store.getStore();
    this.setData({
      avatar: s.avatar || DEFAULT_AVATAR,
      nickname: s.nickname || '',
    });
  },

  /** 临时文件会话结束就失效，先落到用户目录再入库 */
  persistAvatar: function (tempPath) {
    try {
      var fsm = wx.getFileSystemManager && wx.getFileSystemManager();
      if (fsm && typeof fsm.saveFileSync === 'function') {
        var saved = fsm.saveFileSync(tempPath);
        if (saved && saved.savedFilePath) return saved.savedFilePath;
        if (typeof saved === 'string' && saved) return saved;
      }
    } catch (e) {}
    return tempPath;
  },

  /** 已绑定微信：点击头像触发微信官方「使用你的微信头像」选择 */
  onChooseAvatar: function (e) {
    var url = e && e.detail && e.detail.avatarUrl;
    if (!url) return;
    this.dirty = true;
    this.setData({ avatar: this.persistAvatar(url) });
  },

  /** 游客点击头像：提示先绑定微信（原生弹窗不可用时降级为 toast） */
  onAvatarNeedLogin: function () {
    var modalUsable = false;
    try {
      modalUsable = typeof wx.showModal === 'function' && !wx.showModal.__wbStub;
    } catch (e) {}
    if (modalUsable) {
      wx.showModal({
        title: '尚未绑定微信',
        content: '绑定微信后，可以使用你的微信头像和昵称',
        confirmText: '知道了',
        showCancel: false,
      });
    } else {
      wx.showToast({ title: '绑定微信后可使用微信头像', icon: 'none' });
    }
  },

  onNicknameInput: function (e) {
    this.dirty = true;
    this.setData({ nickname: e.detail.value });
  },

  save: function () {
    var name = (this.data.nickname || '').trim();
    if (!name) {
      wx.showToast({ title: '昵称不能为空', icon: 'none' });
      return;
    }
    store.patchStore({ nickname: name, avatar: this.data.avatar });
    this.dirty = false;
    wx.showToast({ title: '已保存', icon: 'success' });
    setTimeout(function () {
      wx.navigateBack();
    }, 600);
  },
});
