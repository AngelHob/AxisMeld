# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check marker ownership in an isolated background process with the guarded allocator."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(binary), '--background', '--factory-startup', '--debug-memory', '--offline-mode',
           '--disable-autoexec', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('wb') as stream:
        proc = subprocess.run(cmd, env=isolated_environment(root), timeout=120, stdout=stream, stderr=subprocess.STDOUT)
    output = log.read_bytes()
    with binary.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    failures = [b'Traceback', b'Not freed memory blocks', b'unfreed memory', b'Memoryblock', b'Error: Python']
    success = (not proc.returncode and b'fully guarded memory allocator' in output and
               b'AXISMELD_MARKER_OWNERSHIP_PASS' in output and b'Blender quit' in output and
               not any(fragment in output for fragment in failures))
    result = dict(returncode=proc.returncode, binarySha256=digest, passed=success, cases=output.count(b'MARKER_CASE '))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(output)
    if not success:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import time_bookmarks as marks
from bl_ui import space_time
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/modules'))
import blendfile

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False


def check_dna(label, count):
    # System ID properties are invisible to marker.keys(). Inspect the serialized DNA instead.
    path = str(ROOT / (label + '.blend'))
    assert bpy.ops.wm.save_as_mainfile(filepath=path, compress=False) == {'FINISHED'}
    with blendfile.open_blend(path) as blend:
        blocks = [block for block in blend.blocks if block.dna_type_name == 'TimeMarker']
        assert len(blocks) == count, (label, len(blocks), count)
        for block in blocks:
            assert block[b'prop'] == 0, (label, block[b'name'], 'unexpected marker ID property')
    print('MARKER_CASE dna', label, count, flush=True)


def suite():
    # Never run native Copy Markers to Scene on the legacy property-backed implementation.
    assert 'axismeld_bookmark_length' not in bpy.types.TimelineMarker.bl_rna.properties
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    C.workspace['axismeld_maya_layout'] = 1
    area = next(a for a in C.screen.areas if a.type == 'DOPESHEET_EDITOR')
    area.spaces.active.mode = 'TIMELINE'
    region = next(r for r in area.regions if r.type == 'WINDOW')
    source = C.scene
    target = bpy.data.scenes.new('Target')
    plain = source.timeline_markers.new('Plain', frame=12)
    camera = source.timeline_markers.new(marks.encode('Camera', 4), frame=17)
    camera.camera = bpy.data.objects['Camera']
    with C.temp_override(area=area, region=region):
        owner = space_time._time_owner(C)
        space_time._set_time_selection(owner, (12, 28))
        try:
            assert bpy.ops.action.axismeld_add_bookmark(name='起跳') == {'FINISHED'}
        finally:
            space_time._set_time_selection(owner, None)
    original = source.timeline_markers[-1]
    assert original.name == marks.encode('起跳', 17) and not original.select
    assert plain.select and camera.select
    assert marks.intervals(source) == [(12, 28, '起跳')]
    original.select = True
    check_dna('before-copy', 3)
    with C.temp_override(area=area, region=region):
        assert bpy.ops.marker.make_links_scene(scene=target.name) == {'FINISHED'}
    assert len(target.timeline_markers) == 3
    copy = target.timeline_markers[original.name]
    assert copy.as_pointer() != original.as_pointer()
    assert target.timeline_markers[camera.name].camera == camera.camera
    copy.name = marks.encode('副本', 31)
    assert marks.intervals(source) == [(12, 28, '起跳')]
    original.name = marks.encode('原件', 5)
    assert marks.intervals(target) == [(12, 42, '副本')]
    assert marks.intervals(source) == [(12, 16, '原件')]
    assert target.timeline_markers['Plain'].frame == plain.frame == 12
    check_dna('after-copy', 6)
    target.timeline_markers.remove(copy)
    assert not marks.intervals(target)
    target.timeline_markers.clear()
    assert not target.timeline_markers and marks.intervals(source) == [(12, 16, '原件')]
    print('MARKER_CASE remove-clear', flush=True)

    plain.select = camera.select = False
    assert C.active_object.keyframe_insert(data_path='location', frame=1)
    action = C.active_object.animation_data.action
    area.spaces.active.mode = 'ACTION'
    with C.temp_override(area=area, region=region):
        assert bpy.ops.action.markers_make_local() == {'FINISHED'}
    assert len(source.timeline_markers) == 2 and not marks.intervals(source)
    assert len(action.pose_markers) == 1 and marks.decode(action.pose_markers[0].name) == ('原件', 5)
    check_dna('action-local', 3)
    clone = action.copy()
    clone.pose_markers[0].name = marks.encode('独立', 6)
    assert marks.decode(action.pose_markers[0].name) == ('原件', 5)
    action.pose_markers.remove(action.pose_markers[0])
    assert not action.pose_markers and len(clone.pose_markers) == 1
    bpy.data.actions.remove(clone)
    assert source.timeline_markers['Plain'].name == 'Plain' and camera.camera == bpy.data.objects['Camera']
    print('MARKER_CASE action-copy-remove', flush=True)
    print('AXISMELD_MARKER_OWNERSHIP_PASS', flush=True)


suite()
