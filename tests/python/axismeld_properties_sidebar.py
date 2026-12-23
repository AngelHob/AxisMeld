# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the ordinary Properties editor and independent 3D sidebar in a Maya layout."""
import os
from pathlib import Path
import sys
import traceback

import bpy
from bl_ui import space_axismeld_dock as dock
from bl_ui.space_properties import tabs_attr_infos, visible_tab_items

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
ART.mkdir(parents=True, exist_ok=True)
prefs = bpy.context.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = prefs.view.show_tooltips = False
prefs.view.language = 'en_US'


def wait(count=6):
    for _ in range(count):
        yield


def region(area, kind='WINDOW'):
    return next(r for r in area.regions if r.type == kind)


def pointer(value):
    return value.as_pointer() if value else None


def geometry(win):
    return [(a.as_pointer(), a.type, a.x, a.y, a.width, a.height) for a in win.screen.areas]


panels = {}


def record_panel(context):
    return (pointer(context.area), pointer(context.region), pointer(context.space_data),
            any(a == context.area for a in context.screen.areas), pointer(context.object))


class OBJECT_PT_sidebar_probe(bpy.types.Panel):
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = 'object'
    bl_label = 'Object Extension'
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls, context):
        return isinstance(context.space_data, bpy.types.SpaceProperties) and context.object is not None

    def draw(self, context):
        self.layout.prop(context.object, 'name', text='Object Extension')
        panels['object'] = record_panel(context)


class VIEW3D_PT_sidebar_probe(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plugin Test'
    bl_label = 'Viewport Extension'

    def draw(self, context):
        self.layout.prop(context.space_data, 'show_gizmo')
        panels['view'] = record_panel(context)


def shot(win, view, name):
    path = ART / (name + '.png')
    with bpy.context.temp_override(window=win, area=view, region=region(view)):
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    print('SCREENSHOT', path, flush=True)


def observe(draws):
    # Collect fresh evidence after the WINDOW region has drawn, independent of the timer context.
    ctx = bpy.context
    key = ctx.space_data.context
    draws[pointer(ctx.area)] = (
        key, pointer(ctx.region), pointer(ctx.scene),
        pointer(ctx.texture_user) if key in {'MODIFIER', 'TEXTURE'} else None,
        pointer(ctx.texture) if key in {'MODIFIER', 'TEXTURE'} else None,
        pointer(ctx.strip) if key.startswith('STRIP') else None,
    )


def check_buttons(win, view, props, nav, ui):
    """Observe the real UI draw and execute the captured operators in their source window."""
    original = dock._dock_button
    buttons = {}

    def record(cell, context, area, token, page, icon, current):
        class Cell:
            context_string_set = cell.context_string_set

            def operator(self, identifier, **kwargs):
                self.op = cell.operator(identifier, **kwargs)
                self.active = kwargs['depress']
                return self.op

        proxy = Cell()
        original(proxy, context, area, token, page, icon, current)
        op = proxy.op
        buttons[context.area.type, page] = (dict(page=op.page, token=op.token, detached=op.detached,
                                                  paired=op.paired), proxy.active, icon, pointer(area))

    def read_buttons():
        buttons.clear()
        props.tag_redraw()
        for area in win.global_areas:
            if area.type == 'TOPBAR':
                area.tag_redraw()
        yield from wait()
        assert set(buttons) == {('TOPBAR', 'Tool'), ('TOPBAR', 'Attribute Editor'),
                                ('PROPERTIES', 'Modeling Toolkit')}, buttons
        assert all(item[3] == pointer(view) for item in buttons.values()), buttons

    def press(owner, page):
        data, active, icon, _ = buttons[owner, page]
        print('PRESS', owner, page, icon, active, flush=True)
        area, target = (props, nav) if owner == 'PROPERTIES' else (view, region(view))
        with bpy.context.temp_override(window=win, area=area, region=target):
            assert bpy.ops.screen.axismeld_dock_page('EXEC_DEFAULT', False, **data) == {'FINISHED'}
        yield from wait(15)
        yield from read_buttons()

    dock._dock_button = record
    try:
        yield from read_buttons()
        icons = {item[2] for key, item in buttons.items() if key[0] == 'PROPERTIES'}
        assert len(icons) == 1 and 'OPTIONS' not in icons and icons.isdisjoint(icon for _, _, icon in tabs_attr_infos)
        assert view.axismeld_outliner_tool and not view.axismeld_outliner_tool_active
        tool = ('TOPBAR', 'Tool')
        assert buttons[tool][0]['paired'] and not buttons[tool][0]['detached'] and not buttons[tool][1]
        yield from press(*tool)
        assert view.axismeld_outliner_tool_active and buttons[tool][1]
        yield from press(*tool)
        assert not view.axismeld_outliner_tool_active and not buttons[tool][1]
        assert any(a.type == 'OUTLINER' for a in win.screen.areas)
        assert not view.spaces.active.show_region_ui
        for page in ('Modeling Toolkit',):
            yield from press('PROPERTIES', page)
            assert view.spaces.active.show_region_ui and ui.active_panel_category == page
            assert buttons['PROPERTIES', page][1] and props.spaces.active.context == 'OBJECT'
            shot(win, view, page.replace(' ', '-'))
            yield from press('PROPERTIES', page)
            assert not view.spaces.active.show_region_ui and not buttons['PROPERTIES', page][1]
    finally:
        dock._dock_button = original


def check_visibility(win, props, other):
    from bl_ui import space_axismeld_workspaces as ws
    from axismeld import workspace_exchange
    space = props.spaces.active
    body = region(props)
    ctx = bpy.context

    def override():
        return ctx.temp_override(window=win, area=props, region=body)

    def refresh():
        props.tag_redraw()
        yield from wait(10)

    def unavailable(key):
        with override():
            try:
                space.context = key
            except TypeError:
                return
        raise AssertionError('Unavailable context could be activated: ' + key)

    def snapshot():
        screen = ws._capture_screen(ctx, win)
        workspace_exchange._screen(screen)
        return screen['areas'][list(win.screen.areas).index(props)]['spaces'][0]

    with override():
        items = visible_tab_items(ctx)
        assert items[0][0] == 'show_properties_common' and items[1:] == tabs_attr_infos[1:]
    assert space.show_properties_common
    original = {key: getattr(space, key) for key, _, _ in tabs_attr_infos}
    space.show_properties_tool = True
    yield from refresh()
    unavailable('TOOL')
    with override():
        space.context = 'AXISMELD_CHANNEL'
    yield from refresh()
    before = snapshot()
    assert before['common_page'] and before.get('common_visible', True)
    nav = region(props, 'NAVIGATION_BAR')
    for alignment in ('LEFT', 'RIGHT'):
        with ctx.temp_override(window=win, area=props, region=nav):
            assert bpy.ops.screen.region_flip() == {'FINISHED'}
        yield from refresh()
        assert nav.alignment == alignment and space.context == 'AXISMELD_CHANNEL'
        unavailable('TOOL')
        flipped = snapshot()
        assert flipped['common_page'] and flipped['navigation_right'] == (alignment == 'RIGHT')
    space.show_properties_common = False
    yield from refresh()
    assert space.context == 'RENDER', space.context
    unavailable('AXISMELD_CHANNEL')
    hidden = snapshot()
    assert not hidden['common_visible'] and hidden['properties_visible_tabs'] == before['properties_visible_tabs']
    assert hidden['properties_tool']
    for key, _, _ in items:
        setattr(space, key, False)
    yield from refresh()
    assert len(space.tab_search_results) == 0
    shot(win, props, 'All-hidden')
    space.show_properties_common = True
    yield from refresh()
    assert space.context == 'AXISMELD_CHANNEL'
    space.show_properties_object = True
    yield from refresh()
    with override():
        space.search_filter = 'Object Extension'
    yield from refresh()
    assert space.context == 'OBJECT' and any(space.tab_search_results)
    space.show_properties_object = False
    yield from refresh()
    assert space.context == 'AXISMELD_CHANNEL'
    with override():
        space.search_filter = ''
    space.show_properties_object = True
    space.pin_id = other
    space.use_pin_id = True
    panels.clear()
    yield from refresh()
    assert space.context == 'OBJECT' and space.pin_id == other
    unavailable('AXISMELD_CHANNEL')
    assert panels['object'][-1] == pointer(other) and win.view_layer.objects.active != other
    for enabled in (False, True):
        space.show_properties_common = enabled
        yield from refresh()
        assert space.context == 'OBJECT' and space.pin_id == other
    space.pin_id = None
    yield from refresh()
    assert space.context == 'AXISMELD_CHANNEL'
    for key, value in original.items():
        setattr(space, key, value)
    yield from refresh()
    print('PROPERTIES_VISIBILITY_OK', hidden['properties_visible_tabs'], flush=True)


def suite(draws):
    win = bpy.context.window
    manager = bpy.context.window_manager
    scene = win.scene
    if not win.workspace.get('axismeld_maya_layout'):
        native = next(a for a in win.screen.areas if a.type == 'PROPERTIES')
        editor = native.spaces.active
        original, shown = editor.context, editor.show_properties_tool
        editor.show_properties_tool = True
        native.tag_redraw()
        yield from wait()
        with bpy.context.temp_override(window=win, area=native, region=region(native)):
            assert visible_tab_items(bpy.context) == tabs_attr_infos
            editor.context = 'TOOL'
        yield from wait()
        assert editor.context == 'TOOL'
        editor.context = original
        editor.show_properties_tool = shown
        yield from wait()
        print('PROPERTIES_NATIVE_TOOL_OK', flush=True)
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(22)
    maya = win.workspace
    assert maya.get('axismeld_maya_layout')
    view, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    props, = [a for a in win.screen.areas if a.type == 'PROPERTIES']
    space = props.spaces.active
    body = region(props)
    nav = region(props, 'NAVIGATION_BAR')
    assert isinstance(space, bpy.types.SpaceProperties) and region(props, 'HEADER').height > 1
    assert props.x >= view.x + view.width - 2 and body.width > 80 and body.height > 100
    assert nav.alignment == 'RIGHT' and nav.width > 1 and nav.x >= body.x + body.width - 2
    assert not view.spaces.active.show_region_ui
    ui = region(view, 'UI')
    keys = {item.identifier for item in space.bl_rna.properties['context'].enum_items_static if item.identifier}
    filters = {name for name, _, _ in tabs_attr_infos}
    assert len(keys) == 22 and 'AXISMELD_CHANNEL' in keys and len(filters) == 21 and 'TOOL' in keys
    assert space.context == 'AXISMELD_CHANNEL', space.context
    header = region(props, 'HEADER')
    assert header.alignment == 'TOP' and abs(header.y + header.height - props.y - props.height) <= 2
    print('PROPERTIES_NATIVE_HEADER', header.y, header.height, props.y, props.height, flush=True)
    shot(win, view, 'Common')
    keys.remove('AXISMELD_CHANNEL')
    assert {name for name in filters if not getattr(space, name)} == {'show_properties_tool'}
    baseline = geometry(win)
    seen = set()

    def unchanged():
        assert list(manager.windows) == [win] and win.scene == scene and win.workspace == maya
        assert geometry(win) == baseline, (baseline, geometry(win))
        assert not any(a.type == 'PROPERTIES' for a in win.global_areas)

    def refresh():
        view.tag_redraw()
        props.tag_redraw()
        yield from wait()

    def page(key):
        print('SELECT', key, 'from', space.context, flush=True)
        draws.clear()
        panels.clear()
        with bpy.context.temp_override(window=win, area=props, region=body):
            assert bpy.context.space_data == space and any(a == props for a in bpy.context.screen.areas)
            space.context = key
        yield from refresh()
        unchanged()
        assert space.context == key, (key, space.context)
        drawn = draws.get(pointer(props))
        assert drawn and drawn[:3] == (key, pointer(body), pointer(scene)), (key, drawn)
        if key == 'OBJECT':
            assert panels.get('object') == (pointer(props), pointer(body), pointer(space), True, pointer(mesh)), panels
        if key == 'TEXTURE':
            assert drawn[3:5] == (pointer(displace), pointer(texture)), (key, drawn, displace.name)
        if key.startswith('STRIP'):
            assert drawn[5] == pointer(strip), (key, drawn)
        if key in {'RENDER', 'MODIFIER', 'TEXTURE', 'SHADERFX', 'BONE_CONSTRAINT', 'STRIP_MODIFIER'}:
            shot(win, view, key)
        if key != 'TOOL':
            seen.add(key)
        print('DRAWN', key, body.x, body.y, body.width, body.height, drawn, flush=True)

    layer = win.view_layer
    mesh = layer.objects.active
    assert mesh.type == 'MESH'
    layer.active_layer_collection = layer.layer_collection.children[0]
    yield from refresh()
    for key in ('RENDER', 'OUTPUT', 'VIEW_LAYER', 'SCENE', 'COMPOSITOR', 'WORLD', 'COLLECTION',
                'OBJECT', 'CONSTRAINT', 'DATA', 'MATERIAL', 'PARTICLES', 'PHYSICS', 'MODIFIER'):
        yield from page(key)

    displace = mesh.modifiers.new('Sidebar Displace', 'DISPLACE')
    texture = bpy.data.textures.new('Sidebar texture', type='CLOUDS')
    displace.texture = texture
    displace.strength = 0.25
    layer.update()
    draws.clear()
    yield from refresh()
    refreshed = draws[pointer(props)]
    print('TEXTURE USER after redraw', refreshed, 'expected', pointer(displace), pointer(texture), flush=True)
    assert refreshed[0] == 'MODIFIER'
    yield from page('TEXTURE')

    with bpy.context.temp_override(window=win, area=view, region=region(view)):
        assert bpy.ops.object.armature_add() == {'FINISHED'}
    arm = layer.objects.active.data
    arm.bones.active = arm.bones[0]
    yield from refresh()
    yield from page('BONE')
    yield from page('BONE_CONSTRAINT')

    gp = bpy.data.objects.new('Sidebar strokes', bpy.data.grease_pencils.new('Sidebar strokes'))
    layer.active_layer_collection.collection.objects.link(gp)
    layer.objects.active = gp
    gp.select_set(True)
    yield from refresh()
    yield from page('SHADERFX')

    layer.objects.active = mesh
    mesh.select_set(True)
    maya.sequencer_scene = scene
    ed = scene.sequence_editor_create()
    strip = ed.strips.new_effect('Sidebar color', type='COLOR', channel=1, frame_start=1, length=15)
    ed.active_strip = strip
    yield from refresh()
    yield from page('STRIP')
    yield from page('STRIP_MODIFIER')
    assert seen == keys - {'TOOL'}, sorted(seen)

    yield from check_visibility(win, props, gp)
    yield from page('OBJECT')
    yield from check_buttons(win, view, props, nav, ui)
    unchanged()
    view.spaces.active.show_region_ui = True
    view.tag_redraw()
    yield from wait(15)
    assert not space.show_properties_tool and ui.width > 80
    try:
        ui.active_panel_category = 'Channel Box'
    except TypeError:
        pass
    else:
        raise AssertionError('Channel Box duplicated in regular 3D sidebar')
    for key in sorted(keys):
        try:
            ui.active_panel_category = 'AXProps.' + key
        except TypeError:
            continue
        raise AssertionError('Unexpected Properties proxy in VIEW_3D: ' + key)
    ui.active_panel_category = 'Plugin Test'
    yield from page('OBJECT')
    assert ui.active_panel_category == 'Plugin Test'
    assert panels.get('view') == (pointer(view), pointer(ui), pointer(view.spaces.active), True, pointer(mesh)), panels
    shot(win, view, 'Native-plugins')
    print('AXISMELD_PROPERTIES_SIDEBAR_PASS', len(seen), sorted(seen), flush=True)


draws = {}
for cls in (OBJECT_PT_sidebar_probe, VIEW3D_PT_sidebar_probe):
    bpy.utils.register_class(cls)
handler = bpy.types.SpaceProperties.draw_handler_add(observe, (draws,), 'WINDOW', 'POST_PIXEL')
steps = suite(draws)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.types.SpaceProperties.draw_handler_remove(handler, 'WINDOW')
        for cls in (VIEW3D_PT_sidebar_probe, OBJECT_PT_sidebar_probe):
            bpy.utils.unregister_class(cls)
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
