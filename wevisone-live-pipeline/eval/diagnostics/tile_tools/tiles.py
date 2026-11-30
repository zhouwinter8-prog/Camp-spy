"""Layout-independent overlapping board grid; all positions receive equal treatment."""
import io,math
from PIL import Image
from assistant.config import CONFIG

def tile_image(image,box=None):
    cfg=CONFIG['tiles'];image=image.convert('RGB')
    box=box or [0,0,image.width,image.height]
    x0,y0,x1,y1=box;w,h=x1-x0,y1-y0
    px,py=w*cfg['padding_ratio'],h*cfg['padding_ratio']
    region=[max(0,math.floor(x0-px)),max(0,math.floor(y0-py)),min(image.width,math.ceil(x1+px)),min(image.height,math.ceil(y1+py))]
    rw,rh=region[2]-region[0],region[3]-region[1]
    horizontal=rw>=rh;long,short=(rw,rh) if horizontal else (rh,rw)
    n=max(cfg['min_tiles'],min(cfg['max_tiles'],math.ceil(long/max(1,short)/cfg['target_aspect'])))
    length=long/(n-(n-1)*cfg['overlap_ratio']);step=length*(1-cfg['overlap_ratio'])
    result=[]
    for index in range(n):
        start=round(index*step);end=long if index==n-1 else min(long,math.ceil(start+length))
        b=[region[0]+start,region[1],region[0]+end,region[3]] if horizontal else [region[0],region[1]+start,region[2],region[1]+end]
        crop=image.crop(b);factor=cfg['input_size']/max(crop.size);crop=crop.resize((max(1,round(crop.width*factor)),max(1,round(crop.height*factor))))
        out=io.BytesIO();crop.save(out,'JPEG',quality=cfg['jpeg_quality'])
        result.append(dict(index=index,box=b,jpeg=out.getvalue(),size=list(crop.size),relative_box=[(b[k]-region[k%2])/(rw if k%2==0 else rh) for k in range(4)]))
    return result

def board_tiles(view):
    with Image.open(view.get('original_path') or view['frame_path']) as im:
        sx=im.width/960;sy=im.height/540
        box=[v*(sx if k%2==0 else sy) for k,v in enumerate(view['box'])]
        tiles=tile_image(im,box)
        for tile in tiles:tile['camera_box']=[v/(sx if k%2==0 else sy) for k,v in enumerate(tile['box'])]
        return tiles
