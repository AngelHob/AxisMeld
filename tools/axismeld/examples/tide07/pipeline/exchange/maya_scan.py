"""Read the real recipient with explicit time sampling, no playback script execution."""
import os,json,sys,hashlib
from pathlib import Path
import maya.standalone
import numpy as np
w=Path(os.environ['TIDE_WORK'])
phase=os.environ['TIDE_PHASE']
extension=next(x for x in ['fbx','ma','mb'] if phase.endswith(x))
raw=phase.startswith('raw')
project=w/('raw' if raw else 'delivery')
p=project/('Tide07.'+extension)
frames=[int(v) for v in os.environ['TIDE_FRAMES'].split(',')]
out=w/'geometry'/phase
out.mkdir(parents=True)
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
def setup():
    import maya.cmds as cmds
    import maya.mel as mel
    import maya.api.OpenMaya as om
    assert cmds.about(batch=True) and Path(cmds.internalVar(userAppDir=True)).resolve()==Path(os.environ['MAYA_APP_DIR']).resolve()
    assert p.is_file()
    cmds.loadPlugin('fbxmaya',quiet=True)
    if not raw:cmds.workspace(project.as_posix(),openWorkspace=True)
    cmds.file(new=True,force=True,executeScriptNodes=False)
    if extension=='fbx':
        for action in ('FBXResetImport;','FBXImportSetTake -takeIndex -1;','FBXImportSetMayaFrameRate -v true;','FBXImportFillTimeline -v true;'):
            mel.eval(action)
    cmds.file(p.as_posix(),open=True,force=True,prompt=False,executeScriptNodes=False,type={'ma':'mayaAscii','mb':'mayaBinary','fbx':'FBX'}[extension])
    data=dict(maya=cmds.about(version=True),fbxmaya=cmds.pluginInfo('fbxmaya',q=True,version=True),sha=sha(p),
        actors=len(cmds.ls(type='transform')),up=cmds.upAxis(query=True,axis=True),unit=cmds.currentUnit(q=True,linear=True),time=cmds.currentUnit(q=True,time=True),
        playback=cmds.getAttr('sceneConfigurationScriptNode.before') if cmds.objExists('sceneConfigurationScriptNode.before') else None,
        interval=[cmds.playbackOptions(q=True,minTime=True),cmds.playbackOptions(q=True,maxTime=True)],keys=[cmds.findKeyframe(cmds.ls(type='joint'),which=which) for which in ['first','last']],
        rig={b:(cmds.listRelatives(b,parent=True) or [''])[0] for b in cmds.ls(type='joint')},
        skins={s:dict(targets=cmds.skinCluster(s,q=True,geometry=True),method=cmds.getAttr(s+'.skinningMethod'),bones=cmds.skinCluster(s,q=True,influence=True)) for s in cmds.ls(type='skinCluster')},images=[],shaders={},objects={})
    print({k:v for k,v in data.items() if k!='objects'},flush=True)
    assert data['up']=='y' and data['unit']=='cm' and data['time']=='film'
    for f in cmds.ls(type='file'):
        src=cmds.getAttr(f+'.fileTextureName')
        fp=Path(cmds.workspace(expandName=src))
        deps=cmds.listConnections(f+'.outColor',source=False,destination=True,plugs=True)
        info=dict(name=f,src=src,resolved=str(fp.resolve()),dependency=deps,hash=sha(fp) if fp.is_file() else None,computed=cmds.getAttr(f+'.computedFileTextureNamePattern'))
        if fp.is_file():
            img=om.MImage()
            img.readFromTextureNode(node(f,om))
            info['size']=img.getSize()
        data['images'].append(info)
    print(data['images'],flush=True)
    cmds.currentTime(frames[0])
    owners={}
    shared={}
    for path in sorted(cmds.ls(type='mesh',long=True,noIntermediate=True)):
        parts=path.split('|')
        name=parts[-2]
        assert name not in owners
        sel=om.MSelectionList()
        sel.add(path)
        fn=om.MFnMesh(sel.getDagPath(0))
        owners[name]=fn
        sg_ids,matidx=fn.getConnectedShaders(0)
        mats=[]
        for sg in sg_ids:
            mat=cmds.listConnections(om.MFnDependencyNode(sg).name()+'.surfaceShader',source=True,destination=False)[0]
            mats.append(mat)
            if mat not in data['shaders']:
                shader=data['shaders'][mat]=dict(type=cmds.nodeType(mat))
                for key in ['color','baseColor','metalness','specularRoughness','coat','emission','emissionColor','incandescence']:
                    if cmds.objExists(mat+'.'+key):shader[key]=cmds.getAttr(mat+'.'+key)
        degrees,loops=fn.getVertices()
        counts,ids=fn.getAssignedUVs()
        shared[name+'_degrees']=np.array(degrees,dtype=np.int32)
        shared[name+'_loops']=np.array(loops,dtype=np.int32)
        if len(loops)!=len(ids):
            print('UV SHORT',name,len(loops),len(ids),flush=True)
            shared[name+'_uv']=np.zeros((len(loops),2),dtype=np.float32)
        else:
            u,v=fn.getUVs()
            shared[name+'_uv']=np.array([list(u),list(v)],dtype=np.float32).T[list(ids)]
        data['objects'][name]=dict(path=path,parent=parts[-3] if len(parts)>3 else None,materials=mats,matidx=sorted(set(matidx)),v=fn.numVertices,f=fn.numPolygons,tris=len(loops)-2*fn.numPolygons,uv=fn.numUVs(),uvlayers=fn.getUVSetNames(),loops=len(loops),uvloops=len(ids))
    np.savez(out/'topology.npz',**shared)
    (out/'scene.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    for fr in frames:
        cmds.currentTime(fr,update=True)
        points={}
        for name,fn in owners.items():
            xyz=np.array([(p.x,-p.z,p.y) for p in fn.getPoints(om.MSpace.kWorld)],dtype=np.float64)
            points[name]=xyz*0.01
        np.savez(out/('%d.npz'%fr),**points)
    print('GEOMETRY',len(owners),frames,flush=True)
    cmds.file(new=True,force=True,executeScriptNodes=False)
def node(name,om):
    sel=om.MSelectionList()
    sel.add(name)
    return sel.getDependNode(0)
maya.standalone.initialize(name='python')
try:setup()
finally:maya.standalone.uninitialize()
print('DCC_OK')
