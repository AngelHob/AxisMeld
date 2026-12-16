from pathlib import Path
import json,os,sys,hashlib
from collections import Counter
import numpy as np
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def scene(p):return json.loads((p/'scene.json').read_text(encoding='utf8'))
def geometry(p,item):return dict(np.load(p/(str(item)+'.npz'),allow_pickle=False))
def floatmax(m):return float(np.max(np.abs(m)))
def record(obj):
    return dict(meshes=len(obj),vertices=sum(x['v'] for x in obj.values()),faces=sum(x['f'] for x in obj.values()),triangles=sum(x['tris'] for x in obj.values()),faceCorners=sum(x['loops'] for x in obj.values()),uvCorners=sum(x['uvloops'] for x in obj.values()),materials=len({m for x in obj.values() for m in x['materials']}))
def aabb(sets):
    pts=np.concatenate(list(sets.values()))
    return [pts.min(0).tolist(),pts.max(0).tolist()]
def topology(a,b,keys):
    for name in keys:
        for tag in ['_degrees','_loops']:assert np.array_equal(a[name+tag],b[name+tag]),(name,tag)
    return max(floatmax(a[k+'_uv']-b[k+'_uv']) for k in keys)
def pbr(mat):
    if 'type' in mat:
        return np.array(mat['color'][0]),np.array(mat['incandescence'][0])
    base=np.array(mat['Base Color']['value'][:3])
    em=np.array(mat['Emission Color']['value'][:3])*mat['Emission Strength']['value']
    return base,em
def pg_compare(source,dest):
    assert set(source)==set(dest)
    base={};emit={}
    for m in source:
        a,b=pbr(source[m]);c,d=pbr(dest[m])
        if m != 'M13_Ship_ID_UV':base[m]=floatmax(a-c)
        emit[m]=floatmax(b-d)
    return dict(baseTested=len(base),maxBaseDelta=max(base.values()),maxEmissionDelta=max(emit.values()),maxBaseName=max(base,key=base.get),maxEmissionName=max(emit,key=emit.get))
def glb_pairs(src,dst,ta,tb):
    # An oblique projection keeps candidate sets small even on axis-aligned planes.
    # A valid pair must match the full 3D position AND its face-corner UV.
    direction=np.array([.659301,.376901,.642113])
    assert np.linalg.norm(direction)<=1.
    pairs={};uv_max=0.
    for k in sorted(src):
        a,b=ta[k+'_loops'],tb[k+'_loops']
        u,v=ta[k+'_uv'],tb[k+'_uv']
        x,y=src[k][a],dst[k][b]
        xp=x @ direction;yp=y @ direction
        order=np.argsort(xp)
        sorted_x=xp[order]
        low=np.searchsorted(sorted_x,yp-5e-5,side='left');high=np.searchsorted(sorted_x,yp+5e-5,side='right')
        count=high-low
        assert np.all(count>0),(k,'unmapped corner')
        j=np.repeat(np.arange(len(y)),count)
        i=order[np.repeat(low-np.cumsum(count)+count,count)+np.arange(len(j))]
        pos=np.linalg.norm(x[i]-y[j],axis=1)
        uvd=np.max(np.abs(u[i]-v[j]),axis=1)
        valid=(pos<5e-5)&(uvd<2e-5)
        i=i[valid];j=j[valid]
        assert len(np.unique(i))==len(a) and len(np.unique(j))==len(b),(k,'missing face corner')
        uv_max=max(uv_max,float(uvd[valid].max()))
        indices=np.unique(np.stack((a[i],b[j]),axis=1),axis=0)
        pairs[k]=indices[:,0],indices[:,1]
        assert len(np.unique(indices[:,0]))==len(src[k]) and len(np.unique(indices[:,1]))==len(dst[k])
    return pairs,uv_max

def analyze(p,raw=False):
    g=p.parent
    src=scene(g/'source')
    expected=src['objects']
    reader=scene(p)
    name=p.name
    obj=reader['objects']
    diff={k:sorted([n for n in obj.keys()&expected.keys() if obj[n][k]!=expected[n][k]]) for k in ('v','f','loops','uvloops','parent','matidx','materials','tris')}
    assert set(obj)==set(expected),(name,sorted(obj.keys()-expected.keys())[:10],sorted(expected.keys()-obj.keys())[:10])
    assert reader['rig']==src['rig'],(name,reader['rig'],src['rig'])
    assert len(reader['skins'])==1
    assert all(obj[n]['uvloops']==obj[n]['loops'] and len(obj[n]['uvlayers'])==1 for n in obj)
    assert len(reader['images'])==1
    img=reader['images'][0]
    assert img['size']==src['images'][0]['size']==[2048,620] and img['hash']==src['images'][0]['hash']
    if 'maya' in reader:
        assert reader['keys']==[1.0,144.0] and reader['up']=='y' and reader['time']=='film' and reader['unit']=='cm'
        if name.endswith('fbx'):assert reader['interval']==[1.0,144.0]
        else:assert (reader['playback'] or '').split()==['playbackOptions','-min','1','-max','144','-ast','1','-aet','144']
        assert img['dependency']==['M13_Ship_ID_UV.color']
        assert list(reader['skins'].values())[0]['targets']==['Flexible_hoseShape']
    else:
        assert reader['unit']==1 and reader['time']==24
        assert 'Flexible_hose' in reader['skins']
        assert any(link[1]=='Base Color' for imgname,links in reader['shaders']['M13_Ship_ID_UV']['images'] for link in links)
    if not name.endswith('fbx') and not name.endswith('glb') and not raw:
        assert Path(img['resolved']).resolve()==(p.parent.parent/'delivery/sourceimages/HullMark.png').resolve()
    assert not diff['matidx'] and not diff['materials'] and not diff['tris'],(name,diff)
    assert diff['parent'] in ([],['Flexible_hose']),(name,diff['parent'])
    stats=dict(reader=reader.get('maya',reader.get('version')),up=reader['up'],unit=reader['unit'],time=reader['time'],jointCount=len(reader['rig']),skins=len(reader['skins']),counts=record(obj),parentDelta=diff['parent'],image=img['hash'],colors=pg_compare(src['shaders'],reader['shaders']),frames={})
    ta=geometry(g/'source','topology');tb=geometry(p,'topology')
    if not name.endswith('glb'):
        assert not any(diff[k] for k in ('v','f','loops','uvloops'))
        stats['maxUVDelta']=topology(ta,tb,obj)
        assert stats['maxUVDelta']<1e-5
    frames=sorted(int(f.stem) for f in p.glob('*.npz') if f.stem.isdigit())
    for f in frames:
        a=geometry(g/'source',f);b=geometry(p,f)
        assert set(a)==set(b)==set(obj)
        assert all(np.isfinite(bb).all() for bb in b.values())
        if name.endswith('glb'):
            if f==frames[0]:pairs,stats['maxUVDelta']=glb_pairs(a,b,ta,tb)
            a={k:array[pairs[k][0]] for k,array in a.items()}
            b={k:array[pairs[k][1]] for k,array in b.items()}
        errors={k:float(np.linalg.norm(a[k]-b[k],axis=1).max()) for k in a}
        worst=max(errors,key=errors.get)
        stats['frames'][str(f)]=dict(maxVertexDistanceMeters=errors[worst],worst=worst,maxBoundsDeltaMeters=floatmax(np.asarray(aabb(a))-aabb(b)),hoseMaxMeters=errors['Flexible_hose'])
    stats['worstMeters']=max(k['maxVertexDistanceMeters'] for k in stats['frames'].values())
    assert stats['worstMeters']<5e-5,(name,stats['worstMeters'])
    return stats
