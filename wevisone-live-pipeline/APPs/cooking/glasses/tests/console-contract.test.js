'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function harness() {
  const nodes = new Map(), outgoing = [];
  const node = () => ({ value: '', textContent: '', hidden: false, disabled: false, listeners: {}, children: [],
    style: {}, dataset: {},
    classList: { values: new Set(), toggle(name, enabled) { if (enabled) this.values.add(name); else this.values.delete(name); }, add() {}, remove() {} },
    addEventListener(event, fn) { this.listeners[event] = fn; },
    replaceChildren(...items) { this.children = items; }, append(...items) { this.children.push(...items); }, focus() {},
  });
  const get = id => { if (!nodes.has(id)) nodes.set(id, node()); return nodes.get(id); };
  const shortcuts = ['这一步完成了', '撤销上一步', '显示总览'].map(command => Object.assign(node(), { dataset: { command } }));
  let response = {};
  const context = vm.createContext({
    document: { getElementById: get, createElement: node, querySelectorAll: () => shortcuts },
    window: { addEventListener() {} }, navigator: { clipboard: { async writeText() {} } },
    crypto: { randomUUID: () => 'test-request' }, setInterval() {}, clearTimeout() {},
    Float32Array, ArrayBuffer, Uint8Array, DataView, Date,
    btoa: value => Buffer.from(value, 'binary').toString('base64'),
    async fetch(path, options) { outgoing.push({ path, body: options?.body && JSON.parse(options.body) });
      return { ok: response.ok !== false, async json() { return response.data; } }; },
  });
  const html = fs.readFileSync(require.resolve('../../console.html'), 'utf8');
  vm.runInContext(html.match(/<script>([\s\S]*?)<\/script>/)[1].replace(/    poll\(\);\s*setInterval\(poll, 350\);/, ''), context);
  vm.runInContext('state = { revision: 2, meal: {}, capabilities: {} };', context);
  return { get, outgoing, shortcuts, html, run: code => vm.runInContext(code, context), response(value) { response = value; } };
}

test('recipe preview names the current task and blocks task shortcuts until returning', async () => {
  const h = harness();
  h.run(`render({revision: 5, meal: {dishes:['番茄炒蛋']}, current_step: {title:'切番茄'},
    ingredients:[{dish:'番茄炒蛋', name:'盐', quantity:2, unit:'克'}],
    response:{kind:'recipe',recipe:{name:'辣椒炒肉',ingredients:[{name:'猪肉',quantity:200,unit:'克'}]}}});`);
  assert.match(h.get('recipeName').textContent, /预览.*辣椒炒肉/);
  assert.match(h.get('currentTask').textContent, /当前做饭.*番茄炒蛋.*切番茄/);
  assert.match(h.get('currentAction').textContent, /预览.*辣椒炒肉/);
  assert.match(h.get('recipeText').textContent, /仅查看菜谱 · 做饭进度未改变/);
  assert.match(h.get('stepActionHint').textContent, /预览.*回到当前做饭/);
  assert.equal(h.shortcuts[0].disabled, true);
  assert.equal(h.shortcuts[1].disabled, true);
  assert.match(h.get('mealIngredients').children[0].textContent, /番茄炒蛋.*盐.*2克/);
  assert.doesNotMatch(h.get('mealIngredients').children[0].textContent, /猪肉/);
  assert.equal(h.outgoing.length, 0);
  h.response({data:{revision:6,meal:{dishes:['番茄炒蛋']},current_step:{title:'切番茄'}}});
  await h.get('returnToMeal').listeners.click();
  assert.equal(h.outgoing[0].body.text, '显示总览');
  assert.equal(h.shortcuts[0].disabled, false);
  assert.equal(h.get('recipeCard').hidden, true);
});

test('active tutorial retains its action under a separate clarification and shows only confirmed ledger entries', () => {
  const h=harness();
  h.run(`render({revision:5,recipe_version:2,meal:{dishes:['辣椒炒肉']},
    current_step:{id:'0-season',dish:'辣椒炒肉',title:'加入生抽后炒匀',status:'active',guidance:{stage:'season',label:'调味',ingredients:[{name:'生抽',quantity:20,unit:'毫升'}]}},
    response:{kind:'clarification',text:'你想做哪道菜？'},ingredient_confirmations:[{step_id:'0-oil',dish:'辣椒炒肉',name:'食用油',quantity:30,unit:'毫升',source:'voice'}]});`);
  assert.equal(h.get('currentAction').textContent,'加青椒和生抽，翻炒均匀');
  assert.equal(h.get('questionText').textContent,'你想做哪道菜？');
  assert.match(h.get('tutorialIngredients').textContent,/计划.*生抽 20毫升/);
  assert.match(h.get('confirmedIngredients').children[0].textContent,/食用油 30毫升.*语音/);
  assert.doesNotMatch(h.get('confirmedIngredients').children[0].textContent,/生抽/);
  assert.equal(h.get('glass').classList.values.has('tutorial-frozen'),true);
  h.run(`render({revision:6,meal:{dishes:['辣椒炒肉']},current_step:{id:'0-prep',dish:'辣椒炒肉',title:'备料',guidance:{stage:'prep',ingredients:[{name:'猪肉',quantity:500,unit:'克'},{name:'青椒',quantity:6,unit:'个'},{name:'食用油',quantity:30,unit:'毫升'},{name:'生抽',quantity:20,unit:'毫升'}]}},response:{kind:'clarification',text:'你想调整什么？'}});`);
  assert.equal(h.get('tutorialIngredients').textContent,'猪肉500克 · 青椒6个\n食用油30毫升 · 生抽20毫升');
  assert.equal(h.get('currentAction').textContent,'备齐食材，生熟用具分开');
});

test('tutorial agent stops showing understanding as soon as its command completes', async () => {
  const h=harness();
  const snapshot={revision:5,meal:{dishes:['辣椒炒肉']},steps:[],
    current_step:{id:'0-oil',dish:'辣椒炒肉',title:'加油',status:'active',guidance:{stage:'oil',label:'加入食用油',ingredients:[]}}};
  h.response({data:snapshot});
  h.run('serviceConnected=true;');
  h.run('render('+JSON.stringify(snapshot)+');');
  await h.run("submit('这一步完成了');");
  assert.equal(h.get('dockAgent').textContent,'陪做');
});

test('console uses the same exact pepper queue and three readable cut states as native', () => {
  const {pepperInventory}=require('../src/scene-model'),h=harness();
  for(const q of [.5,1.5,3,6,18])for(const phase of ['prep','cut_pepper'])
    assert.deepEqual(JSON.parse(h.run(`JSON.stringify(pepperInventory(${q},'${phase}'))`)),pepperInventory(q,phase));
  const metadata={width:600,height:260,frames:{cut_pepper:'cut_pepper.png'},overlays:{},phaseOverlays:{cut_pepper:[]},
    animations:{cut_pepper:{file:'cut_pepper-motion.png',columns:3,rows:1,frameCount:3,fps:3,frameDurationsMs:[500,350,650],bounds:{x:180,y:40,width:156,height:125}}},phaseAnimations:{cut_pepper:['cut_pepper']},
    props:{wholePepper:{file:'whole-pepper.png',displayWidth:32,displayHeight:53},halfPepper:{file:'half-pepper.png',displayWidth:32,displayHeight:53}},quantityQueue:{cut_pepper:{x:80,y:52,width:80,height:180}},
    labels:{cut_pepper:[{text:'切后形状',bounds:{x:350,y:192,width:170,height:24}}]}};
  h.run('tutorialManifest='+JSON.stringify(metadata)+';serviceConnected=true;');
  function show(q,revision) {h.run(`render({revision:${revision},meal:{dishes:['辣椒炒肉']},steps:[],capabilities:{asr:{available:true}},current_step:{id:'0-cut_pepper',dish:'辣椒炒肉',title:'纵切成条',status:'active',guidance:{stage:'cut_pepper',speech_hint:'切好了',ingredients:[{name:'青椒',quantity:${q},unit:'个'}]}}});`);}
  show(3,10);
  assert.equal(h.get('tutorialOverlays').children.filter(x=>x.dataset.kind==='wholePepper').length,2);
  const atlas=h.get('tutorialOverlays').children.find(x=>x.className.includes('tutorial-atlas'));
  assert.equal(atlas.style.animationDuration,'1500ms');assert.equal(atlas.style.backgroundSize,'300% 100%');assert.equal(atlas.style.transform,undefined);
  assert.match(h.get('tutorialAnimationStyle').textContent,/background-position:50% 0%/);
  assert.ok(h.get('tutorialOverlays').children.some(x=>x.textContent==='切后形状' && x.className.includes('tutorial-shape-caption')));
  assert.match(h.get('tutorialQuantity').textContent,/示范1个 · 待切2个/);
  assert.equal(h.get('memoryHint').textContent,'等待你完成 · 可说：切好了');
  show(1.5,11);assert.equal(h.get('tutorialOverlays').children.filter(x=>x.dataset.kind==='halfPepper').length,1);
  show(18,12);assert.equal(h.get('tutorialOverlays').children.filter(x=>x.dataset.kind==='wholePepper').length,5);assert.match(h.get('tutorialQuantity').textContent,/另12个未画出/);
});

test('preview still allows an explicit new meal request and starts with an empty draft', async () => {
  const h = harness();
  assert.match(h.html, /placeholder="今晚两个人[^\"]*"\s*>\s*<\/textarea/);
  h.run("render({revision:5,meal:{},response:{kind:'recipe',recipe:{name:'辣椒炒肉'}}});");
  h.response({data:{revision:6,meal:{},message:'请确认'}});
  await h.get('useRecipe').listeners.click();
  assert.equal(h.outgoing[0].body.text, '用辣椒炒肉新建一顿饭');
});

test('clarification promotes the question and keeps actual task context', () => {
  const h = harness();
  h.run("render({revision:5,meal:{dishes:['番茄炒蛋']},current_step:{title:'切番茄'},response:{kind:'clarification',text:'你想做哪道菜？'}});");
  assert.equal(h.get('currentAction').textContent, '你想做哪道菜？');
  assert.match(h.get('phase').textContent, /需要你补充/);
  assert.match(h.get('nextAction').textContent, /不改变当前做饭/);
});

test('clarification selects the expanded question layout and returning clears it', () => {
  const h = harness();
  h.run("render({revision:5,meal:{},response:{kind:'clarification',text:'你想继续当前的辣椒炒肉，还是只查看另一道菜？请补充菜名。'}});");
  assert.equal(h.get('glass').classList.values.has('clarification'), true);
  h.run("render({revision:6,meal:{},current_step:{title:'切番茄'}});");
  assert.equal(h.get('glass').classList.values.has('clarification'), false);
});

test('preview quantities use the returned serving count without rescaling by the meal', () => {
  const h = harness();
  h.run(`render({revision:5,meal:{servings:3,dishes:['番茄炒蛋']},response:{kind:'recipe',
    recipe:{name:'辣椒炒肉',base_servings:2,servings:4,ingredients:[{name:'猪肉',quantity:400,unit:'克'}]}}});`);
  assert.match(h.get('recipeText').textContent, /4 人份/);
  assert.doesNotMatch(h.get('recipeText').textContent, /2 人份|3 人份/);
  assert.equal(h.get('recipeIngredients').children[0].textContent, '猪肉 400克');
});

test('previewing the current dish never claims it has not started', () => {
  const h = harness();
  h.run(`render({revision:5,meal:{dishes:['番茄炒蛋']},current_step:{title:'翻炒番茄'},
    response:{kind:'recipe',recipe:{name:'番茄炒蛋',base_servings:2}}});`);
  assert.match(h.get('recipeText').textContent, /仅查看菜谱 · 做饭进度未改变/);
  assert.doesNotMatch(h.get('recipeText').textContent, /尚未开始/);
  assert.doesNotMatch(h.get('phase').textContent, /尚未开始/);
  assert.match(h.get('currentTask').textContent, /翻炒番茄/);
});

test('successful connection clears the initial indented loading message', async () => {
  const h = harness();
  h.get('feedback').textContent = '\n          正在连接本地服务…\n        ';
  h.response({data:{revision:3,meal:{}}});
  await h.run('poll();');
  assert.equal(h.get('feedback').textContent, '可以输入新安排，或点击开始说话。');
});

for (const failed of [false, true]) {
  test(`ASR ${failed ? 'error' : 'success'} preserves recoverable transcript and fills unchanged draft`, async () => {
    const h = harness(); h.get('command').value = '原来的安排';
    h.response({ ok: !failed, data: failed ? { error: '模型未就绪', transcript: '三个人吃饭' }
      : { revision: 3, message: '请确认', transcript: '三个人吃饭', meal: {}, capabilities: {} } });
    await h.run(`recording = { inputVersion, inputValue: $('command').value, revision: 2, id: 'audio',
      chunks: [], rate: 16000, processor: {disconnect() {}}, source: {disconnect() {}},
      stream: {getTracks() { return []; }}, context: {async close() {}} }; stopRecording();`);
    assert.equal(h.get('command').value, '三个人吃饭');
    assert.equal(h.get('transcriptText').textContent, '三个人吃饭');
    assert.equal(h.get('transcriptCard').hidden, false);
  });
}

test('typing during audio capture survives ASR, with explicit use appending transcript', () => {
  const h = harness();
  h.get('command').value = '初稿';
  h.run("globalThis.capture = { inputVersion, inputValue: $('command').value };");
  h.get('command').value = '我新写的安排'; h.get('command').listeners.input();
  h.run("recoverTranscript('识别的安排', capture);");
  assert.equal(h.get('command').value, '我新写的安排');
  assert.equal(h.get('transcriptText').textContent, '识别的安排');
  h.get('useTranscript').listeners.click();
  assert.equal(h.get('command').value, '我新写的安排\n识别的安排');
});

test('proposal rendering cannot submit; explicit confirm sends captured ID and revision', async () => {
  const h = harness();
  h.run("render({revision: 5, meal: {}, proposal: {id: 'p5', summary: '三个人', actions: [{op:'meal.update',servings:3}]}});");
  assert.equal(h.outgoing.length, 0);
  assert.equal(h.get('proposalCard').hidden, false);
  assert.match(h.get('proposalActions').children[0].textContent, /3 人/);
  h.response({ data: { revision: 6, meal: {}, message: '已确认' } });
  await h.get('confirmProposal').listeners.click();
  assert.deepEqual(h.outgoing[0], { path: '/proposal', body: {
    proposal_id: 'p5', decision: 'confirm', base_revision: 5, request_id: 'test-request', source: 'text' } });
});
