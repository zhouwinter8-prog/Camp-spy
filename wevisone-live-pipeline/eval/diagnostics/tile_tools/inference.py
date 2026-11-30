"""Shared task-directed VLM path for offline gates and queued live tile jobs."""
import io,time
from PIL import Image
from assistant.config import CONFIG
from eval.diagnostics.tile_tools.answers import task_prompt,parse_answer

def infer_tiles(engine,jobs):
    images=[Image.open(io.BytesIO(j['jpeg'])).convert('RGB') for j in jobs]
    prompts=[task_prompt(j['category']) for j in jobs]
    begin=time.time()
    raw=engine.predict_batch(images,task='freeform',prompt=prompts,max_new_tokens=CONFIG['tiles']['max_new_tokens'],temperature=0,repetition_penalty=CONFIG['models']['repetition_penalty'],decode_matting=False)
    end=time.time()
    results=[]
    for job,answer,prompt in zip(jobs,raw,prompts):
        metadata={k:v for k,v in job.items() if k!='jpeg'}
        results.append(dict(metadata,raw=answer.response,prompt=prompt,**parse_answer(answer.response),allocated_gpu_seconds=(end-begin)/len(jobs)))
    return dict(tile_results=results,calls=[dict(task='tile_verify',batch_size=len(jobs),started_at=begin,finished_at=end,gpu_seconds=end-begin,prompts=prompts,responses=[r.response for r in raw])],gpu_seconds=end-begin,
                allocation='All tiles share one batch; per-tile GPU seconds are equal-slot allocations, not independently timed.')
