// 全部日历页：整月日历、翻月、管理态勾选删除
var store = require('../../utils/store.js');
var dialog = require('../../utils/dialog.js');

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

function keyOf(dt) {
  return dt.getFullYear() + '-' + pad(dt.getMonth() + 1) + '-' + pad(dt.getDate());
}

/** 生成当月日历格子（周一起始，前后补空）；所有展示状态在 JS 里算好 */
function buildMonthCells(year, month, selectedDate, today, dotMap) {
  var cells = [];
  var i;
  var lead = (new Date(year, month - 1, 1).getDay() + 6) % 7;

  function blank(suffix) {
    return {
      key: 'blank-' + suffix,
      day: 0,
      dateKey: '',
      isSelected: false,
      moodDotColor: '',
      showTodayDot: false,
      innerStyle: '',
      textClass: '',
    };
  }

  for (i = 0; i < lead; i++) cells.push(blank('lead-' + i));

  var days = new Date(year, month, 0).getDate();
  for (i = 1; i <= days; i++) {
    var dateKey = year + '-' + pad(month) + '-' + pad(i);
    var isSelected = dateKey === selectedDate;
    var isToday = dateKey === today;
    cells.push({
      key: dateKey,
      day: i,
      dateKey: dateKey,
      isSelected: isSelected,
      moodDotColor: dotMap[dateKey] || '',
      showTodayDot: isToday && !isSelected,
      innerStyle: isSelected
        ? 'border:2px solid #7fa05a;background:#f0ead6;'
        : 'border:2px solid transparent;background:transparent;',
      textClass: isSelected ? 'on' : '',
    });
  }

  while (cells.length % 7 !== 0) cells.push(blank('tail-' + cells.length));
  return cells;
}

Page({
  data: {
    weekdays: WEEK_LABELS,
    selectedDate: '',
    managing: false,
    confirmDelete: false,
    checkedIds: [],
    subtitleText: '',
    yearMonthText: '',
    monthInfoText: '',
    middleHintText: '',
    calendarHintText: '',
    cells: [],
    selectedDateText: '',
    selectedDiaries: [],
    manageText: '编辑',
    selectAllText: '全选（0）',
    allChecked: false,
    deleteText: '删除',
    deleteBtnStyle: '',
    deleteTextStyle: '',
  },

  onLoad: function () {
    var self = this;
    this.setData({ selectedDate: store.todayStr() });
    this.unsubscribe = store.subscribeStore(function () {
      self.refresh();
    });
    this.refresh();
  },

  onShow: function () {
    this.refresh();
  },

  onUnload: function () {
    if (this._confirmTimer) clearTimeout(this._confirmTimer);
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

    var cells = buildMonthCells(year, month, selectedDate, today, dotMap);

    // 选中日期的日记（倒序）；勾选态由 checkedIds 决定
    var allIds = diaries.filter(function (d) { return d.date === selectedDate; })
      .sort(function (a, b) { return (b.createdAt || 0) - (a.createdAt || 0); })
      .map(function (d) { return d.id; });
    // 切日期/删记录后，清掉不在当前日期的勾选
    var checkedIds = this.data.checkedIds.filter(function (id) {
      return allIds.indexOf(id) >= 0;
    });
    var selectedDiaries = diaries.filter(function (d) { return d.date === selectedDate; })
      .sort(function (a, b) { return (b.createdAt || 0) - (a.createdAt || 0); })
      .map(function (d) {
        var mood = moodOf(d.moodKey);
        var content = d.content || '';
        var checked = checkedIds.indexOf(d.id) >= 0;
        return {
          id: d.id,
          title: d.title || '无标题日记',
          hasTitle: !!d.title,
          showMood: !!mood,
          moodEmoji: mood ? mood.emoji : '',
          moodLabel: mood ? mood.label : '',
          preview: content.length > 46 ? content.slice(0, 46) + '…'
            : (content || '（只记了一个心情）'),
          checked: checked,
          checkStyle: checked
            ? 'border-color:#c0392b;background:#c0392b;'
            : 'border-color:#b9bdb0;background:transparent;',
        };
      });

    var allChecked = selectedDiaries.length > 0 && selectedDiaries.every(function (d) {
      return d.checked;
    });
    var deleteCount = checkedIds.length;
    var managing = this.data.managing;

    this.setData({
      checkedIds: checkedIds,
      subtitleText: managing ? '勾选要删除的记录，可多选' : '翻看每一天的记录 · 绿点是写过日记的日子',
      yearMonthText: year + ' 年 ' + month + ' 月',
      monthInfoText: isCurrentMonth ? monthCount + ' 篇 · 本月' : monthCount + ' 篇',
      middleHintText: isCurrentMonth ? '本月' : year + ' 年 ' + month + ' 月 · ' + monthCount + ' 篇',
      calendarHintText: managing
        ? '绿圈是选中日期 · 在下方勾选要删除的记录'
        : '绿圈是今天 · 点日期查看当天日记',
      cells: cells,
      selectedDateText: selectedDate + ' 的日记',
      selectedDiaries: selectedDiaries,
      manageText: managing ? '完成' : '编辑',
      allChecked: allChecked,
      selectAllText: allChecked ? '取消全选' : '全选（' + selectedDiaries.length + '）',
      deleteText: deleteCount > 0 ? '删除（' + deleteCount + '）' : '删除',
      deleteBtnStyle: deleteCount > 0 ? 'background:#c0392b;' : 'background:#d8d5c6;',
      deleteTextStyle: deleteCount > 0 ? 'color:#ffffff;' : 'color:#8a8f7e;',
    });
  },

  pickDate: function (e) {
    var dateKey = e.currentTarget.dataset.datekey;
    if (!dateKey) return;
    this.setData({ selectedDate: dateKey });
    this.refresh();
  },

  onDateChange: function (e) {
    this.setData({ selectedDate: e.detail.value });
    this.refresh();
  },

  goToday: function () {
    this.setData({ selectedDate: store.todayStr() });
    this.refresh();
  },

  shiftMonth: function (e) {
    var delta = Number(e.currentTarget.dataset.delta);
    var sel = dateOf(this.data.selectedDate);
    var base = new Date(sel.getFullYear(), sel.getMonth() + delta, 1);
    var maxDay = new Date(base.getFullYear(), base.getMonth() + 1, 0).getDate();
    var day = Math.min(sel.getDate(), maxDay);
    this.setData({ selectedDate: keyOf(new Date(base.getFullYear(), base.getMonth(), day)) });
    this.refresh();
  },

  onManageToggle: function () {
    if (this._confirmTimer) { clearTimeout(this._confirmTimer); this._confirmTimer = null; }
    this.setData({ managing: !this.data.managing, checkedIds: [], confirmDelete: false });
    this.refresh();
  },

  onRowTap: function (e) {
    var id = e.currentTarget.dataset.id;
    // 非编辑态：点日记卡片进入详情页查看/编辑/删除
    if (!this.data.managing) {
      if (id) wx.navigateTo({ url: '/pages/diary-detail/index?id=' + id });
      return;
    }
    var next = this.data.checkedIds.slice();
    var i = next.indexOf(id);
    if (i >= 0) next.splice(i, 1);
    else next.push(id);
    this.setData({ checkedIds: next });
    this.refresh();
  },

  onSelectAll: function () {
    var next = this.data.allChecked ? [] : this.data.selectedDiaries.map(function (d) {
      return d.id;
    });
    this.setData({ checkedIds: next });
    this.refresh();
  },

  // 批量删除：真机走微信原生弹窗；降级环境走二次确认
  onDelete: function () {
    var ids = this.data.checkedIds.slice();
    if (!ids.length) return;
    var self = this;
    var doDelete = function () {
      store.deleteDiaries(ids);
      self.setData({ checkedIds: [], confirmDelete: false, managing: false });
      self.refresh();
    };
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
    dialog.confirmDelete({
      title: '确认删除',
      content: '将删除选中的 ' + ids.length + ' 篇日记，删除后无法恢复。',
      confirmText: '删除',
      onConfirm: doDelete,
      onFallback: fallback,
    });
  },

  goMoodWrite: function () {
    wx.navigateTo({ url: '/pages/mood-write/index' });
  },
});
