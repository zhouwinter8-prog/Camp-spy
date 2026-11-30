"""Build local navigation PNGs matching Bramble house/message/book icon roles."""
from pathlib import Path
from PIL import Image, ImageDraw
root=Path(__file__).resolve().parents[1]/'miniprogram/assets/tabs'
root.mkdir(parents=True,exist_ok=True)
for name in ['home','chat','journal','me']:
 for selected,color in [(False,'#6B7561'),(True,'#5C7A40')]:
  im=Image.new('RGBA',(192,192));d=ImageDraw.Draw(im);w=12
  if name=='home':
   d.line([(28,90),(96,32),(164,90)],fill=color,width=w,joint='curve')
   d.line([(46,82),(46,157),(146,157),(146,82)],fill=color,width=w,joint='curve')
   d.line([(80,157),(80,114),(112,114),(112,157)],fill=color,width=w)
  elif name=='chat':
   d.rounded_rectangle((29,36,163,136),radius=30,outline=color,width=w)
   d.line([(51,132),(49,161),(86,136)],fill=color,width=w,joint='curve')
   for x in [64,96,128]:d.ellipse((x-5,81,x+5,91),fill=color)
  elif name=='journal':
   d.line([(96,155),(96,43),(62,35),(29,40),(29,148),(62,143),(96,155),(130,143),(163,148),(163,40),(130,35),(96,43)],fill=color,width=w,joint='curve')
  else:
   d.ellipse((66,29,126,89),outline=color,width=w)
   d.arc((38,101,154,211),180,360,fill=color,width=w)
   d.line([(38,156),(154,156)],fill=color,width=w)
  if selected:d.ellipse((90,174,102,186),fill=color)
  im.resize((64,64),Image.Resampling.LANCZOS).save(root/(name+('-active' if selected else '')+'.png'))
