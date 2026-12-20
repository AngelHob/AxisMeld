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


def _menu_query(api, query):
    yield from api['tap']('F', ctrl=True, count=8)
    for ch in query:
        key = 'SPACE' if ch == ' ' else ch.upper() if ch.isascii() else 'A'
        api['put'](key, unicode=ch)
        api['put'](key, 'RELEASE')
    yield from api['wait'](9)


def _search_selection(api):
    """Press Return and check the operation, including the active selection domain."""
    ctx = bpy.context
    prefs = ctx.preferences.view
    original = prefs.language, prefs.use_translate_interface
    with api['view']():
        active = ctx.active_object
        selected = set(ctx.selected_objects)
        targets = set(ctx.selectable_objects)
        assert ctx.mode == 'OBJECT' and active.type == 'MESH' and selected == {active}
        assert len(targets) > 1 and selected < targets

    try:
        prefs.language, prefs.use_translate_interface = 'zh_HANS', True
        yield from api['wait'](10)
        yield from _menu_query(api, '全选')
        api['grab']('select-objects')
        yield from api['tap']('RET', count=10)
        with api['view']():
            assert ctx.mode == 'OBJECT' and set(ctx.selected_objects) == targets
            api['log']('SEARCH_OBJECTS', len(targets))
            for obj in targets - selected:
                obj.select_set(False)
            ctx.view_layer.objects.active = active
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            assert active.data.total_vert_sel == 0
        yield from api['wait'](8)
        yield from _menu_query(api, 'select all')
        api['grab']('select-vertices')
        yield from api['tap']('RET', count=10)
        with api['view']():
            assert ctx.mode == 'EDIT_MESH' and active.data.total_vert_sel == len(active.data.vertices) > 0
            api['log']('SEARCH_VERTICES', active.data.total_vert_sel)
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            assert ctx.active_object == active and set(ctx.selected_objects) == selected
    finally:
        prefs.language, prefs.use_translate_interface = original


def _search_options(api):
    """Use the command's option alias. Search must never run its main action."""
    from axismeld_r4_channel_cases import _panel_image, _changed

    ctx, win = bpy.context, api['win']
    prefs = ctx.preferences.view
    original = prefs.language, prefs.use_translate_interface
    region = api['loc']()[1]

    def state():
        with api['view']():
            return (win.workspace.session_uid, ctx.mode, ctx.active_object.name,
                    tuple(sorted(o.name for o in ctx.scene.objects)),
                    tuple(sorted(o.name for o in ctx.selected_objects)))

    initial = state()
    try:
        for language, confirm in (('zh_HANS', False), ('en_US', True)):
            prefs.language, prefs.use_translate_interface = language, True
            yield from api['wait'](10)
            baseline = _panel_image(api, region, 'gear-before-' + language)
            yield from _menu_query(api, 'createpolygoncubeoptions')
            results = _panel_image(api, region, 'gear-results-' + language)
            yield from api['tap']('RET', count=10)
            dialog = _panel_image(api, region, 'gear-dialog-' + language)
            assert _changed(results, dialog) > 1200 and _changed(baseline, dialog) > 1200
            assert state() == initial, 'Search ran the body without showing its options'
            yield from api['tap']('RET' if confirm else 'ESC', count=12)
            if confirm:
                with api['view']():
                    obj = ctx.active_object
                    assert len(ctx.scene.objects) == len(initial[3]) + 1 and obj.name not in initial[3]
                    assert obj.type == 'MESH' and len(obj.data.vertices) == 8
                    assert all(isclose(d, 1, abs_tol=1e-5) for d in obj.dimensions), tuple(obj.dimensions)
                    assert bpy.ops.ed.undo() == {'FINISHED'}
                yield from api['wait'](10)
            assert not win.modal_operators and state() == initial
            api['log']('SEARCH_GEAR', language, 'confirm and undo' if confirm else 'escape')
    finally:
        prefs.language, prefs.use_translate_interface = original


def _menu_probe(api):
    from axismeld_r4_channel_cases import _panel_image

    ctx, win = bpy.context, api['win']
    tap = api['tap']
    region = api['loc']()[1]

    def state():
        with api['view']():
            return (ctx.mode, win.workspace.session_uid, tuple(o.session_uid for o in ctx.scene.objects),
                    ctx.active_object.session_uid, tuple(o.session_uid for o in ctx.selected_objects))

    initial = state()

    def search(query, tag='search'):
        yield from _menu_query(api, query)
        image = _panel_image(api, region, tag + '-' + query.replace(' ', '-'))
        yield from tap('ESC', count=7)
        assert not win.modal_operators and state() == initial, query
        return image

    return search


def _search_spacing(api):
    """The command icon and name must not extend past the search popup."""
    import numpy as np
    from axismeld_r4_channel_cases import _panel_image

    prefs = bpy.context.preferences.view
    original = prefs.language, prefs.use_translate_interface
    try:
        for language, query in (('en_US', 'recap'), ('zh_HANS', '全选')):
            prefs.language, prefs.use_translate_interface = language, True
            yield from api['wait'](10)
            search = _menu_probe(api)
            before = _panel_image(api, api['loc']()[1], 'bounds-' + language)
            empty = yield from search('wxzqxz', language)
            hits = yield from search(query, language)
            # Measure the popup using its actual background. Ignore the drop
            # shadow and the first 2 px of antialiasing around the border.
            counts = np.sum(np.max(np.abs(empty - before), axis=2) > .04, axis=0)
            cols = np.flatnonzero(counts > counts.max() * .65)
            assert len(cols) > 200 and cols[-1] + 30 < len(counts), cols
            ink = np.max(np.abs(hits - empty), axis=2) > .10
            inside = np.count_nonzero(ink[:, cols[0]:cols[-1] + 1])
            outside = np.count_nonzero(ink[:, cols[-1] + 3:])
            api['log']('SEARCH_BOUNDS', language, int(cols[0]), int(cols[-1]), inside, outside)
            assert inside > 900 and outside == 0, (language, inside, outside)
    finally:
        prefs.language, prefs.use_translate_interface = original


def _cloud_search(api):
    """Compare native Ctrl-F results to an empty search without accepting a command."""
    import numpy as np
    from axismeld_r4_channel_cases import _changed, _panel_image

    search = _menu_probe(api)
    before = _panel_image(api, api['loc']()[1], 'search-before')
    empty = yield from search('qzxqzxqzx')
    probe = yield from search('zwzwzwzwzwzwzw')
    assert _changed(before, empty) > 2500
    # Locate the text field using two impossible queries. Compare the remaining
    # rows in the same window so the test cannot pass if the popup never opened.
    ys = np.flatnonzero(np.max(np.abs(empty - probe), axis=(1, 2)) > .04)
    assert len(ys) and 5 <= ys[-1] - ys[0] < 32, ys
    rows = np.arange(len(empty))
    outside = (rows < ys[0] - 5) | (rows > ys[-1] + 5)
    local = yield from search('select all')
    found = _changed(local[outside], empty[outside])
    assert found > 180, found
    # The native search is fuzzy. "Create New Job" also finds Backburner and
    # Create Joints. Keep unqualified screenshots, and check the original path
    # when an unrelated command is returned for a leaf alone.
    for group, query in (('', 'flow wedging'), ('flow wedging', 'create new job'),
                         ('flow wedging', 'open job monitor'), ('flow', 'open web monitor'),
                         ('generate', 'character generator'), ('generate', 'recap')):
        current = yield from search(query)
        text = _changed(current[~outside], empty[~outside])
        different = _changed(current[outside], empty[outside])
        api['log']('SEARCH_DELTA', query, text, different, found)
        assert text > 20, query
        if different >= 30 and group:
            path = group + ' ' + query
            qualified = yield from search(path)
            assert _changed(qualified[~outside], current[~outside]) > 20, path
            different = _changed(qualified[outside], empty[outside])
            api['log']('SEARCH_QUALIFIED', path, different)
        assert different < 30, query


def cases():
    return [('entry_roster', _roster), ('entry_menus', _menus), ('entry_capture', _capture),
            ('cloud_ui', _cloud_ui), ('cloud_search', _cloud_search), ('search_spacing', _search_spacing),
            ('search_selection', _search_selection), ('search_options', _search_options)]
