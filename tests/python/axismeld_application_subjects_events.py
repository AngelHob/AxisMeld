# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate target-bound menu operators in a disposable Maya window."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from axismeld import application_subjects as subjects

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import shot, wait

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and __debug__


def suite():
    ctx = bpy.context
    win = ctx.window
    assert win.workspace.get('axismeld_maya_layout')
    view = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in view.regions if r.type == 'WINDOW')
    override = dict(window=win, area=view, region=region)
    point = dict(x=region.x + region.width // 2, y=region.y + region.height // 2)
    obj = next(o for o in win.scene.objects if o.type == 'MESH')
    run = bpy.ops.wm.axismeld_application_subject
    key = 'context.assign_new_material'

    def snapshot():
        return len(bpy.data.materials), tuple(m.session_uid if m else 0 for m in obj.data.materials)

    def bind():
        token, proof, reason = subjects.capture(ctx, key)
        assert proof and not reason, reason
        return dict(key=key, token=token, proof=proof)

    with ctx.temp_override(**override):
        bpy.ops.object.select_all(action='DESELECT')
        win.view_layer.objects.active = obj
        assert not subjects.capture(ctx, key)[1]
        obj.select_set(True)
        selected = bind()
        other = obj.copy()
        other.data = obj.data.copy()
        win.scene.collection.objects.link(other)
        win.view_layer.update()
        other.select_set(True)
        assert run(**selected) == {'CANCELLED'}
        obj.select_set(False)
        win.view_layer.objects.active = other
        assert run(**selected) == {'CANCELLED'}
        other.select_set(False)
        win.view_layer.objects.active = obj
        obj.select_set(True)
        assert run(**dict(selected, token='stale')) == {'CANCELLED'}
        for root, en, _, rows in subjects.contributions():
            cache = {}
            for _, command, _ in rows:
                _, proof, hint = subjects.capture(ctx, command, cache=cache)
                assert bool(proof) != bool(hint)
                print('MENU_SUBJECT', root, en, command, hint or 'bound', flush=True)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        ctx.tool_settings.mesh_select_mode = (False, False, True)
        assert run(**selected) == {'CANCELLED'}

        def select_face(index):
            bpy.ops.mesh.select_all(action='DESELECT')
            mesh = bmesh.from_edit_mesh(obj.data)
            mesh.faces.ensure_lookup_table()
            mesh.faces[index].select_set(True)
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
            assert obj.data.total_face_sel == 1

        select_face(0)
        faces = bind()
        select_face(1)
        assert bind()['proof'] != faces['proof']
        assert run(**faces) == {'CANCELLED'}
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        before = snapshot()
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
    yield from wait()
    with ctx.temp_override(**override):
        assert run(**bind()) == {'FINISHED'}
    yield from wait(10)
    shot(win, 'subject-material')
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='ESC', value=value, **point)
        yield from wait()
    assert snapshot() == before and win.view_layer.objects.active == obj
    from bl_ui import space_axismeld_dock as dock
    for entry in subjects.COMMON:
        with ctx.temp_override(**override):
            host = dock.channel_host.properties_for(ctx, view)
            assert dock.channel_host.is_common(host)
            token, proof, hint = subjects.capture(ctx, entry)
            assert proof and not hint, (entry, hint)
            args = dict(key=entry, token=token, proof=proof)
            assert run(**dict(args, proof='stale')) == {'CANCELLED'}
            assert run(**args) == {'FINISHED'}, entry
            page = (ctx.screen.session_uid, host.spaces.active.as_pointer())
            assert (page in dock._anim_views) == (entry == 'common.animation_layers')
        yield from wait(10)
        for code in ('DOWN_ARROW', 'RIGHT_ARROW'):
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type=code, value=value, **point)
            yield from wait(5)
        shot(win, entry)
        for _ in range(2):
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type='ESC', value=value, **point)
            yield from wait(4)
        assert snapshot() == before and win.view_layer.objects.active == obj
    print('AXISMELD_APPLICATION_SUBJECTS_PASS', flush=True)


steps = suite()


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
