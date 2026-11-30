"""Original cooking close-ups, rendered in background Blender (no external art).

Main frames share a camera. Independent utensils are rendered with Blender's
crop border, so their small textures retain the same logical placement.
"""
import bpy
import math
import json
import random
import struct
import os
import zlib
from pathlib import Path
from mathutils import Vector

OUT = Path(os.environ.get('TUTORIAL_OUTPUT_DIR') or
           Path(__file__).resolve().parents[1] / 'glasses/src/assets/tutorial')
OUT.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 48
scene.cycles.use_denoising = True
scene.render.resolution_x = 384
scene.render.resolution_y = 166
scene.render.pixel_aspect_y = 384 * 260 / (166 * 600)
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = True
scene.render.dither_intensity = 0
scene.view_settings.view_transform = 'Standard'
scene.view_settings.exposure = -.85
scene.world.color = (.09, .09, .09)
scene.use_nodes = True
nodes = scene.node_tree.nodes
nodes.clear()
layers = nodes.new('CompositorNodeRLayers')
split = nodes.new('CompositorNodeSepRGBA')
combine = nodes.new('CompositorNodeCombRGBA')
output = nodes.new('CompositorNodeComposite')
scene.node_tree.links.new(layers.outputs['Image'], split.inputs[0])
scene.node_tree.links.new(split.outputs['G'], combine.inputs['G'])
scene.node_tree.links.new(split.outputs['A'], combine.inputs['A'])
scene.node_tree.links.new(combine.outputs[0], output.inputs[0])


def material(name, value, roughness=.4, metal=0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value = (value, value, value, 1)
    bs.inputs['Roughness'].default_value = roughness
    bs.inputs['Metallic'].default_value = metal
    return m


DARK = material('dark enamel', .018, .31)
PAN_BASE = material('softly reflective pan interior', .042, .25)
RIM = material('pan edge', .27, .27, .12)
BOARD = material('rounded jade chopping board', .26, .31)
GRAIN = material('board darker edge', .10, .38)
JADE = material('whole pepper skin', .29, .23)
PEPPER = material('cut pepper bright face', .62, .34)
SEED = material('pale pepper seeds', .76)
RAW = material('raw pork lean', .31, .4)
FAT = material('raw pork pale fat', .74, .34)
COOKED = material('cooked pork slices', .44, .35)
SEARED = material('browned meat grooves', .12)
OIL = material('oil luminous liquid', .66, .12)
SOY = material('soy sauce dark glass', .065, .2)
LABEL = material('bottle label', .42)
METAL = material('knife and spoon', .64, .26, .22)
HANDLE = material('utensil grip', .12)
PLATE = material('serving plate', .32, .28)
STEAM = material('soft steam', .23, .9)


def finish(obj, mat, bevel=0):
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new('rounded original edges', 'BEVEL')
        mod.width = bevel
        mod.segments = 3
        obj.modifiers.new('weighted normals', 'WEIGHTED_NORMAL')
    if obj.type == 'MESH':
        for face in obj.data.polygons:
            face.use_smooth = True
    return obj


def box(name, location, size, mat, bevel=.06):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, mat, bevel)


def rounded_slab(name, location, size, mat, radius=.20, edge=.025):
    """Extruded rounded footprint: corner radius is independent of thickness."""
    x, y, z = location
    width, depth, height = size
    radius = min(radius, width / 2 - .001, depth / 2 - .001)
    outline = []
    for cx, cy, start in [(width/2-radius, depth/2-radius, 0),
                           (-width/2+radius, depth/2-radius, 90),
                           (-width/2+radius, -depth/2+radius, 180),
                           (width/2-radius, -depth/2+radius, 270)]:
        for i in range(9):
            t = math.radians(start + i*90/8)
            outline.append((cx + radius*math.cos(t), cy + radius*math.sin(t)))
    vertices = [(x+xx, y+yy, z+zz) for zz in [-height/2, height/2] for xx, yy in outline]
    n = len(outline)
    faces = [tuple(range(n-1, -1, -1)), tuple(range(n, 2*n))]
    faces.extend((i, (i+1)%n, (i+1)%n+n, i+n) for i in range(n))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return finish(obj, mat, min(edge, height*.24))


def cut_hole(obj, cutter):
    bpy.context.view_layer.objects.active = obj
    # Apply the existing edge treatment first, so the through-hole stays crisp.
    for modifier in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    modifier = obj.modifiers.new('real through hole', 'BOOLEAN')
    modifier.operation = 'DIFFERENCE'
    modifier.solver = 'EXACT'
    modifier.object = cutter
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    return obj


def sphere(name, location, size, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    return finish(obj, mat)


def cylinder(name, location, radius, depth, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius, depth=depth, location=location)
    obj = bpy.context.object
    obj.name = name
    return finish(obj, mat, .035)


def ring(name, location, radius, thickness, mat):
    bpy.ops.mesh.primitive_torus_add(major_segments=48, minor_segments=10,
                                    major_radius=radius, minor_radius=thickness, location=location)
    obj = bpy.context.object
    obj.name = name
    return finish(obj, mat)


def curve(name, points, radius, mat):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    data.bevel_depth = radius
    data.bevel_resolution = 3
    spline = data.splines.new('BEZIER')
    spline.bezier_points.add(len(points) - 1)
    for point, co in zip(spline.bezier_points, points):
        point.co = co
        point.handle_left_type = point.handle_right_type = 'AUTO'
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    data.materials.append(mat)
    return obj


bpy.ops.object.camera_add(location=(0, -7.5, 8.5))
camera = bpy.context.object
camera.rotation_euler = (Vector((0, 0, .27)) - camera.location).to_track_quat('-Z', 'Y').to_euler()
camera.data.type = 'ORTHO'
camera.data.ortho_scale = 7.65
scene.camera = camera
for location, energy, size in [((-3, -4, 6), 900, 4.0), ((4, 2, 5), 500, 3.0)]:
    bpy.ops.object.light_add(type='AREA', location=location)
    light = bpy.context.object
    light.data.energy = energy
    light.data.shape = 'DISK'
    light.data.size = size
    light.rotation_euler = (Vector((0, 0, 0)) - light.location).to_track_quat('-Z', 'Y').to_euler()


def clear():
    for obj in list(bpy.data.objects):
        if obj.type not in ('CAMERA', 'LIGHT'):
            bpy.data.objects.remove(obj, do_unlink=True)


def board(x=0, width=5.1):
    rounded_slab('dark counter below chopping board', (x, .02, -.14),
                 (width+.20, 2.72, .28), DARK, .40, .055)
    rounded_slab('board softly lit thick edge', (x, -.02, .025),
                 (width, 2.6, .19), GRAIN, .33, .035)
    top = rounded_slab('large rounded chopping board', (x, -.02, .105),
                       (width-.035, 2.56, .12), BOARD, .32, .025)
    # A small recessed handhold, not the square tab of the old proxy board.
    hole = rounded_slab('board oval handhold cutter', (x-width/2+.32, -.45, .10),
                        (.20, .67, .7), DARK, .095, .02)
    cut_hole(top, hole)


def whole_pepper(x, y, z=.23, scale=1, angle=0):
    # One smooth, four-lobed skin. The pointed end and shoulders remain legible
    # in the 166-pixel image; overlapping ellipsoids looked like a pea pod.
    vertices, faces = [], []
    segments, rings = 48, 19
    cs, sn = math.cos(angle), math.sin(angle)
    for j in range(rings):
        t = j/(rings-1)
        yy = -.76 + 1.39*t
        radius = .025 + .35*math.sin(math.pi*t)**.62*(.60+.55*t)
        for i in range(segments):
            a = i*math.tau/segments
            r = radius*(1+.15*math.cos(4*a))
            xx = r*math.cos(a)
            zz = .19 + r*.74*math.sin(a)
            vertices.append((x+(xx*cs-yy*sn)*scale,
                             y+(xx*sn+yy*cs)*scale, z+zz*scale))
    for j in range(rings-1):
        for i in range(segments):
            faces.append((j*segments+i, (j+1)*segments+i,
                          (j+1)*segments+(i+1)%segments, j*segments+(i+1)%segments))
    faces.extend([tuple(range(segments)),
                  tuple((rings-1)*segments+i for i in range(segments-1,-1,-1))])
    mesh = bpy.data.meshes.new('continuous four lobed pepper skin')
    mesh.from_pydata(vertices, [], faces); mesh.update()
    obj = bpy.data.objects.new('whole pepper with rounded shoulders', mesh)
    bpy.context.collection.objects.link(obj); finish(obj, JADE)
    curve('curved pepper stem', [(x-.63*sn*scale,y+.63*cs*scale,z+.21*scale),
          (x+(.10*cs-.84*sn)*scale,y+(.10*sn+.84*cs)*scale,z+.25*scale),
          (x+(.27*cs-.88*sn)*scale,y+(.27*sn+.88*cs)*scale,z+.22*scale)], .055*scale, PEPPER)
    return obj


def pepper_chunk(x, y, z, scale=1, angle=0):
    """A short irregular pepper wall with thick dark skin and a pale cut face."""
    outline=[(-.22,-.20),(.15,-.24),(.25,-.10),(.20,.18),(.03,.24),(-.20,.15),(-.26,-.02)]
    cs,sn=math.cos(angle),math.sin(angle)
    vertices=[]
    for lower in [True,False]:
        for xx,yy in outline:
            zz=.065*(xx/.26)**2+(.01 if lower else .085)
            vertices.append((x+(xx*cs-yy*sn)*scale,y+(xx*sn+yy*cs)*scale,z+zz*scale))
    n=len(outline)
    faces=[tuple(range(n-1,-1,-1)),tuple(range(n,n*2))]
    faces.extend((i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n))
    mesh=bpy.data.meshes.new('irregular chunky pepper wall')
    mesh.from_pydata(vertices,[],faces);mesh.update()
    obj=bpy.data.objects.new('thick green pepper chunk',mesh)
    bpy.context.collection.objects.link(obj);finish(obj,JADE,.035*scale)
    mesh.materials.append(PEPPER)
    mesh.polygons[1].material_index=1
    # A raised curved skin edge distinguishes a pepper wall from the flat pork.
    curve('pepper chunk curved skin rim',[(x+(-.19*cs+.15*sn)*scale,y+(-.19*sn-.15*cs)*scale,z+.15*scale),
          (x+(-.23*cs)*scale,y+(-.23*sn)*scale,z+.17*scale),
          (x+(-.16*cs-.12*sn)*scale,y+(-.16*sn+.12*cs)*scale,z+.14*scale)],.022*scale,JADE)


def steak(x, y, z=.25, scale=1):
    rounded_slab('uncut pork lean block',(x,y,z),
                 (1.05*scale,1.30*scale,.25*scale),RAW,.20*scale,.045*scale)
    rounded_slab('continuous pork fat layer',(x,y,z+.087*scale),
                 (1.055*scale,1.305*scale,.07*scale),FAT,.20*scale,.016*scale)
    rounded_slab('top lean layer of pork',(x,y,z+.14*scale),
                 (1.03*scale,1.28*scale,.075*scale),RAW,.20*scale,.017*scale)
    for dx in [-.25,.25]:
        curve('wide fat band across pork top',[(x+(dx-.05)*scale,y-.52*scale,z+.185*scale),
              (x+(dx+.06)*scale,y-.05*scale,z+.19*scale),
              (x+dx*scale,y+.51*scale,z+.185*scale)],.055*scale,FAT)


def meat_strip(x,y,z,scale=1,angle=0,cooked=False):
    # Broad pieces with rounded cut corners and visible fat, never pointed ribbons.
    shape=[(-.24,-.36),(.20,-.38),(.28,-.29),(.26,.27),(.18,.36),(-.20,.35),(-.28,.22),(-.27,-.25)]
    cs,sn=math.cos(angle),math.sin(angle)
    vertices=[(x+(xx*cs-yy*sn)*scale,y+(xx*sn+yy*cs)*scale,z+zz*scale)
              for zz in [-.055,.055] for xx,yy in shape]
    n=len(shape);faces=[tuple(range(n-1,-1,-1)),tuple(range(n,n*2))]
    faces.extend((i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n))
    mesh=bpy.data.meshes.new('broad rounded pork slice');mesh.from_pydata(vertices,[],faces);mesh.update()
    obj=bpy.data.objects.new('cooked pork piece' if cooked else 'raw pork piece',mesh)
    bpy.context.collection.objects.link(obj);finish(obj,COOKED if cooked else RAW,.035*scale)
    def point(xx,yy,zz):
        return (x+(xx*cs-yy*sn)*scale,y+(xx*sn+yy*cs)*scale,z+zz*scale)
    if cooked:
        curve('soft seared edge',[point(-.19,-.28,.065),point(-.22,-.01,.067),point(-.16,.25,.065)],.022*scale,SEARED)
        curve('cooked pale fat seam',[point(.10,-.27,.065),point(.15,-.02,.070),point(.10,.27,.065)],.030*scale,FAT)
    else:
        curve('broad wavy pale fat band',[point(-.08,-.30,.073),point(-.04,-.05,.077),point(-.10,.29,.073)],.052*scale,FAT)
        curve('visible fat at cut edge',[point(-.21,-.35,.025),point(-.02,-.36,.025),point(.17,-.36,.025)],.026*scale,FAT)


def plate(x,y,z=.06,scale=1):
    cylinder('wide serving plate',(x,y,z),1.20*scale,.09,PLATE)
    cylinder('serving plate center',(x,y,z+.055),.97*scale,.035,DARK)
    ring('plate broad rim',(x,y,z+.08),1.10*scale,.075*scale,PLATE)


def pan(x=.55,y=.04):
    # Rounded bowl wall catches soft highlights while the food remains bright.
    profile=[(.01,.08),(.90,.08),(1.12,.14),(1.28,.29),(1.30,.35),
             (1.27,.39),(1.22,.37),(1.10,.25),(.91,.20),(.01,.20)]
    vertices=[]; faces=[]; count=64
    for radius,height in profile:
        vertices.extend((x+radius*math.cos(i*math.tau/count),
                         y+radius*math.sin(i*math.tau/count),height) for i in range(count))
    for j in range(len(profile)-1):
        for i in range(count):
            faces.append((j*count+i,j*count+(i+1)%count,
                          (j+1)*count+(i+1)%count,(j+1)*count+i))
    mesh=bpy.data.meshes.new('soft rounded wok profile');mesh.from_pydata(vertices,[],faces);mesh.update()
    obj=bpy.data.objects.new('rounded dark cooking pan',mesh);bpy.context.collection.objects.link(obj);finish(obj,DARK)
    mesh.materials.append(PAN_BASE)
    for face in mesh.polygons:
        if face.index//count >= 6:face.material_index=1
    ring('bright continuous pan rim',(x,y,.365),1.265,.037,RIM)
    rounded_slab('long rounded pan handle',(x+1.80,y-.13,.24),
                 (1.25,.30,.18),HANDLE,.14,.035)
    ring('handle eye',(x+2.34,y-.13,.34),.075,.021,RIM)


def mixed_food(x,y,z=.30,kind='mixed',count=12,spread=.90):
    rng=random.Random(67)
    # Broad ingredients need breathing room. A sunflower distribution avoids
    # the old random pile, which hid the cut faces under apparent thin strips.
    count=min(count,max(4,int(10*spread*spread)))
    for i in range(count):
        a=.7+i*math.pi*(3-math.sqrt(5));r=spread*math.sqrt((i+.35)/count)
        xx=x+math.cos(a)*r;yy=y+math.sin(a)*r
        if kind=='pepper' or (kind=='mixed' and i%2==0):pepper_chunk(xx,yy,z+.025,.82,rng.random()*5)
        else:meat_strip(xx,yy,z+.01,.88,rng.uniform(-1.2,1.2),cooked=True)


def bottle(x,y,z=.12,kind='oil',scale=1,tilt=0):
    created=set(bpy.data.objects)
    body=box('oil bottle body' if kind=='oil' else 'soy sauce bottle body',(x,y,z+.54*scale),
             (.52*scale,.43*scale,.90*scale),OIL if kind=='oil' else SOY,.13)
    box('bottle label',(x,y-.225*scale,z+.50*scale),(.40*scale,.018,.35*scale),LABEL,.015)
    cylinder('bottle narrow neck',(x,y,z+1.12*scale),.105*scale,.37*scale,RIM if kind=='oil' else SOY)
    cylinder('bottle cap',(x,y,z+1.34*scale),.135*scale,.12*scale,HANDLE if kind=='oil' else METAL)
    if tilt:
        # Rotate every original bottle part together around its neck.
        pivot=Vector((x,y,z+1.12*scale))
        from mathutils import Matrix
        matrix=Matrix.Rotation(tilt,4,'Y')
        for o in set(bpy.data.objects)-created:
            o.location=pivot+matrix@(o.location-pivot)
            o.rotation_euler.y+=tilt


def spoon(x,y,z=.30,filled=False,angle=0):
    bowl=sphere('measuring spoon bowl',(x,y,z),(.22,.32,.07),METAL)
    if filled:sphere('soy in measuring spoon',(x,y,z+.055),(.15,.24,.025),SOY)
    handle=box('measuring spoon long handle',(x,y-.61,z+.01),(.11,.77,.065),METAL,.04)


def stage(name):
    if name=='prep':
        board(-.85,4.3)
        steak(.05,-.05,scale=.83)
        bottle(1.61,.45,kind='oil',scale=.91);bottle(2.44,.45,kind='soy',scale=.91)
        spoon(2.10,-.83,.12)
    elif name=='cut_pepper':
        # Whole peppers come exclusively from the quantity-driven props. The
        # active pepper and cleaver come exclusively from the three-pose atlas.
        board(-.20,5.3)
        for i,(x,y) in enumerate([(.83,.39),(1.72,.36),(1.28,-.39)]):
            pepper_chunk(x,y,.25,1.28,-.10+i*.09)
    elif name=='cut_meat':
        board(-.2,5.3);steak(-1.45,.07,scale=1.12)
        for i,(x,y) in enumerate([(-.02,.52),(.82,.48),(1.63,.43),(-.03,-.48),(.81,-.53),(1.63,-.57)]):
            meat_strip(x,y,.29,1.20,.04+i*.025)
    elif name=='oil':
        pan(.65,-.05)
        sphere('visible oil pooling in pan',(.55,-.1,.255),(.61,.39,.012),OIL)
        curve('thin oil trail',[(.2,-.42,.27),(.1,.05,.27),(.5,.42,.27),(1.,.14,.27)],.026,OIL)
        spoon(-2.05,-.55,.08)
    elif name=='pepper':
        pan(.38,.02);mixed_food(.38,.02,kind='pepper',count=13)
        plate(-2.15,-.13,scale=.59)
        pepper_chunk(-2.14,-.13,.19,1.0)
    elif name=='meat':
        pan(.48,.02);mixed_food(.48,.02,kind='meat',count=15)
        plate(-2.15,-.11,scale=.60);mixed_food(-2.15,-.11,.20,kind='pepper',count=7,spread=.48)
    elif name=='season':
        pan(.64,.02);mixed_food(.64,.02,count=17)
        bottle(-2.38,.49,kind='soy',scale=1.08)
        plate(-1.97,-.66,scale=.45)
        pepper_chunk(-1.97,-.66,.19,1.05)
    elif name=='finish':
        # Transfer composition: pan on the left, a large waiting plate on the right.
        pan(-1.35,.15);mixed_food(-1.35,.15,count=7,spread=.75)
        plate(1.75,-.13,scale=1.02);mixed_food(1.75,-.13,.21,count=9,spread=.70)
    elif name=='served':
        plate(-.15,-.07,scale=1.42);mixed_food(-.15,-.07,.25,count=26,spread=1.21)
        box('pair of chopsticks',(2.12,-.28,.12),(.08,2.20,.07),METAL,.03)
        box('second chopstick',(2.36,-.28,.12),(.08,2.20,.07),METAL,.03)


def overlay(name):
    if name=='cutKnife':
        cutting_pose(0,part='knife')
    elif name=='knife':
        created=set(bpy.data.objects)
        blade=rounded_slab('broad visible cleaver face',(-.77,-.12,.74),
                           (.90,.67,.085),METAL,.065,.018)
        cutter=cylinder('cleaver hanging hole cutter',(-1.08,.09,.74),.055,.45,DARK)
        cut_hole(blade,cutter)
        rounded_slab('cleaver polished cutting edge',(-.77,.20,.74),
                     (.83,.055,.045),FAT,.02,.008)
        rounded_slab('cleaver soft dark handle',(-.50,-.78,.74),
                     (.22,.70,.14),HANDLE,.105,.025)
        for yy in [-.64,-.94]:cylinder('cleaver handle rivet',(-.50,yy,.823),.036,.015,METAL)
        from mathutils import Matrix
        pivot=Vector((-.77,-.12,.74))
        matrix=Matrix.Rotation(-.19,4,'Z') @ Matrix.Rotation(.24,4,'X')
        for obj in set(bpy.data.objects)-created:
            obj.matrix_world=Matrix.Translation(pivot) @ matrix @ Matrix.Translation(-pivot) @ obj.matrix_world
    elif name=='spatula':
        curve('spatula curved shaft',[(.3,.24,.44),(-.17,-.25,.62),(-.58,-.94,.78)],.055,METAL)
        paddle=box('wide slotted spatula head',(.42,.41,.44),(.48,.61,.08),METAL,.10)
        for x in [.29,.42,.55]:box('visible spatula slot',(x,.40,.49),(.035,.32,.012),DARK,.012)
        box('spatula dark grip',(-.62,-1.06,.80),(.20,.51,.15),HANDLE,.07)
    elif name=='pour':
        bottle(-1.65,.30,.07,kind='oil',scale=1.05,tilt=2.0)
        curve('oil pouring stream',[(-1.44,.30,1.16),(-.90,.25,.88),(-.20,.12,.29)],.042,OIL)
        sphere('oil falling droplet',(-.15,.1,.35),(.065,.065,.10),OIL)
    elif name=='pourSoy':
        spoon(-.53,-.04,.91,filled=True)
        curve('measured soy pouring stream',[(-.31,.10,.91),(-.05,.15,.64),(.18,.15,.30)],.031,SOY)
        sphere('soy falling drop',(.18,.15,.34),(.05,.05,.08),RIM)
    elif name=='steam':
        for x,y in [(.04,.27),(.53,.45),(.92,.10)]:
            curve('thin rising steam',[(x,y,.47),(x-.09,y,.70),(x+.06,y,.92),(x-.02,y,1.14)],.018,STEAM)
    elif name=='plating':
        curve('plating turner shaft',[(-.8,.03,.77),(-.15,-.11,1.02),(.49,-.33,1.17)],.052,METAL)
        box('transfer spatula head',(-.87,.13,.75),(.78,.68,.08),METAL,.11)
        pepper_chunk(-.92,.17,.87,1.05,.3);meat_strip(-.70,.10,.88,1.03,.85,True)


def boolean_part(obj, cutter, operation):
    bpy.context.view_layer.objects.active=obj
    modifier=obj.modifiers.new('original mesh longitudinal cut','BOOLEAN')
    modifier.operation=operation;modifier.solver='EXACT';modifier.object=cutter
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def hollow_pepper():
    body=whole_pepper(0,0)
    inner=bpy.data.objects.new('pepper hollow interior cutter',body.data.copy())
    bpy.context.collection.objects.link(inner)
    for vertex in inner.data.vertices:
        vertex.co.x*=.78
        vertex.co.y*=.90
        vertex.co.z=.42+(vertex.co.z-.42)*.70
    boolean_part(body,inner,'DIFFERENCE')
    bpy.data.objects.remove(inner,do_unlink=True)
    return body


def transform_new_objects(created, location=(0,0,0), angle=0, scale=1):
    from mathutils import Matrix
    bpy.context.view_layer.update()
    transform=Matrix.Translation(Vector(location)) @ Matrix.Rotation(angle,4,'Z') @ Matrix.Scale(scale,4)
    for obj in set(bpy.data.objects)-created:
        obj.matrix_world=transform @ obj.matrix_world


def cutting_pose(pose,part='all'):
    """A fixed pepper wall and a level cleaver: lift, straight cut, separated chunk."""
    created=set(bpy.data.objects)
    body=hollow_pepper()
    # De-seeded pepper lies cut-side up; trim only the narrow tip before the demo.
    upper=box('open pepper upper half',(0,0,1.91),(4,4,3),PEPPER,0)
    boolean_part(body,upper,'DIFFERENCE');bpy.data.objects.remove(upper,do_unlink=True)
    tip=box('trim narrow pepper tip',(0,-2.55,.5),(4,4,4),PEPPER,0)
    boolean_part(body,tip,'DIFFERENCE');bpy.data.objects.remove(tip,do_unlink=True)
    if pose:
        piece=bpy.data.objects.new('pepper chunk separating from fixed wall',body.data.copy())
        bpy.context.collection.objects.link(piece)
        cutter=box('straight cross cutting plane',(0,-2.10,.5),(4,4,4),PEPPER,0)
        body.data.materials.append(PEPPER);piece.data.materials.append(PEPPER)
        boolean_part(body,cutter,'DIFFERENCE');boolean_part(piece,cutter,'INTERSECT')
        bpy.data.objects.remove(cutter,do_unlink=True)
        if pose==2:piece.location.x=.58;piece.location.y=-.03
    edge_z=.88 if pose!=1 else .24
    blade=rounded_slab('level broad cleaver blade',(0,0,0),(1.15,.66,.055),METAL,.055,.012)
    blade.rotation_euler.x=math.pi/2
    blade.location=(0,-.10,edge_z+.33)
    hole=cylinder('cleaver hanging hole',(-.37,-.10,edge_z+.50),.05,.35,DARK)
    hole.rotation_euler.x=math.pi/2
    cut_hole(blade,hole)
    box('level horizontal cutting edge',(0,-.10,edge_z+.015),(1.09,.065,.027),FAT,.009)
    rounded_slab('horizontal cleaver handle',(.83,-.10,edge_z+.45),(.52,.18,.16),HANDLE,.085,.026)
    for xx in [.72,1.01]:
        sphere('cleaver handle rivet',(xx,-.196,edge_z+.45),(.033,.012,.033),METAL)
    transform_new_objects(created,(-.65,-.05,.04),0,.85)
    if part!='all':
        for obj in set(bpy.data.objects)-created:
            knife=obj.name.startswith(('level broad cleaver','level horizontal cutting',
                                       'horizontal cleaver handle','cleaver handle rivet'))
            if knife != (part=='knife'):bpy.data.objects.remove(obj,do_unlink=True)


def quantity_pepper(half=False):
    created=set(bpy.data.objects)
    if half:
        body=hollow_pepper()
        cutter=box('remove upper longitudinal half',(0,0,1.91),(4,4,3),PEPPER,0)
        body.data.materials.append(PEPPER)
        boolean_part(body,cutter,'DIFFERENCE')
        bpy.data.objects.remove(cutter,do_unlink=True)
        # A pale cut rim distinguishes a half from a scaled full pepper.
        curve('half pepper near cut lip',[(-.08,-.60,.42),(-.27,-.27,.42),
              (-.30,.22,.42),(-.15,.53,.42)],.027,PEPPER)
        curve('half pepper far cut lip',[(.08,-.60,.42),(.27,-.27,.42),
              (.30,.22,.42),(.15,.53,.42)],.027,PEPPER)
    else:whole_pepper(0,0)
    transform_new_objects(created,scale=.51)


def render_fixed_crop(name, x, y, width, height):
    """Crop a fixed camera rectangle; x/y use a top-left texture origin."""
    scene.render.use_border=True;scene.render.use_crop_to_border=True
    # Blender floors its float border coordinates. Stay just inside the exact
    # pixel boundary to avoid an extra row caused by binary round-off.
    scene.render.border_min_x=x/384+1e-6;scene.render.border_max_x=min(1,(x+width)/384+1e-6)
    scene.render.border_min_y=(166-y-height)/166+1e-6;scene.render.border_max_y=min(1,(166-y)/166+1e-6)
    scene.render.filepath=str(OUT/(name+'.png'))
    bpy.ops.render.render(write_still=True)
    actual=struct.unpack('>II',(OUT/(name+'.png')).read_bytes()[16:24])
    assert actual==(width,height),(name,actual)


def pack_png_frames(names, target, width, height):
    """Losslessly pack our own Blender frames; no art or colors are altered."""
    frames=[]
    for name in names:
        data=(OUT/(name+'.png')).read_bytes();offset=8;compressed=b''
        while offset<len(data):
            length=struct.unpack('>I',data[offset:offset+4])[0]
            kind=data[offset+4:offset+8];payload=data[offset+8:offset+8+length]
            if kind==b'IHDR':assert payload[8:10]==bytes([8,6]),'RGBA8 required'
            if kind==b'IDAT':compressed+=payload
            offset+=length+12
        raw=zlib.decompress(compressed);stride=width*4;previous=bytearray(stride);rows=[]
        for y in range(height):
            start=y*(stride+1);kind=raw[start];row=bytearray(raw[start+1:start+1+stride])
            for i in range(stride):
                a=row[i-4] if i>=4 else 0;b=previous[i];c=previous[i-4] if i>=4 else 0
                if kind==1:predict=a
                elif kind==2:predict=b
                elif kind==3:predict=(a+b)//2
                elif kind==4:
                    p=a+b-c;distances=[abs(p-a),abs(p-b),abs(p-c)]
                    predict=[a,b,c][distances.index(min(distances))]
                else:assert kind==0;predict=0
                row[i]=(row[i]+predict)&255
            rows.append(bytes(row));previous=row
        frames.append(rows)
    raw=b''.join(b'\0'+b''.join(frame[y] for frame in frames) for y in range(height))
    def chunk(kind,data):
        return struct.pack('!I',len(data))+kind+data+struct.pack('!I',zlib.crc32(kind+data))
    packed=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',width*len(frames),height,8,6,0,0,0))
            +chunk(b'IDAT',zlib.compress(raw,9))+chunk(b'IEND',b''))
    (OUT/target).write_bytes(packed)


def render(name, cropped=False):
    scene.render.use_border=False
    scene.render.use_crop_to_border=False
    bounds=None
    filename=name+'.png'
    scene.render.filepath=str(OUT/filename)
    if cropped:
        # Locate support from this original Blender render, then ask Blender to
        # render a cropped camera border. No reference/user bitmap is edited.
        bpy.ops.render.render(write_still=True)
        image=bpy.data.images.load(str(OUT/filename),check_existing=False)
        pixels=image.pixels[:]
        support=[i//4 for i in range(3,len(pixels),4) if pixels[i]>.001]
        assert support,name
        x0=max(0,min(i%384 for i in support)-2)
        x1=min(384,max(i%384 for i in support)+3)
        y0=max(0,min(i//384 for i in support)-2)
        y1=min(166,max(i//384 for i in support)+3)
        bpy.data.images.remove(image)
        scene.render.use_border=True
        scene.render.use_crop_to_border=True
        scene.render.border_min_x=x0/384
        scene.render.border_max_x=x1/384
        scene.render.border_min_y=y0/166
        scene.render.border_max_y=y1/166
    bpy.ops.render.render(write_still=True)
    width,height=struct.unpack('>II',(OUT/filename).read_bytes()[16:24])
    if cropped:
        bounds={'x':round(x0*600/384,4),'y':round((166-y0-height)*260/166,4),
                'width':round(width*600/384,4),'height':round(height*260/166,4)}
        return {'file':filename,'width':width,'height':height,'bounds':bounds}
    assert (width,height)==(384,166)


PHASES=['prep','cut_pepper','cut_meat','oil','pepper','meat','season','finish','served']
PHASE_OVERLAYS={'prep':[],'cut_pepper':['cutKnife'],'cut_meat':['knife'],'oil':['pour'],
                'pepper':['spatula','steam'],'meat':['spatula','steam'],
                'season':['pourSoy'],'finish':['plating'],'served':[]}
LABEL_LAYOUT={
    'prep':[('青椒',(80,16,80,24)),('猪肉',(270,20,80,24)),
            ('食用油',(393,122,90,24)),('生抽',(477,122,80,24))],
    'cut_pepper':[('青椒',(80,16,80,24)),('青椒块',(350,166,170,24)),('切后形状',(350,192,170,24))],
    'cut_meat':[('猪肉',(270,18,90,24))],
    'oil':[('食用油',(85,138,112,24))],
    'pepper':[('青椒',(280,18,90,24))],
    'meat':[('猪肉',(280,18,90,24)),('青椒',(70,106,90,24))],
    'season':[('生抽',(70,118,90,24)),('青椒',(245,18,90,24)),('猪肉',(360,18,90,24))],
    'finish':[('青椒',(245,18,90,24)),('猪肉',(360,18,90,24))],
    'served':[],
}
# Art-direction review can render a few stages into an ignored scratch folder.
# With no environment options, this still produces the complete shipped asset set.
selected=[s.strip() for s in os.environ.get('TUTORIAL_PHASES',','.join(PHASES)).split(',') if s.strip()]
assert selected and all(s in PHASES for s in selected),selected
motion_only=os.environ.get('TUTORIAL_MOTION_ONLY')=='1'
if motion_only:
    assert (OUT/'manifest.json').is_file(),'Motion-only mode requires an existing complete asset set'
    selected=['cut_pepper']
else:
    for phase in selected:
        clear();stage(phase);render(phase)
overlays={}
keys=[key for key in ['knife','spatula','pour','pourSoy','steam','plating','cutKnife']
      if any(key in PHASE_OVERLAYS[phase] for phase in selected)]
for key in keys:
    clear();overlay(key);overlays[key]=render(key,cropped=True)
    if key=='cutKnife':
        overlays[key]['motion']={'kind':'cut','downOffsetY':28.7388,'cycleMs':1500}
animations={};props={}
if 'cut_pepper' in selected:
    pose_names=[]
    for pose in range(3):
        clear();cutting_pose(pose,part='food')
        pose_name='cut_pepper-pose'+str(pose);pose_names.append(pose_name)
        render_fixed_crop(pose_name,110,30,100,80)
        if os.environ.get('TUTORIAL_COMPOSITES')=='1':
            cutting_pose(pose,part='knife')
            stage('cut_pepper');render(pose_name+'-composite')
    pack_png_frames(pose_names,'cut_pepper-motion.png',100,80)
    if os.environ.get('TUTORIAL_COMPOSITES')!='1':
        for pose_name in pose_names:(OUT/(pose_name+'.png')).unlink()
    animations['cut_pepper']={'file':'cut_pepper-motion.png','frameWidth':100,'frameHeight':80,
                             'columns':3,'rows':1,'frameCount':3,'fps':3,'frameDurationsMs':[500,350,650],
                             'bounds':{'x':171.875,'y':46.9879,'width':156.25,'height':125.3012}}
if not motion_only and ('prep' in selected or 'cut_pepper' in selected):
    for key,half in [('wholePepper',False),('halfPepper',True)]:
        clear();quantity_pepper(half)
        filename='half-pepper' if half else 'whole-pepper'
        render_fixed_crop(filename,180,62,24,40)
        props[key]={'file':filename+'.png','width':24,'height':40,
                    'displayWidth':32,'displayHeight':53.3333}
if os.environ.get('TUTORIAL_COMPOSITES')=='1':
    for phase in selected:
        clear();stage(phase)
        if phase=='cut_pepper':cutting_pose(0,part='food')
        for key in PHASE_OVERLAYS[phase]:overlay(key)
        render(phase+'-composite')
manifest={'width':600,'height':260,'textureWidth':384,'textureHeight':166,
          'format':'RGBA PNG, only G and alpha channels contain nonzero values',
          'frames':{phase:phase+'.png' for phase in selected},'overlays':overlays,
          'phaseOverlays':{phase:PHASE_OVERLAYS[phase] for phase in selected},
          'animations':animations,'phaseAnimations':{'cut_pepper':['cut_pepper']} if 'cut_pepper' in selected else {},
          'props':props,'quantityQueue':{phase:{'x':80,'y':52,'width':80,'height':180}
                                         for phase in ['prep','cut_pepper'] if phase in selected},
          'labels':{phase:[{'text':text,'bounds':dict(zip(['x','y','width','height'],rect)),'fontSize':22}
                           for text,rect in LABEL_LAYOUT[phase]] for phase in selected},
          'source':'cooking/art/build_tutorial.py',
          'description':'Original green miniature close-ups. Animations are illustrative; the meal state and explicit confirmation govern progress.'}
if motion_only:
    previous=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    previous['overlays'].update(overlays)
    previous['animations'].update(animations)
    previous['phaseOverlays']['cut_pepper']=['cutKnife']
    manifest=previous
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print('TUTORIAL_RENDER_COMPLETE',json.dumps({'frames':len(selected),'overlays':len(overlays),'output':str(OUT)}))
