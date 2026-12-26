# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open a corrupt blend and prove that the current history survives until a successful load."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import bmesh
import bpy

from axismeld import construction_history_data as data


C = bpy.context
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
C.preferences.use_preferences_save = False
handlers = bpy.app.handlers
events = []


@handlers.persistent
def before(*_):
    events.append('pre')


@handlers.persistent
def failed(*_):
    events.append('fail')


@handlers.persistent
def loaded(*_):
    events.append('post')


def geometry():
    return bmesh.from_edit_mesh(C.edit_object.data)


def exercise(root):
    good = root / 'good.blend'
    bad = root / 'truncated.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(good), compress=False) == {'FINISHED'}
    with good.open('rb') as stream:
        bad.write_bytes(stream.read(24))
    bpy.ops.mesh.primitive_cube_add()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = geometry()
    top = next(f for f in bm.faces if f.normal.z > .99)
    top.select_set(True)
    bm.faces.active = top
    bmesh.update_edit_mesh(C.edit_object.data)
    assert bpy.ops.mesh.axismeld_history_extrude(height=.35) == {'FINISHED'}
    cache = data._cache.copy()
    origin = C.edit_object.data.session_uid
    assert cache
    try:
        status = bpy.ops.wm.open_mainfile(filepath=str(bad))
    except RuntimeError as exc:
        print('Expected load error:', exc, flush=True)
    else:
        assert status == {'CANCELLED'}, status
    print('load failure', events, 'cached generations', len(data._cache), flush=True)
    assert events == ['pre', 'fail']
    assert C.mode == 'EDIT_MESH' and C.edit_object.data.session_uid == origin
    assert cache == data._cache, 'failed load discarded active history'
    assert bpy.ops.mesh.axismeld_history_edit(height=.9) == {'FINISHED'}
    bm = geometry()
    assert abs(max(v.co.z for v in bm.verts) - 1.9) < 1e-6
    assert len(data._cache) > len(cache)
    assert bpy.ops.wm.open_mainfile(filepath=str(good)) == {'FINISHED'}
    print('successful load', events, 'cached generations', len(data._cache), flush=True)
    assert events == ['pre', 'fail', 'pre', 'post'] and not data._cache
    assert data.clear_cache in handlers.load_post and data.clear_cache not in handlers.load_pre


watch = ((handlers.load_pre, before), (handlers.load_post_fail, failed), (handlers.load_post, loaded))
try:
    for group, fn in watch:
        group.append(fn)
    with TemporaryDirectory(dir=Path(os.environ['AXISMELD_TEST_ARTIFACTS'])) as directory:
        exercise(Path(directory))
finally:
    for group, fn in watch:
        if fn in group:
            group.remove(fn)
print('AXISMELD_014_HISTORY_LOAD_PASS', flush=True)
