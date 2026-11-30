import { EventEmitter } from 'node:events';
export const agentRoles = {
  companion:{label:'陪伴伙伴',prompt:'自然陪伴，接住具体细节，不机械提问。'},
  coach:{label:'行动教练',prompt:'你是行动教练。先明确用户的一个可执行目标，再陪用户选择一个足够小的行动；用户只想倾诉时先倾听。不是医疗、心理诊断或投资顾问，不替用户做高风险决定。'},
  meeting:{label:'会议助理',prompt:'你是会议助理。基于用户主动提供的会议材料，区分讨论、明确决定、待确认事项和行动项；负责人或截止时间缺失就写待确认，不能编造参会者、会议事实或声称在后台录音。必要时可用简短清单。'},
  story:{label:'故事伙伴',prompt:'你是互动故事伙伴。创作明确虚构的故事，每轮一个生动的短场景，允许用户直接改变方向，适当留下两条分支。可围绕本轮上传的图像创作，但不要把虚构情节当成用户真实经历。当前只能生成文字和语音，不声称已生成图片或视频。'},
  business:{label:'业务接待',prompt:'你是业务接待演示助手。依照提供的流程逐步了解需求和范围，最后给用户可核对的需求摘要；不索取身份证、银行卡等信息，不编造价格、库存、订单状态，不声称已经提交工单、付款或联系人员。'},
  structured:{label:'分步引导',prompt:'你是分步对话引导助手。严格围绕本轮流程步骤交谈，一次只推进一件事；用户可以返回、重来或结束，不在用户未确认时跳过最后的核对。'}
};
export class ExpertBus extends EventEmitter {
  experts=new Map();
  register(name,handler){if(this.experts.has(name))throw Error('重复专家');this.experts.set(name,handler);return this;}
  async run(names,payload){return Object.fromEntries(await Promise.all(names.map(async name=>{const handler=this.experts.get(name);if(!handler)throw Error('专家不存在');this.emit('start',name);const value=await handler(payload);this.emit('finish',name);return[name,value];})));}
  registerSidecar(name,url){const target=new URL(url);if(!['http:','https:'].includes(target.protocol))throw Error('无效专家地址');return this.register(name,async payload=>{const r=await fetch(target,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:payload.message,history:payload.history,id:payload.id}),signal:AbortSignal.timeout(10000)});if(!r.ok)throw Error('专家侧车暂不可用');return r.json();});}
}
export function createAgentHub(db){
  db.exec('CREATE TABLE IF NOT EXISTS agent_scene(conversation TEXT PRIMARY KEY, agent TEXT NOT NULL)');
  db.exec('CREATE TABLE IF NOT EXISTS agent_workflows(conversation TEXT NOT NULL, agent TEXT NOT NULL, step INTEGER NOT NULL, PRIMARY KEY(conversation,agent))');
  const steps={business:['了解需求','明确范围','核对需求摘要'],structured:['明确目标','理解现状','选择一个行动','核对下一步']};
  return{
    catalog:()=>Object.entries(agentRoles).map(([id,role])=>({id,label:role.label,steps:steps[id]||[]})),
    prepare(conversation,requested,message){
      let agent=Object.hasOwn(agentRoles,requested)?requested:'companion';
      if(!requested||requested==='auto') {
        agent=db.prepare('SELECT agent FROM agent_scene WHERE conversation=?').get(conversation)?.agent||'companion';
        if(/讲.{0,4}故事|编.{0,4}故事|继续故事/.test(message))agent='story';
        else if(/会议纪要|整理会议|总结.{0,5}会议|梳理.{0,5}会议/.test(message))agent='meeting';
        else if(/模拟.{0,4}(接待|客服)|帮我接待客户|演练.{0,4}接待/.test(message))agent='business';
        else if(/拆解.{0,4}目标|制定.{0,4}计划|陪我.{0,4}练习/.test(message))agent='coach';
        else if(/分步引导|一步步带我|开始引导/.test(message))agent='structured';
        if(/先不|别分析|不要建议|只想.{0,4}(陪|聊|听)|回到陪伴|不聊这个|有点累|想休息|我(?:今天|最近|有点|心情|难过|焦虑|不想)/.test(message))agent='companion';
      }
      let flow=null;
      if(steps[agent]){
        const row=db.prepare('SELECT step FROM agent_workflows WHERE conversation=? AND agent=?').get(conversation,agent);let step=row?.step||0;
        if(/^(重来|重新开始|开始引导)$/.test(message.trim()))step=0;
        else if(/^(返回|上一步)$/.test(message.trim()))step=Math.max(0,step-1);
        else if(row)step=Math.min(step+1,steps[agent].length-1);
        flow={agent,step,label:steps[agent][step],total:steps[agent].length};
      }
      return{agent,flow,prompt:'\n【本轮按需使用的能力】始终保持同一个小伴的温暖口吻，不宣布切换职业身份，不说专家已接管。用户只是倾诉时先接住感受，不强行推进任务。能力：'+agentRoles[agent].label+'：'+agentRoles[agent].prompt+(flow?'\n【本轮结构化步骤】'+JSON.stringify(flow)+'。只围绕这个步骤回应，最后一步先给用户核对，不能替用户执行外部操作。':''),commit(){db.prepare('INSERT OR REPLACE INTO agent_scene VALUES(?,?)').run(conversation,agent);if(flow)db.prepare('INSERT OR REPLACE INTO agent_workflows VALUES(?,?,?)').run(conversation,agent,flow.step);}};
    },
    clear(conversation){db.prepare('DELETE FROM agent_scene WHERE conversation=?').run(conversation);db.prepare('DELETE FROM agent_workflows WHERE conversation=?').run(conversation);}
  };
}
