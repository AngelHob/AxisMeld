"""Linked animation, set dressing, Geometry Nodes plume, underwater lighting and finishing."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
import bmesh
s=fresh()
s.name='TIDE07  •  Pelagic Station'
s.render.engine='CYCLES'
s.cycles.device='CPU'
s.cycles.samples=16
s.cycles.max_bounces=4
s.cycles.diffuse_bounces=2
s.cycles.glossy_bounces=2
s.cycles.use_denoising=True
s.cycles.use_adaptive_sampling=True
s.cycles.adaptive_threshold=.07
s.cycles.sample_clamp_indirect=4
s.render.image_settings.file_format='PNG'
s.render.image_settings.color_mode='RGB'
s.render.image_settings.compression=15
s.render.filepath='//../render/Tide_'
s.view_settings.view_transform='AgX'
s.view_settings.look='AgX - Medium High Contrast'
s.render.fps=24
s.world=D.worlds.new('Cold blue ambient')
s.world.color=(.027,.126,.196)
s.world.use_nodes=True
sh=s.world.node_tree.nodes['Background']
sh.inputs[0].default_value=(.12,.34,.48,1)
sh.inputs[1].default_value=.36
stage=col('01  |  Vehicle • linked rig')
reef=col('02  |  Volcanic ridge')
life=col('03  |  Corals')
plume=col('04  |  Plankton & bubbles')
light=col('05  |  Light')
camera=col('06  |  Cameras')
bg=col('07  |  Water column')
with D.libraries.load(str(P/'assets/Tide07.blend'),link=True) as (src, dst):
    assert 'TIDE07' in src.collections
    dst.collections=['TIDE07']
sub=obj(stage,'Tide07 • flight',None)
sub.instance_type='COLLECTION'
sub.instance_collection=dst.collections[0]
sub.empty_display_type='PLAIN_AXES'
sub.empty_display_size=.25
for f,p,ang in [(1,(-1.02,.09,.38),(-5,2,-16)),(37,(-.57,.08,.23),(-2,5,-12)),
                (65,(-.2,0,.09),(2,1,-10)),(94,(.055,-.04,-.045),(2,3,-8)),
                (113,(.16,-.07,.07),(0,-4,-14)),(144,(.665,-.21,.34),(-5,-7,-20))]:
    sub.location=p
    sub.rotation_euler=[radians(v) for v in ang]
    sub.keyframe_insert('location',frame=f)
    sub.keyframe_insert('rotation_euler',frame=f)
def cam(name,frames,focus,aperture):
    rig=obj(camera,name,D.cameras.new(name))
    rig.data.dof.use_dof=True
    rig.data.dof.aperture_fstop=aperture
    rig.data.sensor_width=36
    for f,loc,target,lens in frames:
        rig.location=loc
        rig.rotation_euler=(Vector(target)-rig.location).to_track_quat('-Z','Y').to_euler()
        rig.data.lens=lens
        rig.data.dof.focus_distance=(Vector(focus)-rig.location).length-.28
        rig.keyframe_insert('location',frame=f)
        rig.keyframe_insert('rotation_euler',frame=f)
        rig.data.keyframe_insert('lens',frame=f)
        rig.data.dof.keyframe_insert('focus_distance',frame=f)
    return rig
c1=cam('A • Descent',[(1,(1.94,-12.95,3.35),(.21,0,-.04),44),(42,(3.88,-10.98,2.15),(-.2,0,.06),53)],(-.6,0,.18),1.5)
c2=cam('B • Sampling',[(43,(3.16,-5.22,.486),(1.07,-.25,-.66),58),
    (64,(3.21,-5.09,-.117),(1.39,-.34,-1.104),60),
    (90,(3.46,-4.87,-.54),(1.62,-.39,-1.746),61),
    (102,(3.67,-4.84,-.63),(1.71,-.42,-1.755),62)],(2.09,-.43,-1.478),1.72)
c3=cam('C • Ascent',[(103,(7.18,-10.57,1.15),(.489,-.04,-.35),48),(144,(5.14,-10.71,2.07),(.84,-.2,.21),52)],(.5,-.22,.02),1.7)
for f,c in [(1,c1),(43,c2),(103,c3)]:
    s.timeline_markers.new(c.name,frame=f).camera=c
s.camera=c1

def surface_emission(name,color,strength):
    m=material(name,color)
    t=m.node_tree
    em=t.nodes.new('ShaderNodeEmission')
    em.inputs[0].default_value=rgb(color)
    em.inputs[1].default_value=strength
    t.links.new(em.outputs[0],t.nodes['Material Output'].inputs[0])
    return m
def water():
    m=surface_emission('Water • scattered rays','3CA9BC',1.0)
    t=m.node_tree
    em=next(n for n in t.nodes if n.type=='EMISSION')
    def new(ty,*items):
        n=t.nodes.new(ty)
        for i,sock in items:
            if isinstance(sock,bpy.types.NodeSocket):
                t.links.new(sock,n.inputs[i])
            else:n.inputs[i].default_value=sock
        return n
    def op(kind,x,y):
        n=new('ShaderNodeMath',(0,x),(1,y))
        n.operation=kind
        return n.outputs[0]
    tex=new('ShaderNodeTexCoord')
    split=new('ShaderNodeSeparateXYZ',(0,tex.outputs['Generated']))
    x=split.outputs[0]
    z=split.outputs[2]
    # Light entering from overhead, fine refracted curtains in the distance.
    c=op('SUBTRACT',x,op('MULTIPLY',z,.325))
    v=new('ShaderNodeCombineXYZ',(0,op('MULTIPLY',c,16)),(1,op('MULTIPLY',z,.68)))
    noise=new('ShaderNodeTexNoise',(0,v.outputs[0]))
    noise.inputs['Scale'].default_value=4.25
    noise.inputs['Detail'].default_value=2.2
    f=op('ADD',op('MULTIPLY',op('SUBTRACT',z,.14),1.65),op('MULTIPLY',noise.outputs[0],.273))
    grad=new('ShaderNodeValToRGB',(0,f))
    r=grad.color_ramp
    r.elements[0].color=rgb('041022')
    r.elements[1].color=rgb('59D6E7')
    for a,color in [(.28,'062339'),(.52,'07516A'),(.78,'1493A6')]:
        r.elements.new(a).color=rgb(color)
    t.links.new(grad.outputs[0],em.inputs[0])
    for i,n in enumerate([tex,split,v,noise,grad,em,t.nodes['Material Output']]):
        n.location=(-1340+i*265,120)
    card=mesh(bg,'Water • backdrop',[(-60,17,-18),(34,17,-18),(34,17,16),(-60,17,16)],[(0,1,2,3)],m,smooth=False)
    card.visible_shadow=False
    card.visible_diffuse=False
    card.visible_glossy=False
water()
rng=random.Random(407)
rand=rng.uniform
sand=material('Cold blue silt','29495A',.03,.69)
stone=[material('Basalt '+str(i),v,.07,.67) for i,v in enumerate(['122D40','17364B','245463','1E4456','1E3E50'])]
blue=material('Blue sponges','007F97',.04,.45,.065)
coral=material('Crimson coral','F35238',.08,.49,.095)
ochre=material('Sun cup coral','FFA53A',.06,.45,.13)
kelp=material('Sea fans','138374',.03,.55)
mint=material('Bioluminescent tips','3EF9EA',.04,.29,1.8)
def floor(x,y):
    return -2.56+.138*sin(x*2.1+y*.15)+.06*sin(4.8*y+x*.97)+.17*sin(x*.94-y*.43)
verts=[((i-42)*.36,(j-18)*.36,floor((i-42)*.36,(j-18)*.36)) for j in range(64) for i in range(71)]
faces=[(j*71+i,j*71+i+1,j*71+i+72,j*71+i+71) for j in range(63) for i in range(70)]
mesh(reef,'Ripples',verts,faces,sand)
# Polished volcanic rock shapes, large facets interleaved with denser gravel.
def rock(loc,size,mat,level=2):
    bm=bmesh.new()
    bmesh.ops.create_icosphere(bm,subdivisions=level,radius=1)
    for pt in bm.verts:
        pt.co*=rand(.83,1.14)
        pt.co.z=min(pt.co.z,.73)
    d=D.meshes.new('Basalt')
    bm.to_mesh(d);bm.free()
    o=obj(reef,'Volcanic glass',d,loc)
    d.materials.append(mat)
    o.scale=size
    o.rotation_euler=(rand(-.175,.175),rand(-.27,.27),rand(-pi,pi))
    return o
for i in range(185):
    x,y=rand(-11,7),rand(-3.5,9)
    a=rand(.031,.253)
    rock((x,y,floor(x,y)),(a,a*rand(.7,1.7),a*rand(.41,1.04)),rng.choice(stone),1 if i%3 else 2)
for i in range(31):
    x,y=rand(-17,9),rand(5,13)
    w=rand(.6,2.18)
    height=rand(.6,3.85)
    rock((x,y,-2.68),(w,w*rand(.55,1.44),height),rng.choice(stone))
def outcrop(x,y,z,w,num):
    for i in range(num):
        factor=1 if i==0 else rand(.27,.86)
        xx=x if i==0 else x+rand(-.91,.91)*w
        yy=y if i==0 else y+rand(-.91,.91)*w
        rock((xx,yy,z-.65*w-(1-factor)*w*.2),(w*factor,w*.9*factor,w*.97*factor),rng.choice(stone))
for x,y,z,w in [(-4.68,-.16,-.56,2.2),(3.5,-.48,-1.96,.85),(2.922,-.31,-2.147,.58),
        (-3,-3,-1.54,1.23),(1.42,-3.52,-2.043,.95),(3.937,1.68,-1.34,1.67),(-1,4,-1.89,2)]:
    outcrop(x,y,z,w,7)
# Branches use a single mesh per colony to keep editing responsive.
def colony(x,y,z,h,mat):
    V=[];F=[]
    def branch(p,dir,length,width,depth):
        direction=dir.normalized()
        u=direction.orthogonal().normalized()
        v=direction.cross(u).normalized()
        b=p+length*direction
        a=len(V)
        for q,rad in [(p,width),(b,width*.54 if depth else width*.19)]:
            for j in range(6):
                V.append(q+rad*(u*cos(j*tau/6)+v*sin(j*tau/6)))
        for j in range(6):F.append((a+j,a+(j+1)%6,a+6+(j+1)%6,a+6+j))
        F.append(tuple(a+6+j for j in range(6)))
        F.append(tuple(a+j for j in reversed(range(6))))
        if depth:
            for side in [-1,1]:
                branch(b,direction+Vector((side*rand(.29,.92),rand(-.45,.45),rand(.02,.54))),length*rand(.57,.86),width*.669,depth-1)
    for i in range(4):
        branch(Vector((0,0,0)),Vector((rand(-.89,.89),rand(-.58,.58),1)),h*rand(.251,.445),h*.049,3)
    return mesh(life,'Sea fan',V,F,mat,(x,y,z))
for x,y,z,h in [(-3.993,-.75,-1.28,1.36),(-3.73,-.955,-1.345,.845),(-3.31,-2.421,-1.79,1.08),
                (-2.82,-2.701,-1.87,.68),(3.63,-.84,-2.16,1.506),(3.16,-.91,-2.03,.699),(4.04,1.47,-1.76,1.438),
                (2.853,-.45,-2.235,.768),(1.48,-3.53,-2.2,.723),(-.645,3.14,-1.99,.814)]:
    colony(x,y,z,h,rng.choice((coral,ochre,blue,kelp,coral)))
for x,y,z in [(2.822,-.555,-2.155),(-3.75,-.922,-1.45),(3.316,-.81,-2.013),(-2.863,-2.667,-1.918)]:
    for j in range(8):
        pt=Vector((x+rand(-.27,.27),y+rand(-.15,.15),z))
        end=pt+Vector((rand(-.09,.09),rand(-.084,.084),rand(.23,.514)))
        beam(life,'Glow stalk',pt,end,.019,blue,8)
        ell(life,'Photophore',end,(.045,.047,.067),mint,n=12,k=8)

# A living sample. Its light organ is lifted with the jaw at contact.
pearl=material('Lucent spore','FF612B',.17,.269,2.7)
seed=ell(life,'Specimen • lantern',(2.122,-.528,-2.028),(.078,.078,.078),pearl,n=30,k=16)
anchor=Vector((2.206,-.595,-2.002))
for f in range(96,145):
    s.frame_set(f)
    rig=D.objects['RIG_Sub']
    loc=Vector()
    for k,side in [('Finger.A',1),('Finger.B',-1)]:
        joint=rig.pose.bones[k]
        loc+=sub.matrix_world @ rig.matrix_world @ joint.matrix @ joint.bone.matrix_local.inverted() @ Vector((2.455,-.21-side*.066,-.843+side*.117))
    seed.location=anchor.lerp(loc*.5,min(1,(f-96)/5))
    seed.keyframe_insert('location',frame=f)
# Bubble plume. Time node moves the points in Z and wraps each stream without teleporting the whole emitter.
bubble=material('Bubbles • glints','54D7ED',.24,.132,.17,.67)
nt=bubble.node_tree
bs=nt.nodes['Principled BSDF']
mix=nt.nodes.new('ShaderNodeMixShader')
tr=nt.nodes.new('ShaderNodeBsdfTransparent')
fres=nt.nodes.new('ShaderNodeFresnel')
fres.inputs['IOR'].default_value=1.28
tr.location=(-120,410);fres.location=(-190,630);mix.location=(320,320)
nt.nodes['Material Output'].location=(570,300)
nt.links.new(fres.outputs[0],mix.inputs[0]);nt.links.new(tr.outputs[0],mix.inputs[1]);nt.links.new(bs.outputs[0],mix.inputs[2])
nt.links.new(mix.outputs[0],nt.nodes['Material Output'].inputs[0])
def field(name,points,mat,rmin,rmax,rise):
    o=mesh(plume,name,points,[],None,smooth=False)
    group=D.node_groups.new(name+' | Simulation','GeometryNodeTree')
    group.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
    group.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
    def nd(kind,x,y):
        n=group.nodes.new(kind);n.location=(x,y);return n
    def link(a,ix,b,iy):
        group.links.new(a.outputs[ix],b.inputs[iy])
    inp=nd('NodeGroupInput',-600,440)
    out=nd('NodeGroupOutput',840,390)
    time=nd('GeometryNodeInputSceneTime',-1610,40)
    pos=nd('GeometryNodeInputPosition',-1610,-97)
    split=nd('ShaderNodeSeparateXYZ',-1400,-97);link(pos,0,split,0)
    mul=nd('ShaderNodeMath',-1170,80);mul.operation='MULTIPLY_ADD';mul.inputs[1].default_value=rise
    link(time,'Seconds',mul,0);link(split,'Z',mul,2)
    wrap=nd('ShaderNodeMath',-980,61);wrap.operation='FLOORED_MODULO';wrap.inputs[1].default_value=7.8
    link(mul,0,wrap,0)
    z=nd('ShaderNodeMath',-780,-270);z.operation='SUBTRACT';z.inputs[1].default_value=2.15
    link(wrap,0,z,0)
    sine=nd('ShaderNodeMath',-788,85);sine.operation='SINE';link(wrap,0,sine,0)
    dx=nd('ShaderNodeMath',-578,60);dx.operation='MULTIPLY_ADD';dx.inputs[1].default_value=.185
    link(sine,0,dx,0);link(split,0,dx,2)
    vec=nd('ShaderNodeCombineXYZ',-348,80);link(dx,0,vec,0);link(split,1,vec,1);link(z,0,vec,2)
    move=nd('GeometryNodeSetPosition',-80,392);link(inp,0,move,'Geometry');link(vec,0,move,'Position')
    ico=nd('GeometryNodeMeshIcoSphere',-160,-167)
    ico.inputs['Subdivisions'].default_value=2 if rmax>.04 else 1
    shader=nd('GeometryNodeSetMaterial',60,-168)
    shader.inputs['Material'].default_value=mat
    link(ico,0,shader,'Geometry')
    random=nd('FunctionNodeRandomValue',303,-290);random.data_type='FLOAT'
    low,high=[s for s in random.inputs if s.enabled and s.name in ('Min','Max')]
    low.default_value=rmin;high.default_value=rmax
    inst=nd('GeometryNodeInstanceOnPoints',525,350);link(move,0,inst,'Points');link(shader,0,inst,'Instance')
    group.links.new(next(s for s in random.outputs if s.enabled),inst.inputs['Scale'])
    link(inst,0,out,0)
    o.modifiers.new('Rising current','NODES').node_group=group
    return o
field('Underwater snow',[(rand(-9,6),rand(-1.55,9),rand(0,7.8)) for i in range(785)],
      surface_emission('Plankton','69EBDD',.87),.003,.017,.117)
air=[]
for x,y,n in [(-2.817,.826,57),(-3.51,-.73,28),(2.02,1.77,32),(3.72,.12,25),(.83,2.25,22)]:
    for i in range(n):
        air.append((x+rng.gauss(0,.219),y+rng.gauss(0,.179),rand(0,7.8)))
field('Bubble columns',air,bubble,.022,.087,.785)
def area(name,where,target,power,color,w,h):
    data=D.lights.new(name,'AREA');data.energy=power
    data.shape='RECTANGLE';data.size=w;data.size_y=h
    data.color=rgb(color)[:3]
    ob=obj(light,name,data,where)
    ob.rotation_euler=(Vector(target)-ob.location).to_track_quat('-Z','Y').to_euler()
    return ob
area('A • broad key',(1,-4,6.3),(0,0,0),973,'FFF0CE',5.5,3.6)
area('B • water caustic',(-.75,2.1,4.87),(.28,-.52,-.41),1510,'65DAFF',5.87,1.317)
area('C • bow strip',(4.715,.416,2.455),(.5,.21,.22),473,'D5FFFF',.61,4.93)
area('D • trim',(-4.614,-1.02,2.06),(-.23,0,.407),438,'70CBFF',.75,3.77)
area('E • bounce',(3,-4.54,.04),(.33,0,-.776),183,'74D9FA',4.81,3.27)
area('F • thermal vent',(2.7,-2.04,-.35),(2.36,-.65,-1.68),52,'FF925D',.47,.41)
# Output-referred glow from the lamps and bioluminescent life.
nt=D.node_groups.new('Finish • cool water','CompositorNodeTree')
s.compositing_node_group=nt
nt.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor')
ril=nt.nodes.new('CompositorNodeRLayers');ril.location=(-404,160)
gl=nt.nodes.new('CompositorNodeGlare');gl.location=(-130,160);gl.inputs['Type'].default_value='Fog Glow'
if gl.inputs.get('Strength'):gl.inputs['Strength'].default_value=.23
if gl.inputs.get('Threshold'):gl.inputs['Threshold'].default_value=1.55
if gl.inputs.get('Size'):gl.inputs['Size'].default_value=.51
out=nt.nodes.new('NodeGroupOutput');out.location=(199,160)
nt.links.new(ril.outputs['Image'],gl.inputs['Image'])
nt.links.new(gl.outputs['Image'],out.inputs[0])
s.frame_set(122)
s.camera=c3
C.view_layer.update()
for a in C.screen.areas if C.screen else []:
    if a.type=='VIEW_3D':
        sp=a.spaces.active;sp.region_3d.view_perspective='CAMERA'
        sp.overlay.show_overlays=False
        sp.shading.color_type='MATERIAL'
        sp.shading.light='STUDIO'
sub.select_set(True);C.view_layer.objects.active=sub
save(P/'shots/Tide07.blend')
print('SHOT',len(s.objects),len(D.libraries),len(D.node_groups),[l.filepath for l in D.libraries])
