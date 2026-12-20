# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check installed commands separately from live menu opening and editing."""

import json
from math import isclose

import bpy


def _roster(api):
    from axismeld.modeling_registry import SPECS

    ops = {}
    errors, dynamic = [], set()
    calls = parameters = enums = 0
    for key, spec in SPECS.items():
        for call in spec.calls:
            calls += 1
            name = call.operator
            if name not in ops:
                category, operation = name.split('.')
                try:
                    ops[name] = getattr(getattr(bpy.ops, category), operation).get_rna_type()
                except (KeyError, AttributeError, RuntimeError):
                    ops[name] = None
            if ops[name] is None:
                errors.append((key, name, 'operator is missing'))
                continue
            for field, value in call.kwargs:
                parameters += 1
                prop = ops[name].properties.get(field)
                if prop is None:
                    errors.append((key, name, 'missing parameter', field))
                    continue
                if prop.type != 'ENUM':
                    continue
                items = {item.identifier for item in prop.enum_items_static if item.identifier}
                if not items:
                    dynamic.add((name, field))
                    continue
                enums += 1
                values = value if isinstance(value, (set, frozenset, tuple, list)) else (value,)
                if not items.issuperset(values):
                    errors.append((key, name, field, repr(value), sorted(items)))
    counts = dict(commands=len(SPECS), calls=calls, operators=len(ops),
                  parameters=parameters, static_enums=enums)
    api['log']('INSTALLED_RNA', counts, 'dynamic', len(dynamic), 'issues', len(errors))
    (api['root'] / 'roster.json').write_text(
        json.dumps(dict(**counts, dynamic=sorted(dynamic), issues=errors), indent=2), encoding='utf8')
    assert errors == [], errors[:8]
    with api['view']():
        space = bpy.context.space_data
        assert isclose(space.axismeld_fog_end, 100)
        assert isclose(space.axismeld_fog_density, .1, abs_tol=1e-6)
        assert tuple(space.axismeld_fog_color) == (.5, .5, .5, 1)
        assert 'axismeld_playblast_lines' in bpy.ops.render.opengl.get_rna_type().properties
        assert bpy.ops.outliner.axismeld_select_brushes.get_rna_type()
    yield from api['wait'](2)


def _walk(nodes):
    for node in nodes:
        yield node
        if node.get('options'):
            yield node['options']
        yield from _walk(node.get('children', ()))


def _capture(api):
    from axismeld import hotbox_runtime
    ctx = bpy.context
    prefs = ctx.preferences.view
    previous = prefs.language, prefs.use_translate_interface
    try:
        for language in ('en_US', 'zh_HANS'):
            prefs.language = language
            prefs.use_translate_interface = True
            yield from api['wait'](6)
            with api['view']():
                for mode, settings in (('space', {}), ('direct', dict(include_workflows=False)),
                                       ('components', dict(include_workflows=False, component_actions=True))):
                    data = hotbox_runtime.snapshot(ctx, **settings).encode('utf8')
                    (api['root'] / (mode + '-' + language + '.json')).write_bytes(data)
                    api['log']('CAPTURE', mode, language, len(data))
    finally:
        prefs.language, prefs.use_translate_interface = previous


def _menus(api):
    from axismeld import hotbox_runtime
    from axismeld_cloud_retirement_test import REMOVED

    ctx, win = bpy.context, api['win']
    put, wait = api['put'], api['wait']
    prefs = ctx.preferences.view
    previous = prefs.language, prefs.use_translate_interface

    def selection():
        with api['view']():
            return (ctx.mode, ctx.active_object.session_uid,
                    sorted(obj.session_uid for obj in ctx.selected_objects))

    initial = selection()
    assert initial[0] == 'OBJECT' and initial[2]
    try:
        for language in ('en_US', 'zh_HANS'):
            prefs.language = language
            prefs.use_translate_interface = True
            yield from wait(10)
            api['grab']('startup-' + language)
            with api['view']():
                for space in (True, False):
                    menus = json.loads(hotbox_runtime.snapshot(ctx, include_workflows=space))['menus']
                    rows = {row['id']: row for row in _walk(menus)}
                    assert not REMOVED.intersection(rows)
                    assert not {'generate.character_generator', 'generate.recap'}.intersection(
                        row.get('command') for row in rows.values())
                    assembly = rows['maya.common.create.scene_assembly']['children']
                    commands = {row.get('command') for row in _walk(assembly)}
                    assert commands >= {'object.assembly_reference', 'object.assembly_definition',
                                        'object.assembly_definition.options'}, assembly
                    held = rows['maya.common.windows.animation_editors.motionmaker_editor']
                    assert not held['enabled'] and not held['command'] and held['reason'], held
                    assert rows['context.modeling_object_menu']['children']
                    assert rows['context.component_menu']['children']
                    assert rows['maya.modeling.generate.paint_effects_tool']['command'] == 'generate.paint_effects_tool'
                    api['log']('LIVE_MENUS', language, space, len(rows), held['reason'])
            for key in ('SPACE', 'RIGHTMOUSE'):
                point = api['mid']()
                put('MOUSEMOVE', 'NOTHING', point)
                yield from wait(3)
                put(key, 'PRESS', point)
                yield from wait(14)
                active = {op.bl_idname for op in win.modal_operators}
                assert 'VIEW3D_OT_axismeld_hotbox' in active, (key, language, active)
                api['grab'](key.lower() + '-' + language)
                put('ESC', 'PRESS', point)
                put('ESC', 'RELEASE', point)
                put(key, 'RELEASE', point)
                yield from wait(8)
                assert not win.modal_operators and selection() == initial, (key, language, selection())
    finally:
        prefs.language, prefs.use_translate_interface = previous


def _cloud_ui(api):
    from axismeld_cloud_retirement_test import REMOVED, RETIRED, walk
    from bl_ui import space_axismeld_layout as layout, space_axismeld_menubar as bar
    from bl_ui import space_axismeld_shelf as shelf

    ctx, win = bpy.context, api['win']
    put, wait = api['put'], api['wait']

    def state():
        with api['view']():
            view = ctx.space_data.region_3d
            return (win.workspace.session_uid, win.screen.session_uid, ctx.mode,
                    win.scene.session_uid, ctx.active_object.session_uid,
                    tuple(obj.session_uid for obj in ctx.selected_objects),
                    view.view_perspective, tuple(view.view_location), tuple(view.view_rotation),
                    view.view_distance, ctx.space_data.lens)

    initial = state()
    for key, mode in (('F2', 'MODELING'), ('F3', 'RIGGING'), ('F4', 'ANIMATION'),
                      ('F5', 'FX'), ('F6', 'RENDERING'), ('F2', 'MODELING')):
        yield from api['tap'](key, count=10)
        with api['view']():
            assert ctx.window_manager.axismeld_viewport_menus == mode
            assert layout._top_menu_set(ctx) == mode
            roots = bar._CATALOG['sets'][mode]
            ids = {n['id'] for n in walk(bar._NODES[root] for root in roots)}
            assert not REMOVED.intersection(ids)
            assert 'menubar.help' in roots and 'menubar.cache' in roots
            assert not {'#' + name for name in RETIRED}.intersection(shelf._ALLOWED)
        assert state() == initial, (key, state(), initial)
        api['log']('MENU_SET', key, mode, len(ids))
        api['grab']('retired-' + mode)

    prefs = ctx.preferences.view
    original = prefs.language, prefs.use_translate_interface
    try:
        prefs.language, prefs.use_translate_interface = 'zh_HANS', True
        yield from wait(8)
        x, y = api['mid']()
        # Bottom-right root in the 1x General modeling layout.
        target = (x + 144, y - 76)
        put('SPACE', 'PRESS', (x, y))
        yield from wait(14)
        put('MOUSEMOVE', 'NOTHING', target)
        yield from wait(10)
        put('LEFTMOUSE', 'PRESS', target)
        yield from wait(12)
        assert any(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in win.modal_operators)
        api['grab']('generate-zh_HANS')
        for key, value in (('ESC', 'PRESS'), ('ESC', 'RELEASE'), ('LEFTMOUSE', 'RELEASE'), ('SPACE', 'RELEASE')):
            put(key, value, target)
            yield from wait(2)
        yield from wait(6)
        assert not win.modal_operators and state() == initial
    finally:
        prefs.language, prefs.use_translate_interface = original


def cases():
    return [('entry_roster', _roster), ('entry_menus', _menus), ('entry_capture', _capture),
            ('cloud_ui', _cloud_ui)]
