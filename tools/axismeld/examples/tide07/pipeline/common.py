import bpy, sys, json, math, random, os
from math import pi, sin, cos, tau, radians
from mathutils import Euler, Vector, Matrix
from pathlib import Path
P = Path(__file__).resolve().parents[1]
C = bpy.context
D = bpy.data
args = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []

def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    C.preferences.filepaths.save_version=0
    s=C.scene
    s.render.fps=24
    s.frame_start,s.frame_end=1,144
    s.unit_settings.system='METRIC'
    s.unit_settings.scale_length=1
    s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage=1280,720,100
    return s

def col(name,parent=None):
    c=D.collections.new(name)
    (parent or C.scene.collection).children.link(c)
    return c

def lin(x):
    return x/12.92 if x<.04045 else ((x+.055)/1.055)**2.4

def rgb(v):
    if isinstance(v,str):
        return (*[lin(int(v[i:i+2],16)/255) for i in (0,2,4)],1)
    return (*v,1) if len(v)==3 else v

def material(name,base,metal=0,rough=.4,glow=0,coat=0):
    m=D.materials.new(name)
    m.diffuse_color=rgb(base)
    m.use_nodes=True
    sh=m.node_tree.nodes.get("Principled BSDF")
    sh.inputs['Base Color'].default_value=rgb(base)
    sh.inputs['Metallic'].default_value=metal
    sh.inputs['Roughness'].default_value=rough
    sh.inputs['Coat Weight'].default_value=coat
    if glow:
        sh.inputs['Emission Color'].default_value=rgb(base)
        sh.inputs['Emission Strength'].default_value=glow
    return m

def obj(group,name,data,loc=(0,0,0)):
    o=D.objects.new(name,data)
    group.objects.link(o)
    o.location=loc
    return o

def mesh(group,name,verts,faces,mat,loc=(0,0,0),smooth=True,uvs=None):
    data=D.meshes.new(name)
    data.from_pydata(verts,[],faces)
    data.update()
    o=obj(group,name,data,loc)
    if mat:data.materials.append(mat)
    if smooth:data.polygons.foreach_set('use_smooth',[True]*len(faces))
    if uvs is not None:
        layer=data.uv_layers.new(name='UVMap')
        assert len(data.loops)==len(uvs)
        layer.data.foreach_set('uv',[x for pt in uvs for x in pt])
    return o

def orient(o,axis):
    if tuple(axis)!=(1,0,0):
        o.rotation_euler=Vector((1,0,0)).rotation_difference(Vector(axis).normalized()).to_euler()
    return o

def spin(group,name,p,profile,mat,axis=(1,0,0),n=48,closed=False):
    # Revolve around X. Seam at the bottom. End caps have separate planar islands.
    v=[]; faces=[];uv=[]
    for x,r in profile:
        for j in range(n):
            a=j*tau/n-pi/2
            v.append((x,r*cos(a),r*sin(a)))
    count=len(profile)
    length=[0.]
    for i in range(count if closed else count-1):
        length.append(length[-1]+math.dist(profile[i],profile[(i+1)%count]))
    def tex(i,j):
        return (.01+.98*j/n,.01+(.98 if closed else .68)*length[i]/length[-1])
    for i in range(len(length)-1):
        ne=(i+1)%count
        for j in range(n):
            k=(j+1)%n
            faces.append((i*n+j,i*n+k,ne*n+k,ne*n+j))
            uv.extend((tex(i,j),tex(i,j+1),tex(i+1,j+1),tex(i+1,j)))
    if not closed:
        for i,cx in ((0,.23),(count-1,.77)):
            indices=list(range(n)) if i else list(reversed(range(n)))
            faces.append([n*i+j for j in indices])
            uv.extend([(cx+.133*cos(j*tau/n),.84+.133*sin(j*tau/n)) for j in indices])
    o=mesh(group,name,v,faces,mat,p,True,uv)
    if not closed:
        for f in list(o.data.polygons)[-2:]:f.use_smooth=False
    return orient(o,axis)

def ring(group,name,loc,r,t,mat,axis=(1,0,0),n=48,k=10):
    return spin(group,name,loc,[(t*sin(tau*j/k),r+t*cos(tau*j/k)) for j in range(k)],mat,axis,n,True)

def cyl(group,name,loc,r,w,mat,axis=(1,0,0),bevel=.03,n=36):
    b=min(w*.35,r*.38,bevel)
    h=w*.5
    return spin(group,name,loc,[(-h,r-b),(-h+b*.29,r-b*.29),(-h+b,r),(h-b,r),(h-b*.29,r-b*.29),(h,r-b)],mat,axis,n)

def ell(group,name,loc,radii,mat,n=44,k=24):
    a,b,c=radii
    prof=[(-a*cos(pi*(i+.03)/(k+.06)),sin(pi*(i+.03)/(k+.06))) for i in range(k+1)]
    o=spin(group,name,loc,prof,mat,n=n)
    o.data.transform(Matrix.Diagonal((1,b,c,1)))
    return o

def bevel(o,b,segments=4):
    mod=o.modifiers.new("Edge roll",'BEVEL')
    mod.width=b;mod.segments=segments
    mod.harden_normals=True
    mod=o.modifiers.new('Panel normals','WEIGHTED_NORMAL')
    mod.keep_sharp=True
    return o

def block(group,name,loc,size,mat,r=.04,rot=(0,0,0)):
    a,b,c=[x/2 for x in size]
    verts=[(x*a,y*b,z*c) for z in (-1,1) for y in (-1,1) for x in (-1,1)]
    faces=[(0,2,3,1),(4,5,7,6),(0,1,5,4),(2,6,7,3),(0,4,6,2),(1,3,7,5)]
    uv=[((i%3+.05+.9*u)/3,(i//3+.05+.9*v)/2) for i in range(6) for u,v in ((0,0),(1,0),(1,1),(0,1))]
    o=mesh(group,name,verts,faces,mat,loc,False,uv)
    if r:bevel(o,r)
    o.rotation_euler=rot
    return o

def beam(group,name,p,q,r,mat,n=20):
    v=Vector(q)-Vector(p)
    return cyl(group,name,(Vector(p)+Vector(q))*.5,r,v.length,mat,v,min(r*.28,.03),n)

def tube(group,name,route,r,mat,n=12):
    pts=list(map(Vector,route))
    verts=[];faces=[];uv=[]
    axis=None
    for i,p in enumerate(pts):
        t=(pts[min(i+1,len(pts)-1)]-pts[max(0,i-1)]).normalized()
        if axis is None:
            axis=t.orthogonal().normalized()
        axis=(axis-axis.dot(t)*t).normalized()
        other=t.cross(axis)
        for j in range(n):
            verts.append(p+r*(axis*cos(j*tau/n)+other*sin(j*tau/n)))
            if i:
                a=(i-1)*n; k=(j+1)%n
                faces.append((a+j,a+k,a+k+n,a+j+n))
                uv.extend([(u/n*.98+.01,.01+.68*v/(len(pts)-1)) for u,v in ((j,i-1),(j+1,i-1),(j+1,i),(j,i))])
    for i,cx in ((0,.23),(len(pts)-1,.77)):
        js=list(range(n)) if i else list(reversed(range(n)))
        faces.append([i*n+j for j in js])
        uv.extend([(cx+.13*cos(j*tau/n),.84+.13*sin(j*tau/n)) for j in js])
    return mesh(group,name,verts,faces,mat,uvs=uv)
def save(path):
    C.preferences.filepaths.save_version=0
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path),check_existing=False,relative_remap=True,compress=True)=={'FINISHED'}
    print('SAVED',path.name,flush=True)
