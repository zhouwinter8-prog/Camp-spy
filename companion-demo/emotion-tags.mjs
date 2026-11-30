import {normalizeEmotion,emotionCaption} from './public/emotion-tags.js';
export {normalizeEmotion};
export function acousticEmotionPrompt(value){const e=normalizeEmotion(value);return e?'\n【本轮声音线索，非事实判断】'+emotionCaption(e)+'。来自 SenseVoiceSmall 音频识别，可能误判或来自背景。仅调整本轮回应的温和程度，不下心理诊断，不把标签当成用户自述，不推断人物意图，不据此触发危险预警或写入长期记忆。用户明确表达、更正和拒绝优先；声音与原话冲突时保留不确定性，不说“你明明很难过”。开心不强迫庆祝，生气不模仿愤怒，哭声不等于危机。不要向用户念出这些内部标签。':'';}
