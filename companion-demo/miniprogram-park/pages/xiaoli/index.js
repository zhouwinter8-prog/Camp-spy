// 小棘对话页：云端流式聊天
const api=require('../../utils/xiaoj-api');
var HEDGEHOG_AVATAR = '/images/hedgehog-avatar.png';

var QUICK_PROMPTS = ['想写日记', '做测评'];
var GUIDE_LINES = [
  { text: '试试对我说：', bullet: false },
  { text: '「今天有点累」→ 接住你的情绪', bullet: true },
];

var seq = 0;
function nextId() {
  seq += 1;
  return 'msg_' + Date.now() + '_' + seq;
}

function makeMessage(role, text, action, extra) {
  var msg = { id: nextId(), role: role, text: text, isUser: role === 'user', type: 'text' };
  if (action) {
    msg.action = action;
    // 提升到顶层，避免 WXML 深层取值
    msg.actionPath = action.path;
    msg.actionLabel = action.label;
  }
  if (extra) {
    Object.keys(extra).forEach(function (k) { msg[k] = extra[k]; });
  }
  return msg;
}

Page({
  data: {
    avatar: HEDGEHOG_AVATAR,
    messages: [],
    empty: true,
    input: '',busy:false,error:'',
    quickPrompts: QUICK_PROMPTS,
    guideLines: GUIDE_LINES,
    scrollTarget: 'msg-bottom-a',
    recording: false,
    playingVoiceId: '',
  },

  onLoad: function () {
    var self = this;
    // 录音管理器（真机可用；模拟器无此能力时降级提示）
    if (typeof wx.getRecorderManager === 'function') {
      this.recorder = wx.getRecorderManager();
      this.recorder.onStop(function (res) {
        self._onRecordStop(res);
      });
      this.recorder.onError(function () {
        self.setData({ recording: false });
        wx.showToast({ title: '录音失败，请重试', icon: 'none' });
      });
    }
    if (typeof wx.createInnerAudioContext === 'function') {
      this.audio = wx.createInnerAudioContext();
      var audio = this.audio;
      var clear = function () { self.setData({ playingVoiceId: '' }); };
      audio.onEnded(clear);
      audio.onStop(clear);
      audio.onError(clear);
    }
  },

  onUnload: function () {
    this.epoch=(this.epoch||0)+1;this.stopCloud();
    if (this.audio) { try { this.audio.destroy(); } catch (e) {} }
    if (this.recording && this.recorder) { try { this.recorder.stop(); } catch (e) {} }
  },

  onInput: function (e) {
    this.setData({ input: e.detail.value });
  },

  onConfirm: function () {
    this.send(this.data.input);
  },

  onSend: function () {
    this.send(this.data.input);
  },

  // 追加消息：交替滚动锚点，保证连续发送时都能触发 scroll-into-view
  appendMessages: function (msgs, clearInput) {
    var target = this.data.scrollTarget === 'msg-bottom-a' ? 'msg-bottom-b' : 'msg-bottom-a';
    var patch = {
      messages: this.data.messages.concat(msgs),
      empty: false,
      scrollTarget: target,
    };
    if (clearInput) patch.input = '';
    this.setData(patch);
  },

  onShow: async function(){
    this.stopCloud();this.epoch=(this.epoch||0)+1;const epoch=this.epoch;const session=api.session();this.setData({messages:[],empty:true,busy:!!session,error:session?'':'请先登录后使用云端聊天'});
    this.owner=session&&session.user.id;if(!session)return;
    try{const history=await api.request('/api/v1/history','POST',{conversation:api.conversation()});if(epoch!==this.epoch)return;const messages=history.slice(-60).map(m=>makeMessage(m.role==='user'?'user':'agent',m.content));this.setData({messages,empty:!messages.length});}catch(e){if(epoch===this.epoch)this.setData({error:e.message});}finally{if(epoch===this.epoch)this.setData({busy:false});}
  },
  onHide:function(){this.epoch=(this.epoch||0)+1;this.stopCloud();},
  stopCloud:function(){if(this.call)this.call.abort();this.call=null;clearTimeout(this.flushTimer);this.flushTimer=null;},
  goLogin:function(){getApp().globalData.returnPath='/pages/xiaoli/index';wx.navigateTo({url:'/pages/login/index?authorize=1'});},
  send: async function(text){
    const value=(text||'').trim();if(!value||this.data.busy)return;
    if(!api.session()){this.goLogin();return;}
    if(Array.from(value).length>1000){this.setData({error:'单次最多输入1,000个字符'});return;}
    const epoch=this.epoch;const messages=this.data.messages.slice(-58).concat([makeMessage('user',value),makeMessage('agent','')]);
    const index=messages.length-1;let answer='';this.setData({messages,input:'',empty:false,busy:true,error:''});
    const flush=()=>{clearTimeout(this.flushTimer);this.flushTimer=null;if(epoch===this.epoch)this.setData({['messages['+index+'].text']:answer,scrollTarget:this.data.scrollTarget==='msg-bottom-a'?'msg-bottom-b':'msg-bottom-a'});};
    const call=api.streamChat(value,(event,data)=>{if(epoch!==this.epoch)return;if(event==='delta'){answer+=data.text||'';if(!this.flushTimer)this.flushTimer=setTimeout(flush,120);}if(event==='done')flush();});this.call=call;
    try{await call.promise;}catch(e){if(epoch===this.epoch)this.setData({error:e.message});}finally{if(epoch===this.epoch){flush();this.call=null;this.setData({busy:false});}}
  },

  onQuick: function (e) {
    var prompt = e.currentTarget.dataset.prompt;
    if (prompt === '想写日记') {
      wx.navigateTo({ url: '/pages/mood-write/index' });
      return;
    }
    if (prompt === '做测评') {
      wx.navigateTo({ url: '/pages/explore/personality' });
      return;
    }
    this.send(prompt);
  },

  onAction: function (e) {
    var path = e.currentTarget.dataset.path;
    if (!path) return;
    wx.navigateTo({
      url: path,
      fail: function () {
        wx.switchTab({ url: path });
      },
    });
  },

  goSettings: function () {
    wx.navigateTo({ url: '/pages/settings/index' });
  },

  // 加号：选择照片 / 拍摄 / 文件
  onPlus: function () {
    var self = this;
    wx.showActionSheet({
      itemList: ['拍照 / 相册（图片）', '选择文件'],
      success: function (res) {
        if (res.tapIndex === 0) self.chooseImage();
        else if (res.tapIndex === 1) self.chooseFile();
      },
      fail: function () {}, // 用户取消
    });
  },

  chooseImage: function () {
    var self = this;
    if (typeof wx.chooseMedia !== 'function') {
      wx.showToast({ title: '当前环境不支持选图', icon: 'none' });
      return;
    }
    wx.chooseMedia({
      count: 6,
      mediaType: ['image'],
      sourceType: ['album', 'camera'],
      success: function (res) {
        var files = res.tempFiles || [];
        if (!files.length) return;
        var msgs = files.map(function (f) {
          return makeMessage('user', '', null, { type: 'image', imagePath: f.tempFilePath });
        });
        msgs.push(makeMessage('agent', '图片仅在本机展示，当前模型尚未接入图片理解。'));
        self.appendMessages(msgs, false);
      },
      fail: function () {},
    });
  },

  chooseFile: function () {
    var self = this;
    if (typeof wx.chooseMessageFile !== 'function') {
      wx.showToast({ title: '请在真机微信中选择文件', icon: 'none' });
      return;
    }
    wx.chooseMessageFile({
      count: 9,
      type: 'file',
      success: function (res) {
        var files = res.tempFiles || [];
        if (!files.length) return;
        var msgs = files.map(function (f) {
          return makeMessage('user', '', null, {
            type: 'file',
            fileName: f.name || '文件',
            fileSize: formatSize(f.size || 0),
            filePath: f.path,
          });
        });
        msgs.push(makeMessage('agent', '文件仅在本机展示，尚未上传模型分析。'));
        self.appendMessages(msgs, false);
      },
      fail: function () {},
    });
  },

  // 语音按钮：按住说话，松手发送（短按切为点击录音）
  onVoiceStart: function () {wx.showToast({title:'当前云端版本仅支持文字聊天',icon:'none'});},

  onVoiceEnd: function () {
    if (!this.data.recording) return;
    this.setData({ recording: false });
    var elapsed = Date.now() - (this._recordStartAt || Date.now());
    if (elapsed < 800) {
      // 太短，视为误触，停止录音但不发送
      try { this.recorder.stop(); } catch (e) {}
      wx.showToast({ title: '说话时间太短', icon: 'none' });
      return;
    }
    try { this.recorder.stop(); } catch (e) {}
  },

  _onRecordStop: function (res) {
    var self = this;
    var path = res && res.tempFilePath;
    if (!path) return;
    var duration = res.duration ? Math.max(1, Math.round(res.duration / 1000)) : 1;
    var msgs = [
      makeMessage('user', '', null, { type: 'voice', voicePath: path, voiceDuration: duration }),
      makeMessage('agent', '听到你的语音啦～'),
    ];
    self.appendMessages(msgs, false);
  },

  onPlayVoice: function (e) {
    if (!this.audio) {
      wx.showToast({ title: '当前环境不支持播放语音', icon: 'none' });
      return;
    }
    var id = e.currentTarget.dataset.id;
    var path = e.currentTarget.dataset.path;
    if (!path) return;
    if (this.data.playingVoiceId === id) {
      this.audio.stop();
      this.setData({ playingVoiceId: '' });
      return;
    }
    this.setData({ playingVoiceId: id });
    this.audio.src = path;
    this.audio.play();
  },

  onPreviewImage: function (e) {
    var path = e.currentTarget.dataset.path;
    if (!path) return;
    wx.previewImage({ current: path, urls: [path] });
  },

  onOpenFile: function () {
    wx.showToast({ title: '文件已在聊天中保存，可在微信中打开', icon: 'none' });
  },
});

// 文件大小格式化
function formatSize(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}
