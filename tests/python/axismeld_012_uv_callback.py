# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private background build. Exercise the UV callback pair with real edit meshes and no graphics."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from types import SimpleNamespace as Bag
from unittest.mock import Mock, patch

import bmesh
import bpy
from axismeld.uv_editor import display, navigation, overlay

assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
out = Path(os.environ['AXISMELD_TEST_ARTIFACTS']) / 'uv-callback-012.json'


def exercise(obj, size, split):
    bm = bmesh.from_edit_mesh(obj.data)
    layer = bm.loops.layers.uv.active
    if split:
        for face in bm.faces:
            for i, loop in enumerate(face.loops):
                loop[layer].uv = ((0, 0), (1, 0), (1, 1), (0, 1))[i]
    fields = Bag(hud_reversed=False, hud_overlap=False, hud_used=False, hud_shells=False,
                 border_color=(1, 1, 1), border_width=1)
    space = Bag(type='IMAGE_EDITOR', uv_editor=Bag(show_faces=False, show_stretch=False))
    area = Bag(type='IMAGE_EDITOR', ui_type='UV')
    win = Bag(screen=Bag(areas=[area]))
    ctx = Bag(mode='EDIT_MESH', tool_settings=bpy.context.tool_settings,
              window_manager=Bag(axismeld_uv_fields=fields, windows=[win]),
              preferences=Bag(system=Bag(ui_scale=1), view=Bag(use_axismeld_blender_ui=False)),
              window=win, area=area, region=Bag(as_pointer=lambda: 1),
              objects_in_mode_unique_data=(obj,), space_data=space)
    settings = dict(border=True, stats=True)
    slots = {}

    def add(callback, args, kind, phase):
        assert kind == 'WINDOW'
        slots[phase] = callback, args
        return phase

    def fire(phase):
        callback, args = slots[phase]
        callback(*args)

    def view():
        fire('POST_VIEW')

    def hud():
        fire('POST_PIXEL')

    ui = Bag(draw_handler_add=add, draw_handler_remove=lambda key, _: slots.pop(key))
    api = Bag(context=ctx, app=Bag(timers=Mock(), handlers=Bag(load_pre=[], depsgraph_update_post=[])))
    with ExitStack() as stack:
        stack.enter_context(patch.multiple(
            display, bpy=api, SpaceImageEditor=ui, _states={(1, 2, 3): settings}, _handlers=[],
            _id=lambda *_: (1, 2, 3), _bounds=lambda *_: (0, 0, 1, 1),
            in_editor=lambda _: True, _previewable=lambda _: True, _lines=lambda *_: None,
            t=lambda _, text, zh: text, _save_hooks=lambda _: None))
        stack.enter_context(patch.object(display.image_view, 'prune', lambda _: None))
        stack.enter_context(patch.object(navigation, 'visible_bounds', lambda _: (0, 0, 500, 500)))
        stack.enter_context(patch.object(overlay, 'edge_color', lambda _: (1, 1, 1, 1)))
        text = Mock()
        stack.enter_context(patch.dict(sys.modules, blf=text))
        display._sync(ctx)
        pending, = slots['POST_VIEW'][1]
        assert slots['POST_PIXEL'][1][0] is pending
        start = perf_counter()
        view()
        hud()
        cold = 1000 * (perf_counter() - start)
        assert not pending and settings['cache'][2][2][1] == len(bm.faces)
        label = text.draw.call_args
        measured = [[], []]
        for i in range(14):
            start = perf_counter()
            view()
            assert len(pending) == 1
            # Drop the handoff on alternate samples to force the original validation.
            if not i % 2:
                pending.clear()
            hud()
            measured[i % 2].append((perf_counter() - start) * 1000)
            assert text.draw.call_args == label and not pending
        result = dict(faces=len(bm.faces), split=split, build_ms=cold,
                      before_ms=median(measured[0]), paired_ms=median(measured[1]),
                      max_before_ms=max(measured[0]), max_paired_ms=max(measured[1]))
        if size == 32 and split:
            with patch.object(display, '_borders_current', wraps=display._borders_current) as probe:
                view()
                hud()
                assert probe.call_count == 1
                hud()
                assert probe.call_count == 2
                view()
                ctx.region.as_pointer = lambda: 2
                hud()
                assert probe.call_count == 4
                view()
                old = settings['cache']
                settings['cache'] = tuple(list(old))
                hud()
                assert probe.call_count == 6
                view()
                display.invalidate_geometry()
                hud()
                assert settings['cache'] is not old and not pending
                view()
                with patch.object(display, '_lines', side_effect=ValueError):
                    try:
                        view()
                    except ValueError:
                        assert not pending
                    else:
                        raise AssertionError('Expected interrupted drawing')
            bm.faces.ensure_lookup_table()
            for face in bm.faces:
                for loop in face.loops:
                    loop.uv_select_edge = False
            a, b = tuple(bm.faces[0].loops)[:2]
            a.uv_select_edge = True
            view()
            hud()
            first = settings['cache'][2][0][1]
            a.uv_select_edge = False
            b.uv_select_edge = True
            view()
            hud()
            second = settings['cache'][2][0][1]
            assert len(first) == len(second) == 2 and first != second
            view()
            ctx.tool_settings.uv_select_mode = 'VERTEX'
            hud()
            assert not pending and not settings['cache'][1]
            ctx.tool_settings.uv_select_mode = 'EDGE'
            result['single_use_and_invalidation'] = True
        display._remove_handlers()
        assert not slots
        return result


def main():
    tools = bpy.context.tool_settings
    tools.use_uv_select_sync = False
    tools.uv_select_mode = 'EDGE'
    rows = []
    for size in (32, 128, 224):
        for split in (False, True):
            bpy.ops.mesh.primitive_grid_add(x_subdivisions=size, y_subdivisions=size, calc_uvs=True)
            obj = bpy.context.active_object
            bpy.ops.object.mode_set(mode='EDIT')
            rows.append(exercise(obj, size, split))
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.data.objects.remove(obj, do_unlink=True)
    out.write_text(json.dumps(rows, indent=2), encoding='utf8')
    print('AXISMELD_UV_CALLBACK_012_PASS', rows)


main()
