"""Causal admission rules shared by live execution and cache preflight."""
from collections import deque
from dataclasses import dataclass
from PIL import ImageChops,ImageStat
from tracking import normalize,edit_distance

@dataclass(frozen=True)
class IconConfig:
 window_s:float=20.
 gpu_fraction:float=.30
 reserve_s:float=2.8
 max_candidates:int=2
 change_threshold:float=.055

def changed(previous,current,threshold=.055):
 if previous is None:return True
 return ImageStat.Stat(ImageChops.difference(previous,current)).mean[0]/255>=threshold

def reasonable_box(box,width,height):
 x1,y1,x2,y2=box;w=x2-x1;h=y2-y1
 return (0<=x1<x2<=width and 0<=y1<y2<=height and w>=4 and h>=4
         and .00003<=w*h/(width*height)<=.15 and .08<=w/h<=16)

class IconBudget:
 def __init__(self,config=None):self.config=config or IconConfig();self.costs=deque();self.estimate=self.config.reserve_s
 def used(self,now):
  while self.costs and self.costs[0][0]<=now-self.config.window_s:self.costs.popleft()
  return sum(c for _,c in self.costs)
 def available(self,now):return self.used(now)+self.estimate<=self.config.window_s*self.config.gpu_fraction
 def charge(self,now,cost):self.costs.append((now,cost));self.estimate=max(self.config.reserve_s,cost)

def name_candidate(observed,requested):
 a,b=normalize(observed),normalize(requested)
 if not a or not b:return False
 if b in a:return True
 # Match a contiguous substring or one edit in a short name, without brands.
 if len(a)>=2 and a in b and len(a)/len(b)>=.6:return True
 return min(len(a),len(b))>=3 and edit_distance(a,b)<=max(1,int(max(len(a),len(b))*.25))

def reading_rank(text,confidence,count=1):
 """Confidence plus completeness: neither one short high score nor size alone wins."""
 length=len(normalize(text))
 return max(0.,min(1.,confidence))*min(length,32)*(1+min(max(count-1,0),3)*.05)

def best_reading(track):
 values=track.get('texts',[])
 return max(values,key=lambda v:reading_rank(v['text'],v['confidence'],v.get('count',1)),default=dict(text='',confidence=0.,count=0))
