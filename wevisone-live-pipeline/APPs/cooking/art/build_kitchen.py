"""Original miniature kitchen. Run with Blender --background --python this_file.

All models are procedural originals. No external textures or fonts. Scene frames
and animation overlays share the same orthographic camera and transparent canvas.
"""
import bpy
import math
import json
import random
import sys
import os
import numpy as np
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

OUT = Path(__file__).resolve().parents[1] / 'glasses/src/assets/kitchen'
OUT.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 24
scene.cycles.use_denoising = True
TEXTURE_WIDTH = int(os.environ.get('KITCHEN_TEXTURE_WIDTH', '384'))
TEXTURE_HEIGHT = round(TEXTURE_WIDTH * 260 / 600)
scene.render.resolution_x = TEXTURE_WIDTH
scene.render.resolution_y = TEXTURE_HEIGHT
scene.render.pixel_aspect_y = TEXTURE_WIDTH * 260 / (TEXTURE_HEIGHT * 600)
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = True
scene.render.dither_intensity = 0.0
scene.view_settings.view_transform = 'Standard'
scene.world.color = (.20, .20, .20)
scene.use_nodes = True
tree = scene.node_tree
tree.nodes.clear()
rl = tree.nodes.new('CompositorNodeRLayers')
sep = tree.nodes.new('CompositorNodeSepRGBA')
combine = tree.nodes.new('CompositorNodeCombRGBA')
composite = tree.nodes.new('CompositorNodeComposite')
tree.links.new(rl.outputs['Image'], sep.inputs[0])
tree.links.new(sep.outputs['G'], combine.inputs['G'])
tree.links.new(sep.outputs['A'], combine.inputs['A'])
tree.links.new(combine.outputs[0], composite.inputs[0])

def mat(name, value, rough=.38, metallic=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (value, value, value, 1)
    m.use_nodes = True
    bs = m.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value = (value, value, value, 1)
    bs.inputs['Roughness'].default_value = rough
    bs.inputs['Metallic'].default_value = metallic
    return m

DARK=mat('basalt green', .035)
EDGE=mat('countertop', .105)
BOARD=mat('chopping board', .30)
METAL=mat('enamel cookware', .24, .27, .28)
BRIGHT=mat('ivory green', .66)
PEPPER=mat('pepper jade', .27,.27)
MEAT=mat('meat pale', .49,.48)
TOMATO=mat('tomato lime', .38,.30)
EGG=mat('egg light', .78,.35)
LEAF=mat('seaweed', .09,.45)
STEAM=mat('steam', .32,.8)

def finish(o, material, bevel=0):
    o.data.materials.append(material)
    if bevel:
        b=o.modifiers.new('soft molded edges','BEVEL');b.width=bevel;b.segments=4
        o.modifiers.new('weighted normals','WEIGHTED_NORMAL')
    if o.type=='MESH':
        for p in o.data.polygons:p.use_smooth=True
    return o

def box(name, loc, scale, material, bevel=.08):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o=bpy.context.object;o.name=name;o.dimensions=scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o,material,bevel)

def ball(name, loc, scale, material):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, location=loc)
    o=bpy.context.object;o.name=name;o.scale=scale
    return finish(o,material)

def cyl(name, loc, radius, depth, material):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius, depth=depth, location=loc)
    o=bpy.context.object;o.name=name
    return finish(o,material,.035)

def ring(name, loc, radius, tube, material):
    bpy.ops.mesh.primitive_torus_add(major_segments=48,minor_segments=12,location=loc,major_radius=radius,minor_radius=tube)
    o=bpy.context.object;o.name=name
    return finish(o,material)

def curve(name, points, radius, material):
    data=bpy.data.curves.new(name,'CURVE');data.dimensions='3D';data.bevel_depth=radius;data.bevel_resolution=4
    s=data.splines.new('BEZIER');s.bezier_points.add(len(points)-1)
    for p,co in zip(s.bezier_points,points):p.co=co;p.handle_left_type='AUTO';p.handle_right_type='AUTO'
    o=bpy.data.objects.new(name,data);bpy.context.collection.objects.link(o);data.materials.append(material)
    return o

def camera():
    bpy.ops.object.camera_add(location=(6,-10,9))
    o=bpy.context.object;o.rotation_euler=(Vector((0,0,.4))-o.location).to_track_quat('-Z','Y').to_euler()
    o.data.type='ORTHO';o.data.ortho_scale=10.2;scene.camera=o
    for loc,power,size in [((-3,-4,8),1150,6),((5,3,6),850,5)]:
        bpy.ops.object.light_add(type='AREA',location=loc)
        l=bpy.context.object;l.data.energy=power;l.data.shape='DISK';l.data.size=size
        l.rotation_euler=(Vector((0,0,0))-l.location).to_track_quat('-Z','Y').to_euler()
camera()

def base():
    box('rounded kitchen island',(0,0,-.24),(7.8,3.05,.48),DARK,.22)
    box('continuous counter edge',(0,0,.015),(7.88,3.12,.15),EDGE,.15)
    box('cutting board',(-2.15,-.15,.16),(2.25,2.0,.18),BOARD,.18)
    box('board handle',(-3.38,-.15,.16),(.55,.62,.15),BOARD,.12)
    ring('handle eye',(-3.48,-.15,.245),.12,.025,DARK)
    box('double hob',(1.65,.15,.15),(3.55,2.45,.16),DARK,.18)
    for x in [.65,2.7]:
        cyl('burner',(x,.3,.28),.78,.07,EDGE)
        ring('burner coil',(x,.3,.33),.63,.035,BRIGHT)
        for a in [0,math.pi/2]:
            o=box('burner support',(x,.3,.39),(1.55,.12,.09),METAL,.025);o.rotation_euler.z=a
    # Front frying pan, rear stockpot. Interior is visible and accepts food layers.
    cyl('frying pan',(.65,.3,.46),.88,.16,METAL)
    cyl('dark pan interior',(.65,.3,.555),.78,.025,DARK)
    ring('pan rim',(.65,.3,.59),.84,.055,BRIGHT)
    box('pan handle',(.65,-1.04,.51),(.26,1.25,.20),METAL,.1)
    box('pan grip',(.65,-1.45,.51),(.30,.59,.23),DARK,.09)
    cyl('stockpot',(2.7,.4,.64),.69,.57,METAL)
    cyl('pot interior',(2.7,.4,.94),.60,.025,DARK)
    ring('pot rim',(2.7,.4,.96),.65,.05,BRIGHT)
    for x in [1.86,3.54]:box('pot ear',(x,.4,.78),(.35,.32,.14),METAL,.08)
    for x in [1.8,2.3,2.8]:cyl('hob knob',(x,-.93,.30),.115,.12,BRIGHT)

def food(kind, center, n=8, spread=.55):
    rng=random.Random(23)
    x,y,z=center
    for i in range(n):
        a=i*2.399;r=spread*math.sqrt((i+.5)/n)
        p=(x+math.cos(a)*r,y+math.sin(a)*r,z+.015*(i%3))
        if kind=='pepper':
            o=ring('pepper sliced ring',p,.125,.048,PEPPER);o.scale=(1,1.3,1);o.rotation_euler.x=.12
        elif kind=='meat':
            o=box('separated meat slice',p,(.34,.19,.09),MEAT,.07);o.rotation_euler.z=a
        elif kind=='tomato':
            o=ball('tomato wedge',p,(.18,.12,.13),TOMATO);o.rotation_euler.z=a
            ball('cut face',(p[0],p[1]-.04,p[2]+.09),(.12,.08,.035),BRIGHT)
        elif kind=='egg':ball('folded egg',p,(.19,.14,.09),EGG)
        else:
            o=box('seaweed flake',p,(.22,.11,.035),LEAF,.025);o.rotation_euler.z=a

def whole_pepper(x,y):
    curve('whole pepper',[(x-.38,y,.40),(x-.1,y,.42),(x+.16,y+.08,.43),(x+.32,y+.23,.43)],.13,PEPPER)
    curve('pepper stem',[(x-.38,y,.40),(x-.50,y+.06,.44)],.035,BRIGHT)

def bowl(x,y,eggs=True):
    cyl('prep bowl',(x,y,.36),.37,.28,METAL)
    cyl('beaten egg surface',(x,y,.51),.32,.03,EGG if eggs else LEAF)
    ring('bowl lip',(x,y,.52),.35,.035,BRIGHT)

def setup_stage(stage):
    base()
    if stage=='idle':
        whole_pepper(-2.4,.2);ball('whole tomato',(-1.65,.3,.43),(.30,.30,.29),TOMATO);bowl(-2.4,-.65)
    elif stage in {'served','tomato-served','soup-served'}:
        cyl('serving plate',(-2.1,-.1,.30),.88,.12,BRIGHT)
        ring('plate rim',(-2.1,-.1,.39),.80,.055,EGG)
        if stage=='served':food('pepper',(-2.1,-.1,.43),9);food('meat',(-2.1,-.1,.50),7)
        elif stage=='tomato-served':food('tomato',(-2.1,-.1,.43),8);food('egg',(-2.1,-.1,.50),7)
        else:
            cyl('soup serving bowl',(-2.1,-.1,.48),.68,.30,METAL)
            ring('soup bowl rim',(-2.1,-.1,.66),.65,.04,BRIGHT)
            cyl('soup surface',(-2.1,-.1,.64),.60,.02,BOARD)
            food('leaf',(-2.1,-.1,.67),8,.43);food('egg',(-2.1,-.1,.68),5,.4)
    elif stage.startswith('pepper') or stage=='meat-cook':
        if stage=='pepper-prep':
            whole_pepper(-2.5,.45);food('pepper',(-2.5,-.4,.34),5,.40)
            food('meat',(-1.6,-.2,.34),5,.34)
        elif stage=='pepper-cook':food('pepper',(.65,.3,.65),12)
        elif stage=='meat-cook':food('meat',(.65,.3,.65),10);bowl(-2.2,.1,False)
        else:food('pepper',(.65,.3,.65),10);food('meat',(.65,.3,.70),7)
    elif stage.startswith('tomato') or stage=='egg-cook':
        if stage=='tomato-prep':
            food('tomato',(-2.35,-.25,.37),5,.45);bowl(-1.6,.48)
            for x in [-2.7,-2.4]:ball('whole egg',(x,.65,.36),(.13,.18,.20),EGG)
        elif stage=='egg-cook':food('egg',(.65,.3,.65),10);food('tomato',(-2.3,.1,.37),5,.45)
        elif stage=='tomato-cook':food('tomato',(.65,.3,.65),10);bowl(-2.2,.1)
        else:food('tomato',(.65,.3,.65),8);food('egg',(.65,.3,.72),7)
    else:
        if stage=='soup-prep':food('leaf',(-2.35,.1,.35),12,.5);bowl(-1.6,.5)
        else:
            cyl('water',(2.7,.4,.97),.59,.025,BOARD)
            for x,y in [(2.45,.3),(2.8,.5),(2.6,.65)]:ring('simmer ring',(x,y,.995),.09,.014,BRIGHT)
            if stage=='soup-finish':food('leaf',(2.7,.4,1.01),7,.43);food('egg',(2.7,.4,1.035),5,.40)

def clear_models():
    for o in list(bpy.data.objects):
        if o.type not in {'LIGHT','CAMERA'}:bpy.data.objects.remove(o,do_unlink=True)

overlay_names={'knife','spatula','steam','steam-soup'}
overlay_metadata={}
if (OUT/'manifest.json').exists():
    previous=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    overlay_metadata={v['file'][:-4]:v for v in previous.get('overlays',{}).values()}

def render(name):
    if '--' in sys.argv and name not in sys.argv[sys.argv.index('--')+1:]:return
    tree.links.new(combine.outputs[0], composite.inputs[0])
    scene.render.filepath=str(OUT/(name+'.png'));bpy.ops.render.render(write_still=True)
    if name not in overlay_names:return
    # Find alpha support and export Blender's linear image buffer at the cropped
    # dimensions. Composite output itself retains the full render resolution.
    im=bpy.data.images.load(scene.render.filepath,check_existing=False)
    w,h=im.size
    pixels=np.empty(w*h*4,dtype=np.float32);im.pixels.foreach_get(pixels)
    ys,xs=np.where(pixels.reshape(h,w,4)[:,:,3]>0)
    x0=max(0,int(xs.min())-2);x1=min(w,int(xs.max())+3)
    y0=max(0,int(ys.min())-2);y1=min(h,int(ys.max())+3)
    bpy.data.images.remove(im)
    cropped=bpy.data.images.new(name+' export',width=x1-x0,height=y1-y0,alpha=True,float_buffer=True)
    cropped.pixels.foreach_set(np.ascontiguousarray(pixels.reshape(h,w,4)[y0:y1,x0:x1,:]).ravel())
    cropped.save_render(scene.render.filepath,scene=scene)
    bpy.data.images.remove(cropped)
    overlay_metadata[name]={'width':x1-x0,'height':y1-y0,
        'bounds':{'x':round(x0*600/w,4),'y':round((h-y1)*260/h,4),
                  'width':round((x1-x0)*600/w,4),'height':round((y1-y0)*260/h,4)}}

stages=['idle','pepper-prep','pepper-cook','meat-cook','pepper-finish','tomato-prep','egg-cook','tomato-cook','tomato-finish','soup-prep','soup-boil','soup-finish','served','tomato-served','soup-served']
for stage in stages:
    clear_models();setup_stage(stage);render(stage)
clear_models();base();render('base')
clear_models()
o=box('knife blade',(-2.05,-.15,.85),(.08,.65,.33),BRIGHT,.045);o.rotation_euler.z=-.35
o=box('knife grip',(-1.85,-.70,.85),(.16,.48,.20),DARK,.075);o.rotation_euler.z=-.35
render('knife')
clear_models()
curve('spatula shaft',[(.45,.3,.80),(.35,-.1,1.0),(.22,-.7,1.18)],.055,BOARD)
o=box('spatula paddle',(.45,.44,.76),(.32,.43,.10),BRIGHT,.10);o.rotation_euler.x=.25
box('spatula grip',(.22,-.78,1.19),(.17,.37,.14),METAL,.06)
render('spatula')
clear_models()
for x,y in [(.35,.4),(.7,.35),(1.,.45)]:
    curve('rising steam',[(x,y,.8),(x-.07,y,1.02),(x+.07,y,1.3),(x+.02,y,1.53)],.024,STEAM)
render('steam')
clear_models()
for x,y in [(2.4,.4),(2.7,.35),(3.,.45)]:
    curve('soup steam',[(x,y,1.08),(x-.07,y,1.30),(x+.07,y,1.58),(x+.02,y,1.81)],.024,STEAM)
render('steam-soup')
centers = {}
for name, point in {'fry':(.65,.3,.59),'soup':(2.7,.4,.96),'board':(-2.15,-.15,.3)}.items():
    p=world_to_camera_view(scene, scene.camera, Vector(point))
    centers[name]={'x':round(p.x*600),'y':round((1-p.y)*260)}
clear_models()
scene.render.resolution_x=96;scene.render.resolution_y=64
scene.render.pixel_aspect_y=1
scene.camera.location=(3,-5,5)
scene.camera.rotation_euler=(Vector((0,0,.1))-scene.camera.location).to_track_quat('-Z','Y').to_euler()
scene.camera.data.ortho_scale=2.7
cyl('individual serving plate',(0,0,.08),.90,.12,BOARD)
cyl('plate inner well',(0,0,.15),.72,.03,METAL)
ring('rolled plate rim',(0,0,.17),.82,.07,BRIGHT)
render('plate')
manifest={'width':600,'height':260,'format':'RGBA PNG','palette':'green channel only; red and blue are zero','camera':'orthographic fixed, all frames and overlays share coordinates','scene_frames':stages,'base':'base.png','overlays':{'knife':{'file':'knife.png','motion':'vertical +/- 4 px; prep only'},'spatula':{'file':'spatula.png','motion':'x +/- 3 px, y +/- 2 px; fry only'},'steam':{'file':'steam.png','motion':'y -8..0 px with opacity pulse; fry only'},'steamSoup':{'file':'steam-soup.png','motion':'y -8..0 px with opacity pulse; soup only'}},'composition':'Draw one complete scene frame at origin then relevant transparent overlay at same origin; do not additionally draw base. Motion is illustrative and never means actual doneness.','source':'cooking/art/build_kitchen.py'}
manifest['anchors']=centers
manifest['textureWidth']=TEXTURE_WIDTH
manifest['textureHeight']=TEXTURE_HEIGHT
manifest['composition']='Draw one scene texture scaled to logical 600x260. Place cropped overlays at their bounds in that logical coordinate system; scale all bounds uniformly with the scene. Load only the current scene texture; release previous scene resources. Never infer cooking completion from animation.'
for layer in manifest['overlays'].values():
    layer.update({k:v for k,v in overlay_metadata[layer['file'][:-4]].items() if k in {'width','height','bounds'}})
manifest['plate']={'file':'plate.png','width':96,'height':64,'purpose':'repeat one per requested serving'}
manifest['decodedBytesPerPixel']=2
manifest['activeTextureBudgetBytes']=TEXTURE_WIDTH*TEXTURE_HEIGHT*2+96*64*2+sum(v['width']*v['height']*2 for v in manifest['overlays'].values())
manifest['overlays']['knife']['motion']='vertical 0..9 px; prep only'
manifest['overlays']['spatula']['motion']='x +/- 7 px, y +/- 3 px; fry only'
manifest['overlays']['steam']['motion']='rise 0..13 px, opacity 0.35..0.85; fry only'
manifest['overlays']['steamSoup']['motion']='rise 0..13 px, opacity 0.35..0.85; soup only'
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
