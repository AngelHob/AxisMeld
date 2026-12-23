# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background dialog services. Window visibility, real confirmation and undo need GUI coverage."""
import argparse
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch


CASES = ('group', 'parent', 'match', 'transfer')
if 'bpy' not in sys.modules:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--only', choices=CASES, nargs='+', default=CASES)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    subprocess.run([str(args.blender.resolve(strict=True)), '--background', '--factory-startup',
                    '--offline-mode', '--disable-autoexec', '--python-exit-code', '1',
                    '--python', str(Path(__file__).resolve()), '--', *dict.fromkeys(args.only)],
                   env=isolated_environment(args.output), check=True)
    raise SystemExit

import bpy
from mathutils import Matrix
from axismeld import group_options, parent_options, match_options, transfer_attribute_options, menubar_runtime


C, D = bpy.context, bpy.data
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
if (not __debug__ or not bpy.app.background or bpy.app.online_access or D.filepath or
        not Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)):
    raise RuntimeError('Requires isolated offline factory startup with assertions')
C.preferences.use_preferences_save = False


def cube(x, size=2):
    assert bpy.ops.mesh.primitive_cube_add(size=size, location=(x, 0, 0)) == {'FINISHED'}
    return C.active_object


def select(*objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    C.view_layer.objects.active = objects[-1]
    C.view_layer.update()


def request(**props):
    return SimpleNamespace(report=lambda level, msg: print('REPORT', level, msg), _source=source, **props)


def group():
    common, a, b = cube(10), cube(1), cube(5)
    a.parent = b.parent = common
    select(a, b)
    before = [o.matrix_world.copy() for o in (a, b)]
    for remove in (False, True):
        stamp, _, _ = group_options._snapshot(C, remove)
        op = request(_stamp=stamp, ungroup=remove, group_name='Root Pair', world=False, pivot='ORIGIN')
        assert group_options.OBJECT_OT_axismeld_group_options.execute(op, C) == {'FINISHED'}
        C.view_layer.update()
        if not remove:
            node = C.active_object
            assert node.name == 'Root Pair' and node.parent == common
            assert node.matrix_world.translation.x == 10 and a.parent == b.parent == node
        else:
            assert 'Root Pair' not in D.objects and a.parent == b.parent == common
        assert before == [o.matrix_world for o in (a, b)]


def parent():
    old, new, child = cube(10), cube(20), cube(7)
    child.parent = old
    child.matrix_parent_inverse = Matrix.Translation((-4, 0, 0))
    for clear, expected in ((False, 23), (True, 3)):
        select(child, *(() if clear else (new,)))
        stamp = parent_options._snapshot(C, clear, parent_options._targets(C, clear))
        assert stamp
        op = request(_stamp=stamp, unparent=clear, preserve_position=False)
        assert parent_options.OBJECT_OT_axismeld_parent_options.execute(op, C) == {'FINISHED'}
        C.view_layer.update()
        assert child.parent == (None if clear else new)
        assert child.matrix_world.translation.x == expected and child.location.x == 3


def match():
    target, ref = cube(1), cube(8, 4)
    ref.scale = (3, 4, 5)
    target.scale = (1, 2, 3)
    select(target, ref)
    stamp = match_options._snapshot(C, 'SCALE')
    assert stamp
    op = request(_stamp=stamp, action='SCALE', axes=(True, False, False), match_dimensions=True)
    execute = match_options.TRANSFORM_OT_axismeld_match_options.execute
    target.lock_scale[0] = True
    assert execute(op, C) == {'CANCELLED'} and tuple(target.scale) == (1, 2, 3)
    target.lock_scale[0] = False
    op._stamp = match_options._snapshot(C, 'SCALE')
    assert execute(op, C) == {'FINISHED'}
    C.view_layer.update()
    assert tuple(target.scale) == (6, 2, 3) and target.dimensions.x == ref.dimensions.x == 12
    assert target.location.x == 1 and tuple(ref.scale) == (3, 4, 5)


def transfer():
    a, b, ref = cube(1), cube(2), cube(3)
    ref['gain'], ref['keep'], ref['conflict'] = 8, 'new', 7
    a['gain'], a['keep'], b['conflict'] = 2, 'old', 'locked type'
    select(a, b, ref)
    state, _ = transfer_attribute_options._snapshot(C)
    assert [row[0] for row in state[-1]] == ['gain', 'keep']
    rows = [SimpleNamespace(name=row[0], include=row[0] == 'gain') for row in state[-1]]
    op = request(_state=state, rows=rows)
    assert transfer_attribute_options.MESH_OT_axismeld_transfer_attribute_options.execute(op, C) == {'FINISHED'}
    assert a['gain'] == b['gain'] == 8 and a['keep'] == 'old' and 'keep' not in b
    assert 'conflict' not in a and b['conflict'] == 'locked type'


win = C.window
area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
with C.temp_override(window=win, area=area, region=region):
    # Background regions can have zero pixel extent. Supply only the sizing predicate
    # for this real area and region, never replace token resolution or data checks.
    routed = menubar_runtime._from_token(C, menubar_runtime.source_token(C), True)
    print('TRANSFORM_ROUTE', 'native' if routed else 'background region size shim', flush=True)
    with (nullcontext() if routed else patch.object(menubar_runtime, '_visible', lambda v: v in (area, region))):
        source = menubar_runtime.source_token(C)
        assert menubar_runtime._from_token(C, source, True)
        cases = dict(group=group, parent=parent, match=match, transfer=transfer)
        for key in dict.fromkeys(sys.argv[sys.argv.index('--') + 1:]):
            cases[key]()
            print('TRANSFORM_CASE_OK', key, flush=True)
