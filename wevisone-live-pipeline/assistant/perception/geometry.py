"""Original-image xyxy coordinates and source-video seconds are canonical."""
def size(frame):
    return tuple(frame.get('original_size') or frame.get('coordinate_size') or (960,540))


def convert(box, source, destination):
    return [v*destination[k%2]/source[k%2] for k,v in enumerate(box)]


def viewport(source, target=(640,360), offset=(0,60)):
    scale=min(target[0]/source[0],target[1]/source[1])
    return dict(scale=scale,x=offset[0]+(target[0]-source[0]*scale)/2,y=offset[1]+(target[1]-source[1]*scale)/2)


def hud_box(box,source):
    v=viewport(source)
    return [box[0]*v['scale']+v['x'],box[1]*v['scale']+v['y'],(box[2]-box[0])*v['scale'],(box[3]-box[1])*v['scale']]


def source_now(state):
    return float(state.state.get('source_ts',0))
