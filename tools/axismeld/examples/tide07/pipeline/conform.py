"""Check the edit against the exact source frames and render using the saved sequencer."""
import bpy,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1]
bpy.ops.wm.open_mainfile(filepath=str(P/'edit/Tide07_Edit.blend'),load_ui=False)
s=bpy.context.scene
args=sys.argv[sys.argv.index('--')+1:]
strips=s.sequence_editor.strips
assert len(strips)==4 and s.render.fps==24 and s.frame_end==144 and s.render.use_sequencer
items={}
for st in strips:
    if st.type=='SOUND':
        assert st.sound.filepath.startswith('//')
        assert Path(bpy.path.abspath(st.sound.filepath)).resolve()==P/'edit/Sonar.wav'
        assert st.duration==144
        continue
    assert st.type=='IMAGE' and st.directory.startswith('//'),st.directory
    assert Path(bpy.path.abspath(st.directory)).resolve()==P/'render'
    assert len(st.elements)==st.duration
    for i,element in enumerate(st.elements,st.left_handle):
        assert i not in items
        assert element.filename=='Tide_%04d.png'%i
        path=P/'render'/element.filename
        assert path.is_file()
        items[i]=path
assert sorted(items)==list(range(1,145))
print('TIDE_EDIT_PASS',flush=True)
if 'output' in args:
    s.render.filepath=str(P/'preview/Tide07.mp4')
    s.render.use_file_extension=False
    assert bpy.ops.render.render(animation=True)=={'FINISHED'}
    print('TIDE_MOVIE_WRITTEN',flush=True)
