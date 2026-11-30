'use strict';

// These keys mirror recipes.py. Never derive a cooking stage from display text.
const RECIPES = {
  '辣椒炒肉': { dishKey: 'pepper', phases: ['prep', 'pepper', 'meat', 'finish'] },
  '番茄炒蛋': { dishKey: 'tomato', phases: ['prep', 'eggs', 'tomato', 'finish'] },
  '紫菜蛋花汤': { dishKey: 'soup', phases: ['prep', 'boil', 'finish'] },
};
const TUTORIAL_PHASES = ['prep','cut_pepper','cut_meat','oil','pepper','meat','season','finish'];

function count(value, fallback, upper) {
  return Number.isFinite(value) ? Math.max(1, Math.min(upper, Math.trunc(value))) : fallback;
}

function pepperInventory(quantity, phase, hasHalf = true) {
  if(!Number.isFinite(quantity) || quantity<0 || !['prep','cut_pepper'].includes(phase)) return null;
  const cutting=phase==='cut_pepper',demonstrationQuantity=cutting && quantity>=1?1:0;
  const waiting=cutting && quantity<1?0:quantity-demonstrationQuantity;
  const wholeCount=Math.min(5,Math.floor(waiting)),halfCount=hasHalf && waiting-Math.floor(waiting)===0.5?1:0;
  const extraQuantity=Number((waiting-wholeCount-halfCount*.5).toFixed(6));
  const shown=wholeCount+halfCount*.5,shownText=shown===.5?'半个':shown+'个';
  const label=cutting && quantity<1
    ? `青椒${quantity}个 · 仅示范切法，${quantity===.5?'实际取半个':'按计划取量'}`
    : `${cutting?'示范1个'+(shown?' · 待切'+shownText:''):''}${extraQuantity?(cutting?' · ':'')+'另'+extraQuantity+'个未画出':''}`;
  return {quantity,demonstrationQuantity,wholeCount,halfCount,extraQuantity,label};
}

function stepPhase(step) {
  const recipe = step && Object.hasOwn(RECIPES, step.dish) && RECIPES[step.dish];
  const match = step && typeof step.id === 'string' && /^\d+-(\w+)$/.exec(step.id);
  const tutorial = step?.dish === '辣椒炒肉' && match && step.guidance?.stage === match[1] && TUTORIAL_PHASES.includes(match[1]);
  return recipe && match && (recipe.phases.includes(match[1]) || tutorial)
    ? { dishKey: recipe.dishKey, phase: match[1], tutorial: Boolean(tutorial) } : null;
}

/** Pure visual projection. Timers are independent reminders, never cooking evidence. */
function sceneModel(state = {}, nowMs = 0, connected = true) {
  state = state || {};
  const meal = state.meal || {};
  const steps = Array.isArray(state.steps) ? state.steps : [];
  const completed = steps.filter(step => step && step.status === 'done').length;
  const pendingProposal = Boolean(state.proposal);
  const preview = !pendingProposal && Boolean(state.response && state.response.kind === 'recipe');
  const burners = count(meal.burners, 2, 4);
  let dishKey = 'none', phase = 'idle', stepId = null, activeBurner = null;
  let motion = 'none';
  let tutorial = false;

  if (preview) {
    const name = state.response.recipe && state.response.recipe.name;
    const recipe = Object.hasOwn(RECIPES, name) && RECIPES[name];
    if (recipe) { dishKey = recipe.dishKey; phase = 'prep'; }
  } else if (state.current_step) {
    const current = state.current_step;
    const mapped = stepPhase(current);
    if (mapped) {
      ({ dishKey, phase, tutorial } = mapped);
      stepId = current.id;
      // engine.py schedules burner slots as slot + 1; prep has no burner slot.
      if (current.resource === 'burner' && Number.isInteger(current.burner_slot)
          && current.burner_slot >= 1 && current.burner_slot <= burners) {
        activeBurner = current.burner_slot;
      }
      if (current.status === 'active') {
        motion = tutorial ? ({cut_pepper:'chopping',cut_meat:'chopping',oil:'pouring',pepper:'stirring',meat:'stirring',season:'pouring',finish:'plating'}[phase] || 'none') : phase === 'prep' ? 'chopping'
          : dishKey === 'soup' ? 'steam' : 'stirring';
      }
    }
  } else if (steps.length && completed === steps.length) {
    const mapped = stepPhase(steps[steps.length - 1]);
    if (mapped) { dishKey = mapped.dishKey; phase = 'served'; tutorial = mapped.tutorial; }
  }

  const animated = Boolean(connected) && !pendingProposal
    && state.response?.kind !== 'clarification' && motion !== 'none';
  const time = Number.isFinite(nowMs) ? Math.max(0, nowMs) : 0;
  return {
    dishKey, phase, stepId, activeBurner, motion, tutorial,mealId:state.meal_id ?? 0,
    pepperInventory: tutorial ? pepperInventory(state.current_step?.guidance?.ingredients?.find(x=>x.name==='青椒' && x.unit==='个')?.quantity,phase) : null,
    navigationPhase: tutorial ? ({cut_pepper:'prep',cut_meat:'prep',oil:'pepper',season:'finish'}[phase] || phase) : phase,
    motionFrame: animated ? Math.floor(time / 125) % 4 : 0,
    animated, frozen: !animated, connected: Boolean(connected), preview, pendingProposal,
    progress: { completed, total: steps.length, ratio: steps.length ? completed / steps.length : 0 },
    servings: count(meal.servings, 2, 12), burners,
    dishCount: Array.isArray(meal.dishes) ? Math.min(3, meal.dishes.length) : 0,
  };
}

module.exports = { sceneModel, pepperInventory };
