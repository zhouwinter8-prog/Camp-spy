'use strict';
  function step(t, p, n) { return Math.floor(((t % p + p) % p) / p * n); }
  function lvl(s) { return s === 'miss' ? 'low' : s === 'seek' ? 'mid' : 'high'; }
  // 闭着的眼睛：向下弯的眼皮 + 两根睫毛
  function closed(L) { return [[0,1,1,1,L],[1,2,1,1,L],[2,3,6,1,L],[8,2,1,1,L],[9,1,1,1,L],[3,4,1,2,L],[6,4,1,2,L]]; }
  function outline(L) { return [[2,0,6,1,L],[1,1,1,1,L],[8,1,1,1,L],[0,2,1,2,L],[9,2,1,2,L],[1,4,1,1,L],[8,4,1,1,L],[2,5,6,1,L]]; }

  var ICONS = {
    // 智能体：赛题的五种状态
    eye: { size: [10, 6], draw: function (s, t) {
      if (s === 'offline') return [[0, 3, 10, 1, 'low']];
      if (s === 'standby') {
        var c = t % 4.8; if (c > 2.3 && c < 2.42) return [[0, 3, 10, 1, 'mid']];
        return outline('mid').concat([[[3, 4, 5, 4][step(t, 4.8, 4)], 2, 2, 2, 'high']]);
      }
      if (s === 'busy') {
        var k = step(t, 1.2, 3);
        return [[1,1,8,1,'high'],[1,4,8,1,'high'],[0,2,1,2,'high'],[9,2,1,2,'high'],
                [3,2,1,2,k===0?'peak':'low'],[5,2,1,2,k===1?'peak':'low'],[7,2,1,2,k===2?'peak':'low']];
      }
      if (s === 'ask') return outline('high').concat([[4, 2, 2, 2, t % 1.2 < 0.6 ? 'peak' : 'mid']]);   // 瞳孔一闪一闪，带 ?
      if (s === 'error') return [[1,2,8,1,'mid'],[0,3,1,1,'mid'],[9,3,1,1,'mid'],[2,4,6,1,'mid']];      // 半闭
      return outline(t % 4 < 0.3 ? 'peak' : 'high').concat([[4, 2, 2, 2, 'peak']]);                      // done
    } },
    // 话筒：胶囊里的填充随音量涨落
    // 形象：完全关闭（闭眼，暗，不动，没有声波）
    off: { size: [10, 6], draw: function () { return closed('low'); } },
    // 形象：仅语音（闭眼 + 两道声波）
    voice: { size: [14, 6], draw: function (s, t) {
      var o = closed(s === 'standby' || s === 'error' ? 'mid' : 'high');
      if (s === 'error') return o;
      var h = s === 'busy' ? [[1,3],[3,5],[5,3],[3,1]][step(t, 0.8, 4)] : s === 'standby' ? (t % 2.4 < 1.2 ? [1,3] : [3,1]) : [3,5];
      var B = s === 'busy' ? 'peak' : s === 'standby' ? 'mid' : 'high';
      [11, 13].forEach(function (x, i) { o.push([x, 3 - Math.floor((h[i] + 1) / 2) + 1, 1, h[i], B]); });
      return o;
    } },
    // 演示数据标记：小播放三角
    demo: { size: [3, 5], draw: function () { return [[0,0,1,5,'mid'],[1,1,1,3,'mid'],[2,2,1,1,'mid']]; } },
    mic: { size: [10, 9], draw: function (s, t) {
      var L = s === 'pending' ? (t % 1 < 0.5 ? 'mid' : 'low') : s === 'error' ? 'low' : 'high';
      var o = [[4,0,2,1,L],[3,1,1,4,L],[6,1,1,4,L],[4,5,2,1,L],[1,3,1,3,L],[8,3,1,3,L],[1,6,8,1,L],[4,7,2,1,L],[2,8,6,1,L]];
      if (s === 'rec') { var h = [1,3,4,2,3,1,4,2,3,2][step(t, 1.5, 10)]; o.push([4, 5 - h, 2, h, 'peak']); }
      if (s === 'asr') o.push([4, 1, 2, 4, step(t, 0.6, 2) ? 'peak' : 'mid']);
      return o;
    } },
    // 键盘：收到文字时按键依次亮
    kbd: { size: [10, 7], draw: function (s, t) {
      var L = s === 'idle' ? 'mid' : 'high', k = s === 'typing' ? step(t, 0.9, 3) : -1;
      return [[0,0,10,1,L],[0,0,1,7,L],[9,0,1,7,L],[0,6,10,1,L],
              [2,2,1,1,k===0?'peak':L],[4,2,1,1,k===1?'peak':L],[6,2,1,1,k===2?'peak':L],[3,4,4,1,L]];
    } },
    task: { size: [8, 8], draw: function (s, t) {
      var L = lvl(s), i = s === 'seek' ? step(t, 1.2, 2) : s === 'found' ? 1 : 0, a = 3 - i, e = 8 - i;
      return [[i,i,a,1,L],[i,i,1,a,L],[e-a,i,a,1,L],[e-1,i,1,a,L],[i,e-1,a,1,L],[i,e-a,1,a,L],[e-a,e-1,a,1,L],[e-1,e-a,1,a,L],[3,3,2,2,s==='found'?'peak':L]];
    } }
  };
  var BADGE = { maybe: ['?', 'high'], found: ['✓', 'high'], miss: ['×', 'low'], ask: ['?', 'peak'], done: ['✓', 'high'], error: ['！', 'high'], pending: ['…', 'mid'] };
  var MICBADGE = { error: ['×', 'low'] };


module.exports = {ICONS,BADGE,MICBADGE};
