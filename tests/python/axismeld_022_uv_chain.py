# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop only. Use -- --only=world,stale to retry selected groups."""
import json
import os
from pathlib import Path
import sys
import traceback

import bpy
from mathutils import Vector

from axismeld.uv_editor import chain, planar_preview
from axismeld.uv_editor.geometry import maps


CTX = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert '--enable-event-simulate' in sys.argv and OUT.is_relative_to(ROOT)
OUT.mkdir(parents=True, exist_ok=True)
CTX.preferences.use_preferences_save = CTX.preferences.view.show_splash = False
CTX.preferences.edit.use_global_undo = True
DONE = {'FINISHED'}
APPLY = {'even': 'EVEN', 'uv': 'UV', 'world': 'WORLD', 'vertex': 'EVEN'}
REJECT = ('branch', 'cycle', 'gap', 'pinned', 'hidden', 'overlap')
GROUPS = (*APPLY, 'cancel', 'stale', 'suspend', 'collapsed', 'rollback', 'noop', *REJECT)
RUN = next((arg.split('=', 1)[1].split(',') for arg in sys.argv if arg.startswith('--only=')), GROUPS)
assert RUN and set(RUN) <= set(GROUPS)
REPORT = dict(passed=False, requested=RUN, completed=[], checks={})


def save():
    (OUT / 'result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')


# The chosen path runs A, B, C, D. Neither vertex indices nor U coordinates give that order.
A, B, C, D = 5, 1, 7, 2
PATH = (A, B, C, D)
UVS = ((0, 1), (.5, 0), (.25, .75), (1, 1), (.75, 1), (0, 0), (.5, 1), (.25, 0), (0, -1))
STEPS = dict(EVEN=(1 / 3, 2 / 3), UV=(1 / 3, .5), WORLD=(2 / 9, 5 / 9))


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('UV chain')
    me.from_pydata([(0, 0, 1), (1, 0, 0), (3, 3, 0), (3, 3, 1), (1, 3, 1),
                    (0, 0, 0), (1, 0, 1), (1, 3, 0), (0, -1, 0)], [],
                   [(C, D, 3, 4), (A, B, 6, 0), (B, C, 4, 6), (B, A, 8)])
    me.update()
    me.uv_layers.new(name='Paint')
    me.uv_layers.new(name='Light')
    me.uv_layers.active_index = 0
    ob = bpy.data.objects.new('UV ribbon', me)
    CTX.scene.collection.objects.link(ob)
    ob.select_set(True)
    CTX.view_layer.objects.active = ob
    CTX.tool_settings.use_uv_select_sync = False
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    mesh, = maps(CTX)
    mesh.bm.faces.ensure_lookup_table()
    mesh.bm.faces[1].edges[0].seam = True


def prepare(group):
    CTX.edit_object.scale.x = 0. if group == 'collapsed' else 2.
    CTX.view_layer.update()
    ts = CTX.tool_settings
    ts.use_uv_select_sync = False
    ts.uv_select_mode = 'VERTEX' if group == 'vertex' else 'EDGE'
    ts.uv_sticky_select_mode = 'DISABLED'
    mesh, = maps(CTX)
    for face in mesh.bm.faces:
        face.hide_set(False)
        face.select_set(True)
    mesh.update()
    mesh, = maps(CTX)
    a, b = mesh.bm.loops.layers.uv.values()
    assert len(mesh.faces) == 4 and mesh.layer.name == 'Paint'
    for face in mesh.faces:
        for loop in face.loops:
            i = loop.vert.index
            loop[a].uv = UVS[i]
            loop[a].pin_uv = i in (A, D) or (i == B and group == 'pinned')
            loop[b].uv = (9., i)
            if i == D and group == 'overlap':
                loop[a].uv = UVS[A]
            if face == mesh.faces[-1] and i == A and group != 'hidden':
                # B's UV coincides across this split but A's does not. Never move this copy of B.
                loop[a].uv = (-.25, 0)
    if group == 'hidden':
        mesh.faces[-1].hide_set(True)
        mesh.update()
        mesh, = maps(CTX)
    if group == 'vertex':
        mesh.select(vertices=[l for face in mesh.faces[:3] for l in face.loops if l.vert.index in PATH])
    else:
        edges = {(A, B), (B, C), (C, D)}
        if group == 'branch':
            edges.add((B, 6))
        if group == 'gap':
            edges.remove((B, C))
        selected = [l for l in mesh.loops if (l.vert.index, l.link_loop_next.vert.index) in edges]
        mesh.select(edges=mesh.faces[1].loops if group == 'cycle' else selected)


def state():
    mesh, = maps(CTX)
    a, b = mesh.bm.loops.layers.uv.values()
    assert mesh.layer.name == a.name == 'Paint' and b.name == 'Light'
    movable = [l for face in mesh.faces[:3] for l in face.loops if l.vert.index in (B, C)]
    payload = tuple((l.vert.index, tuple(l[a].uv)) for l in movable)
    guard = (tuple((f.select, f.hide, f.uv_select) for f in mesh.bm.faces),
             tuple((e.select, e.seam) for e in mesh.bm.edges),
             tuple((v.select, tuple(v.co)) for v in mesh.bm.verts),
             tuple((l.uv_select_vert, l.uv_select_edge, l[a].pin_uv, tuple(l[b].uv),
                    tuple(l[a].uv) if l not in movable else None) for f in mesh.bm.faces for l in f.loops))
    assert len(payload) == 4
    return payload, guard


def expected(spacing):
    return {i: tuple(Vector((.25 * k, .75 * k))) for i, k in zip((B, C), STEPS[spacing])}


def verify_preview(op, group):
    preview = op._preview
    assert preview.sample.uv == tuple(UVS[i] for i in PATH)
    assert preview.sample.world_lengths == ((0., 3., 0.) if group == 'collapsed' else (2., 3., 4.))
    assert preview.spacing == 'EVEN' and len(preview.arrow) == 3
    for spacing in ('UV', 'WORLD', 'EVEN', APPLY.get(group, 'WORLD')):
        op.spacing = spacing
        op.check(CTX)
        if spacing == 'WORLD' and group == 'collapsed':
            assert preview.error and not preview.lines and not preview.arrow
            continue
        assert not preview.error and len(preview.lines) == 10
        assert tuple(preview.lines[:2]) == (UVS[A], UVS[D])
        for j, pos in enumerate(expected(spacing).values()):
            x, y = preview.lines[4 + 2 * j:6 + 2 * j]
            assert (Vector(pos) - (Vector(x) + Vector(y)) * .5).length < 1.e-6
    return preview.error or preview.measure


def verify_transaction(group, before):
    sample, mesh, groups = chain._capture(CTX)
    points = chain._coordinates(CTX, sample, 'EVEN')
    if group == 'noop':
        try:
            chain._commit(CTX, mesh, groups, sample.uv)
        except ValueError as exc:
            assert 'already in place' in str(exc) or '已位于' in str(exc), exc
        else:
            raise AssertionError('Unchanged UVs should not create an undo entry')
    else:
        update = mesh.update
        calls = []

        def fail_once():
            calls.append(state() == before)
            if len(calls) == 1:
                raise RuntimeError('UV022 injected update failure')
            update()

        mesh.update = fail_once
        try:
            chain._commit(CTX, mesh, groups, points)
        except RuntimeError as exc:
            assert str(exc) == 'UV022 injected update failure', exc
        else:
            raise AssertionError('Failed mesh update must be reported')
        finally:
            mesh.update = update
        assert calls == [False, True], calls
    assert state() == before


def suite():
    main, = CTX.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(10)
    if not main.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == DONE
        yield from range(24)
    area = max((a for a in main.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    with CTX.temp_override(window=main, area=area, region=region):
        fixture()
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from range(20)
    win = next(w for w in CTX.window_manager.windows if w.parent == main)
    uv = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    r = next(r for r in uv.regions if r.type == 'WINDOW')
    xy = dict(x=r.x + r.width // 2, y=r.y + r.height // 2)

    def editor():
        return CTX.temp_override(window=win, area=uv, region=r)

    owners = []
    original = chain.Preview.update
    draw = planar_preview.draw

    def remember(self, context, owner):
        owners.append(owner)
        return original(self, context, owner)

    def trace(kind, coords, color):
        draw(kind, coords, color)
        drawn.add((CTX.area == uv, kind, len(coords)))

    win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from range(4)
    planar_preview.draw = trace
    try:
        for group in RUN:
            REPORT['running'] = group
            save()
            drawn = set()
            with editor():
                prepare(group)
                if group in APPLY:
                    assert bpy.ops.ed.undo_push(message='UV chain fixture') == DONE
                before = state()
                if group in ('rollback', 'noop'):
                    verify_transaction(group, before)
                    REPORT['checks'][group] = dict(unchanged=True)
                    REPORT['completed'].append(group)
                    print('UV_022_PASS', group, flush=True)
                    save()
                    continue
                chain.Preview.update = remember
                try:
                    result = bpy.ops.uv.axismeld_uv_straight_chain('INVOKE_REGION_WIN')
                finally:
                    chain.Preview.update = original
                if group in REJECT:
                    assert result == {'CANCELLED'} and not owners and not planar_preview._open
                    assert state() == before
                    REPORT['checks'][group] = dict(rejected=True)
                else:
                    assert result == {'RUNNING_MODAL'}, result
                    op = owners[0]
                    owners.clear()
                    preview = op._preview
                    handle = preview.cleanup
                    assert handle.alive
            if group not in REJECT:
                yield from range(7)
                with editor():
                    assert (True, 'LINES', 10) in drawn and (True, 'TRIS', 3) in drawn, drawn
                    info = verify_preview(op, group)
                    REPORT['checks'][group] = dict(message=info, draws=sorted(drawn), spacing=op.spacing)
                    assert state() == before
                    if group == 'stale':
                        CTX.edit_object.scale.x = 3.
                        CTX.view_layer.update()
                    if group == 'suspend':
                        planar_preview.suspend()
                        assert not preview.lines and not handle.alive
                    del op
                yield from range(4)
                for value in ('PRESS', 'RELEASE'):
                    win.event_simulate(type='ESC' if group == 'cancel' else 'RET', value=value, **xy)
                    yield from range(5)
                with editor():
                    assert not handle.alive and not planar_preview._open and preview.sample is None
                    assert not preview.lines and not preview.arrow
                    if group in APPLY:
                        target = expected(APPLY[group])
                        payload = tuple((i, target[i]) for i, _ in before[0])
                        assert state() == (payload, before[1]), (group, state(), payload, before)
                        REPORT['checks'][group]['payload'] = payload
                        assert bpy.ops.ed.undo() == DONE
                    else:
                        assert state() == before
                if group in APPLY:
                    yield from range(8)
                    with editor():
                        assert state() == before
                        REPORT['checks'][group]['undo'] = True
            REPORT['completed'].append(group)
            print('UV_022_PASS', group, flush=True)
            save()
    finally:
        planar_preview.draw = draw
    REPORT.pop('running')
    REPORT['passed'] = True
    save()
    print('AXISMELD_022_UV_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        REPORT['failure'] = traceback.format_exc()
        save()
        traceback.print_exc()
        sys.stderr.flush()
        bpy.ops.wm.quit_blender()
    return None


steps = suite()
bpy.app.timers.register(tick, first_interval=1.)
