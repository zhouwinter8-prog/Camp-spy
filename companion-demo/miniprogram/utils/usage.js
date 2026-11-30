function usageStep(state,now){if(!state||!Number.isFinite(state.start)||!Number.isFinite(state.last)||now-state.last>5*60000||now<state.last)return {state:{start:now,last:now},remind:false};const remind=now-state.start>=2*3600000;return {state:{start:remind?now:state.start,last:now},remind};}
module.exports={usageStep};
