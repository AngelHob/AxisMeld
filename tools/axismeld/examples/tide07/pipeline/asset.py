"""Tide 07 model library. Rebuild in a project copy."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
s=fresh()
s.name='TIDE 07  |  Vehicle assembly'
allparts=col('TIDE07')
body=col('01 • Hull & livery',allparts)
glass=col('02 • Optics',allparts)
jets=col('03 • Thrusters',allparts)
tools=col('04 • Sample arm',allparts)
trim=col('05 • Rails & fittings',allparts)
controls=col('06 • Rig',allparts)
Z=(0,0,1);Y=(0,1,0);X=(1,0,0)
yellow=material('01 / Mango enamel','FFAA0F',.19,.275,0,.42)
amber=material('02 / Rescue orange','F05213',.19,.27,0,.35)
cream=material('03 / Warm ceramic','F9EED2',.14,.24,0,.45)
dark=material('04 / Midnight navy','0F2335',.46,.28)
rubber=material('05 / Rubber','06121C',.04,.53)
steel=material('06 / Anodized steel','8599A5',.79,.22)
alu=material('07 / Dull aluminum','435762',.62,.34)
lens=material('08 / Sapphire enamel','064765',.58,.165,.12,.63)
window=material('09 / Acrylic viewport','042944',.48,.135,0,.73)
lamp=material('10 / Warm running lights','FFF2C2',.08,.19,4.0)
aqua=material('11 / Aqua status','4AFFF0',.15,.20,3.2)
red=material('12 / Port beacon','FF3712',.17,.24,2.5)
decal=material('13 / Ship ID • UV','FFAA0F',.16,.31,0,.27)
node=decal.node_tree.nodes.new('ShaderNodeTexImage')
image=D.images.load(str(P/'textures/HullMark.png'))
node.image=image
node.location=(-510,270)
decal.node_tree.links.new(node.outputs['Color'],decal.node_tree.nodes['Principled BSDF'].inputs['Base Color'])
# Fresnel enamel with the edges of the dome filmed in blue.
tree=window.node_tree
lw=tree.nodes.new('ShaderNodeLayerWeight');lw.location=(-760,240)
ramp=tree.nodes.new('ShaderNodeValToRGB');ramp.location=(-500,240)
ramp.color_ramp.elements[0].color=rgb('05213E')
ramp.color_ramp.elements[1].color=rgb('1394AB')
tree.links.new(lw.outputs['Facing'],ramp.inputs['Fac'])
tree.links.new(ramp.outputs[0],tree.nodes['Principled BSDF'].inputs['Base Color'])
# Main pressure vessel, service band, front eye and fasteners.
main=spin(body,'Hull_Pressure',(0,0,0),[(-1.86,.31),(-1.78,.48),(-1.51,.75),(-1.13,.94),(-.68,1.015),(.54,1.015),(.90,.978),(1.21,.89),(1.32,.78)],yellow,n=88)
for x,r,w,m in [(-1.68,.603,.18,dark),(-1.53,.766,.06,amber),(-1.21,.945,.125,cream),(-1.107,.96,.044,rubber),(.806,1.006,.05,rubber),(.869,1.003,.06,steel),(.978,.985,.157,cream),(1.104,.954,.086,amber)]:
    cyl(body,'Pressure hoop',(x,0,0),r,w,m,n=80)
cyl(glass,'Face seal',(1.221,0,0),.928,.22,dark,n=84)
ring(glass,'Oculus rim',(1.343,0,0),.825,.092,cream,n=96,k=16)
ring(glass,'Oculus gasket',(1.371,0,0),.745,.053,rubber,n=80)
ring(glass,'Oculus lightguide',(1.412,0,0),.706,.016,aqua,n=80)
ell(glass,'Observation dome',(1.361,0,0),(.522,.714,.714),window,n=92,k=48)
for j in range(14):
    ang=(j+.5)*tau/14
    p=(1.428,.835*cos(ang),.835*sin(ang))
    cyl(glass,'Captive fastener',p,.031,.027,alu,n=8)
# Side ID is a real UV-mapped enamel decal following the hull, with a manual rectangular island.
for side in (-1,1):
    vv=[];ff=[];uv=[]
    for j in range(13):
        angle=.068+j*.418/12
        for u in range(2):
            vv.append((-.056+(u-.5)*1.375*(-side),side*1.022*cos(angle),1.022*sin(angle)))
        if j:
            a=(j-1)*2
            ff.append((a,a+1,a+3,a+2))
            uv.extend(((0,(j-1)/12),(1,(j-1)/12),(1,j/12),(0,j/12)))
    o=mesh(body,'Decal_Port' if side<0 else 'Decal_Starboard',vv,ff,decal,uvs=uv)
    sol=o.modifiers.new('Enamel backing','SOLIDIFY');sol.thickness=.006
    for j in range(3):
        block(trim,'Vent',( -.913+.076*j,side*.957,.176),(.036,.041,.237),dark,.012,(0,.13,0))
    block(body,'Lower fairing',(.025,side*.776,-.527),(1.48,.39,.37),amber,.15)
    block(body,'Side recess',(.045,side*.963,-.506),(1.155,.05,.163),rubber,.021)
    for j in range(7):
        block(body,'Intake grille',(-.393+.145*j,side*.992,-.507),(.071,.025,.125),alu,.011,(0,.27,0))
# Hatch and handrails.
cyl(trim,'Tower seal',(-.13,0,.983),.547,.16,dark,Z,n=56)
cyl(trim,'Hatch',(-.13,0,1.092),.49,.158,cream,Z,n=56)
cyl(trim,'Hatch insert',(-.13,0,1.182),.373,.054,amber,Z)
ring(trim,'Hatch wheel',(-.13,0,1.28),.242,.033,steel,Z)
for i in range(4):
    beam(trim,'Wheel spoke',(-.13,0,1.248),(-.13+.242*cos(i*pi/2),.242*sin(i*pi/2),1.276),.018,steel)
cyl(trim,'Wheel boss',(-.13,0,1.239),.072,.104,dark,Z)
for side in (-1,1):
    for a in (-.75,.58):
        beam(trim,'Rail bracket',(a,.51*side,.758),(a,.712*side,1.005),.041,dark)
    tube(trim,'Handhold',[(-.78,.577*side,.82),(-.78,.681*side,.973),(-.725,.716*side,1.027),(.53,.716*side,1.027),(.594,.681*side,.973),(.594,.577*side,.82)],.038,cream)
    # Landing cradle and spots.
    for j in (-.85,.712):
        beam(trim,'Skid mount',(j,.452*side,-.703),(j,.717*side,-1.152),.092,alu)
        cyl(trim,'Skid foot',(j,.717*side,-1.148),.124,.106,dark,Z)
    tube(trim,'Skid',[(-1.274,.717*side,-1.012),(-1.15,.717*side,-1.175),(-1.001,.717*side,-1.21),(.965,.717*side,-1.21),(1.11,.717*side,-1.16),(1.255,.717*side,-1.008)],.089,cream,16)
    for j in (-.85,.712):
        cyl(trim,'Anti-slip pad',(j,.717*side,-1.222),.101,.438,rubber)
    p=(1.084,side*.758,-.5)
    cyl(glass,'Lamp pod',p,.206,.502,dark)
    cyl(glass,'Lamp bezel',(1.343,p[1],p[2]),.178,.076,steel)
    cyl(glass,'Sealed lamp',(1.391,p[1],p[2]),.138,.036,lamp)
    ring(glass,'Halo',(1.408,p[1],p[2]),.148,.012,yellow)
    cyl(glass,'Tracking mount',(.835,.664*side,.69),.123,.212,alu)
    cyl(glass,'Navigation light',(.957,.664*side,.69),.093,.055,red if side<0 else aqua)
for z,r,w,m in [(.858,.135,.188,steel),(1.041,.075,.256,dark),(1.341,.035,.475,cream),(1.589,.061,.091,dark),(1.68,.069,.124,red)]:
    cyl(trim,'Retractable beacon',(-.988,.01,z),r,w,m,Z)
# Variable pitch thrusters, two ducted pods and rear impeller.
joint={}
def attach(key,o):
    joint.setdefault(key,[]).append(o)
    return o
for side in (-1,1):
    y=side*1.16
    beam(jets,'Nacelle yoke',(-1,.62*side,-.147),(-1.145,y,-.13),.138,alu)
    tube(jets,'Power umbilical',[(-.446,.89*side,-.212),(-.51,1.128*side,-.184),(-.627,y,-.091),(-.766,y,-.09)],.045,rubber)
    cyl(jets,'Nacelle core',(-1.32,y,-.125),.301,1.177,dark)
    cyl(jets,'Nacelle shell',(-1.255,y,-.125),.342,.844,cream)
    cyl(jets,'Nacelle band',(-1.44,y,-.125),.351,.218,amber)
    cyl(jets,'Nacelle grille',(-.787,y,-.125),.264,.128,rubber)
    ring(jets,'Intake rim',(-.732,y,-.125),.243,.038,yellow)
    for dz in range(-2,3):
        block(jets,'Grille',(-.718,y,-.125+dz*.072),(.02,.367-.025*abs(dz),.027),steel,.007)
    cyl(jets,'Stator',(-1.821,y,-.125),.372,.22,dark)
    ring(jets,'Duct light',(-1.948,y,-.125),.333,.026,aqua)
    ring(jets,'Duct guard',(-2.083,y,-.125),.343,.032,yellow)
    for j in range(3):
        a=j*tau/3
        beam(jets,'Standoff',(-1.827,y+.344*cos(a),-.125+.344*sin(a)),(-2.08,y+.344*cos(a),-.125+.344*sin(a)),.023,alu)
    key='Rotor.L' if side<0 else 'Rotor.R'
    for j in range(5):
        a=j*tau/5
        attach(key,block(jets,'Blade',(-1.993,y+.178*cos(a),-.125+.178*sin(a)),(.074,.227,.046),steel,.016,(a,.20,.04)))
    attach(key,cyl(jets,'Hub',(-2.024,y,-.125),.102,.23,amber))
cyl(jets,'Aft bell',(-1.88,0,0),.451,.299,rubber)
ring(jets,'Aft guard',(-2.02,0,0),.427,.038,amber)
for side in (1,-1):
    block(jets,'Hydroplane',(-1.74,side*.61,.1),(.55,.725,.102),yellow,.048,(0,-.076,-side*.22))
block(jets,'Fin',(-1.657,0,.672),(.54,.131,.745),amber,.057,(0,-.29,0))
block(jets,'Fin stripe',(-1.746,0,.914),(.515,.143,.085),cream,.034,(0,-.29,0))

# Two-link sampler, mechanical claw, articulated hydraulic line.
p0=(.72,-.21,-.803); p1=(1.44,-.21,-1.19); p2=(2.06,-.21,-.843)
pivots={'Shoulder':p0,'Elbow':p1,'Finger.A':p2,'Finger.B':p2,'Rotor.L':(-2,-1.16,-.125),'Rotor.R':(-2,1.16,-.125)}
for k,a,b in [('Shoulder',p0,p1),('Elbow',p1,p2)]:
    attach(k,beam(tools,'Sample arm',a,b,.118,yellow))
    attach(k,beam(tools,'Piston rail',Vector(a)+Vector((0,-.122,.052)),Vector(b)+Vector((0,-.122,.052)),.033,steel))
    attach(k,cyl(tools,'Pivot',a,.175,.361,dark,Y))
    attach(k,cyl(tools,'Lock',Vector(a)+Vector((0,-.196,0)),.108,.045,amber,Y,n=16))
    attach(k,cyl(tools,'Hex',Vector(a)+Vector((0,-.229,0)),.06,.053,steel,Y,n=6))
attach('Elbow',cyl(tools,'Grip axis',p2,.128,.288,alu,Y))
for k,sign in [('Finger.A',1),('Finger.B',-1)]:
    y=p2[1]-.066*sign
    tip=[(p2[0],y,p2[2]),(2.206,y,p2[2]+sign*.173),(2.392,y,p2[2]+sign*.16),(2.506,y,p2[2]+sign*.079)]
    attach(k,tube(tools,'Sampler jaw',tip,.047,cream))
    attach(k,beam(tools,'Contact pad',tip[2],tip[3],.057,rubber))
cable_points=[(.72,-.21,-.83),(.82,-.21,-1.024),(1.008,-.21,-1.226),(1.19,-.21,-1.33),(1.35,-.21,-1.405),(1.49,-.21,-1.429),(1.62,-.21,-1.38),(1.72,-.21,-1.274),(1.865,-.21,-1.13),(1.971,-.21,-1.006),(2.032,-.21,-.886)]
hose=tube(tools,'Flexible hose',cable_points,.035,rubber)
arm=D.armatures.new('Tide | Armature')
rig=obj(controls,'RIG_Sub',arm)
rig.show_in_front=True
arm.display_type='STICK'
C.view_layer.objects.active=rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for k,p in {'Master':(0,0,0),**pivots}.items():
    b=arm.edit_bones.new(k);b.head=p
    b.tail=Vector(p)+Vector((.29,0,0) if k.startswith('Rotor') else (0,0,.3))
    if not k.startswith('Rotor'):b.align_roll(Vector((0,1,0)))
    if k!='Master':
        b.parent=arm.edit_bones[{'Finger.A':'Elbow','Finger.B':'Elbow','Elbow':'Shoulder'}.get(k,'Master')]
bpy.ops.object.mode_set(mode='OBJECT')
C.view_layer.update()
for k,items in joint.items():
    for o in items:
        mat=o.matrix_world.copy()
        o.parent=rig;o.parent_type='BONE';o.parent_bone=k
        o.matrix_world=mat
for o in list(allparts.all_objects):
    if o.type=='MESH' and not o.parent:o.parent=rig
for k in ('Shoulder','Elbow'):
    group=hose.vertex_groups.new(name=k)
    for i in range(len(cable_points)):
        wt=max(0,min(1,(i-3)/4))
        group.add(list(range(i*12,(i+1)*12)),wt if k=='Elbow' else 1-wt,'REPLACE')
mod=hose.modifiers.new('Flexible line • skin','ARMATURE')
mod.object=rig
mod.use_deform_preserve_volume=False
for k in pivots:
    b=rig.pose.bones[k]
    b.rotation_mode='XYZ'
    if k in ('Shoulder','Elbow'):
        c=b.constraints.new('LIMIT_ROTATION')
        c.owner_space='LOCAL';c.use_limit_z=True;c.min_z=-.92;c.max_z=.92
        c.name='Mechanical stops'
    if k.startswith('Rotor'):
        for f in (1,145):
            b.rotation_euler[1]=(f-1)*tau/18*(1 if k.endswith('L') else -1)
            b.keyframe_insert('rotation_euler',index=1,frame=f,group=k)
    else:
        for i,f in enumerate((1,30,55,77,96,105,120,144)):
            values={'Shoulder':[-9,-12,-3,13,21,21,2,-9],'Elbow':[12,18,14,21,27,27,16,12],
                    'Finger.A':[0,0,-7,-18,-21,15,12,0],'Finger.B':[0,0,7,18,21,-15,-12,0]}
            b.rotation_euler.z=radians(values[k][i])
            b.keyframe_insert('rotation_euler',index=2,frame=f,group=k)
act=rig.animation_data.action;act.name='Tide 07 | Sampling cycle'
for layer in act.layers:
    for strip in layer.strips:
        for bag in strip.channelbags:
            for fc in bag.fcurves:
                if 'Rotor' in fc.data_path:
                    for k in fc.keyframe_points:k.interpolation='LINEAR'
for f,label in [(1,'Idle'),(55,'Extend'),(96,'Inspect'),(105,'Close'),(144,'Home')]:
    s.timeline_markers.new(label,frame=f)
rig['Project']='Tide 07'
rig['Description']='Local +X forward. Animate the collection instance for the shot.'
s.frame_set(1)
C.view_layer.update()
rig.select_set(False)
main.select_set(True)
C.view_layer.objects.active=main
for a in C.screen.areas if C.screen else []:
    if a.type=='VIEW_3D':
        v=a.spaces.active.region_3d
        v.view_rotation=Vector((-5,10,-3)).to_track_quat('-Z','Y')
        v.view_distance=7
save(P/'assets/Tide07.blend')
print('LIBRARY',len(allparts.all_objects),len(D.meshes),len(D.materials),len(arm.bones),image.filepath)
