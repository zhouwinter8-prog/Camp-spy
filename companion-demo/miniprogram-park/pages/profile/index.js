// 个人中心：资料卡 / 徽章墙入口 / 微信绑定 / 退出登录 / 返回首页
var store = require('../../utils/store.js');
var cloudApi = require('../../utils/cloud.js');

var DEFAULT_AVATAR = store.DEFAULT_AVATAR;

// 冷启动跳过登录页用的进入标记，退出登录时要清掉
var ENTERED_KEY = 'xiaoli_entered_v1';

Page({
  data: {
    avatar: DEFAULT_AVATAR,
    nickname: '未命名旅人',
    metaText: '',
    badgeHint: '0 枚已获得',
    isGuest: null, // true = 未绑定微信的游客；null = 判定中（两个入口都不显示，防闪烁）
    binding: false,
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

  onShow: function () {
    this.refresh();
  },

  refresh: function () {
    var self = this;
    var s = store.getStore();
    var badges = s.badges || [];
    var earned = 0;
    for (var i = 0; i < badges.length; i++) {
      if (badges[i].earned) earned++;
    }
    this.setData({
      avatar: s.avatar || DEFAULT_AVATAR,
      nickname: s.nickname || '未命名旅人',
      badgeHint: earned + ' 枚已获得',
    });
    this.refreshIdentity();
  },

  /** 按微信会话判断游客 / 已绑定，并更新绑定状态文案 */
  refreshIdentity: function () {
    var self = this;
    cloudApi.getCurrentUser().then(function (user) {
      var bound = !!(user && (user.id || user.sub));
      self.setData({
        isGuest: !bound,
        metaText: bound
          ? '已绑定微信 · 连续陪伴 ' + (store.getStore().companionDays || 0) + ' 天'
          : '游客模式 · 数据保存在本机',
      });
    }).catch(function () {
      self.setData({ isGuest: true, metaText: '游客模式 · 数据保存在本机' });
    });
  },

  goEditProfile: function () {
    wx.navigateTo({ url: '/pages/edit-profile/index' });
  },

  goBadge: function () {
    wx.navigateTo({ url: '/pages/badge/index' });
  },

  goBack: function () {
    wx.navigateBack();
  },

  bindWechat:function(){getApp().globalData.returnPath='/pages/profile/index';wx.navigateTo({url:'/pages/login/index'});},

  signOut: function () {
    var swallow = function () {};
    var done = function () {
      wx.reLaunch({ url: '/pages/login/index', fail: swallow });
    };
    try { wx.removeStorageSync(ENTERED_KEY); } catch (e) {}
    try {
      var result = cloudApi.signOut();
      if (result && typeof result.then === 'function') {
        result.then(done).catch(done);
      } else {
        done();
      }
    } catch (e) {
      done();
    }
  },
});
