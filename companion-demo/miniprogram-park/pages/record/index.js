// 日记页：心情日记（tabBar 页）
var store = require('../../utils/store.js');

var WEEK_LABELS = ['一', '二', '三', '四', '五', '六', '日'];

function pad(n) { return ('0' + n).slice(-2); }

function moodOf(key) {
  var list = store.MOOD_OPTIONS;
  for (var i = 0; i < list.length; i++) {
    if (list[i].key === key) return list[i];
  }
  return null;
}

function dateOf(str) {
  var p = String(str).split('-');
  return new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
}

Page({
  data: {
    selectedDate: '',
    yearMonthText: '',
    monthInfoText: '',
    count: 0,
    progressText: '0/10',
    progressPercent: 0,
    weekCells: [],
    selectedDateText: '',
    selectedSummary: '',
    selectedDiaries: [],
  },

  onLoad: function () {
    var self = this;
    this.setData({ selectedDate: store.todayStr() });
    // 数据层变化（含写日记、云端同步）时自动刷新
    this.unsubscribe = store.subscribeStore(function () {
      self.refresh();
    });
    this.refresh();
  },

  onShow: function () {
    this.refresh();
  },

  onUnload: function () {
    if (typeof this.unsubscribe === 'function') this.unsubscribe();
  },

  refresh: function () {
    var s = store.getStore();
    var diaries = s.diaries || [];
    var selectedDate = this.data.selectedDate || store.todayStr();
    var today = store.todayStr();
    var sel = dateOf(selectedDate);
    var year = sel.getFullYear();
    var month = sel.getMonth() + 1;
    var now = new Date();
    var isCurrentMonth = year === now.getFullYear() && month === now.getMonth() + 1;
    var count = store.monthDiaryCount();
    var monthPrefix = year + '-' + pad(month) + '-';
    var monthCount = diaries.filter(function (d) {
      return d.date.indexOf(monthPrefix) === 0;
    }).length;

    // date -> 心情色
    var dotMap = {};
    diaries.forEach(function (d) {
      var mood = moodOf(d.moodKey);
      if (mood) dotMap[d.date] = mood.color;
    });

    // 选中日期所在周（周一起始）7 天
    var weekdayIdx = (sel.getDay() + 6) % 7;
    var weekCells = [];
    for (var i = 0; i < 7; i++) {
      var dt = new Date(year, month - 1, sel.getDate() - weekdayIdx + i);
      var dateKey = dt.getFullYear() + '-' + pad(dt.getMonth() + 1) + '-' + pad(dt.getDate());
      weekCells.push({
        dateKey: dateKey,
        day: dt.getDate(),
        weekdayLabel: WEEK_LABELS[i],
        isToday: dateKey === today,
        picked: dateKey === selectedDate,
        dotColor: dotMap[dateKey] || 'transparent',
      });
    }

    // 选中日期的日记（倒序）：标题 / 心情（未选则不显示）/ 正文预览，文案在 JS 里算好
    var selectedDiaries = diaries.filter(function (d) { return d.date === selectedDate; })
      .sort(function (a, b) { return (b.createdAt || 0) - (a.createdAt || 0); })
      .map(function (d) {
        var mood = moodOf(d.moodKey);
        var content = d.content || '';
        return {
          id: d.id,
          title: d.title || '无标题日记',
          hasTitle: !!d.title,
          showMood: !!mood,
          moodEmoji: mood ? mood.emoji : '',
          moodLabel: mood ? mood.label : '',
          preview: content.length > 46 ? content.slice(0, 46) + '…'
            : (content || '（只记了一个心情）'),
        };
      });

    var selectedSummary;
    if (selectedDiaries.length === 0) {
      selectedSummary = selectedDate === today
        ? '今天还没有记心情，点下面按钮写一笔吧～'
        : selectedDate + ' 这天还没有写过日记。';
    } else {
      var first = selectedDiaries[0];
      var extra = first.preview && first.preview !== '（只记了一个心情）'
        ? ' · ' + first.preview.slice(0, 12) : '';
      var moodPart = first.showMood ? first.moodEmoji + ' ' + first.moodLabel : '已记录';
      selectedSummary = (selectedDate === today ? '今天：' : selectedDate + '：') + moodPart + extra;
    }

    this.setData({
      count: count,
      progressText: count + '/10',
      progressPercent: Math.min(count * 10, 100),
      yearMonthText: year + ' 年 ' + month + ' 月',
      monthInfoText: isCurrentMonth
        ? count + ' 篇 · 再写 ' + Math.max(10 - count, 0) + ' 篇解锁'
        : '本月 ' + monthCount + ' 篇',
      weekCells: weekCells,
      selectedDateText: selectedDate + ' 的日记',
      selectedSummary: selectedSummary,
      selectedDiaries: selectedDiaries,
    });
  },

  onDateChange: function (e) {
    this.setData({ selectedDate: e.detail.value });
    this.refresh();
  },

  pickDate: function (e) {
    this.setData({ selectedDate: e.currentTarget.dataset.datekey });
    this.refresh();
  },

  openDiary: function (e) {
    var id = e.currentTarget.dataset.id;
    if (id) wx.navigateTo({ url: '/pages/diary-detail/index?id=' + id });
  },

  goMoodWrite: function () {
    wx.navigateTo({ url: '/pages/mood-write/index' });
  },

  goAllCalendar: function () {
    wx.navigateTo({ url: '/pages/all-calendar/index' });
  },
});
