// 删除确认：真机优先用微信原生 wx.showModal；模拟器里 showModal 被降级为空函数时回退到回调处理
// 用法：confirmDelete({ title, content, onConfirm, onFallback })
function isNativeModal() {
  if (typeof wx === 'undefined') return false;
  try {
    if (typeof wx.showModal !== 'function') return false;
    // app.js 兼容层注入的空函数带 __wbStub 标记，视为不可用
    if (wx.showModal.__wbStub) return false;
    return true;
  } catch (e) { return false; }
}

/**
 * 弹出删除确认
 * @param {Object} opts: { title, content, confirmText, onConfirm, onFallback }
 *  onConfirm   —— 原生弹窗点了「确认」时执行
 *  onFallback  —— 无原生弹窗能力时执行（调用方自行做二次确认）
 */
function confirmDelete(opts) {
  opts = opts || {};
  if (!isNativeModal()) {
    if (typeof opts.onFallback === 'function') opts.onFallback();
    return;
  }
  wx.showModal({
    title: opts.title || '确认删除',
    content: opts.content || '删除后无法恢复。',
    confirmText: opts.confirmText || '删除',
    confirmColor: '#c0392b',
    success: function (res) {
      if (res.confirm && typeof opts.onConfirm === 'function') opts.onConfirm();
    },
    fail: function () {
      if (typeof opts.onFallback === 'function') opts.onFallback();
    },
  });
}

module.exports = { isNativeModal, confirmDelete };
