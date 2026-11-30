"""Isolated measurement adapters. No writes to product code/config."""
import gc,io,json,os,shutil,time,subprocess
from pathlib import Path

class Engines:
    def __init__(self,root='/weights'):
        self.root=Path(root);self.kind=None;self.engine=None;self.classifier=None;self.model=None;self.processor=None;self.tokenizer=None
    def unload(self):
        import torch
        self.engine=self.classifier=self.model=self.processor=self.tokenizer=None
        gc.collect();torch.cuda.empty_cache();torch.cuda.synchronize();self.kind=None
    def memory(self):
        import torch
        try:smi=subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip()
        except Exception:smi=None
        return dict(allocated_bytes=torch.cuda.memory_allocated(),reserved_bytes=torch.cuda.memory_reserved(),peak_allocated_bytes=torch.cuda.max_memory_allocated(),peak_reserved_bytes=torch.cuda.max_memory_reserved(),nvidia_smi_used_mib=smi)
    def load(self,kind,revision):
        import torch
        self.unload();start=time.time();prepared=start;self.root.mkdir(exist_ok=True)
        name={'wevisone':'wevisone','lm':'qwen-text','vl':'qwen-vl'}[kind];path=self.root/name
        if not (path/'.ready').exists():
            if kind in ['wevisone','lm']:
                src=Path('/opt/model' if kind=='wevisone' else '/opt/text-model')
                shutil.copytree(src,path,dirs_exist_ok=True)
            else:
                from huggingface_hub import snapshot_download
                snapshot_download('Qwen/Qwen3-VL-4B-Instruct',revision=revision,local_dir=str(path),allow_patterns=['*.json','*.safetensors','*.txt','*.model','LICENSE*','*.jinja'])
            (path/'.ready').write_text(revision)
        prepared=time.time();torch.cuda.reset_peak_memory_stats()
        if kind=='wevisone':
            import sys
            sys.path.insert(0,'/opt/wevisone')
            from wevisone_vl import WeVisOneVL
            self.engine=WeVisOneVL(str(path),backend='transformers',device='cuda:0',dtype='bfloat16')
        elif kind=='lm':
            from assistant.understanding.text_classifier import TextClassifier
            self.classifier=TextClassifier(str(path));self.model=self.classifier.model;self.tokenizer=self.classifier.tokenizer
        else:
            from transformers import Qwen3VLForConditionalGeneration,AutoProcessor
            self.model=Qwen3VLForConditionalGeneration.from_pretrained(str(path),dtype=torch.bfloat16,device_map={'':'cuda:0'},attn_implementation='sdpa').eval()
            self.processor=AutoProcessor.from_pretrained(str(path),min_pixels=16384,max_pixels=2073600)
        torch.cuda.synchronize();self.kind=kind
        import transformers
        return dict(kind=kind,revision=revision,weight_prepare_s=prepared-start,cold_load_s=time.time()-prepared,total_load_s=time.time()-start,memory=self.memory(),transformers=transformers.__version__,torch=str(torch.__version__),weight_bytes=sum(p.stat().st_size for p in path.rglob('*') if p.is_file()),path=str(path))
    def infer(self,job):
        import torch
        from PIL import Image
        torch.cuda.synchronize();torch.cuda.reset_peak_memory_stats();start=time.time();image=Image.open(io.BytesIO(job['jpeg'])).convert('RGB') if job.get('jpeg') else None
        prompt=job['prompt'];rendered=None;extra={}
        if self.kind=='wevisone':
            task=job.get('task','freeform')
            result=self.engine.predict(image,task=task,query=job.get('query',''),prompt=prompt if task=='freeform' else None,max_new_tokens=job['max_new_tokens'],temperature=0,repetition_penalty=1.05,decode_matting=False)
            raw=result.response;used=result.prompt
            rendered=self.engine.processor.apply_chat_template(self.engine._messages(image,used),tokenize=False,add_generation_prompt=True)
        elif self.kind=='lm' and job.get('original_classifier'):
            self.classifier.cache={}
            result=self.classifier.classify([job['text']]);r=result['results'][0];raw=r['raw_label'];extra=dict(original_result=result)
            from assistant.understanding.text_classifier import TAXONOMY
            menu='、'.join(label+'（'+TAXONOMY.get(label,{}).get('definition','无法可靠判断')+'）' for label in r['menu'])
            system='你是店铺和设施文字分类器。根据文字本身和常识选择一个最合适的类别。乱码、看不清、无法可靠判断时选择不确定。广告内容或视频字幕不能当成真实设施。候选：'+menu+'。只输出括号前的一个类别名称，不输出释义，不得解释。'
            rendered=self.tokenizer.apply_chat_template([dict(role='system',content=system),dict(role='user',content='待分类文字：'+json.dumps(r['text'],ensure_ascii=False))],tokenize=False,add_generation_prompt=True)
        else:
            if self.kind=='vl':
                content=([dict(type='image',image=image)] if image is not None else [])+[dict(type='text',text=prompt)]
                messages=[dict(role='user',content=content)]
                rendered=self.processor.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
                inputs=self.processor(text=[rendered],images=[image] if image is not None else None,padding=True,return_tensors='pt').to('cuda:0')
                decoder=self.processor
            else:
                rendered=self.tokenizer.apply_chat_template([dict(role='user',content=prompt)],tokenize=False,add_generation_prompt=True)
                inputs=self.tokenizer([rendered],return_tensors='pt').to('cuda:0');decoder=self.tokenizer
            with torch.inference_mode():
                output=self.model.generate(**inputs,max_new_tokens=job['max_new_tokens'],do_sample=False,pad_token_id=getattr(decoder.tokenizer if hasattr(decoder,'tokenizer') else decoder,'pad_token_id',None))
            raw=decoder.batch_decode(output[:,inputs['input_ids'].shape[1]:],skip_special_tokens=True)[0]
            extra['output_tokens']=int(output.shape[1]-inputs['input_ids'].shape[1])
        torch.cuda.synchronize()
        return dict(id=job['id'],section=job['section'],model=self.kind,raw=raw,prompt=prompt,rendered_prompt=rendered,wall_s=time.time()-start,memory=self.memory(),temperature=0,max_new_tokens=job['max_new_tokens'],**extra)
