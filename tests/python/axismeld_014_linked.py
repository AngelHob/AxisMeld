# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose a linked namesake and keep its exact mesh after another object's removal."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy

from axismeld import menubar_runtime, quad_references

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert ART.is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False


def wait(n):
    for _ in range(n):
        yield


def key(obj):
    return obj.session_uid, obj.data.session_uid


def link(obj, folder):
    # Two different libraries deliberately use the same base filename.
    folder.mkdir()
    path = str(folder / 'parts.blend')
    bpy.data.libraries.write(path, {obj})
    with bpy.data.libraries.load(path, link=True) as (src, dst):
        assert obj.name in src.objects
        dst.objects = [obj.name]
    linked, = dst.objects
    assert linked and linked.library and linked.name == obj.name
    C.scene.collection.objects.link(linked)
    return linked


def exercise():
    win = next(w for w in C.window_manager.windows if not w.parent)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    center = region.x + region.width // 2, region.y + region.height // 2
    with C.temp_override(window=win, area=area, region=region):
        mesh = bpy.data.meshes.new('外壳 Housing')
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
        mesh.update()
        local = bpy.data.objects.new('外壳 Housing', mesh)
        C.scene.collection.objects.link(local)
        C.view_layer.update()
        other = link(local, ART / 'alpha')
        wanted = link(local, ART / 'beta')
        C.view_layer.update()
        C.evaluated_depsgraph_get()
        choices = quad_references.search_choices(
            obj for obj in C.view_layer.objects if obj.name == local.name)
        assert len(choices) == 3 and choices[local.name] == key(local), choices
        assert set(choices.values()) == {key(local), key(other), key(wanted)}
        label = next(label for label, pair in choices.items() if pair == key(wanted))
        assert label != local.name and not C.space_data.axismeld_quad_reference_count()
        token = menubar_runtime.source_token(C)
        assert bpy.ops.view3d.axismeld_quad_reference_action(
            'INVOKE_DEFAULT', token=token, action='PICK', target=label) == {'RUNNING_MODAL'}
    yield from wait(10)
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='RET', value=value, x=center[0], y=center[1])
        yield from wait(5)
    with C.temp_override(window=win, area=area, region=region):
        view = C.space_data
        assert view.axismeld_quad_reference_count() == 1
        assert view.axismeld_quad_reference_at(0, validate=False) == wanted
        prior = list(C.view_layer.objects).index(wanted)
        # Remove the unrelated local namesake before the first polling read.
        C.scene.collection.objects.unlink(local)
        C.view_layer.update()
        current = list(C.view_layer.objects).index(wanted)
        assert current != prior, (prior, current)
        assert quad_references.resolve(C) == ((wanted,), None)
        assert view.axismeld_quad_reference_at(0, validate=False) == wanted
        assert other.library and wanted.library and other.library != wanted.library
        assert not view.axismeld_quad_reference_remove(0, *key(other))
        assert view.axismeld_quad_reference_remove(0, *key(wanted))
        assert not view.axismeld_quad_reference_count()
        result = dict(namesakes=3, linkedLibraries=2, selectedSecondLibrary=True,
                      priorIndex=prior, relocatedIndex=current, wrongRemovalRejected=True)
        (ART / 'linked.json').write_text(json.dumps(result), 'utf8')
        print('AXISMELD_014_LINKED_PASS', result, flush=True)


steps = exercise()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
