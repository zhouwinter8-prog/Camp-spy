"""Bounded range requests for large official model/runtime downloads."""
import concurrent.futures, pathlib, urllib.request, time
def download_ranges(url,target,size,workers=12):
    target=pathlib.Path(target);target.parent.mkdir(parents=True,exist_ok=True)
    parts=pathlib.Path(str(target)+'.chunks');parts.mkdir(exist_ok=True)
    step=8*1024*1024
    def get(start):
        end=min(size-1,start+step-1);part=parts/str(start)
        if part.exists() and part.stat().st_size==end-start+1:return
        for attempt in range(4):
            try:
                req=urllib.request.Request(url+('&' if '?' in url else '?')+f'chunk={start}',headers={'Range':f'bytes={start}-{end}'})
                with urllib.request.urlopen(req,timeout=60) as r:
                    if r.status!=206 or not r.headers.get('Content-Range','').startswith(f'bytes {start}-'):raise ValueError('Unexpected range response')
                    data=r.read()
                if len(data)!=end-start+1:raise ValueError('Incomplete range')
                part.write_bytes(data);return
            except Exception:
                if attempt==3:raise
                time.sleep(1)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for i,_ in enumerate(pool.map(get,range(0,size,step))):
            if i%16==0:print(f'{target.name}: {min(size,(i+1)*step)//1048576}/{size//1048576} MiB',flush=True)
    with target.open('wb') as output:
        for start in range(0,size,step):output.write((parts/str(start)).read_bytes())
