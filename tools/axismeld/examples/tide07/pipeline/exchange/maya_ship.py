"""Make a portable sibling project. Preserve the unmodified operator output as raw/."""
import os,json,sys,re,shutil,hashlib
from pathlib import Path
import maya.standalone
w=Path(os.environ['TIDE_WORK'])
project=w/'delivery'
project.mkdir()
(project/'sourceimages').mkdir()
(project/'workspace.mel').write_text('workspace -fr "scene" ".";\nworkspace -fr "sourceImages" "sourceimages";\n','ascii')

shutil.copyfile(w/'raw/Tide07.glb',project/'Tide07.glb')
shutil.copyfile(w/'portable.fbx',project/'Tide07.fbx')
shutil.copyfile(w/'staged.json',project/'mapping.json')
def prepare():
    import maya.cmds as c
    assert c.about(batch=True) and Path(c.internalVar(userAppDir=True)).resolve()==Path(os.environ['MAYA_APP_DIR']).resolve()
    c.loadPlugin('fbxmaya',quiet=True)
    c.workspace(project.as_posix(),openWorkspace=True)
    for ext,typ in [('ma','mayaAscii'),('mb','mayaBinary')]:
        filename='Tide07.'+ext
        c.file(new=True,force=True,executeScriptNodes=False)
        c.file((w/'raw'/filename).as_posix(),open=True,force=True,prompt=False,executeScriptNodes=False,type=typ)
        skin,=c.ls(type='skinCluster')
        assert c.skinCluster(skin,q=True,geometry=True)==['Flexible_hoseShape']
        assert c.getAttr(skin+'.skinningMethod') in (-1,0)
        file,=c.ls(type='file')
        assert c.getAttr(file+'.fileTextureName').endswith('HullMark.png')
        import maya.api.OpenMaya as om
        sel=om.MSelectionList();sel.add(file)
        om.MFnDependencyNode(sel.getDependNode(0)).findPlug('fileTextureName',False).setString('sourceimages/HullMark.png')
        c.playbackOptions(minTime=1,maxTime=144,animationStartTime=1,animationEndTime=144)
        c.currentTime(1)
        c.select(clear=True)
        c.file(rename=(project/filename).as_posix())
        c.file(save=True,type=typ,prompt=False)
        print('SAVED',typ,c.getAttr(file+'.fileTextureName'),c.getAttr(skin+'.skinningMethod'),(project/filename).stat().st_size,flush=True)
    c.file(new=True,force=True,executeScriptNodes=False)
maya.standalone.initialize(name='python')
try:prepare()
finally:maya.standalone.uninitialize()
shutil.copyfile(w/'src/textures/HullMark.png',project/'sourceimages/HullMark.png')
print('DCC_OK')
