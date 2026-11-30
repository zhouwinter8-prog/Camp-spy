'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { sceneModel, pepperInventory } = require('../src/scene-model');

test('pepper inventory preserves exact planned quantity with a bounded illustrative queue', () => {
  assert.deepEqual(pepperInventory(3,'cut_pepper'),{quantity:3,demonstrationQuantity:1,wholeCount:2,halfCount:0,extraQuantity:0,label:'示范1个 · 待切2个'});
  const six=pepperInventory(6,'cut_pepper');assert.equal(six.wholeCount,5);assert.equal(six.extraQuantity,0);
  const eighteen=pepperInventory(18,'cut_pepper');assert.equal(eighteen.wholeCount,5);assert.equal(eighteen.extraQuantity,12);assert.match(eighteen.label,/另12个未画出/);
  const fractional=pepperInventory(1.5,'cut_pepper');assert.equal(fractional.wholeCount,0);assert.equal(fractional.halfCount,1);assert.match(fractional.label,/待切半个/);
  const half=pepperInventory(.5,'cut_pepper');assert.equal(half.demonstrationQuantity,0);assert.match(half.label,/仅示范切法.*半个/);
  assert.equal(pepperInventory(3,'prep').wholeCount,3);
  assert.equal(pepperInventory(18,'prep').extraQuantity,13);
  assert.equal(pepperInventory(NaN,'prep'),null);
  const missingHalf=pepperInventory(1.5,'cut_pepper',false);assert.equal(missingHalf.halfCount,0);assert.equal(missingHalf.extraQuantity,.5);assert.match(missingHalf.label,/另0.5个未画出/);
});

test('pepper drawing follows current guidance rather than guessing amount from servings or elapsed frames', () => {
  const current={id:'0-cut_pepper',dish:'辣椒炒肉',status:'active',guidance:{stage:'cut_pepper',ingredients:[{name:'青椒',quantity:1.5,unit:'个'}]}};
  const state={meal:{servings:12,dishes:['辣椒炒肉']},current_step:current,steps:[current]},before=JSON.stringify(state);
  for(const time of [0,500,850,1500,90000]) {
    const inventory=sceneModel(state,time).pepperInventory;
    assert.equal(inventory.quantity,1.5);assert.equal(inventory.halfCount,1);assert.equal(inventory.wholeCount,0);
  }
  assert.equal(JSON.stringify(state),before);assert.equal(state.current_step.status,'active');
});

const recipes = [
  ['辣椒炒肉', 'pepper', ['prep', 'pepper', 'meat', 'finish']],
  ['番茄炒蛋', 'tomato', ['prep', 'eggs', 'tomato', 'finish']],
  ['紫菜蛋花汤', 'soup', ['prep', 'boil', 'finish']],
];

test('guidance-backed pepper steps select distinct closeups and motion without migrating legacy tasks', () => {
  const keys = ['prep','cut_pepper','cut_meat','oil','pepper','meat','season','finish'];
  const motions = ['none','chopping','chopping','pouring','stirring','stirring','pouring','plating'];
  for (let i=0;i<keys.length;i++) {
    const current={id:'0-'+keys[i],dish:'辣椒炒肉',status:'active',guidance:{stage:keys[i],label:'动作'}};
    const state={recipe_version:2,meal:{dishes:['辣椒炒肉']},steps:[current],current_step:current};
    const result=sceneModel(state,125);
    assert.equal(result.tutorial,true); assert.equal(result.phase,keys[i]); assert.equal(result.motion,motions[i]);
    state.response={kind:'clarification',text:'请补充'};
    assert.equal(sceneModel(state,125).phase,keys[i]); assert.equal(sceneModel(state,125).animated,false);
  }
  assert.equal(sceneModel(snapshot(recipes[0])).tutorial,false);
  const last={id:'0-finish',dish:'辣椒炒肉',status:'done',guidance:{stage:'finish'}};
  assert.equal(sceneModel({recipe_version:2,steps:[last]}).tutorial,true);
  assert.equal(sceneModel({recipe_version:2,steps:[last]}).phase,'served');
});

// Engine snapshots use <dish index>-<recipe key>, active/pending/done and 1-based slots.
function snapshot([dish, , keys], index = 0) {
  const steps = keys.map((key, i) => ({
    id: `0-${key}`, dish, title: '标题可以随时更改',
    resource: key === 'prep' ? 'hands' : 'burner',
    ...(key === 'prep' ? {} : { burner_slot: 2 }),
    status: i < index ? 'done' : i === index ? 'active' : 'pending',
  }));
  return { meal: { servings: 3, burners: 2, dishes: [dish] }, steps,
    current_step: steps[index] || null, timers: [], response: null, proposal: null };
}

for (const recipe of recipes) {
  test(`${recipe[0]} maps every authoritative step and explicit completion`, () => {
    for (let index = 0; index < recipe[2].length; index++) {
      const result = sceneModel(snapshot(recipe, index), 125);
      assert.equal(result.dishKey, recipe[1]);
      assert.equal(result.phase, recipe[2][index]);
      assert.equal(result.stepId, `0-${recipe[2][index]}`);
      assert.equal(result.activeBurner, index ? 2 : null);
      assert.equal(result.motion, index ? recipe[1] === 'soup' ? 'steam' : 'stirring' : 'chopping');
      assert.deepEqual(result.progress, { completed: index, total: recipe[2].length, ratio: index / recipe[2].length });
    }
    const served = sceneModel(snapshot(recipe, recipe[2].length), 125);
    assert.equal(served.phase, 'served');
    assert.equal(served.dishKey, recipe[1]);
    assert.equal(served.progress.ratio, 1);
    assert.equal(served.motion, 'none');
    assert.equal(served.activeBurner, null);
  });
}

test('undo returns immediately to the prior actual step; new meal returns idle', () => {
  assert.equal(sceneModel(snapshot(recipes[0], 2), 0).phase, 'meat');
  assert.equal(sceneModel(snapshot(recipes[0], 1), 0).phase, 'pepper');
  const fresh = sceneModel({ meal: { dishes: [], servings: 2, burners: 2 }, steps: [], current_step: null }, 0);
  assert.equal(fresh.phase, 'idle');
  assert.equal(fresh.dishKey, 'none');
  assert.equal(fresh.dishCount, 0);
  assert.deepEqual(fresh.progress, { completed: 0, total: 0, ratio: 0 });
});

test('preview is static prep for each recipe and preserves actual progress and meal', () => {
  for (const [dish, dishKey] of recipes) {
    const state = snapshot(recipes[0], 2);
    state.response = { kind: 'recipe', recipe: { name: dish, steps: [{ title: 'never inspect me' }] } };
    const before = JSON.stringify(state);
    const result = sceneModel(state, 500);
    assert.equal(result.preview, true);
    assert.equal(result.dishKey, dishKey);
    assert.equal(result.phase, 'prep');
    assert.equal(result.frozen, true);
    assert.equal(result.activeBurner, null);
    assert.equal(result.progress.completed, 2);
    assert.equal(JSON.stringify(state), before);
  }
});

test('unconfirmed proposal preserves actual scene even with recipe response', () => {
  const state = snapshot(recipes[0], 2);
  const actual = sceneModel(state, 125);
  state.response = { kind: 'recipe', recipe: { name: '紫菜蛋花汤' } };
  state.proposal = { actions: [{ command: '新建任务' }], summary: '改做汤' };
  assert.deepEqual(sceneModel(state, 125), { ...actual, pendingProposal: true, animated: false, frozen: true, motionFrame: 0 });
});

test('clarification preserves the actual stage but freezes illustrative action', () => {
  const state = snapshot(recipes[0], 2);
  state.response = { kind: 'clarification', text: '你想做哪道菜？' };
  const before = JSON.stringify(state);
  const visual = sceneModel(state, 125);
  assert.equal(visual.phase, 'meat');
  assert.equal(visual.stepId, '0-meat');
  assert.equal(visual.frozen, true);
  assert.equal(visual.animated, false);
  assert.deepEqual(sceneModel(state, 125), sceneModel(state, 999));
  assert.equal(JSON.stringify(state), before);
});

test('expired reminders never move or complete cooking, regardless of clock', () => {
  const state = snapshot(recipes[0], 1);
  const before = sceneModel(state, 1000);
  state.timers = [{ id: 'timer-1', deadline: 1, status: 'elapsed' }, { id: 'timer-2', deadline: 1, status: 'running' }];
  for (const now of [1000, 1e12]) {
    const result = sceneModel(state, now);
    assert.deepEqual({ ...result, motionFrame: 0 }, { ...before, motionFrame: 0 });
  }
  assert.equal(state.current_step.status, 'active');
});

test('animation is deterministic, bounded and frozen for disconnected or inactive scenes', () => {
  const state = snapshot(recipes[1], 1);
  assert.equal(sceneModel(state, 0).motionFrame, 0);
  assert.equal(sceneModel(state, 125).motionFrame, 1);
  assert.equal(sceneModel(state, 500).motionFrame, 0);
  assert.deepEqual(sceneModel(state, 125), sceneModel(state, 125));
  assert.deepEqual(sceneModel(state, 125, false), sceneModel(state, 9999, false));
  assert.equal(sceneModel(state, 125, false).animated, false);
  state.current_step.status = 'pending';
  assert.deepEqual(sceneModel(state, 125), sceneModel(state, 9999));
  for (const now of [-1, NaN, Infinity]) assert.equal(sceneModel(state, now).motionFrame, 0);
});

test('unknown recipes and invalid phase keys safely idle without guessing from labels', () => {
  const state = snapshot(recipes[0], 1);
  state.current_step.id = '0-unknown';
  state.current_step.title = '先炒青椒至表面起皱';
  assert.equal(sceneModel(state, 0).phase, 'idle');
  state.current_step.id = '0-eggs'; // A valid key for another recipe is still invalid here.
  assert.equal(sceneModel(state, 0).phase, 'idle');
  for (const name of ['unknown', 'toString', '__proto__']) {
    state.current_step.dish = name;
    assert.equal(sceneModel(state, 0).dishKey, 'none');
    state.response = { kind: 'recipe', recipe: { name } };
    assert.equal(sceneModel(state, 0).phase, 'idle');
  }
});

test('mixed dish snapshots use current dish and real slot; counts stay bounded', () => {
  const state = snapshot(recipes[2], 1);
  state.current_step.id = '2-boil';
  state.current_step.burner_slot = 1;
  state.meal = { servings: 1000, burners: 1000, dishes: ['辣椒炒肉', '番茄炒蛋', '紫菜蛋花汤', 'extra'] };
  const result = sceneModel(state, 0);
  assert.equal(result.dishKey, 'soup');
  assert.equal(result.activeBurner, 1);
  assert.equal(result.servings, 12);
  assert.equal(result.burners, 4);
  assert.equal(result.dishCount, 3);
  for (const slot of [0, -1, 5, 1.5, '1', undefined]) {
    state.current_step.burner_slot = slot;
    assert.equal(sceneModel(state, 0).activeBurner, null);
  }
  state.meal.servings = -10;
  state.meal.burners = NaN;
  assert.equal(sceneModel(state, 0).servings, 1);
  assert.equal(sceneModel(state, 0).burners, 2);
});

test('deep frozen authoritative input is never mutated; output owns its progress', () => {
  function freeze(value) {
    if (value && typeof value === 'object') {
      Object.values(value).forEach(freeze);
      Object.freeze(value);
    }
    return value;
  }
  const state = freeze(snapshot(recipes[0], 1));
  const before = JSON.stringify(state);
  const result = sceneModel(state, 125);
  result.progress.completed = 99;
  assert.equal(JSON.stringify(state), before);
  assert.equal(sceneModel(state, 125).progress.completed, 1);
  assert.equal(sceneModel(null).phase, 'idle');
});
