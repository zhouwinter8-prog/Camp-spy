// 小棘乐园 · 原生小程序入口

// WorkBuddy 模拟器 / 低版本基础库的 wx 是精简实现，可能缺少部分 UI API，
// 页面直接调用会抛 "xxx is not a function" 并在顶部弹错误条、中断业务逻辑。
// 这里只补齐「缺失」的方法：真机上这些方法本就存在，完全不会被改动。
(function ensureWxCompat() {
  if (typeof wx === 'undefined' || !wx) return;
  var noop = function () {};
  var fallbacks = {
    showLoading: noop,
    hideLoading: noop,
    showToast: noop,
    showModal: noop,
    chooseImage: function (options) {
      if (options && typeof options.fail === 'function') {
        options.fail({ errMsg: 'chooseImage:fail unsupported runtime' });
      }
    },
  };
  Object.keys(fallbacks).forEach(function (name) {
    var missing = false;
    try { missing = typeof wx[name] !== 'function'; } catch (e) { return; }
    if (!missing) return;
    // 打标记，供业务层判断是否为降级空函数（如删除确认：真机走原生弹窗，降级环境走二次确认）
    try { fallbacks[name].__wbStub = true; } catch (e) {}
    try { wx[name] = fallbacks[name]; } catch (e) { /* wx 只读时跳过 */ }
  });
})();

const store = require('./utils/store.js');
const cloudApi = require('./utils/cloud.js');

App({
  globalData: {
    // 登录前暂存的回跳路径
    returnPath: '',
    cloudAvailable: cloudApi.isAvailable(),
  },

  onLaunch() {
    // 订阅登录态并初始化云端数据同步（拉取/切换账号）
    store.initUserDataSync();
  },

  onShow() {
    // 页面 onShow 时由各页自行刷新数据，这里不重复
  },
});
