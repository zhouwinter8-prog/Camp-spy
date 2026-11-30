// Keep speech deltas immediate; coalesce only their visual representation.
export function createLatestRenderer(render,{intervalMs=60,schedule=(fn,ms)=>globalThis.setTimeout(fn,ms),cancel=id=>globalThis.clearTimeout(id)}={}){
  let timer=null,pending=false,latest;
  function flush(){if(timer!==null){cancel(timer);timer=null;}if(pending){pending=false;render(latest);}}
  return{push(value){latest=value;pending=true;if(timer===null)timer=schedule(()=>{timer=null;flush();},intervalMs);},flush,cancel(){if(timer!==null)cancel(timer);timer=null;pending=false;}};
}
