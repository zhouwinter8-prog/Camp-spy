'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const { EventEmitter } = require('node:events');

// SDK boundary harness: fences are controlled independently of HTTP completion.
function harness({ autoCompleteImages = true } = {}) {
  const outgoing = [], fences = [], labels = [], textQueue = [], navQueue = [], audioEvents = [], timers = new Map();
  const images = [];
  const texts=[];
  let allocatedBytes=0,peakBytes=0;
  let lifecycle, captures = 0, finishes = 0, nextTimer = 0, clock = Date.now();
  const node = () => ({
    setParent() {}, setIgnoreLayout() {}, setSize(value) {this.size=value;}, setPosition(value) {this.position=value;}, setText(value) { this.text=value;labels.push(value); }, dispose() {},
    getLocalStyle() {const target=this;return { setBackgroundColor() {}, setTextColor() {}, setTextFont(font) {target.font=font;}, setTextAlign() {}, setOpacity() {} };},
  });
  function image() {
    const listeners = [];
    const result = { ...node(), source: null, position: null, opacity: 0,
      animateCalls:0,animate(){this.animateCalls++;throw Error('device clips must not be used');},
      setSpriteGrid() {},setSpriteFrame() {},
      onDataCompletion: { add(callback) { listeners.push(callback); } },
      bytes:0,
      setSource(source) { this.source = source;
        const png=fs.readFileSync(source),bytes=png.readUInt32BE(16)*png.readUInt32BE(20)*2;
        this.bytes+=bytes;allocatedBytes+=bytes;peakBytes=Math.max(peakBytes,allocatedBytes);
        assert.ok(allocatedBytes<=524288,'decoded image pool exceeded: '+allocatedBytes);
        if (autoCompleteImages) this.complete(0, source); },
      resetSource() { allocatedBytes-=this.bytes;this.bytes=0;this.source=null; },
      setPosition(position) { this.position = [...position]; },
      getLocalStyle() { return { setOpacity: value => { this.opacity = value; } }; },
      complete(code = 0, source = this.source) { for (const listener of listeners) listener(code, source); },
    };
    images.push(result); return result;
  }
  const ui = {

    Text: { create() {const result=node();texts.push(result);return result;} }, Board: { create: node }, Image: { create: image }, Color: { fromRGB8() {} }, Font: { getCachedFont(path,size,bold) {return{path,size,bold};} }, TextAlign: { TOP_LEFT: 1 },
    PresentationState: { Pending: 0, Presented: 1, Failed: 2 },
    FusionRoot: { acquireFusionRootFromWindow: () => ({ getRootWidget: node, requestPresentation() {
      const fence = { state: 0,accepted:false,isAccepted(){return this.accepted || this.state===1;},getState() { return this.state; } }; fences.push(fence); return fence;
    } }) },
  };
  const os = {
    AppLifecycle: { ON_CREATE: 0, ON_DESTROY: 1, ON_FOREGROUND: 2, ON_BACKGROUND: 3, ON_REOPEN: 4 },
    App: { createApp(callback) { lifecycle = callback; } },
    WindowProperty: { create: () => ({ setTitle() {}, setSize() {} }) }, Window: { create: () => ({ close() {} }) },
  };
  const input = {
    requestWindowFocus() {}, takeTextInput: () => textQueue.shift() || null, takeNavigationAction: () => navQueue.shift() || null,
    getVoiceInputAvailability: () => ({ canRequest: true }),
    requestVoiceInput() { captures++; return { takeEvent: () => audioEvents.shift() || null, cancel() {}, finish() { finishes++; } }; },
  };
  const http = { request(url, options, callback) {
    const req = new EventEmitter();
    req.end = bytes => outgoing.push({ url, options, body: bytes ? JSON.parse(bytes) : null, req, callback });
    req.destroy = error => req.emit('error', error || Error('destroyed'));
    return req;
  } };
  const context = vm.createContext({
    Buffer, console: { log() {} }, Date: { now: () => clock }, __dirname: path.resolve(__dirname, '../src'),
    require(name) {
      if (name === '@irisview/osx/os') return os;
      if (name === '@irisview/osx/os/input') return input;
      if (name === '@irisview/osx/fusionui') return ui;
      if (name === 'node:http') return http;
      if (name === './format') return require('../src/format');
      if (name === './scene-model') return require('../src/scene-model');
      if (name === './kitchen-scene') return require('../src/kitchen-scene');
      if (name === './task-dock') return require('../src/task-dock');
      return require(name);
    },
    setInterval(callback, ms) { const id = ++nextTimer; timers.set(id, { callback, ms }); return id; },
    clearInterval(id) { timers.delete(id); },
  });
  vm.runInContext(fs.readFileSync(require.resolve('../src/index'), 'utf8'), context);
  lifecycle(0);
  return {
    outgoing, fences, labels, textQueue, navQueue, audioEvents, images, texts, captures: () => captures, finishes: () => finishes, peakBytes:()=>peakBytes,
    advance(ms) { clock += ms; },
    tick() { for (const { callback, ms } of [...timers.values()]) if (ms === 40) callback(); },
    present(count=2) {for(let i=0;i<count;i++){clock+=300;fences.at(-1).state=1;for(const {callback,ms}of [...timers.values()])if(ms===40)callback();}},
    poll() { for (const { callback, ms } of [...timers.values()]) if (ms === 450) callback(); },
    pause() { lifecycle(3); },
    resume() { lifecycle(2); },
    reply(route, data, status = 200) {
      const request = outgoing.find(r => r.url.endsWith(route) && !r.answered);
      assert.ok(request, 'expected outgoing ' + route); request.answered = true;
      const res = new EventEmitter(); res.statusCode = status; request.callback(res);
      res.emit('data', Buffer.from(JSON.stringify(data))); res.emit('end');
      return request;
    },
  };
}

function state(revision = 1) {
  return { schema_version: 1, revision, status: 'done', meal: {}, timers: [], memory: [],
    current_step: { title: '翻炒番茄' }, last_command: { request_id: 'command-' + revision } };
}

test('tutorial presents the actual closeup and amount while clarification occupies its own bounded label', () => {
  const h=harness();
  const current={id:'0-oil',dish:'辣椒炒肉',title:'加入食用油',status:'active',guidance:{stage:'oil',label:'加油',ingredients:[{name:'食用油',quantity:30,unit:'毫升'}]}};
  h.reply('/state',{...state(20),recipe_version:2,meal:{dishes:['辣椒炒肉'],servings:4},current_step:current,steps:[current],
    response:{kind:'clarification',text:'你想做哪道菜？'},ingredient_confirmations:[{name:'生抽',quantity:10,unit:'毫升',source:'voice'}]});
  h.tick();
  assert.ok(h.images.some(x=>x.source?.includes('tutorial') && path.basename(x.source)==='oil.png'));
  assert.ok(h.labels.some(x=>x==='加入计划用量的食用油'));
  assert.ok(h.labels.some(x=>x.includes('计划')&&x.includes('食用油 30毫升')));
  assert.ok(h.labels.some(x=>x==='你想做哪道菜？'));
  assert.ok(h.labels.some(x=>x.includes('已确认加入')&&x.includes('生抽 10毫升')));
  h.present();
  assert.ok(h.outgoing.find(x=>x.url.endsWith('/displayed')).body.scene.assets.includes('tutorial/oil.png'));
});

test('native prep lists every planned ingredient including the full soy amount at two and four servings', () => {
  for(const scale of [1,2,6]) {
    const h=harness(),ingredients=[{name:'青椒',quantity:3*scale,unit:'个'},{name:'猪肉',quantity:250*scale,unit:'克'},
      {name:'食用油',quantity:15*scale,unit:'毫升'},{name:'生抽',quantity:10*scale,unit:'毫升'}];
    const current={id:'0-prep',dish:'辣椒炒肉',title:'备齐食材',status:'active',guidance:{stage:'prep',label:'备料',ingredients}};
    h.reply('/state',{...state(30),recipe_version:2,meal:{dishes:['辣椒炒肉'],servings:2*scale},steps:[current],current_step:current});h.tick();
    const label=h.labels.find(x=>x.startsWith('猪肉'+250*scale+'克'));
    assert.ok(label);assert.ok(label.includes('生抽'+10*scale+'毫升'));assert.ok(label.includes('食用油'+15*scale+'毫升'));
    assert.ok(!label.includes('…'));
    const amounts=h.texts.find(x=>x.text===label),action=h.texts.find(x=>x.text==='备齐食材，生熟用具分开');
    assert.equal(amounts.size[1],70,'actual SDK two-line leading needs the full prep quantity box');
    assert.ok(amounts.position[1]+amounts.size[1]<=action.position[1]);
    assert.ok(action.position[1]+action.size[1]<=393,'keep the confirmed-ingredient row clear');
  }
});

test('prep clarification keeps quantities, current action and question in separate rows',()=>{
  const h=harness(),current={id:'0-prep',dish:'辣椒炒肉',title:'备齐食材，生熟用具分开',status:'active',guidance:{stage:'prep',ingredients:[{name:'猪肉',quantity:250,unit:'克'},{name:'青椒',quantity:3,unit:'个'},{name:'食用油',quantity:15,unit:'毫升'},{name:'生抽',quantity:10,unit:'毫升'}]}};
  const clarified={...state(91),status:'confirm',message:'你想调整什么？',current_step:current,steps:[current],response:{kind:'clarification',text:'你想调整什么？'}};
  h.reply('/state',clarified);h.tick();h.present();
  const amounts=h.texts.find(x=>x.text?.startsWith('猪肉250克')),action=h.texts.find(x=>x.text===current.title),question=h.texts.find(x=>x.text==='你想调整什么？');
  assert.ok(amounts.position[1]+amounts.size[1]<=action.position[1]);assert.ok(action.position[1]+action.size[1]<=question.position[1]);
  assert.ok(amounts.text.includes('生抽10毫升'));assert.ok(!h.texts.some(x=>x.text==='空闲计时器'));
  const status=h.texts.find(x=>x.position?.[1]===418);assert.equal(status.text,'','question is already fully shown in its dedicated row');
  h.poll();h.reply('/state',{...clarified,revision:92,status:'error',message:'本地服务出错'});h.tick();
  assert.equal(status.text,'本地服务出错','errors remain visible even with a pending question');
  assert.equal(question.text,'','important status takes priority over the optional question area');
});

test('finished plating remains once-only across HTTP polls and layout switches without confirming a step',()=>{
  const h=harness(),current={id:'0-finish',dish:'辣椒炒肉',title:'检查熟度后装盘',status:'active',guidance:{stage:'finish',ingredients:[]}};
  const base={...state(92),meal_id:10,current_step:current,steps:[current]};h.reply('/state',base);h.tick();h.present();
  const plate=h.images.find(x=>x.source?.endsWith('plating.png'));h.advance(1500);h.tick();const held=[...plate.position];
  for(const layout of ['focus','overview','focus']) {h.fences.at(-1).state=1;h.tick();h.advance(2000);h.poll();h.reply('/state',{...base,layout});h.tick();}
  assert.equal(plate.animateCalls,0);assert.deepEqual(plate.position,held);assert.equal(current.status,'active');assert.equal(h.outgoing.some(x=>x.url.endsWith('/command')),false);
});

test('a long tutorial proposal requires full console review before native confirmation', () => {
  const h=harness(),current={id:'0-oil',dish:'辣椒炒肉',title:'加油',status:'active',guidance:{stage:'oil',ingredients:[]}};
  h.reply('/state',{...state(31),meal:{dishes:['辣椒炒肉']},steps:[current],current_step:current,
    proposal:{id:'long-proposal',summary:'请认真核对以下人数和菜单调整。'.repeat(15)}});h.tick();
  assert.ok(h.labels.some(x=>x.includes('请在控制台查看完整调整')));
  h.fences.at(-1).state=1;h.tick();h.navQueue.push('activate');h.tick();
  assert.equal(h.outgoing.some(x=>x.url.endsWith('/proposal')),false);
  h.navQueue.push('right','activate');h.tick();
  assert.equal(h.outgoing.find(x=>x.url.endsWith('/proposal')).body.decision,'cancel');
});

test('tutorial to idle to legacy and back releases unused textures before loading replacements', () => {
  const h=harness();let revision=40;
  const actual=phase=>{const current={id:'0-'+phase,dish:'辣椒炒肉',title:'当前动作',status:'active',guidance:{stage:phase,ingredients:[]}};
    return {...state(revision++),recipe_version:2,current_step:current,steps:[current]};};
  const values=[actual('finish'),{...state(revision++),current_step:null,steps:[]},
    {...state(revision++),current_step:{id:'0-eggs',dish:'番茄炒蛋',title:'炒蛋',status:'active'},steps:[]},
    ...['prep','cut_pepper','cut_meat','oil','pepper','meat','season','finish'].map(actual)];
  values.forEach((value,i)=>{
    if(i)h.poll();h.reply('/state',value);h.tick();
    // A prior legacy pulse frame may still be pending. Drain it, the visible
    // fade and the final business frame instead of assuming exactly two fences.
    for(let attempt=0;attempt<8 && !h.outgoing.some(x=>x.url.endsWith('/displayed') && x.body.revision===value.revision);attempt++)h.present(1);
    assert.ok(h.outgoing.some(x=>x.url.endsWith('/displayed') && x.body.revision===value.revision),'missing Presented receipt for '+value.revision);
  });
  assert.ok(h.peakBytes()<524288);
  assert.ok(h.outgoing.filter(x=>x.url.endsWith('/displayed')).length>=values.length);
});

test('tutorial focus visibly hides the next instruction and dims the small navigation', () => {
  const h=harness(),current={id:'0-pepper',dish:'辣椒炒肉',title:'炒青椒',status:'active',guidance:{stage:'pepper',ingredients:[]}};
  const overview={...state(60),current_step:current,steps:[current],next_step:{title:'炒肉'},layout:'overview'};
  h.reply('/state',overview);h.tick();h.present();const action=h.texts.find(x=>x.text==='青椒炒至起皱，再盛出');assert.ok(action);assert.equal(action.font.size,28);
  h.poll();h.reply('/state',{...overview,revision:61,layout:'focus'});h.tick();
  assert.equal(action.font.size,30);
  assert.equal(h.images.find(x=>x.source?.includes('navigation')).opacity,0.4);
});

test('ready tutorial waits for explicit speech confirmation while processing and errors retain priority', () => {
  const h=harness(),current={id:'0-cut_pepper',dish:'辣椒炒肉',title:'纵切青椒',status:'active',guidance:{stage:'cut_pepper',ingredients:[],speech_hint:'切好了'}};
  const base={...state(70),current_step:current,steps:[current],capabilities:{asr:{available:true}}};
  h.reply('/state',base);h.tick();h.present();assert.ok(h.texts.some(x=>x.text==='等待你完成 · 可说：切好了'));
  h.fences.at(-1).state=1;h.tick();h.poll();h.reply('/state',{...base,revision:71,status:'processing'});h.tick();
  assert.ok(!h.texts.some(x=>x.text?.startsWith('等待你完成')));assert.ok(h.texts.some(x=>x.text?.includes('处理中')));
  h.fences.at(-1).state=1;h.tick();h.poll();h.reply('/state',{...base,revision:72,status:'error',message:'语音处理失败'});h.tick();
  assert.ok(!h.texts.some(x=>x.text?.startsWith('等待你完成')));assert.ok(h.texts.some(x=>x.text==='语音处理失败'));
});

test('native receipt waits for Presented; Failed and HTTP completion are insufficient', () => {
  const h = harness(); h.reply('/state', state()); h.tick();
  assert.equal(h.fences.length, 1);
  h.tick();
  assert.equal(h.outgoing.filter(r => r.url.endsWith('/displayed')).length, 0);
  h.fences[0].state = 2; h.tick();
  assert.equal(h.outgoing.filter(r => r.url.endsWith('/displayed')).length, 0);
  h.fences[1].state = 1; h.tick();
  assert.equal(h.outgoing.some(r=>r.url.endsWith('/displayed')),false,'base target presentation is only internal preparation');
  h.present();
  const receipt = h.outgoing.find(r => r.url.endsWith('/displayed'));
  assert.equal(receipt.body.revision, 1);
  assert.equal(receipt.body.request_id, 'command-1');
  assert.ok(receipt.body.presented_at > 0);
  h.reply('/displayed', { ok: true }); h.tick();
  assert.equal(h.outgoing.filter(r => r.url.endsWith('/displayed')).length, 1);
});

test('retained motion writes only after business Accepted and never changes resources or acknowledges Pending',()=>{
  const h=harness(),current={id:'0-oil',dish:'辣椒炒肉',title:'加油',status:'active',guidance:{stage:'oil',ingredients:[]}};
  h.reply('/state',{...state(101),current_step:current,steps:[current]});h.tick();
  const moving=h.images.find(x=>x.source?.endsWith('pour.png')),frame=h.images.find(x=>x.source?.includes('tutorial') && path.basename(x.source)==='oil.png'),business=h.fences.at(-1),sources=h.images.map(x=>x.source),start=[...moving.position];
  h.advance(1000);h.tick();assert.deepEqual(moving.position,start,'unaccepted destinations stay immutable');assert.equal(frame.opacity,.01);
  business.accepted=true;h.advance(40);h.tick();assert.notDeepEqual(moving.position,start);assert.ok(frame.opacity>.01 && frame.opacity<1,'waiting for Accepted is not counted as played fade time');
  assert.equal(business.state,0);assert.deepEqual(h.images.map(x=>x.source),sources);assert.equal(h.outgoing.some(x=>x.url.endsWith('/displayed')),false);
  h.advance(220);h.tick();assert.equal(frame.opacity,1);assert.equal(h.outgoing.some(x=>x.url.endsWith('/displayed')),false);
  business.state=1;h.tick();assert.equal(h.outgoing.some(x=>x.url.endsWith('/displayed')),false,'the transparent captured frame remains ineligible');
  h.present(1);assert.equal(h.outgoing.find(x=>x.url.endsWith('/displayed')).body.revision,101);
});

test('capture is explicitly initiated and PCM uses revision captured before a later state update', () => {
  const h = harness(); h.reply('/state', state()); h.tick();
  assert.equal(h.captures(), 0);
  h.textQueue.push({ text: '/录音' }); h.tick();
  assert.equal(h.captures(), 1);
  h.poll(); h.reply('/state', state(2));
  h.audioEvents.push({ type: 'state', state: 'recording' }, {
    type: 'audio', sampleRate: 16000, channels: 1, format: 's16le', sequence: 0, sampleOffset: 0,
    sampleCount: 2, data: Uint8Array.from([0, 1, 255, 127]),
  }, { type: 'end', status: 'completed', reason: 'none' });
  h.tick();
  const audio = h.outgoing.find(r => r.url.endsWith('/audio'));
  assert.equal(audio.body.base_revision, 1);
  assert.equal(audio.body.sample_rate, 16000);
  assert.equal(audio.body.pcm_base64, Buffer.from([0, 1, 255, 127]).toString('base64'));
  assert.equal('text' in audio.body, false);
});

test('initial readiness requires Presented and retries network/service failure without a command ID', () => {
  const h = harness(); h.reply('/state', { ...state(0), last_command: null }); h.tick();
  assert.equal(h.outgoing.some(r => r.url.endsWith('/ready')), false);
  h.fences[0].state = 1; h.tick();
  h.present();
  assert.equal(h.outgoing.filter(r => r.url.endsWith('/ready')).length, 1);
  assert.equal(h.outgoing.some(r => r.url.endsWith('/displayed')), false);
  h.reply('/ready', { error: 'temporary' }, 503);
  h.advance(2001); h.tick();
  assert.equal(h.outgoing.filter(r => r.url.endsWith('/ready')).length, 2);
  h.reply('/ready', { ok: true }); h.advance(3000); h.tick();
  assert.equal(h.outgoing.filter(r => r.url.endsWith('/ready')).length, 2);
  h.textQueue.push({ text: '/录音' }); h.tick();
  h.fences.at(-1).state = 1; h.tick();
  assert.equal(h.outgoing.filter(r => r.url.endsWith('/ready')).length, 3);
  const heartbeat = h.outgoing.filter(r => r.url.endsWith('/ready')).at(-1).body;
  assert.equal(heartbeat.session_id, h.outgoing.find(r => r.url.endsWith('/ready')).body.session_id);
  assert.ok(heartbeat.presented_at > 0);
});

test('background cancellation discards queued PCM and still drains authoritative end', () => {
  const h = harness(); h.reply('/state', state());
  h.textQueue.push({ text: '/录音' }); h.tick(); h.pause();
  h.audioEvents.push({ type: 'end', status: 'completed', reason: 'background' }); h.tick();
  assert.equal(h.outgoing.filter(r => r.url.endsWith('/audio')).length, 0);
  assert.equal(h.audioEvents.length, 0);
});


test('pending proposal is never auto confirmed; explicit navigation binds its ID and revision', () => {
  const h = harness();
  h.reply('/state', { ...state(3), proposal: { id: 'p3', summary: '改成三个人', base_revision: 3 } });
  h.tick();
  assert.equal(h.outgoing.some(r => r.url.endsWith('/proposal')), false);
  h.fences.at(-1).state = 1; h.tick();
  h.navQueue.push('right', 'activate'); h.tick();
  const decision = h.outgoing.find(r => r.url.endsWith('/proposal'));
  assert.equal(decision.body.proposal_id, 'p3');
  assert.equal(decision.body.base_revision, 3);
  assert.equal(decision.body.decision, 'cancel');
  assert.ok(decision.options.timeout >= 70000);
});

test('old recording controls cannot confirm a newly polled proposal', () => {
  const h = harness(); h.reply('/state', state()); h.tick();
  h.present();
  h.poll(); h.reply('/state', { ...state(2), proposal: { id: 'new-proposal' } });
  h.navQueue.push('activate'); h.tick();
  assert.equal(h.outgoing.some(r => r.url.endsWith('/proposal')), false);
  assert.equal(h.captures(), 0);
  assert.ok(h.labels.some(text => text.includes('画面更新中')));
  h.fences.at(-1).state = 1; h.tick();
  h.navQueue.push('activate'); h.tick();
  assert.equal(h.outgoing.find(r => r.url.endsWith('/proposal')).body.proposal_id, 'new-proposal');
});

test('stale proposal controls cannot execute a newly updated focus mode', () => {
  const h = harness(); h.reply('/state', { ...state(), proposal: { id: 'old' } }); h.tick();
  h.fences.at(-1).state = 1; h.tick();
  h.poll(); h.reply('/state', { ...state(2), layout: 'focus' });
  h.navQueue.push('right', 'activate'); h.tick();
  assert.equal(h.outgoing.some(r => /\/(proposal|command)$/.test(r.url)), false);
});

test('recording start label cannot secretly finish a capture started by text', () => {
  const h = harness(); h.reply('/state', state()); h.tick();
  h.present();
  h.textQueue.push({ text: '/录音' }); h.navQueue.push('activate'); h.tick();
  assert.equal(h.captures(), 1);
  assert.equal(h.finishes(), 0);
  assert.ok(h.labels.some(text => text.includes('画面更新中')));
});

test('Pending and Failed control frames cannot execute keyboard actions', () => {
  const h = harness(); h.reply('/state', state()); h.tick();
  h.navQueue.push('activate'); h.tick(); assert.equal(h.captures(), 0);
  h.fences.at(-1).state = 2;
  h.navQueue.push('activate'); h.tick(); assert.equal(h.captures(), 0);
  h.fences.at(-1).state = 1;
  h.navQueue.push('activate'); h.tick(); assert.equal(h.captures(), 1);
});

test('finish recording label never starts a new recording after audio ends', () => {
  const h = harness(); h.reply('/state', state());
  h.textQueue.push({ text: '/录音' }); h.tick();
  h.fences.at(-1).state = 1; h.tick();
  h.audioEvents.push({ type: 'end', status: 'completed' });
  h.navQueue.push('activate'); h.tick();
  assert.equal(h.captures(), 1);
  assert.equal(h.finishes(), 0);
});

test('rapid selection executes the presented right action and repeated Enter waits for next frame', () => {
  const h = harness(); h.reply('/state', { ...state(), layout: 'focus' }); h.tick();
  h.fences.at(-1).state = 1; h.tick();
  h.navQueue.push('right', 'activate', 'activate'); h.tick();
  const commands = h.outgoing.filter(r => r.url.endsWith('/command'));
  assert.equal(commands.length, 1);
  assert.equal(commands[0].body.text, '总览模式');
});

test('revision change alone invalidates the presented action binding', () => {
  const h = harness(); h.reply('/state', state()); h.tick();
  h.fences.at(-1).state = 1; h.tick();
  h.poll(); h.reply('/state', state(2)); h.navQueue.push('activate'); h.tick();
  assert.equal(h.captures(), 0);
});

test('background invalidates controls until foreground presents a fresh frame', () => {
  const h = harness(); h.reply('/state', state()); h.tick();
  h.fences.at(-1).state = 1; h.tick(); h.pause(); h.resume();
  h.reply('/state', state()); h.navQueue.push('activate'); h.tick();
  assert.equal(h.captures(), 0);
  h.fences.at(-1).state = 1; h.tick(); h.navQueue.push('activate'); h.tick();
  assert.equal(h.captures(), 1);
});

test('recipe preview offers return to cooking using the visible action set', () => {
  const h = harness(); h.reply('/state', { ...state(), response: { kind: 'recipe', recipe: { name: '炒肉', steps: [] } } }); h.tick();
  h.fences.at(-1).state = 1; h.tick();
  assert.ok(h.labels.some(text => text.includes('回到做饭')));
  assert.ok(h.labels.some(text => text.includes('Client ←/→选择 · 确认执行')));
  h.navQueue.push('right', 'activate'); h.tick();
  assert.equal(h.outgoing.find(r => r.url.endsWith('/command')).body.text, '总览模式');
});

test('text and voice bind proposal identity at submission and capture start', () => {
  const h = harness();
  h.reply('/state', { ...state(4), proposal: { id: 'p4' } });
  h.textQueue.push({ text: '确认' }); h.tick();
  assert.equal(h.outgoing.find(r => r.url.endsWith('/command')).body.proposal_id, 'p4');
  h.textQueue.push({ text: '/录音' }); h.tick();
  h.poll(); h.reply('/state', { ...state(5), proposal: { id: 'p5' } });
  h.audioEvents.push({ type: 'audio', sampleRate: 16000, channels: 1, format: 's16le', sequence: 0,
    sampleOffset: 0, sampleCount: 1, data: Uint8Array.from([0, 1]) }, { type: 'end', status: 'completed' });
  h.tick();
  const audio = h.outgoing.find(r => r.url.endsWith('/audio'));
  assert.equal(audio.body.proposal_id, 'p4');
  assert.equal(audio.body.base_revision, 4);
});


test('successful native audio retains transcript separately from recipe result', () => {
  const h=harness(); h.reply('/state',state(1));
  h.textQueue.push({text:'/录音'}); h.tick();
  h.audioEvents.push({type:'audio',sampleRate:16000,channels:1,format:'s16le',sequence:0,
    sampleOffset:0,sampleCount:1,data:Uint8Array.from([0,1])},{type:'end',status:'completed'});
  h.tick();
  h.reply('/audio',{...state(2),transcript:'辣椒炒肉怎么做',response:{kind:'recipe',text:'先切肉再炒',recipe:{name:'辣椒炒肉',ingredients:[],steps:[{title:'切好肉片'}]}}});
  h.fences.at(-1).state=1; h.tick();
  assert.ok(h.labels.some(text=>text.startsWith('听到：辣椒炒肉怎么做')));
  assert.ok(h.labels.some(text=>text.includes('预览 辣椒炒肉\n仅查看菜谱 · 先：切好肉片')));
});

test('Presented before required images finish loading cannot acknowledge that revision', () => {
  const h = harness({ autoCompleteImages: false });
  h.reply('/state', state(12)); h.tick();
  assert.ok(h.images.some(image => image.source), 'native kitchen must request real image assets');
  // Images finish after this frame was captured. Its fence must remain ineligible.
  for (const image of h.images) if (image.source) image.complete();
  h.fences[0].state = 1; h.tick();
  assert.equal(h.outgoing.some(request => request.url.endsWith('/displayed')), false);
  assert.equal(h.outgoing.some(request => request.url.endsWith('/ready')), false);
  assert.ok(h.fences.length >= 2, 'loaded artwork must receive a new presentation fence');
  h.fences.at(-1).state = 1; h.tick();
  h.present();
  assert.equal(h.outgoing.filter(request => request.url.endsWith('/displayed')).length, 1);
  assert.equal(h.outgoing.find(request => request.url.endsWith('/displayed')).body.revision, 12);
});

test('image load failure leaves text available without claiming graphics presentation', () => {
  const h = harness({ autoCompleteImages: false });
  h.reply('/state', state(13)); h.tick();
  for (const image of h.images) if (image.source) image.complete(1);
  for (let i = 0; i < 3; i++) {
    h.fences.at(-1).state = 1; h.advance(250); h.tick();
  }
  assert.equal(h.outgoing.some(request => request.url.endsWith('/displayed')), false);
  assert.equal(h.outgoing.some(request => request.url.endsWith('/ready')), false);
  assert.ok(h.labels.some(text => text.includes('素材加载失败')));
  h.textQueue.push({ text: '刚才做到哪了' }); h.tick();
  assert.equal(h.outgoing.find(request => request.url.endsWith('/command')).body.text, '刚才做到哪了');
});

test('image readiness changing while a native fence is pending invalidates its receipt', () => {
  const h = harness();
  h.reply('/state', state(15)); h.tick();
  const background = h.images.find(image => image.source);
  assert.ok(background);
  background.complete(1);
  h.fences[0].state = 1; h.tick();
  assert.equal(h.outgoing.some(request => request.url.endsWith('/displayed')), false);
  background.complete(0);
  h.fences.at(-1).state = 1; h.tick();
  assert.equal(h.outgoing.some(request => request.url.endsWith('/displayed')), false);
  h.fences.at(-1).state = 1; h.tick();
  h.present();
  assert.equal(h.outgoing.filter(request => request.url.endsWith('/displayed')).length, 1);
  assert.equal(h.outgoing.find(request => request.url.endsWith('/displayed')).body.revision, 15);
});

test('retained motion survives pending business frames without changing cooking snapshot or exact headcount', () => {
  const h = harness();
  const current = { id: '0-pepper', dish: '辣椒炒肉', title: '先炒青椒', status: 'active', resource: 'burner', burner_slot: 1 };
  const actual = { ...state(14), meal: { servings: 12, burners: 2, dishes: ['辣椒炒肉'] }, current_step: current, steps: [current] };
  const before = JSON.stringify(actual);
  h.reply('/state', actual); h.tick();
  const moving = h.images.find(image => image.source && path.basename(image.source) === 'spatula.png');
  assert.ok(moving);
  const first = moving.position;
  h.fences.at(-1).state = 1; h.advance(250); h.tick();
  assert.notDeepEqual(moving.position, first);
  assert.equal(moving.animateCalls,0);
  assert.equal(JSON.stringify(actual), before);
  assert.equal(h.images.filter(image => image.opacity > 0 && image.source && path.basename(image.source) === 'plate.png').length, 6);
  assert.ok(h.labels.some(text => /12 人/.test(text)));
});
