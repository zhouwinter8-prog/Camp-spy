import {mkdir,writeFile,rename,stat,open,unlink} from 'node:fs/promises';
import {createWriteStream,createReadStream} from 'node:fs';
import {createHash} from 'node:crypto';
import {Readable} from 'node:stream';
import {pipeline} from 'node:stream/promises';
const base='https://modelscope.cn/api/v1/models/iic/SenseVoiceSmall/repo';
const root=new URL('../models/sensevoice-small/',import.meta.url);
await mkdir(root,{recursive:true});
const metadata=await (await fetch(base+'/files?Revision=master&Recursive=true')).json();
const names=['model.pt','config.yaml','configuration.json','am.mvn','chn_jpn_yue_eng_ko_spectok.bpe.model','example/zh.mp3'];
const files=[];
for(const name of names){
 const item=metadata.Data.Files.find(x=>x.Path===name);if(!item)throw Error('Missing '+name);
 const target=new URL(name,root);await mkdir(new URL('./',target),{recursive:true});
 const hash=async path=>{const h=createHash('sha256');for await(const b of createReadStream(path))h.update(b);return h.digest('hex');};
 let valid=false;try{valid=(await stat(target)).size===item.Size&&await hash(target)===item.Sha256;}catch{}
 if(!valid){
  console.log('Downloading '+name);
  const url=base+'?Revision='+item.Revision+'&FilePath='+encodeURIComponent(name),part=new URL(name+'.part',root);
  if(item.Size>100000000){
   const offset=await stat(part).then(s=>s.size).catch(()=>0),size=8*1024*1024,jobs=[];
   for(let start=offset;start<item.Size;start+=size)jobs.push({start,end:Math.min(item.Size-1,start+size-1),file:new URL(name+'.chunk-'+start,root)});
   let index=0;
   await Promise.all(Array.from({length:4},async()=>{while(index<jobs.length){const job=jobs[index++];
    if(await stat(job.file).then(s=>s.size===job.end-job.start+1).catch(()=>false))continue;
    let last;
    for(let attempt=0;attempt<3;attempt++){try{
     const r=await fetch(url+'&chunk='+job.start,{headers:{Range:`bytes=${job.start}-${job.end}`},signal:AbortSignal.timeout(90000)});
     if(r.status!==206||!r.headers.get('content-range')?.startsWith(`bytes ${job.start}-`))throw Error('Invalid range');
     await pipeline(Readable.fromWeb(r.body),createWriteStream(job.file));
     if((await stat(job.file)).size!==job.end-job.start+1)throw Error('Incomplete range');last=null;break;
    }catch(e){last=e;}}if(last)throw last;
   }}));
   const output=await open(part,'a');try{for(const job of jobs){for await(const bytes of createReadStream(job.file))await output.write(bytes);}}finally{await output.close();}
   for(const job of jobs)await unlink(job.file);
  }else{
   const r=await fetch(url,{signal:AbortSignal.timeout(120000)});if(!r.ok)throw Error('HTTP '+r.status);
   await pipeline(Readable.fromWeb(r.body),createWriteStream(part));
  }
  if(await hash(part)!==item.Sha256)throw Error('Checksum mismatch '+name);await rename(part,target);
 }
 files.push({name,revision:item.Revision,sha256:item.Sha256});console.log('Ready '+name);
}
await writeFile(new URL('manifest.json',root),JSON.stringify({repository:'iic/SenseVoiceSmall',files},null,2));
