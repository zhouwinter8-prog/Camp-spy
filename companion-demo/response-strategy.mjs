// A bounded, local conversation policy. These are turn-level cues, not user traits.
import {normalizeEmotion,acousticEmotionPrompt} from './emotion-tags.mjs';
import {planEmotionalSupport,emotionalSupportPrompt} from './emotional-support.mjs';
export const responseStrategyVersion='companion-response-v2-esconv-inspired';
const noAdvice=/不要(?:再)?(?:给我)?建议|别(?:再)?(?:给我)?(?:建议|分析|讲道理)|不(?:用|要|想)(?:你)?(?:分析|出主意)|只想.{0,5}(?:倾诉|说说|听我|陪)|只(?:要|需).{0,3}(?:听|陪)/;
const noQuestions=/别(?:再)?(?:问|追问)|不要(?:再)?(?:问|追问)|不想(?:再)?(?:回答|解释)|不用问|不问问题/;
const noMemory=/(?:别|不要)(?:再)?提.{0,6}(?:以前|过去|之前|记忆)|不要.{0,5}(?:调用|引用|检索|回忆).{0,4}(?:记忆|过去|之前)|别翻旧账|只聊现在/;
const action=/怎么办|怎么做|如何|帮我.{0,6}(?:写|回复|安排|计划|制定|解决|找|选)|给我.{0,4}(?:建议|办法|方案)|一起.{0,4}想办法/;
const reflect=/帮我.{0,5}(?:梳理|分析|理清)|一起.{0,5}(?:梳理|分析|理清)|想不明白|理不清|不知道.{0,4}(?:为什么|怎么回事)/;
const playful=/讲.{0,4}故事|编.{0,4}故事|讲个笑话|逗我|玩个|玩游戏|聊点.{0,4}轻松|换个.{0,3}话题|你先(?:说|开口)/;
const distress=/难过|委屈|难受|失落|孤独|孤单|害怕|焦虑|烦躁|崩溃|心累|没用|不开心|不高兴|被忽略|被拒绝/;
const positive=/太好了|好开心|很开心|好消息|终于.{0,8}(?:完成|做完|做到|通过|成功)|升职|考上|获奖/;
const labels={listen:'倾听',comfort:'安慰',reflect:'一起梳理',action:'实际行动',playful:'轻松互动',safety:'安全支持',touch:'轻触回应'};

export function planResponse({message='',acousticEmotion=null,history=[],memorySources=[],mode='listen',channel='text',activity='companion',agent='companion',riskStage='none',touch=false,relationshipAmbiguity=false,eventAmbiguity=false}={}){
 const text=String(message).slice(0,4000),recent=history.slice(-8),lastUser=[...recent].reverse().find(row=>row.role==='user')?.content||'';
 const lastAssistant=[...recent].reverse().find(row=>row.role==='assistant')?.content||'';
 const quiet=mode==='quiet'||/安静.{0,4}(?:陪|待)|不想说话|不想解释|先别说话/.test(text);
 const wantsAction=action.test(text),wantsReflect=reflect.test(text),wantsPlay=playful.test(text);
 const declinedAdvice=noAdvice.test(text)||(!wantsAction&&!wantsReflect&&!wantsPlay&&noAdvice.test(lastUser));
 const explicitQuestion=/问我(?:一个|个|几个|一些)?问题|你(?:可以|来)问|通过提问/.test(text);
 const declinedQuestions=noQuestions.test(text)||(!explicitQuestion&&noQuestions.test(lastUser));
 const safety=riskStage!=='none';
 let need='listen';
 if(safety)need='safety';
 else if(touch)need='touch';
 else if(quiet||declinedAdvice)need=distress.test(text)?'comfort':'listen';
 else if(wantsPlay||agent==='story')need='playful';
 else if(wantsReflect)need='reflect';
 else if(wantsAction||mode==='solve'||['coach','meeting','business','structured'].includes(agent)||activity!=='companion')need='action';
 else if(distress.test(text))need='comfort';
 else if(text.length<18&&distress.test(lastUser))need='comfort';
 const task=['meeting','business','structured','story'].includes(agent)||activity!=='companion';
 const length=quiet||touch?'brief':/详细|展开讲|多说一点/.test(text)?'expanded':task?'task':channel==='voice-call'?'brief':'short';
 const askedRecently=/[？?]/.test(lastAssistant);
 const questionBudget=safety?1:quiet||touch||declinedQuestions?0:explicitQuestion?1:relationshipAmbiguity||eventAmbiguity?1:askedRecently?0:['reflect','action'].includes(need)?1:0;
 const suppressMemory=safety||touch||quiet||noMemory.test(text)||noMemory.test(lastUser);
 const memoryAllowed=!suppressMemory;
 const expression=safety?'concerned':quiet?'listening':need==='comfort'?'concerned':positive.test(text)?'happy':need==='reflect'?'curious':'gentle';
 const advice=!quiet&&!declinedAdvice&&need==='action';
 const support=planEmotionalSupport({text,history:recent,need,quiet,advice,questionBudget,task});
 return {acousticEmotion:normalizeEmotion(acousticEmotion),version:responseStrategyVersion,need,label:labels[need],length,questionBudget,advice,memory:{allowed:memoryAllowed,maxReferences:memoryAllowed&&memorySources.length?1:0},expression,tone:need==='comfort'?'温和、具体，不催促振作':need==='playful'?'轻松自然，不强迫开心':'真诚、平等、有分寸',quiet,task,support,identityUncertain:relationshipAmbiguity&&memoryAllowed,eventUncertain:eventAmbiguity&&memoryAllowed};
}

export function strategyMemory(strategy,recalled={prompt:'',sources:[]}){
 return strategy.memory.allowed?recalled:{prompt:'',sources:[]};
}

export function responseStrategyPrompt(plan){
 const supportPrompt=emotionalSupportPrompt(plan.support)+(plan.identityUncertain?'\n人物指代尚未确定：'+(plan.questionBudget?'本轮唯一问题用于轻声确认指代或区分同名人物，不用猜测的身份直接给建议。':'用户本轮不想回答问题，保持中性回应，不擅自把代词替换为某个名字。'):'')+(plan.eventUncertain?'\n有多件同类事件，不能认定当前说的是哪一件。'+(plan.questionBudget?'只用一个简短问题确认是哪场，不提前引用猜测的旧细节。':'本轮不追问，只回应当前原话，不引用某场的旧细节。'):'');
 const lengths={brief:'通常一到两句短话，留出用户接话空间。',short:'通常两到三句，每句推进一点，不展开长篇。',expanded:'按用户要求适度展开，避免重复。',task:'按任务需要给出有用成品，保留必要信息；通话仍先给简短摘要。'};
 const approaches={listen:'回应眼前的具体内容，允许只接一句，不替用户补全感受。',comfort:'承认具体的不容易，不急着劝乐观，不把推测说成事实。',reflect:'围绕一个关键点共同理清，提出可被纠正的理解，不下心理诊断。',action:'先给一个能实际尝试的小动作或用户请求的成品，不用分类提问代替帮助。',playful:'直接开始一个轻松话题或故事，跟随用户兴趣，不把互动变成情绪问卷。',safety:'优先遵循现有安全支持规则，本策略不能降低风险响应。',touch:'仅回应界面的轻触互动，不声称真实触觉，不安排任务。'};
 return `\n【本轮回应策略 ${plan.version}】\n这是本轮可调整的沟通选择，不是对用户的固定标签；不要向用户念出策略或内部判断。\n需要：${plan.label}。${approaches[plan.need]}\n长度：${lengths[plan.length]}\n追问：${plan.questionBudget===0?'本轮提问额度为零。使用陈述句，不主动提问、不用反问、不列二选一问题，也不用“告诉我/说说看”变相索要回答。即使信息不足，也先回应已知、把未知留白；一起梳理时先给一个整理角度，不继续问细节。':'最多一个必要问题；已知信息不重复问，也可以不问。'}\n建议：${plan.advice?'只给与本轮请求相关的一个小选择；任务成品按需求完成。':'不主动布置行动、不提供清单或讲道理。'}\n记忆：${plan.memory.allowed?'只有与当前话题直接相关才自然提到最多一个已提供的细节，不为展示记忆而提及；当前更正优先，不确定或过时就保留余地。':'本轮不主动调用或引用过去记忆，只回应当下。'}\n语气：${plan.tone}。表情优先考虑 [[${plan.expression}]]，可按实际回复内容在允许的表情中调整。\n本轮策略优先于通用表达长度和示例，不覆盖用户明确任务、隐私边界或安全规则。`+supportPrompt+acousticEmotionPrompt(plan.acousticEmotion);
}
