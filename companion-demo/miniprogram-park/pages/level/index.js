// 关卡详情页：读取进度、提交任务、通关提示
var store = require('../../utils/store.js');

function buildDots(progress) {
  var dots = [];
  for (var i = 0; i < 3; i++) {
    dots.push({ key: 'd' + i, color: i < progress ? '#55743a' : '#ddd8c4' });
  }
  return dots;
}

function findByKey(list, key) {
  for (var i = 0; i < list.length; i++) {
    if (list[i].key === key) return list[i];
  }
  return null;
}

Page({
  data: {
    zoneTitle: '',
    levelName: '',
    icon: '',
    cleared: false,
    progressText: '',
    dots: [],
    descText: '',
    btnText: '',
  },

  onLoad: function (options) {
    var zoneKey = (options && options.zone) || 'wusong';
    var levelKey = (options && options.level) || '';

    var zones = store.ZONES || [];
    var zone = findByKey(zones, zoneKey) || zones[0];
    var level = findByKey(zone.levels || [], levelKey) || zone.levels[0];

    this.zoneKey = zone.key;
    this.levelKey = level.key;
    this.levelKind = level.kind;
    this.zoneTitle = zone.title;
    this.levelName = level.name;
    this.icon = level.kind === 'solo' ? '🌲' : '👥';

    var self = this;
    this.unsubscribe = store.subscribeStore(function () {
      self.refresh();
    });
    this.refresh();
  },

  onUnload: function () {
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
  },

  refresh: function () {
    var progress = (store.getStore().levels || {})[this.levelKey] || 0;
    var cleared = progress >= 3;
    var isTeam = this.levelKind === 'team';

    this.setData({
      zoneTitle: this.zoneTitle,
      levelName: this.levelName,
      icon: this.icon,
      cleared: cleared,
      progressText: cleared ? '本关已通关' : '当前进度 ' + progress + '/3',
      dots: buildDots(progress),
      descText: isTeam
        ? '这是协作关卡：你需要先完成自己的部分，再等队友一起提交才算通关。'
        : '完成本轮小任务即可点亮一档进度，集齐三档就算通关并获得徽章。',
      btnText: cleared ? '已经通关啦' : isTeam ? '提交我的部分' : '完成任务',
    });
  },

  // 提交进度
  submit: function () {
    if (this.data.cleared) return;

    if (this.levelKind === 'team') {
      wx.showModal({
        title: '组队关卡',
        content: '已提交你的部分，等待队友完成后共同通关。',
        showCancel: false,
        confirmText: '好的',
      });
      store.advanceLevel(this.zoneKey, this.levelKey);
      return;
    }

    var next = store.advanceLevel(this.zoneKey, this.levelKey);
    wx.showToast({
      title: next >= 3 ? '通关啦！' : '点亮第 ' + next + ' 档',
      icon: 'none',
    });
  },

  goBack: function () {
    wx.navigateBack();
  },
});
