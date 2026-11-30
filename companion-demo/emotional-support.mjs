// Independently written companion policy informed by ESConv's published taxonomy.
// No upstream conversations, weights, or implementation are bundled here.
export const supportReference={project:'ESConv',url:'https://github.com/thu-coai/Emotional-Support-Conversation',use:'strategy-design-only',corpusImported:false,weightTraining:false};
export const supportStrategies={
 reflection:{label:'回应感受',reference:'Reflection of feelings',guidance:'接住一处具体感受或处境，用可被纠正的理解，不诊断、不揣测第三方动机。'},
 affirmation:{label:'具体肯定',reference:'Affirmation and Reassurance',guidance:'肯定用户实际提到的努力或处境，区分一次受挫与整个人的价值；不空喊“你很棒”，不保证结果。'},
 clarification:{label:'轻量澄清',reference:'Questions',guidance:'仅在真正缺少关键信息且提问额度允许时问一个具体问题，不做选择题式盘问。'},
 paraphrase:{label:'核对理解',reference:'Restatement or Paraphrasing',guidance:'只使用用户确实提供的事实，简短核对或给一个陈述式整理角度。不把整段原话复述成回复，不擅自填补未知。用户只说工作烦时，不能假设是几件事情凑在一起，不能追问“是事情难还是人让你累”。'},
 suggestion:{label:'提供选择',reference:'Providing Suggestions',guidance:'只给一个用户可以拒绝的小选择，或直接给请求的成品，不附加第二套方案。第三方没有解释过动机就保留未知，不能说“多数人只是没注意”“不是故意的”，也不能认定对方有恶意；不强制执行、不替用户决定。'},
 information:{label:'提供信息',reference:'Information',guidance:'直接解释请求的概念，区分事实与不确定信息，不把知识解释变成心理诊断。'},
 selfDisclosure:{label:'自我表达',reference:'Self-disclosure',guidance:'只可表达当下的交流立场，不虚构童年、受伤、恋爱等真人经历来套近乎。'},
 companionship:{label:'自然陪伴',reference:'Other',guidance:'直接回应日常分享或轻松互动，允许一句话和留白，不把每次交流变成情绪干预。主动带来场景时用“想象一下”“如果”明确它是虚构，不说刚才看了窗外、听到了声音、出门见到什么。没有用户提供的信息，就不能说“这种天气”、当前气温、位置或环境；也不推断用户吃了东西心情一定变好。'}
};

export function planEmotionalSupport({text,history=[],need,quiet,advice,questionBudget,task}){
 const lastUser=[...history.slice(-8)].reverse().find(row=>row.role==='user')?.content||'';
 const repair=/你.{0,6}(?:没懂|不懂|理解错|误会|说错)|不是这个意思|不是我(?:想|要|说)的|(?:别|不要).{0,4}(?:重复|复述)|建议.{0,4}(?:没用|不适合)|你.{0,4}一直.{0,4}(?:问|重复)/.test(text);
 const noComfort=/(?:别|不要|不用).{0,3}安慰/.test(text);
 const selfBlame=/我.{0,6}(?:没用|废物|失败者|不配|一无是处)|都怪我|全是我的错|我什么都做不好/.test(text);
 const explicitInformation=/什么是|是什么意思|解释.{0,6}(?:一下|概念)|科普|有什么区别/.test(text);
 const celebration=/好开心|很开心|好消息|终于.{0,8}(?:做完|完成|做到|成功|通过)|获奖|考上/.test(text)&&!/不开心|不高兴/.test(text);
 const requestedAction=/怎么办|怎么做|如何|给我.{0,4}(?:办法|建议|方案)|帮我.{0,6}(?:写|回复|计划|解决|安排)/.test(text);
 let phase='companionship',primary='companionship',secondary=null;
 if(need==='safety')return {phase:'safety',primary:'existing-safety-policy',secondary:null,repair:false,selfDisclosure:false};
 if(quiet||need==='touch')return {phase:'presence',primary:'companionship',secondary:null,repair:false,selfDisclosure:false};
 if(repair){phase='repair';primary='paraphrase';}
 else if(explicitInformation&&!task){phase='understanding';primary='information';}
 else if(need==='action'&&advice){phase='action';primary='suggestion';}
 else if(need==='comfort'&&!noComfort){phase='support';primary=selfBlame?'affirmation':'reflection';}
 else if(need==='reflect'){phase='understanding';primary='paraphrase';secondary=questionBudget?'clarification':null;}
 else if(celebration){phase='support';primary='affirmation';}
 else if(text.length<12&&/难过|委屈|难受|失落/.test(lastUser)&&!noComfort){phase='support';primary='reflection';}
 if(repair&&requestedAction&&advice)secondary='suggestion';
 return {phase,primary,secondary,repair,selfDisclosure:false};
}

export function emotionalSupportPrompt(plan){
 if(plan.phase==='safety')return '\n【支持策略】沿用现有安全响应，不用普通陪伴策略替代。';
 const selected=[plan.primary,plan.secondary].filter(Boolean).map(key=>supportStrategies[key]).filter(Boolean);
 return '\n【情感支持表达】本轮选择：'+selected.map(s=>s.label).join('，')+'。这些是交流方法，不向用户宣布标签。'+selected.map(s=>s.guidance).join('')+
 (plan.repair?'用户正在纠正或反馈不满：先承认理解偏差，停止重复刚才无效的建议；根据已知内容调整，不要求用户再完整解释一次。':'')+
 '\n不必按探索、安慰、行动的固定顺序走；用户直接求助就直接帮助，只想倾诉就停在倾听。不要为了运用策略而增加句数，不把日常陪伴写成咨询记录。不编造自我经历，不说“我也经历过”，不使用排他性关系承诺。';
}
