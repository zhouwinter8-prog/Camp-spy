'use strict';

// Width units follow the HUD's CJK font: CJK/full-width glyphs use two units.
function wrap(value, width = 34, maxLines = 2) {
  const output = [''];
  let used = 0;
  const chars = Array.from(String(value || '').replace(/[\r\t]/g, ' '));
  for (let i = 0; i < chars.length; i++) {
    const char = chars[i], units = char.codePointAt(0) > 255 ? 2 : 1;
    if (char === '\n' || used + units > width) {
      if (output.length === maxLines) {
        output[output.length - 1] = output.at(-1).replace(/.$/u, '') + '…';
        break;
      }
      output.push(''); used = 0;
      if (char === '\n') continue;
    }
    output[output.length - 1] += char; used += units;
  }
  return output.join('\n');
}

function countdown(timer, nowSeconds) {
  if (!timer) return '--:--';
  if (timer.status === 'elapsed' || timer.deadline <= nowSeconds) return '请检查';
  const seconds = Math.max(0, Math.ceil(timer.deadline - nowSeconds));
  return `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
}

function actionTitle(step) { return step ? step.title || String(step) : ''; }
const TUTORIAL_ACTIONS={prep:'备齐食材，生熟用具分开',cut_pepper:'青椒切块，放在一旁',cut_meat:'切好肉片，生熟分开',oil:'加入计划用量的食用油',pepper:'青椒炒至起皱，再盛出',meat:'炒散肉片，充分炒熟',season:'加青椒和生抽，翻炒均匀',finish:'检查熟度后装盘',served:'本餐步骤已确认完成'};
function tutorialQuestion(value) {
  const text=String(value || '').replace(/^这是询问，还没有确认完成。请(?:先)?核对当前步骤，完成后(?:请)?明确说“(.+?)”。$/u,'核对当前步骤；完成后说“$1”');
  const shown=wrap(text,70,2);
  return shown.includes('…') ? wrap(text,70,1)+'\n完整问题见控制台' : shown;
}

function model(state, nowSeconds) {
  const meal = state.meal || {};
  const timers = (state.timers || []).filter(t => t.status !== 'cancelled').slice(0, 2);
  const dishes = (meal.dishes || []).map(d => typeof d === 'string' ? d : d.name || d.title || '').filter(Boolean);
  const memory = (state.memory || []).at(-1);
  const recall = state.response && state.response.kind === 'recall' && typeof state.response.text === 'string';
  const proposal = state.proposal;
  const recipe = state.response && state.response.kind === 'recipe' && state.response.recipe;
  const clarification = state.response && state.response.kind === 'clarification';
  const ingredientText = (items, compact = false) => (items || []).map(x => x.name + (compact ? '' : ' ') + (x.quantity ?? '') + (x.unit || '')).join('、');
  const planned=state.current_step?.guidance?.ingredients || [];
  const prepLines=[['猪肉','青椒'],['食用油','生抽']].map(names=>ingredientText(names.map(name=>planned.find(x=>x.name===name)).filter(Boolean),true).replace(/、/g,' · '));
  return {
    proposal: Boolean(proposal), recipe: Boolean(recipe), recipeSteps: recipe ? (recipe.steps || []).length : 0,
    clarification: Boolean(clarification),
    currentAction: actionTitle(state.current_step) || '本餐步骤已确认完成',
    tutorialAction:TUTORIAL_ACTIONS[state.current_step?.guidance?.stage || 'served'] || actionTitle(state.current_step),
    prepLines,
    plannedIngredients: ingredientText(state.current_step?.guidance?.ingredients),
    prepIngredients: ingredientText(state.current_step?.guidance?.ingredients,true),
    confirmedIngredients: ingredientText(state.ingredient_confirmations),
    speechHint: state.current_step?.guidance?.speech_hint || '',
    stageLabel: state.current_step?.guidance?.label || '',
    question: clarification ? state.response.text || state.message : '',
    tutorialQuestion: clarification ? tutorialQuestion(state.response.text || state.message) : '',
    upNext: actionTitle(state.next_step) || '确认完成后即可上桌',
    focus: state.layout === 'focus',
    header: `${meal.servings || 2} 人  /  ${meal.burners || 1} 灶  /  ${meal.deadline || '待定'} 开饭`,
    dishes: dishes.join(' + ') || '先告诉我今晚吃什么',
    recall: Boolean(recall),
    action: clarification ? state.response.text || state.message : proposal ? proposal.summary : recipe ? '预览 ' + recipe.name + '\n仅查看菜谱 · 先：' + actionTitle((recipe.steps || [])[0]) : recall ? state.response.text : actionTitle(state.current_step) || state.message || '准备今晚的一顿饭',
    dish: clarification ? '需要你补充' : proposal ? '待确认的调整' : recipe ? '菜谱预览' : state.current_step && state.current_step.dish || 'COOKING COPILOT',
    next: clarification ? '补充菜名或安排 · 这次提问不改变当前做饭' : proposal ? '确认后才会应用 · 取消可保留现有安排' : recipe ? (recipe.ingredients || []).slice(0, 5).map(x => x.name + ' ' + (x.quantity ?? '') + (x.unit || '')).join('、') : actionTitle(state.next_step) || '等待你的下一条指令',
    memory: recipe ? '想开始时请说：用' + recipe.name + '新建一顿饭' : memory ? memory.text : '尚无确认记录 · 到时仅提醒检查',
    timers: [0, 1].map(i => ({ active:Boolean(timers[i]),label: timers[i] ? timers[i].label : '空闲计时器', value: countdown(timers[i], nowSeconds) })),
  };
}

module.exports = { wrap, countdown, model, TUTORIAL_ACTIONS };
