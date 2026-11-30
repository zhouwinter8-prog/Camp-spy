// Record the production HUD's native drawing commands without loading the SDK.
'use strict';
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const ROOT = path.join(__dirname, '../src/hud');
function createRenderer() {
  let clock = 0;
  const epoch = 1700000000;
  const nodes = [];
  const sdk = {
    Color: {fromRGB8: (r,g,b) => [r,g,b]},
    Font: {getCachedFont: (_family,size) => size},
  };
  function load(name, dependencies = {}) {
    const box = {
      module: {exports: {}}, console: {log() {}}, Date: {now: () => (epoch+clock)*1000},
      require(p) {
        if (p === '@irisview/osx/fusionui') return sdk;
        if (Object.hasOwn(dependencies,p)) return dependencies[p];
        throw Error('Unreviewed HUD dependency: '+p);
      },
    };
    vm.runInNewContext(fs.readFileSync(path.join(ROOT,name+'.js'),'utf8'),box,{filename:name+'.js'});
    return box.module.exports;
  }
  const T = load('tokens'), I = require('../src/hud/icons');
  function node(parent,x,y,w,h,kind='View') {
    const n = {
      parent,kind,x,y,w,h,hidden:false,ink:null,text:'',font:T.TYPE.label,
      setParent() { throw Error('Video HUD nodes must stay mounted'); },
      setHidden(v) { this.hidden=v; },
      setPosition([x,y]) { this.x=x;this.y=y; },
      setSize([w,h]) { this.w=w;this.h=h; },
      getLocalStyle() { return {setTextFont(v) {n.font=v;}}; },
    };
    nodes.push(n);return n;
  }
  const B = {
    node,
    text(p,x,y,w,h,type,level) { const n=node(p,x,y,w,h,'Text');n.font=T.TYPE[type];n.ink=level;return n; },
    words(n,v) {n.text=String(v||'');},
    ink(n,k) {n.ink=k;},
  };
  const screen = load('screen',{'./base':B,'./tokens':T,'./icons':I})({},2);
  const model = load('model').model;
  return function render({t,state={},model:explicit,connected=true,selection=0}) {
    if (!Number.isFinite(t) || t<0) throw Error('Nonnegative video timestamp required');
    clock=t;
    // Timeline clocks are seconds from video start. A positive epoch preserves
    // the production model's paging semantics for replies created exactly at 0.
    const timed={...state};
    if (state.reply_at!==undefined) timed.reply_at=epoch+state.reply_at;
    if (state.alert && state.alert.created!==undefined)
      timed.alert={...state.alert,created:epoch+state.alert.created};
    const m=explicit || model(timed,connected);
    const ids=screen.render(m,t,selection);
    const rects=[],texts=[];
    for (const n of nodes) {
      if (n.hidden || !n.ink) continue;
      const ink=[0,T.LUM[n.ink],0];
      if (n.kind==='Text') {
        if (n.text) texts.push({x:n.x,y:n.y,w:n.w,h:n.h,text:n.text,size:n.font,ink});
      } else rects.push({x:n.x,y:n.y,w:n.w,h:n.h,ink});
    }
    return {rects,texts,ids:Array.from(ids),mode:m.mode,widgets:nodes.length+4};
  };
}
module.exports={createRenderer};
if (require.main===module) {
  const render=createRenderer();
  const lines=require('node:readline').createInterface({input:process.stdin});
  lines.on('line',line=>{
    try { process.stdout.write(JSON.stringify(render(JSON.parse(line)))+'\n'); }
    catch (e) { process.stderr.write(e.stack+'\n');process.exitCode=1;lines.close(); }
  });
}
