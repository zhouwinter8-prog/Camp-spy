// 自定义导航栏：状态栏占位 + < 返回 + 居中标题
// 替代微信原生导航栏原生返回按钮（模拟器显示为「返回」文字），统一为 < 符号
Component({
  properties: {
    title: { type: String, value: '' },
    showBack: { type: Boolean, value: true },
  },

  data: {
    statusBarHeight: 20,
  },

  lifetimes: {
    attached: function () {
      var h = 20;
      try {
        var info = typeof wx.getWindowInfo === 'function'
          ? wx.getWindowInfo()
          : wx.getSystemInfoSync();
        if (info && info.statusBarHeight) h = info.statusBarHeight;
      } catch (e) {}
      this.setData({ statusBarHeight: h });
    },
  },

  methods: {
    onBack: function () {
      wx.navigateBack({
        fail: function () {
          wx.switchTab({ url: '/pages/index/index' });
        },
      });
    },
  },
});
