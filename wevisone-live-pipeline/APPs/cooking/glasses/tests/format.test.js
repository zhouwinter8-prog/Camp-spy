'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { wrap, countdown, model } = require('../src/format');

test('tutorial keeps actual action and planned amounts separate from questions and confirmed history', () => {
  const state={current_step:{title:'加入食用油',guidance:{stage:'oil',label:'加油',ingredients:[{name:'食用油',quantity:30,unit:'毫升'}],speech_hint:'油加好了'}},
    next_step:{title:'先炒青椒'},response:{kind:'clarification',text:'你想做哪道菜？'},
    ingredient_confirmations:[{name:'生抽',quantity:10,unit:'毫升',source:'voice'}]};
  const result=model(state,0);
  assert.equal(result.currentAction,'加入食用油');
  assert.equal(result.plannedIngredients,'食用油 30毫升');
  assert.equal(result.question,'你想做哪道菜？');
  assert.equal(result.upNext,'先炒青椒');
  assert.match(result.confirmedIngredients,/生抽 10毫升/);
  assert.doesNotMatch(result.confirmedIngredients,/食用油/);
  const full='这是询问，还没有确认完成。请先核对当前步骤，完成后请明确说“完成这一步”。';
  const question=model({...state,response:{kind:'clarification',text:full}},0);
  assert.equal(question.tutorialQuestion,'核对当前步骤；完成后说“完成这一步”');
  assert.equal(question.question,full,'controller detail keeps the full authoritative clarification');
  assert.equal(model({...state,response:{kind:'clarification',text:full.replace('请先核对','请核对').replace('请明确说','明确说')}},0).tutorialQuestion,question.tutorialQuestion);
});

test('countdown rounds up, handles minute boundaries, and requests a check at expiry', () => {
  assert.equal(countdown({ deadline: 161, status: 'running' }, 100.01), '01:01');
  assert.equal(countdown({ deadline: 160, status: 'running' }, 100), '01:00');
  assert.equal(countdown({ deadline: 100, status: 'running' }, 100), '请检查');
  assert.equal(countdown({ deadline: 999, status: 'elapsed' }, 100), '请检查');
  assert.equal(countdown(null, 100), '--:--');
});

test('mixed width Chinese labels remain bounded without splitting Unicode', () => {
  assert.equal(wrap('番茄炒蛋ABC', 8, 2), '番茄炒蛋\nABC');
  assert.equal(wrap('一二三四五六七八九十', 8, 2), '一二三四\n五六七…');
  assert.equal(wrap('A😀B', 4, 2), 'A😀B');
  assert.equal(wrap('准备\n下锅', 8, 2), '准备\n下锅');
});

test('focus retains authoritative action and elapsed reminders never become step confirmations', () => {
  const state = { layout: 'focus', current_step: { title: '翻炒番茄', dish: '番茄炒蛋', status: 'active' },
    timers: [{ label: '旧计时器', status: 'cancelled', deadline: 10 }, { label: '焖煮', status: 'running', deadline: 100 }],
    memory: [{ text: '已打散鸡蛋' }], meal: { servings: 3, burners: 1, deadline: '19:00', dishes: ['番茄炒蛋'] } };
  const result = model(state, 101);
  assert.equal(result.focus, true);
  assert.equal(result.action, '翻炒番茄');
  assert.equal(result.timers[0].value, '请检查');
  assert.equal(result.timers[1].value, '--:--');
  assert.equal(result.memory, '已打散鸡蛋');
  assert.equal(state.current_step.status, 'active');
  assert.match(result.header, /3 人.*1 灶.*19:00/);
});

test('recall promotes actual completion evidence after a later condition update in both layouts', () => {
  const proof = '最近证据：用户确认完成：切番茄、打散鸡蛋；当前：热锅后炒鸡蛋并盛出';
  const state = { current_step: { title: '热锅后炒鸡蛋并盛出' },
    memory: [{ text: '用户确认完成：切番茄、打散鸡蛋' }, { text: '条件更新：3人，1个灶，19:00开饭。' }],
    response: { kind: 'recall', text: proof } };
  for (const layout of ['overview', 'focus']) {
    const result = model({ ...state, layout }, 100);
    assert.equal(result.recall, true);
    assert.equal(result.action, proof);
    assert.match(wrap(result.action, 44, 3), /用户确认完成/);
    assert.doesNotMatch(result.action, /条件更新/);
  }
});

test('proposal overrides current action until a guarded decision; recipe is read-only preview', () => {
  const base = { current_step: { title: '正在切菜' }, meal: { dishes: ['番茄炒蛋'] } };
  const proposal = model({ ...base, proposal: { summary: '今晚改为三个人吃饭' } }, 100);
  assert.equal(proposal.proposal, true);
  assert.equal(proposal.action, '今晚改为三个人吃饭');
  assert.match(proposal.next, /确认后/);
  const recipe = { name: '辣椒炒肉', ingredients: [{ name: '猪肉', quantity: 200, unit: '克' }], steps: [{title:'分别切好青椒和肉片'}, {title:'翻炒'}] };
  const result = model({ ...base, response: { kind: 'recipe', text: '先切肉再炒', recipe } }, 100);
  assert.equal(result.recipe, true);
  assert.equal(result.action, '预览 辣椒炒肉\n仅查看菜谱 · 先：分别切好青椒和肉片');
  assert.equal(result.action.split('辣椒炒肉').length - 1, 1);
  assert.equal(result.recipeSteps, 2);
  assert.match(result.next, /猪肉 200克/);
  assert.match(result.memory, /用辣椒炒肉新建一顿饭/);
  assert.equal(base.current_step.title, '正在切菜');
});

test('previewing an already cooking dish preserves its step and uses neutral preview copy', () => {
  const state = {meal:{dishes:['番茄炒蛋']},current_step:{title:'翻炒番茄'},
    response:{kind:'recipe',recipe:{name:'番茄炒蛋',steps:[{title:'切番茄'}]}}};
  const result = model(state,100);
  assert.match(result.action, /预览 番茄炒蛋\n仅查看菜谱/);
  assert.doesNotMatch(result.action, /尚未开始/);
  assert.equal(state.current_step.title, '翻炒番茄');
});

test('clarification is the main action instead of the old cooking step in either layout', () => {
  for (const layout of ['overview', 'focus']) {
    const result = model({layout, meal:{dishes:['番茄炒蛋']}, current_step:{title:'切番茄'},
      response:{kind:'clarification',text:'你想做哪道菜？'}}, 100);
    assert.equal(result.clarification, true);
    assert.equal(result.action, '你想做哪道菜？');
    assert.equal(result.dish, '需要你补充');
    assert.match(result.next, /不改变当前做饭/);
  }
});
