# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the two workspace launchers in an isolated Maya-style window."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_monitor_runner import isolated_environment, run_private
    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--menu-only', action='store_true')
    parser.add_argument('--controls', nargs='+', choices=('bars', 'toolbox', 'settings', 'lights',
                                                         'timeline', 'group', 'side', 'shade', 'camera',
                                                         'filters', 'through', 'panels', 'panel_stroke',
                                                         'lock', 'masks', 'display_keys', 'repeat', 'repeat_transform',
                                                         'open_pref', 'open_editors', 'open_outliner', 'quick',
                                                         'quick_pick', 'arrange', 'gate', 'create_lights',
                                                         'frame_hierarchy', 'transform_options', 'vertex_dots',
                                                         'view_step', 'view_split', 'tool_source',
                                                         'prefix', 'vertex_size', 'vertex_apply',
                                                         'fly', 'walk', 'nav_cancel',
                                                         'camera_cycle', 'camera_from', 'camera_ortho', 'camera_duplicate',
                                                         'panel_copy',
                                                         'shading_details',
                                                         'pmp_copy',
                                                         'pmp_density',
                                                         'aim', 'camera_attrs',
                                                         'loop_steps', 'fit_curve',
                                                         'view_axis', 'view_face',
                                                         'track', 'tumble', 'roll', 'dolly', 'zoom_box',
                                                         'view_menu',
                                                         'pane_layouts', 'contiguous', 'snap_points', 'pane_menu',
                                                         'boolean_split', 'image_plane', 'image_movie', 'panel_maps',
                                                         'solid_colors', 'three_panes', 'surface_cut',
                                                         'view_manage',
                                                         'poly_extra',
                                                         'gear_adjust', 'next_panes',
                                                         'two_points', 'three_points', 'plate_attrs', 'attr_cells'))
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    exe, script = args.blender.resolve(strict=True), Path(__file__).resolve()
    env = isolated_environment(root)
    if args.controls:
        env['AXM_CONTROLS'] = ' '.join(args.controls)
        if 'image_movie' in args.controls:
            import subprocess
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                            'testsrc2=size=64x48:rate=4', '-frames:v', '4', '-c:v', 'mjpeg',
                            str(root / 'plate.avi')], check=True, timeout=15)
    if args.menu_only:
        env['AXM_MENU_ONLY'] = '1'
    command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-border', '--window-geometry', '20', '20',
               '1920', '1017', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    info = run_private(command, env, log, timeout=85)
    text = log.read_text('utf8', errors='replace')
    print(text[-1250:])
    assert info['returncode'] == info['foreground'] == 0 and info['samples'] > 0
    assert text.rstrip().endswith('Blender quit') and 'WORKSPACE_MENU_OK' in text.splitlines()
    assert 'Traceback' not in text and 'BLI_assert' not in text


assert __debug__
sys.path.insert(0, str(Path(__file__).resolve().parent))
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import blf
from axismeld_hotbox_geometry_fixture import primary_titles, native_fixture_surface, native_page
from axismeld import hotbox_runtime as runtime
from axismeld.workflows.workspaces import WORKSPACE_MENU
from bl_ui import space_axismeld_menubar as bar, space_axismeld_workspaces as ws

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
ctx = bpy.context


def wait(n=7):
    for _ in range(n):
        yield


def window_state(win, selected):
    assert not ws._pending and ws._checked_preset(ctx) == selected
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with ctx.temp_override(window=win, area=area, region=region):
        menus = json.loads(runtime.snapshot(ctx))['menus']
        assert runtime.dispatch(ctx, 'workspace.delete_current_workspace') == {'CANCELLED'}
    windows = next(n for group in menus for n in group['children'] if n['id'] == 'common.windows')
    menu = next(n for n in windows['children'] if n['id'] == WORKSPACE_MENU)
    presets = {n['id'].split('.')[-1]: n['checked'] for n in menu['children']
               if n.get('indicator') == 'radio' and n['enabled']}
    assert set(presets) == {'general', 'modeling_standard', 'uv_editing', 'animation', 'rigging',
                            'fx', 'rendering_standard'}, presets
    assert sum(presets.values()) == 1 and presets[{'GENERAL': 'general', 'MODELING': 'modeling_standard'}[selected]]
    return region, menus, windows, menu


def page(anchor, entries, bounds, target):
    indicator = any(n.get('indicator') for n in entries)
    widths = {}
    for n in entries:
        extra = 0 if n['kind'] == 'separator' else 20 + 20*indicator
        if n['kind'] != 'menu' and n['children']:
            extra += 24
        label = n['label']
        widths[label] = max(widths.get(label, 0), blf.dimensions(0, label)[0]+extra)
    rows = native_page(anchor, [n['label'] for n in entries], widths.__getitem__, bounds,
                       submenu_indices=[i for i, n in enumerate(entries) if n['kind'] == 'menu'])
    return next(rect for n, rect in zip(entries, rows['items']) if n['id'] == target)


def point(rect):
    x, y, w, h = rect
    return int(x+w/2), int(y+h/2)


def window_controls(win, cases):
    from axismeld import menubar_runtime as menu
    from bl_ui import space_time
    workspace = win.workspace

    def area_region(kind='VIEW_3D', region_type='WINDOW'):
        a = next(a for a in win.screen.areas if a.type == kind and
                 (kind != 'VIEW_3D' or a.axismeld_active_view_region))
        return a, next(r for r in a.regions if r.type == region_type)

    def tool_tab(source):
        assert source.axismeld_outliner_tool and source.axismeld_active_view_region
        group, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and
                  any(s.type == 'OUTLINER' for s in a.spaces))
        assert group != source and not group.axismeld_active_view_region
        panel, = (r for r in group.regions if r.type == 'UI' and r.width > 1 and r.height > 1)
        with ctx.temp_override(window=win, area=group, region=panel):
            assert group.axismeld_tool_source() == source
        return group.as_pointer(), group.spaces.active.as_pointer()

    def fold_outliner():
        # Start with a visible, uniquely identified dock. A missed click cannot pass
        # merely because the original number of windows happened to stay unchanged.
        out, = [a for a in win.screen.areas if a.type == 'OUTLINER']
        identity = out.as_pointer(), out.spaces.active.as_pointer()
        dimensions = out.width, out.height
        windows = {w.as_pointer() for w in ctx.window_manager.windows}
        search = out.spaces.active.filter_text
        out.spaces.active.filter_text = 'Cube'
        with ctx.temp_override(window=win, area=out):
            assert bpy.ops.screen.axismeld_dock(action='TOGGLE') == {'FINISHED'}
        yield from wait(10)
        assert out.width < dimensions[0] // 2 or out.height < dimensions[1] // 2, (dimensions, out.width, out.height)
        print('OUTLINER_FOLDED', identity, dimensions, (out.width, out.height), flush=True)

        def restored():
            assert {w.as_pointer() for w in ctx.window_manager.windows} == windows
            current, = [a for a in win.screen.areas if a.type == 'OUTLINER']
            assert (current.as_pointer(), current.spaces.active.as_pointer()) == identity
            assert (current.width, current.height) == dimensions, (dimensions, current.width, current.height)
            assert current.spaces.active.filter_text == 'Cube'
            current.spaces.active.filter_text = search
            print('OUTLINER_RESTORED', identity, dimensions, flush=True)
        return restored

    def invoke(key, hot=False):
        area, region = area_region()
        with ctx.temp_override(window=win, area=area, region=region):
            if hot:
                return runtime.dispatch(ctx, key)
            token = menu.source_token(ctx)
            assert menu.available(ctx, 'command', key, token)[0], key
            return menu.run(ctx, 'command', key, token)

    def check(keys, enabled=True):
        area, region = area_region()
        with ctx.temp_override(window=win, area=area, region=region):
            rows = json.loads(runtime.snapshot(ctx))['menus']
            token = menu.source_token(ctx)
            windows = next(n for group in rows for n in group['children'] if n['id'] == 'common.windows')
            elements = next(n for n in windows['children'] if n['id'].endswith('.ui_elements'))
            hot = {n['command']: n for n in elements['children'] if n['command']}
            for key, value in keys.items():
                node = hot[key]
                assert (node['enabled'], node.get('checked')) == (enabled, value), node
                assert menu.available(ctx, 'command', key, token)[0] == enabled, key
                assert menu.state(ctx, 'command', key, token) == ('checkbox', value), key

    def tap(key):
        _area, region = area_region()
        x, y = region.x+region.width//2, region.y+region.height//2
        for kind, value in (('MOUSEMOVE', 'NOTHING'), (key, 'PRESS'), (key, 'RELEASE')):
            win.event_simulate(type=kind, value=value, x=x, y=y)
            yield from wait(3)

    def dialog_click(dx=0, dy=0):
        _area, region = area_region()
        x, y = region.x+region.width//2+dx, region.y+region.height//2+dy
        for kind, state in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
            win.event_simulate(type=kind, value=state, x=x, y=y)
            yield from wait(3)

    if 'quick' in cases:
        from bl_ui import space_axismeld_quick as quick
        from axismeld import quick_names, quick_transform
        from math import degrees, radians

        # Coordinates are in the isolated 1920 x 1017 factory status line.
        axis_field, text_field = 910, 925

        def event(key, x=axis_field, char='', **kwargs):
            for value in (('NOTHING',) if key == 'MOUSEMOVE' else ('PRESS', 'RELEASE')):
                options = {'unicode': char} if char and value == 'PRESS' else {}
                win.event_simulate(type=key, value=value, x=x, y=win.height-40, **options, **kwargs)
                yield from wait(2)

        def focus(x):
            yield from event('MOUSEMOVE', x)
            yield from event('LEFTMOUSE', x)

        def active():
            return win.view_layer.objects.active

        def mode(index):
            assert bpy.ops.view3d.axismeld_quick_mode(index=index) == {'FINISHED'}
            yield from wait(5)
            assert quick._index(ctx) == index and quick._state(ctx)

        area, region = area_region()
        with ctx.temp_override(window=win, area=area, region=region):
            assert active().name == 'Cube' and quick._index(ctx) == 0
            assert bpy.ops.ed.undo_push(message='Before Quick Input') == {'FINISHED'}
        bpy.ops.screen.screenshot(filepath=str(ROOT/'quick.png'))
        yield from focus(axis_field)
        yield from event('FOUR', char='4')
        yield from event('TAB')
        assert tuple(active().location) == (0, 0, 0)
        assert ctx.window_manager.axismeld_quick_x == '4', quick._state(ctx)
        yield from event('TWO', char='2')
        yield from event('RET')
        yield from wait(4)
        assert tuple(active().location) == (4, 2, 0), (tuple(active().location), quick._state(ctx))
        assert not any(quick._state(ctx).values.values())
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait(6)
        assert tuple(active().location) == (0, 0, 0)
        print('QUICK_MOVE_UNDO_OK', flush=True)
        yield from mode(2)
        assert ctx.window_manager.axismeld_quick_text == 'Cube'
        yield from focus(text_field)
        yield from event('A', text_field, ctrl=True)
        yield from event('P', text_field, 'p')
        yield from event('ESC', text_field)
        assert active().name == 'Cube' and ctx.window_manager.axismeld_quick_text == 'Cube'
        yield from focus(text_field)
        yield from event('A', text_field, ctrl=True)
        yield from event('D', text_field, 'd')
        yield from event('NUMPAD_ENTER', text_field)
        yield from wait()
        assert active().name == 'd' and active().data.name == 'Cube', (active().name, quick._state(ctx))
        print('QUICK_RENAME_ESCAPE_OK', flush=True)
        yield from mode(3)
        yield from focus(text_field)
        yield from event('L', text_field, 'L', shift=True)
        yield from event('EIGHT', text_field, '*', shift=True)
        yield from event('RET', text_field)
        yield from wait(4)
        assert active().name == 'Light' and not ctx.window_manager.axismeld_quick_text, (
            active().name, quick._state(ctx))
        print('QUICK_SELECT_OK', flush=True)
        yield from mode(2)
        stale = quick._state(ctx).token
        with ctx.temp_override(window=win, area=area, region=region):
            obj = bpy.data.objects['d']
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
            assert bpy.ops.ui.axismeld_quick_input(token=stale, field='axismeld_quick_text',
                                                text='Stale') == {'CANCELLED'}
            assert active().name == 'd' and 'Light' in ctx.scene.objects
            assert not quick_names.apply(ctx, 'RENAME', 'Camera')[0]
            assert quick_names.apply(ctx, 'RENAME', '零 件09')[0]
            assert {o.name for o in ctx.selected_objects} == {'零_件09', '零_件10'}
            assert not quick_names.apply(ctx, 'SELECT', 'missing?')[0] and len(ctx.selected_objects) == 2
            obj.name = 'A[1]'
            assert quick_names.apply(ctx, 'SELECT', 'A[1]')[0] and ctx.selected_objects == [obj]
        print('QUICK_GUARDS_OK', flush=True)
        yield from mode(1)
        yield from tap('R')
        with ctx.temp_override(window=win, area=area, region=region):
            obj = active()
            obj.scale = (2, 3, 4)
            assert quick_transform.apply(ctx, 'REL', ('4', '', '')) and tuple(obj.scale) == (8, 3, 4)
            assert quick_transform.apply(ctx, 'ABS', ('4', '', '')) and tuple(obj.scale) == (4, 3, 4)
            obj.lock_scale[1] = True
            for values in (('2', '1', ''), ('3', '', '1e-999'), ('nan', '', '')):
                try:
                    quick_transform.apply(ctx, 'REL', values)
                except ValueError:
                    assert tuple(obj.scale) == (4, 3, 4)
                else:
                    raise AssertionError(values)
        yield from tap('E')
        with ctx.temp_override(window=win, area=area, region=region):
            obj = active()
            obj.rotation_euler = tuple(map(radians, (10, 20, 30)))
            assert quick_transform.apply(ctx, 'REL', ('20', '', ''))
            expected = (27.463505, 9.247349, 34.46083)
            assert all(abs(degrees(a)-b) < 0.0001 for a, b in zip(obj.rotation_euler, expected))
        print('QUICK_NUMERIC_OK', flush=True)

    if 'quick_pick' in cases:
        from bl_ui import space_axismeld_quick as quick
        for key, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
            win.event_simulate(type=key, value=value, x=825, y=win.height-40)
            yield from wait(3)
        bpy.ops.screen.screenshot(filepath=str(ROOT/'quick-mode.png'))
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='ESC', value=value, x=825, y=win.height-40)
            yield from wait(3)
        assert bpy.ops.view3d.axismeld_quick_mode(index=3) == {'FINISHED'}
        yield from wait()
        draft = quick._state(ctx)
        assert bpy.ops.ui.axismeld_quick_input(token=draft.token, field='axismeld_quick_text',
                                            text='Cube') == {'CANCELLED'}
        yield from wait()
        assert not ctx.window_manager.axismeld_quick_text and quick._state(ctx).token != draft.token
        ctx.window_manager.axismeld_quick_text = 'draft'
        assert bpy.ops.wm.axismeld_status_group(index=6) == {'FINISHED'}
        yield from wait()
        assert quick._state(ctx) is None and not ctx.window_manager.axismeld_quick_text
        assert bpy.ops.wm.axismeld_status_group(index=6) == {'FINISHED'}
        yield from wait()
        assert quick._index(ctx) == 3 and not ctx.window_manager.axismeld_quick_text
        assert bpy.ops.view3d.axismeld_quick_mode(index=0) == {'FINISHED'}
        print('QUICK_PICK_OK', flush=True)

    if 'arrange' in cases:
        area, region = area_region()
        view = area.spaces.active
        source = (area.as_pointer(), win.view_layer.objects.active.name, ctx.scene.camera.name)
        with ctx.temp_override(window=win, area=area, region=region):
            menus = json.loads(runtime.snapshot(ctx))['menus']
            assert runtime.dispatch(ctx, 'panel.single_pane') == {'CANCELLED'}
        panels = next(n for group in menus for n in group['children'] if n['id'] == 'pane.panels')
        parent_id = 'maya.pane.panels.layouts'
        items = next(n['children'] for n in panels['children'] if n['id'] == parent_id)
        assert next(n for n in items if n['command'] == 'panel.four_panes')['enabled'], items
        center = region.x+region.width//2, region.y+region.height//2
        bounds = (region.x, region.y, region.width, region.height)
        native_fixture_surface((0, 0, win.width, win.height))
        blf.size(0, ctx.preferences.ui_styles[0].widget.points)
        title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['Panels']
        parent = page(title, panels['children'], bounds, parent_id)
        target = page(parent, items, bounds, parent_id+'.four_panes')
        for key, value, pos in (
                ('MOUSEMOVE', 'NOTHING', center), ('SPACE', 'PRESS', center),
                ('MOUSEMOVE', 'NOTHING', point(title)), ('LEFTMOUSE', 'PRESS', point(title)),
                ('MOUSEMOVE', 'NOTHING', point(parent)), ('MOUSEMOVE', 'NOTHING', point(target)),
                ('LEFTMOUSE', 'RELEASE', point(target)), ('SPACE', 'RELEASE', point(target))):
            win.event_simulate(type=key, value=value, x=pos[0], y=pos[1])
            yield from wait(5)
        windows = [r for r in area.regions if r.type == 'WINDOW']
        assert len(windows) == len(view.region_quadviews) == 4, (len(windows), len(view.region_quadviews))
        source_region = min(windows, key=lambda r: (r.x, -r.y))
        with ctx.temp_override(window=win, area=area, region=source_region):
            rotation = ctx.region_data.view_rotation.copy()
            assert runtime.dispatch(ctx, 'panel.four_panes') == {'CANCELLED'}
            assert runtime.dispatch(ctx, 'panel.single_pane') == {'FINISHED'}
        yield from wait(6)
        assert not view.region_quadviews and view.region_3d.view_rotation == rotation
        assert source == (area.as_pointer(), win.view_layer.objects.active.name, ctx.scene.camera.name)
        workspace['axismeld_layout_locked'] = 1
        assert invoke('panel.four_panes', hot=True) == {'CANCELLED'}
        workspace['axismeld_layout_locked'] = 0
        print('PANEL_ARRANGE_OK', flush=True)

    if 'gate' in cases:
        area, region = area_region()
        view = area.spaces.active
        camera = ctx.scene.camera
        local = camera.copy()
        local.data = camera.data.copy()
        ctx.collection.objects.link(local)
        data = local.data
        view.use_local_camera = True
        view.camera = local
        view.region_3d.view_perspective = 'CAMERA'
        view.overlay.show_camera_guides = view.overlay.show_overlays = True
        data.show_passepartout, data.passepartout_alpha = True, 0.6
        data.show_safe_areas = False
        before = (camera.data.show_safe_areas, camera.data.show_passepartout, data.show_safe_center)
        yield from wait()
        with ctx.temp_override(window=win, area=area, region=region):
            menus = json.loads(runtime.snapshot(ctx))['menus']
            entry = next(row for group in menus for row in group['children'] if row['id'] == 'pane.view')
            rows = next(n['children'] for n in entry['children'] if n['id'] == 'maya.pane.view.camera_settings')
            safe, = [n for n in rows if n['id'].endswith(('.safe_title', '.safe_action'))]
            assert safe['enabled'] and safe['command'] == 'view.safe_areas' and not safe['checked'], safe
            assert 'Shared Camera' in safe['label']
            visible = view.overlay.show_camera_passepartout
            assert runtime.dispatch(ctx, 'view.gate_mask') == {'FINISHED'}
            assert view.overlay.show_camera_passepartout != visible and data.show_passepartout
            data.passepartout_alpha = 0
            assert runtime.dispatch(ctx, 'view.gate_mask') == {'CANCELLED'}
            data.passepartout_alpha = 0.6
            view.overlay.show_camera_guides = False
            assert runtime.dispatch(ctx, 'view.safe_areas') == {'CANCELLED'} and not data.show_safe_areas
            view.overlay.show_camera_guides = True
            assert bpy.ops.ed.undo_push(message='Before Safe Areas') == {'FINISHED'}
            assert runtime.dispatch(ctx, 'view.safe_areas') == {'FINISHED'} and data.show_safe_areas
            assert (camera.data.show_safe_areas, camera.data.show_passepartout, data.show_safe_center) == before
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait()
        area, region = area_region()
        view = area.spaces.active
        assert view.camera != ctx.scene.camera and not view.camera.data.show_safe_areas
        view.region_3d.view_perspective = 'PERSP'
        view.use_local_camera = False
        assert invoke('view.safe_areas', hot=True) == {'CANCELLED'}
        print('CAMERA_DISPLAY_OK', flush=True)

    if 'create_lights' in cases:
        from axismeld.menubar_actions import HOTBOX_CREATES
        area, region = area_region()
        with ctx.temp_override(window=win, area=area, region=region):
            menus = json.loads(runtime.snapshot(ctx))['menus']
            create = next(n for group in menus for n in group['children'] if n['id'] == 'common.create')
            links = {n['id']: n for group in create['children'] for n in group['children']}
            for command, identifier in HOTBOX_CREATES.items():
                entry = links[identifier]
                assert entry['command'] == command and entry['enabled'] and entry['children'][0]['kind'] == 'disabled'
            assert bpy.ops.ed.undo_push(message='Before Camera and Lights') == {'FINISHED'}
        old = {o.name for o in ctx.scene.objects}
        original_camera = ctx.scene.camera.name
        for kind in ('SUN', 'POINT', 'SPOT', 'AREA', 'CAMERA'):
            area, region = area_region()
            with ctx.temp_override(window=win, area=area, region=region):
                command = 'create.' + ('' if kind == 'CAMERA' else 'light_') + kind.lower()
                assert runtime.dispatch(ctx, command) == {'FINISHED'}
                obj = ctx.active_object
                assert obj.name not in old and (obj.type if kind == 'CAMERA' else obj.data.type) == kind
                assert ctx.scene.camera.name == original_camera
                assert bpy.ops.ed.undo() == {'FINISHED'} and {o.name for o in ctx.scene.objects} == old
            yield from wait(2)
        print('CREATE_CAMERA_LIGHTS_OK', flush=True)

    if 'frame_hierarchy' in cases:
        area, region = area_region()
        view = area.spaces.active
        rv = view.region_3d
        rv.view_perspective = 'PERSP'
        ctx.preferences.view.smooth_view = 0
        root = win.view_layer.objects.active

        def add_child(parent, distance):
            child = root.copy()
            ctx.collection.objects.link(child)
            child.parent = parent
            child.location.x = distance
            child.select_set(False)
            return child

        child = add_child(root, 10)
        leaf = add_child(child, 10)
        hidden = add_child(root, 170)
        hidden.hide_viewport = True
        add_child(None, -250)
        pos = region.x+region.width//2, region.y+region.height//2

        def chord(key, *mods):
            events = [('MOUSEMOVE', 'NOTHING', ())]
            for i, mod in enumerate(mods, 1):
                events.append(('LEFT_'+mod.upper(), 'PRESS', mods[:i]))
            events += [(key, state, mods) for state in ('PRESS', 'RELEASE')]
            for i in reversed(range(len(mods))):
                events.append(('LEFT_'+mods[i].upper(), 'RELEASE', mods[:i]))
            for kind, state, held in events:
                win.event_simulate(type=kind, value=state, x=pos[0], y=pos[1], **dict.fromkeys(held, True))
                yield from wait(2)
            yield from wait()

        yield from wait()
        with ctx.temp_override(window=win, area=area, region=region):
            assert ctx.selected_objects == [root] and leaf.matrix_world.translation.x == 20
        yield from chord('P', 'alt')
        assert rv.view_perspective == 'ORTHO', rv.view_perspective
        yield from chord('P', 'alt')
        assert rv.view_perspective == 'PERSP'
        print('PROJECTION_KEY_OK', flush=True)
        rv.view_location.x = -50
        yield from chord('F')
        assert abs(rv.view_location.x) < 1e-5, tuple(rv.view_location)
        distance = rv.view_distance
        assert invoke('view.center_selected', hot=True) == {'FINISHED'}
        yield from wait()
        assert abs(rv.view_location.x-10) < 1e-5 and abs(rv.view_distance-distance) < 1e-5, (
            tuple(rv.view_location), rv.view_distance, distance)
        assert invoke('view.frame_children', hot=True) == {'FINISHED'}
        yield from wait()
        assert abs(rv.view_location.x-10) < 1e-5 and rv.view_distance > distance
        yield from chord('F', 'shift')
        assert abs(rv.view_location.x) < 1e-5, tuple(rv.view_location)
        yield from chord('F', 'ctrl', 'shift')
        assert abs(rv.view_location.x-10) < 1e-5, tuple(rv.view_location)
        with ctx.temp_override(window=win, area=area, region=region):
            assert ctx.selected_objects == [root] and ctx.active_object == root
            assert child.parent == root and leaf.parent == child and hidden.hide_viewport
            # Independent native callers do not inherit the previous include-children option.
            assert bpy.ops.view3d.view_selected() == {'FINISHED'}
        yield from wait()
        assert abs(rv.view_location.x) < 1e-5
        print('FRAME_HIERARCHY_OK', flush=True)

    if 'transform_options' in cases:
        from bl_ui import space_axismeld_dock as dock
        area, region = area_region()

        props, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
        initial_sidebar = dock._current(area)
        outline, = (a for a in win.screen.areas if a.type == 'OUTLINER')
        original_outline = outline.spaces.active.as_pointer()

        def active_tool():
            return workspace.tools.from_space_view3d_mode('OBJECT').idname

        assert invoke('properties.channel', hot=True) == {'FINISHED'}
        yield from wait(10)
        assert dock._current(props) == 'Channel Box'
        with ctx.temp_override(window=win, area=area, region=region):
            menus = json.loads(runtime.snapshot(ctx))['menus']
        modify = next(n for group in menus for n in group['children'] if n['id'] == 'common.modify')
        parent_id = 'maya.common.modify.transformation_tools'
        items = next(n['children'] for n in modify['children'] if n['id'] == parent_id)
        assert next(item['enabled'] for row in items for item in row['children']
                    if item['command'] == 'transform.move.options'), items
        center = region.x+region.width//2, region.y+region.height//2
        bounds = (region.x, region.y, region.width, region.height)
        native_fixture_surface((0, 0, win.width, win.height))
        blf.size(0, ctx.preferences.ui_styles[0].widget.points)
        title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['Modify']
        parent = page(title, modify['children'], bounds, parent_id)
        x, y, w, h = page(parent, items, bounds, parent_id+'.move_tool')
        option = (int(x+w-10), int(y+h/2))
        for key, value, pos in (
                ('MOUSEMOVE', 'NOTHING', center), ('SPACE', 'PRESS', center),
                ('MOUSEMOVE', 'NOTHING', point(title)), ('LEFTMOUSE', 'PRESS', point(title)),
                ('MOUSEMOVE', 'NOTHING', point(parent)), ('MOUSEMOVE', 'NOTHING', option),
                ('LEFTMOUSE', 'RELEASE', option), ('SPACE', 'RELEASE', option)):
            win.event_simulate(type=key, value=value, x=pos[0], y=pos[1])
            yield from wait(5)
            if key == 'MOUSEMOVE' and pos == option:
                bpy.ops.screen.screenshot(filepath=str(ROOT/'move-option.png'))
        assert (active_tool(), dock._current(props)) == ('builtin.move', 'Channel Box')
        settings = tool_tab(area)
        assert settings[0] == outline.as_pointer()
        for tool, hot in (('move', True), ('rotate', False), ('scale', True)):
            assert invoke('transform.'+tool+'.options', hot=hot) == {'FINISHED'}
            yield from wait()
            assert (active_tool(), dock._current(props)) == ('builtin.'+tool, 'Channel Box')
            assert tool_tab(area) == settings
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.view3d.axismeld_view(action='TOOL_SETTINGS') == {'FINISHED'}
        yield from wait()
        assert dock._current(props) == 'Channel Box', dock._current(props)
        assert dock._current(area) == initial_sidebar
        assert outline.type == 'OUTLINER' and outline.spaces.active.as_pointer() == original_outline
        restored = yield from fold_outliner()
        area.spaces.active.show_region_ui = False
        yield from wait(10)
        workspace['axismeld_layout_locked'] = 1
        assert invoke('transform.move.options', hot=True) == {'CANCELLED'}
        assert active_tool() == 'builtin.scale' and not area.spaces.active.show_region_ui
        workspace['axismeld_layout_locked'] = 0
        assert invoke('transform.move.options', hot=True) == {'FINISHED'}
        yield from wait(10)
        assert tool_tab(area) == settings and active_tool() == 'builtin.move'
        assert not area.spaces.active.show_region_ui
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.view3d.axismeld_view(action='TOOL_SETTINGS') == {'FINISHED'}
        yield from wait()
        restored()
        print('WINDOW_TRANSFORM_OPTIONS_OK', flush=True)
    if 'tool_source' in cases:
        # Run in a fresh layout. A tab click alone cannot choose between two live viewports.
        area, region = area_region()
        group, = (a for a in win.screen.areas if a.type == 'OUTLINER')
        outline = group.spaces.active.as_pointer()
        props, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
        original = props.spaces.active.as_pointer()
        obj = win.view_layer.objects.active
        before = obj.matrix_world.copy(), tuple(v.co.copy() for v in obj.data.vertices)
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
        yield from wait(10)
        first, second = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D' and
                                a.axismeld_active_view_region), key=lambda a: a.x)
        with ctx.temp_override(window=win, area=group):
            assert bpy.ops.screen.axismeld_dock(action='SELECT', index=2) == {'FINISHED'}
        yield from wait(8)
        panel, = (r for r in group.regions if r.type == 'UI' and r.width > 1 and r.height > 1)
        with ctx.temp_override(window=win, area=group, region=panel):
            assert not group.axismeld_tool_source()
        settings = group.as_pointer(), group.spaces.active.as_pointer()
        for source in (first, second):
            with ctx.temp_override(window=win, area=source, region=source.axismeld_active_view_region):
                assert bpy.ops.view3d.axismeld_show_tool_settings('EXEC_DEFAULT', False) == {'FINISHED'}
            yield from wait(8)
            assert tool_tab(source) == settings
            assert not source.spaces.active.show_region_ui
        # The second source disappears. The first must not silently take its place.
        with ctx.temp_override(window=win, area=second):
            second.ui_type = 'TEXT_EDITOR'
        yield from wait(10)
        assert second.type == 'TEXT_EDITOR' and first.axismeld_active_view_region
        with ctx.temp_override(window=win, area=group, region=panel):
            assert not group.axismeld_tool_source()
        with ctx.temp_override(window=win, area=first, region=first.axismeld_active_view_region):
            assert bpy.ops.screen.axismeld_focus_outliner('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait(8)
        assert group.type == 'OUTLINER' and group.spaces.active.as_pointer() == outline
        assert props.type == 'PROPERTIES' and props.spaces.active.as_pointer() == original
        assert win.view_layer.objects.active == obj
        assert (obj.matrix_world, tuple(v.co for v in obj.data.vertices)) == before
        print('WINDOW_TOOL_SOURCE_OK', flush=True)

    if 'vertex_dots' in cases:
        import bmesh
        from bpy_extras.view3d_utils import location_3d_to_region_2d
        area, region = area_region()
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.screen.area_split(direction='VERTICAL', factor=0.5) == {'FINISHED'}
        yield from wait(10)
        left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
        for a in (left, right):
            view = a.spaces.active
            view.show_region_ui = False
            view.overlay.show_overlays = True
            assert not view.overlay.show_vertex_dots
            rv3d = view.region_3d
            rv3d.view_rotation = (1, 0, 0, 0)
            rv3d.view_location = (0, 0, 0)
            rv3d.view_distance = 6
            rv3d.view_perspective = 'ORTHO'
        yield from wait(8)
        region = next(r for r in left.regions if r.type == 'WINDOW')
        overlay = left.spaces.active.overlay
        cmd = 'display.vertex_dots'

        def pick(domain, local):
            bpy.ops.mesh.select_all(action='DESELECT')
            result = bpy.ops.view3d.select('EXEC_DEFAULT', location=tuple(round(v) for v in local))
            assert 'FINISHED' in result, (domain, tuple(local), result)
            bm = bmesh.from_edit_mesh(ctx.edit_object.data)
            ids = [elem.index for elem in getattr(bm, domain) if elem.select]
            assert len(ids) == 1, (domain, ids)
            return ids

        with ctx.temp_override(window=win, area=left, region=region):
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            bpy.ops.mesh.select_mode(type='EDGE')
            bpy.ops.mesh.select_all(action='DESELECT')
        yield from wait()
        rv3d = left.spaces.active.region_3d
        corner, edge, face = (location_3d_to_region_2d(region, rv3d, co)
                              for co in ((1, 1, 1), (0, 1, 1), (0.3, 0.3, 1)))
        print('Vertex pixel', region.x+round(corner.x), win.height-region.y-round(corner.y), flush=True)
        bpy.ops.screen.screenshot(filepath=str(ROOT/'dots-off.png'))
        with ctx.temp_override(window=win, area=left, region=region):
            before = pick('edges', edge)
            bpy.ops.mesh.select_all(action='DESELECT')
            assert runtime.dispatch(ctx, cmd) == {'FINISHED'}
            assert overlay.show_vertex_dots and not right.spaces.active.overlay.show_vertex_dots
            assert ctx.edit_object.data.total_vert_sel == 0
        yield from wait()
        bpy.ops.screen.screenshot(filepath=str(ROOT/'dots-on.png'))
        with ctx.temp_override(window=win, area=left, region=region):
            assert before == pick('edges', edge)
            bpy.ops.mesh.select_mode(type='FACE')
            left.spaces.active.shading.show_xray = True
        yield from wait()
        with ctx.temp_override(window=win, area=left, region=region):
            before = pick('faces', face)
            assert menu.run(ctx, 'command', cmd, menu.source_token(ctx)) == {'FINISHED'}
            assert not overlay.show_vertex_dots and not right.spaces.active.overlay.show_vertex_dots
            assert before == pick('faces', face)
            bpy.ops.mesh.select_mode(type='VERT')
            assert not menu.available(ctx, 'command', cmd, menu.source_token(ctx))[0]
            bpy.ops.object.mode_set(mode='OBJECT')
        print('WINDOW_VERTEX_DOTS_OK', flush=True)
    if 'view_step' in cases:
        area, region = area_region()
        rv = area.spaces.active.region_3d
        ctx.preferences.view.smooth_view = 0
        undo_view = bpy.ops.view3d.axismeld_view_back
        redo_view = bpy.ops.view3d.axismeld_view_forward
        root = win.view_layer.objects.active
        child = root.copy()
        ctx.collection.objects.link(child)
        child.parent = root
        child.select_set(False)
        yield from wait()

        def pose():
            return (tuple(rv.view_location), tuple(rv.view_rotation), rv.view_distance,
                    rv.view_perspective, rv.lock_rotation)

        x, y = region.x+region.width//2, region.y+region.height//2
        before = pose()
        for kind, value, held, dx in (
                ('MOUSEMOVE', 'NOTHING', False, 0), ('LEFT_ALT', 'PRESS', True, 0),
                ('MIDDLEMOUSE', 'PRESS', True, 0), ('MOUSEMOVE', 'NOTHING', True, 19),
                ('MOUSEMOVE', 'NOTHING', True, 55), ('MIDDLEMOUSE', 'RELEASE', True, 55),
                ('LEFT_ALT', 'RELEASE', False, 55)):
            win.event_simulate(type=kind, value=value, x=x+dx, y=y, alt=held)
            yield from wait(3)
        moved = pose()
        assert moved[0] != before[0], (before, moved)
        yield from tap('LEFT_BRACKET')
        assert pose() == before, (pose(), before)
        yield from tap('RIGHT_BRACKET')
        assert pose() == moved and win.view_layer.objects.active == root and not child.select_get()
        assert invoke('view.undo_view_change', hot=True) == {'FINISHED'}
        yield from wait()
        assert pose() == before
        rv.view_distance *= 0.6
        yield from wait()
        branch = pose()
        with ctx.temp_override(window=win, area=area, region=region):
            assert undo_view.poll() and not redo_view.poll()
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        yield from tap('LEFT_BRACKET')
        assert pose() == before
        assert invoke('view.redo_view_change') == {'FINISHED'}
        assert pose() == branch
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.object.mode_set(mode='OBJECT')
            assert bpy.ops.view3d.axismeld_view(action='TOP') == {'FINISHED'}
        yield from wait()
        assert rv.lock_rotation and rv.view_perspective == 'ORTHO'
        yield from tap('LEFT_BRACKET')
        assert pose() == branch and root.select_get() and not child.select_get()
        print('VIEW_STEP_OK', flush=True)
    if 'view_split' in cases:
        area, region = area_region()
        old = area.as_pointer()
        rv = area.spaces.active.region_3d
        rv.view_distance *= 1.25
        yield from wait()
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.screen.area_split(direction='VERTICAL', factor=0.5) == {'FINISHED'}
        yield from wait(9)
        original, clone = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'),
                                 key=lambda a: a.as_pointer() != old)
        assert original.as_pointer() == old
        rv = clone.spaces.active.region_3d
        other = original.spaces.active.region_3d
        saved = rv.view_distance, other.view_distance
        region = next(r for r in clone.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=win, area=clone, region=region):
            assert not bpy.ops.view3d.axismeld_view_back.poll()
            assert not bpy.ops.view3d.axismeld_view_forward.poll()
        rv.view_distance *= 1.5
        yield from wait()
        with ctx.temp_override(window=win, area=clone, region=region):
            assert bpy.ops.view3d.axismeld_view_back() == {'FINISHED'}
            assert (rv.view_distance, other.view_distance) == saved
        print('VIEW_SPLIT_OK', flush=True)
    if 'vertex_size' in cases:
        area, region = area_region()
        theme = ctx.preferences.themes[0].view_3d
        cmd = 'display.vertex_size'
        initial = theme.vertex_size
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.view3d.axismeld_m3_vertex_size('EXEC_DEFAULT', size=initial+1) == {'CANCELLED'}
        x, y = region.x+region.width//2, region.y+region.height//2
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from wait(3)
        assert 'RUNNING_MODAL' in invoke(cmd, hot=True)
        yield from wait(4)
        bpy.ops.screen.screenshot(filepath=str(ROOT/'vertex-size.png'))
        yield from tap('ESC')
        assert theme.vertex_size == initial
        print('VERTEX_SIZE_CANCEL_OK', x, y, initial, flush=True)
    if 'vertex_apply' in cases:
        area, region = area_region()
        theme = ctx.preferences.themes[0].view_3d
        initial = theme.vertex_size
        x, y = region.x+region.width//2, region.y+region.height//2
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from wait(3)
        assert 'RUNNING_MODAL' in invoke('display.vertex_size')
        yield from wait(4)
        yield from dialog_click(235, 30)
        assert theme.vertex_size == initial
        bpy.ops.screen.screenshot(filepath=str(ROOT/'vertex-draft.png'))
        yield from dialog_click(-52)
        assert theme.vertex_size == initial+1, (theme.vertex_size, initial)
        print('VERTEX_SIZE_APPLY_OK', flush=True)
    if 'prefix' in cases:
        from axismeld.modeling_common_ops import _prefix_targets
        from axismeld import quick_names
        area, region = area_region()
        root = win.view_layer.objects.active
        for label in ('Arm', 'Tip'):
            node = root.copy()
            ctx.collection.objects.link(node)
            node.name = label
            node.parent = root if label == 'Arm' else ctx.scene.objects['Arm']
            node.select_set(label == 'Arm')
        node.hide_viewport = True
        yield from wait()
        labels = {'Cube', 'Arm', 'Tip'}
        initial = set(ctx.scene.objects.keys())
        target = (initial-labels) | {'prefix_'+n for n in labels}
        with ctx.temp_override(window=win, area=area, region=region):
            objects, snapshot = _prefix_targets(ctx)
            assert {o.name for o in objects} == labels and len(objects) == 3
            assert not quick_names.rename_batch(ctx, [(root, root.name, 'Camera')])[0]
            assert bpy.ops.object.axismeld_m3_prefix_hierarchy_names('EXEC_DEFAULT') == {'CANCELLED'}
            bpy.ops.ed.undo_push(message='Prefix baseline')
        cmd = 'modify.prefix_hierarchy_names'
        assert 'RUNNING_MODAL' in invoke(cmd, hot=True)
        yield from wait(5)
        yield from dialog_click(-52)
        assert set(ctx.scene.objects.keys()) == target, tuple(ctx.scene.objects.keys())
        assert ctx.scene.objects['prefix_Tip'].data.name == 'Cube'
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.ed.undo() == {'FINISHED'}
            assert set(ctx.scene.objects.keys()) == initial
            assert bpy.ops.ed.redo() == {'FINISHED'}
            assert set(ctx.scene.objects.keys()) == target
        yield from wait()
        assert 'RUNNING_MODAL' in invoke(cmd)
        yield from wait(3)
        ctx.scene.objects['prefix_Arm'].select_set(False)
        yield from dialog_click(-52)
        assert set(ctx.scene.objects.keys()) == target
        with ctx.temp_override(window=win, area=area, region=region):
            extra = bpy.data.scenes.new('Linked scene')
            extra.collection.objects.link(ctx.scene.objects['prefix_Tip'])
            assert not _prefix_targets(ctx)[0]
            bpy.data.scenes.remove(extra)
        print('PREFIX_HIERARCHY_OK', flush=True)
    if {'fly', 'walk', 'nav_cancel'}.intersection(cases):
        area, region = area_region()
        rv = area.spaces.active.region_3d
        ctx.preferences.view.smooth_view = 0
        center = region.x+region.width//2, region.y+region.height//2
        bounds = (region.x, region.y, region.width, region.height)
        native_fixture_surface((0, 0, win.width, win.height))
        blf.size(0, ctx.preferences.ui_styles[0].widget.points)
        with ctx.temp_override(window=win, area=area, region=region):
            menus = json.loads(runtime.snapshot(ctx))['menus']
            assert runtime.dispatch(ctx, 'view.fly') == {'CANCELLED'}
            assert runtime.dispatch(ctx, 'view.walk') == {'CANCELLED'}
        group = next(n for g in menus for n in g['children'] if n['id'] == 'pane.view')
        title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['View']
        parent_id = 'maya.pane.view.camera_tools'
        items = next(n['children'] for n in group['children'] if n['id'] == parent_id)
        parent = page(title, group['children'], bounds, parent_id)

        def modal_tools():
            return [op.bl_idname for op in win.modal_operators]

        def nav_event(kind, state, pos):
            win.event_simulate(type=kind, value=state, x=pos[0], y=pos[1])
            yield from wait(4)

        for case in ('nav_cancel', 'fly', 'walk'):
            if case not in cases:
                continue
            tool = 'walk' if case == 'walk' else 'fly'
            key = 'view.'+tool
            assert next(n['enabled'] for n in items if n['command'] == key), items
            item = point(page(parent, items, bounds, parent_id+'.'+tool+'_tool'))
            start = tuple(rv.view_rotation), tuple(rv.view_location), rv.view_distance
            for kind, value, pos in (
                    ('MOUSEMOVE', 'NOTHING', center), ('SPACE', 'PRESS', center),
                    ('MOUSEMOVE', 'NOTHING', point(title)), ('LEFTMOUSE', 'PRESS', point(title)),
                    ('MOUSEMOVE', 'NOTHING', point(parent)), ('MOUSEMOVE', 'NOTHING', item)):
                yield from nav_event(kind, value, pos)
            if case != 'nav_cancel':
                bpy.ops.screen.screenshot(filepath=str(ROOT/(case+'.png')))
            yield from nav_event('LEFTMOUSE', 'RELEASE', item)
            assert not modal_tools(), modal_tools()
            if case == 'nav_cancel':
                yield from nav_event('ESC', 'PRESS', item)
                yield from nav_event('ESC', 'RELEASE', item)
            yield from nav_event('SPACE', 'RELEASE', item)
            if case != 'nav_cancel':
                assert modal_tools() == ['VIEW3D_OT_'+tool], (modal_tools(), title, parent, item)
                yield from nav_event('ESC', 'PRESS', center)
                yield from nav_event('ESC', 'RELEASE', center)
            assert not modal_tools(), modal_tools()
            after = tuple(rv.view_rotation), tuple(rv.view_location), rv.view_distance
            assert all(abs(a-b) < 1e-5 for a, b in zip((*start[0], *start[1], start[2]),
                                                       (*after[0], *after[1], after[2]))), (start, after)
            print(case.upper()+'_OK', flush=True)
    if 'camera_cycle' in cases:
        area, region = area_region()
        view = area.spaces.active
        rv = view.region_3d
        ctx.preferences.view.smooth_view = 0
        render = ctx.scene.camera
        selected = win.view_layer.objects.active
        hidden, second = render.copy(), render.copy()
        for camera in (hidden, second):
            ctx.collection.objects.link(camera)
            camera.select_set(False)
        hidden.hide_viewport = True
        second.location.x += 3
        yield from wait()
        cmd = 'view.cycle_through_cameras'
        for expected, hot in ((render, True), (second, False), (render, True)):
            assert invoke(cmd, hot=hot) == {'FINISHED'}
            yield from wait()
            assert view.use_local_camera and view.camera == expected and rv.view_perspective == 'CAMERA'
            assert ctx.scene.camera == render and win.view_layer.objects.active == selected
            assert selected.select_get() and not expected.select_get()
        view.lock_camera = True
        with ctx.temp_override(window=win, area=area, region=region):
            assert not menu.available(ctx, 'command', cmd, menu.source_token(ctx))[0]
        view.lock_camera = False
        rv.view_perspective = 'PERSP'
        view.use_local_camera = False
        yield from wait()
        print('CAMERA_CYCLE_OK', flush=True)
    if {'camera_from', 'camera_ortho', 'camera_duplicate'}.intersection(cases):
        from bpy_extras.view3d_utils import location_3d_to_region_2d
        from mathutils import Vector
        cmd = 'view.create_camera_from_view'
        ctx.preferences.view.smooth_view = 0
        for case in ('camera_from', 'camera_ortho', 'camera_duplicate'):
            if case not in cases:
                continue
            area, region = area_region()
            view = area.spaces.active
            rv = view.region_3d
            view.use_local_camera = False
            render = ctx.scene.camera
            mode = {'camera_from': 'PERSP', 'camera_ortho': 'ORTHO', 'camera_duplicate': 'CAMERA'}[case]
            rv.view_perspective = mode
            if mode == 'CAMERA':
                rv.view_camera_offset = (0.03, 0.04)
                rv.view_camera_zoom = 12
            yield from wait()
            sample = Vector((0.35, 0.7, 0.4))
            screen = location_3d_to_region_2d(region, rv, sample)
            before = set(ctx.scene.objects.keys()), len(bpy.data.cameras), win.view_layer.objects.active.name
            matrix = render.matrix_world.copy()
            with ctx.temp_override(window=win, area=area, region=region):
                assert menu.available(ctx, 'command', cmd, menu.source_token(ctx))[0], mode
                bpy.ops.ed.undo_push(message='Camera creation baseline')
            assert invoke(cmd, hot=mode != 'ORTHO') == {'FINISHED'}, mode
            yield from wait()
            target = view.camera
            assert view.use_local_camera and rv.view_perspective == 'CAMERA'
            assert target != render and target.data != render.data
            assert ctx.scene.camera == render and matrix == render.matrix_world
            assert win.view_layer.objects.active.name == before[2]
            assert target.data.type == (render.data.type if mode == 'CAMERA' else mode)
            assert len(ctx.scene.objects) == len(before[0])+1 and len(bpy.data.cameras) == before[1]+1
            pixel_error = (location_3d_to_region_2d(region, rv, sample) - screen).length
            print(case, 'pixel delta', pixel_error, flush=True)
            assert pixel_error < 0.1, (mode, screen, pixel_error)
            with ctx.temp_override(window=win, area=area, region=region):
                assert bpy.ops.ed.undo() == {'FINISHED'}
            yield from wait(6)
            assert (set(ctx.scene.objects.keys()), len(bpy.data.cameras),
                    win.view_layer.objects.active.name) == before
            print(case.upper()+'_OK', flush=True)
    if 'shading_details' in cases:
        area, region = area_region()
        view = area.spaces.active
        rv = view.region_3d
        render = ctx.scene.camera
        lens = render.data.lens
        dof, bones = 'view.depth_of_field', 'view.x_ray_joints'

        def checked(command, allowed, value):
            with ctx.temp_override(window=win, area=area, region=region):
                token = menu.source_token(ctx)
                assert menu.available(ctx, 'command', command, token)[0] == allowed, (command, allowed)
                assert menu.state(ctx, 'command', command, token) == ('checkbox', value)
                rows = json.loads(runtime.snapshot(ctx))['menus']
                group = next(n for g in rows for n in g['children'] if n['id'] == 'pane.shading')
                row = next(n for n in group['children'] if n['command'] == command)
                assert (row['enabled'], row.get('checked')) == (allowed, value), row

        view.shading.type = 'SOLID'
        view.shading.use_dof = False
        view.shading.show_xray = False
        rv.view_perspective = 'CAMERA'
        render.data.dof.use_dof = False
        checked(dof, False, False)
        render.data.dof.use_dof = True
        checked(dof, True, False)
        assert invoke(dof, hot=True) == {'FINISHED'}
        checked(dof, True, True)
        view.shading.xray_alpha = 0.5
        view.shading.show_xray = True
        checked(dof, False, True)
        view.shading.show_xray = False
        assert invoke(dof) == {'FINISHED'}
        assert render.data.lens == lens and render.data.dof.use_dof and not view.shading.use_dof
        rv.view_perspective = 'PERSP'
        view.overlay.show_overlays = view.overlay.show_bones = True
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.object.armature_add()
            bpy.ops.object.mode_set(mode='POSE')
        yield from wait()
        value = view.overlay.show_xray_bone
        checked(bones, True, value)
        assert invoke(bones, hot=True) == {'FINISHED'}
        checked(bones, True, not value)
        assert invoke(bones) == {'FINISHED'}
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.object.mode_set(mode='EDIT')
        checked(bones, False, value)
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.object.mode_set(mode='OBJECT')
        print('SHADING_DETAILS_OK', flush=True)
    if 'pmp_copy' in cases:
        from axismeld.modeling_mesh_ops import _surface_snapshot

        cmd = 'mesh.remesh_surface'

        def boundary(mesh):
            remaining = set()
            for f in mesh.polygons:
                for edge in f.edge_keys:
                    remaining.symmetric_difference_update({edge})
            return {tuple(sorted(tuple(mesh.vertices[i].co) for i in edge)) for edge in remaining}

        area, region = area_region()
        win.event_simulate(type='MOUSEMOVE', value='NOTHING',
                           x=region.x+region.width//2, y=region.y+region.height//2)
        yield from wait()
        for opened in (False, True):
            with ctx.temp_override(window=win, area=area, region=region):
                if opened:
                    bpy.ops.mesh.primitive_grid_add(x_subdivisions=8, y_subdivisions=8, size=2)
                else:
                    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2)
                obj = ctx.active_object
                obj.location = (1.75, -2.25, 3.0)
                obj.scale = (2.0, 2.0, 2.0)
                obj.data.materials.append(bpy.data.materials.new('Surface material'))
                ctx.view_layer.update()
                src = obj.name
                meshes = len(bpy.data.meshes)
                names = set(ctx.scene.objects.keys())
                source, length = _surface_snapshot(ctx, suggest=True)
                bounds = boundary(obj.data)
                assert bool(bounds) == opened and obj.data.uv_layers
                assert bpy.ops.mesh.axismeld_uniform_copy.poll()
                assert bpy.ops.mesh.axismeld_m3_remesh_surface('EXEC_DEFAULT') == {'CANCELLED'}
                if not opened:
                    assert bpy.ops.mesh.axismeld_uniform_copy(target_length=1e-6) == {'CANCELLED'}
                assert set(ctx.scene.objects.keys()) == names and len(bpy.data.meshes) == meshes
                bpy.ops.ed.undo_push(message='Surface baseline')
            assert 'RUNNING_MODAL' in invoke(cmd, hot=not opened)
            yield from wait(5)
            yield from dialog_click(-52)
            with ctx.temp_override(window=win, area=area, region=region):
                added = set(ctx.scene.objects.keys()) - names
                assert len(added) == 1, added
                copy = ctx.scene.objects[added.pop()]
                assert copy.display_type == 'WIRE' and copy.hide_render
                assert copy.users == copy.data.users == 1 and copy.matrix_world == obj.matrix_world
                assert copy.data != obj.data and not copy.data.materials and not copy.data.uv_layers
                assert ctx.active_object == obj and ctx.selected_objects == [obj]
                assert _surface_snapshot(ctx)[0] == source and obj.data.uv_layers and obj.data.materials
                assert all(len(f.vertices) == 3 for f in copy.data.polygons) and copy.data.polygons
                assert boundary(copy.data) == bounds
                print('Surface', length, len(obj.data.polygons), len(copy.data.polygons), len(bounds), flush=True)
                assert bpy.ops.ed.undo() == {'FINISHED'}
            yield from wait()
            assert set(ctx.scene.objects.keys()) == names and len(bpy.data.meshes) == meshes
            assert win.view_layer.objects.active.name == src
        assert 'RUNNING_MODAL' in invoke(cmd)
        yield from wait(4)
        ctx.scene.objects[src].data.vertices[0].co.x += 0.01
        yield from dialog_click(-52)
        assert set(ctx.scene.objects.keys()) == names and len(bpy.data.meshes) == meshes
    if 'pmp_density' in cases:
        area, region = area_region()
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1)
            src = ctx.active_object
            original = set(ctx.scene.objects.keys())
            count = len(bpy.data.meshes)
            op = bpy.ops.mesh.axismeld_uniform_copy
            src.scale.x = 2
            assert not op.poll()
            src.scale.x = 1
            assert op(target_length=0.26, iterations=2) == {'FINISHED'}
            result, = set(ctx.scene.objects.keys()) - original
            dst = ctx.scene.objects[result]
            assert len(src.data.polygons) == 20 and len(dst.data.polygons) > 20
            assert ctx.active_object == src and not dst.select_get()
            print('Densify', len(src.data.polygons), len(dst.data.polygons), flush=True)
            src.data.vertices.add(1)
            src.data.update()
            assert op(target_length=0.3) == {'CANCELLED'}
            assert len(bpy.data.meshes) == count + 1 and set(ctx.scene.objects.keys()) == original | {result}
    if 'aim' in cases:
        from mathutils import Vector
        from bpy_extras.view3d_utils import location_3d_to_region_2d
        area, region = area_region()
        view = area.spaces.active
        rv = view.region_3d
        rv.view_perspective = 'PERSP'
        rv.view_location = (3, 1, 0)
        yield from wait()
        eye = rv.view_matrix.inverted().translation
        start = rv.view_matrix.copy()
        lens = view.lens
        target = win.view_layer.objects.active.matrix_world.translation
        center = Vector((region.width * .5, region.height * .5))
        assert (location_3d_to_region_2d(region, rv, target)-center).length > 5
        assert invoke('view.look_at_selection', hot=True) == {'FINISHED'}
        yield from wait()
        pixel = (location_3d_to_region_2d(region, rv, target)-center).length
        moved = (eye - rv.view_matrix.inverted().translation).length
        print('Aim pixel/eye', pixel, moved, flush=True)
        assert pixel < 0.1 and moved < 0.0001 and view.lens == lens
        assert invoke('view.undo_view_change') == {'FINISHED'}
        yield from wait()
        assert max(abs(a-b) for p, q in zip(start, rv.view_matrix) for a, b in zip(p, q)) < 0.0001
        rv.view_perspective = 'ORTHO'
        with ctx.temp_override(window=win, area=area, region=region):
            assert not bpy.ops.view3d.axismeld_look_at_selection.poll()
        rv.view_perspective = 'PERSP'
    if 'camera_attrs' in cases:
        area, region = area_region()
        view = area.spaces.active
        rv = view.region_3d
        ctx.preferences.view.smooth_view = 0
        render = ctx.scene.camera
        before = {w.as_pointer() for w in ctx.window_manager.windows}
        selected = win.view_layer.objects.active
        other = render.copy()
        other.data = render.data.copy()
        ctx.collection.objects.link(other)
        other.select_set(False)
        view.use_local_camera = True
        view.camera = other
        rv.view_perspective = 'CAMERA'
        yield from wait()
        center = region.x+region.width//2, region.y+region.height//2
        bounds = (region.x, region.y, region.width, region.height)
        native_fixture_surface((0, 0, win.width, win.height))
        blf.size(0, ctx.preferences.ui_styles[0].widget.points)
        with ctx.temp_override(window=win, area=area, region=region):
            menus = json.loads(runtime.snapshot(ctx))['menus']
            assert runtime.dispatch(ctx, 'view.camera_attribute_editor') == {'CANCELLED'}
        group = next(n for g in menus for n in g['children'] if n['id'] == 'pane.view')
        title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['View']
        identifier = 'maya.pane.view.camera_attribute_editor'
        assert next(n['enabled'] for n in group['children'] if n['id'] == identifier)
        item = point(page(title, group['children'], bounds, identifier))

        def camera_release(stale):
            for kind, value, pos in (
                    ('MOUSEMOVE', 'NOTHING', center), ('SPACE', 'PRESS', center),
                    ('MOUSEMOVE', 'NOTHING', point(title)), ('LEFTMOUSE', 'PRESS', point(title)),
                    ('MOUSEMOVE', 'NOTHING', item), ('LEFTMOUSE', 'RELEASE', item),
                    ('SPACE', 'RELEASE', item)):
                if stale and (kind, value) == ('SPACE', 'RELEASE'):
                    other.data = other.data.copy()
                win.event_simulate(type=kind, value=value, x=pos[0], y=pos[1])
                yield from wait(4)
            yield from wait(6)

        yield from camera_release(True)
        assert {w.as_pointer() for w in ctx.window_manager.windows} == before
        yield from camera_release(False)
        child, = [w for w in ctx.window_manager.windows if w.as_pointer() not in before]
        target, = child.screen.areas
        props = target.spaces.active
        assert target.type == 'PROPERTIES' and props.use_pin_id and props.pin_id == other.data
        assert props.context == 'DATA' and child.scene == win.scene
        with ctx.temp_override(window=win, area=area, region=region):
            op = bpy.ops.view3d.axismeld_camera_attributes
            assert op(camera_token=f'{render.session_uid}/{render.data.session_uid}') == {'CANCELLED'}
            assert op(camera_token=f'{other.session_uid}/{other.data.session_uid}') == {'FINISHED'}
        yield from wait(6)
        assert {w.as_pointer() for w in ctx.window_manager.windows} == before | {child.as_pointer()}
        assert win.scene.camera == render and win.view_layer.objects.active == selected and selected.select_get()
        assert view.camera == other and not other.select_get()
        with ctx.temp_override(window=child, area=target, region=next(r for r in target.regions if r.type == 'WINDOW')):
            assert bpy.ops.wm.window_close() == {'FINISHED'}
        yield from wait(8)
        assert {w.as_pointer() for w in ctx.window_manager.windows} == before
        print('CAMERA_ATTRIBUTES_OK', flush=True)
    if 'loop_steps' in cases:
        from axismeld_modeling_menu_cases import loop_steps
        yield from loop_steps(win, *area_region(), invoke, wait)
    if 'fit_curve' in cases:
        from axismeld_modeling_menu_cases import fit_curve
        yield from fit_curve(win, *area_region(), invoke, wait, dialog_click)
    if {'view_axis', 'view_face'}.intersection(cases):
        from axismeld_view_menu_cases import orientation
        yield from orientation(win, *area_region(), invoke, wait, cases)
    if {'track', 'tumble', 'roll', 'dolly', 'zoom_box'}.intersection(cases):
        from axismeld_view_menu_cases import navigation
        yield from navigation(win, *area_region(), cases, wait, page, point)
    if {'view_menu', 'pane_menu'}.intersection(cases):
        area, region = area_region()
        view = ctx.preferences.view
        language, translate = view.language, view.use_translate_interface
        names = ('VIEW3D_MT_view', 'VIEW3D_MT_view_cameras')
        if 'view_menu' in cases:
            names += ('AXISMELD_MT_view_more', 'AXISMELD_MT_camera_tools', 'AXISMELD_MT_view_along_axis')
        if 'pane_menu' in cases:
            names += ('VIEW3D_MT_axismeld_panel_layouts',)
        for name in names:
            view.language = 'zh_HANS'
            view.use_translate_interface = True
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=region.x+region.width//2,
                               y=region.y+region.height//2)
            yield from wait(4)
            with ctx.temp_override(window=win, area=area, region=region):
                assert bpy.ops.wm.call_menu(name=name) in ({'FINISHED'}, {'INTERFACE'})
            yield from wait(4)
            with ctx.temp_override(window=win):
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name+'.png'))) == {'FINISHED'}
            yield from tap('ESC')
        view.language, view.use_translate_interface = language, translate
        print('VIEW_MENU_OK', flush=True)
    if 'pane_layouts' in cases:
        from axismeld_view_menu_cases import pane_layouts
        yield from pane_layouts(win, area_region()[0], wait, page, point, ROOT)
    if 'contiguous' in cases:
        from axismeld_modeling_menu_cases import contiguous
        yield from contiguous(win, *area_region(), invoke, wait)
    if 'snap_points' in cases:
        from axismeld_modeling_menu_cases import snap_points
        yield from snap_points(win, *area_region(), invoke, wait, dialog_click)
    if 'boolean_split' in cases:
        from axismeld_modeling_menu_cases import boolean_split
        yield from boolean_split(win, *area_region(), invoke, wait)
    if {'image_plane', 'image_movie'}.intersection(cases):
        from axismeld_view_menu_cases import image_plane
        yield from image_plane(win, *area_region(), cases, wait, page, point, ROOT)
    if 'panel_maps' in cases:
        from axismeld_view_menu_cases import panel_maps
        yield from panel_maps(win, *area_region(), wait)
    if 'surface_cut' in cases:
        from axismeld_modeling_menu_cases import surface_cut
        yield from surface_cut(win, *area_region(), invoke, wait)
    if 'solid_colors' in cases:
        from axismeld_view_menu_cases import solid_colors
        yield from solid_colors(win, *area_region(), invoke, wait)
    if 'three_panes' in cases:
        from axismeld_view_menu_cases import three_panes
        yield from three_panes(win, area_region()[0], wait, page, point, ROOT)
    if 'view_manage' in cases:
        from axismeld_view_menu_cases import view_manage
        yield from view_manage(win, *area_region(), wait, dialog_click, ROOT)
    if 'poly_extra' in cases:
        from axismeld_modeling_menu_cases import polygon_extras
        yield from polygon_extras(win, *area_region(), invoke, wait, ROOT)
    if 'gear_adjust' in cases:
        from axismeld_modeling_menu_cases import gear_adjust
        yield from gear_adjust(win, *area_region(), invoke, wait, dialog_click)
    if 'next_panes' in cases:
        from axismeld_view_menu_cases import next_panes
        yield from next_panes(win, area_region()[0], wait, page, point)
    for n, label in ((2, 'two_points'), (3, 'three_points')):
        if label in cases:
            from axismeld_modeling_menu_cases import snap_pairs
            yield from snap_pairs(win, *area_region(), invoke, wait, dialog_click, ROOT, n)
    if 'attr_cells' in cases:
        from axismeld_view_menu_cases import attribute_table
        yield from attribute_table(win, *area_region(), wait)
    if 'plate_attrs' in cases:
        from axismeld_view_menu_cases import image_attributes
        yield from image_attributes(win, *area_region(), wait, page, point, ROOT)
    if 'bars' in cases:
        frame = ctx.scene.frame_current, ctx.scene.frame_preview_start, ctx.scene.frame_preview_end
        bits = {'display.status_line': 1, 'display.shelf': 2, 'display.command_line': 8,
                'display.help_line': 16, 'display.range_slider': 32}
        settings = {}
        ws._settings(settings, {'axismeld_hidden_bars': 127})
        assert settings['axismeld_hidden_bars'] == 63
        mask = workspace.get('axismeld_hidden_bars', 0)
        assert mask == 0 and workspace.get('axismeld_layout_locked') != 1
        assert bpy.ops.screen.axismeld_bar(element='TABS') == {'FINISHED'}
        yield from wait()
        mask |= 4
        for key, bit in bits.items():
            assert invoke(key) == {'FINISHED'}, key
            yield from wait(3)
            mask |= bit
            assert workspace['axismeld_hidden_bars'] == mask, key
        check(dict.fromkeys(bits, False))
        timeline, header = area_region('DOPESHEET_EDITOR', 'HEADER')
        with ctx.temp_override(window=win, area=timeline, region=header):
            assert space_time._maya_timeline(ctx) and not space_time._maya_range_visible(ctx)
        bpy.ops.screen.screenshot(filepath=str(ROOT/'hidden.png'))
        workspace['axismeld_layout_locked'] = 1
        check(dict.fromkeys(bits, False), enabled=False)
        assert invoke('display.shelf', hot=True) == {'CANCELLED'}
        workspace['axismeld_layout_locked'] = 0
        for key, bit in reversed(bits.items()):
            assert invoke(key, hot=True) == {'FINISHED'}, key
            yield from wait(3)
            mask ^= bit
            assert workspace['axismeld_hidden_bars'] == mask, key
        assert mask == 4 and bpy.ops.screen.axismeld_bar(element='TABS') == {'FINISHED'}
        yield from wait()
        check(dict.fromkeys(bits, True))
        timeline, header = area_region('DOPESHEET_EDITOR', 'HEADER')
        with ctx.temp_override(window=win, area=timeline, region=header):
            assert space_time._maya_range_visible(ctx)
        assert frame == (ctx.scene.frame_current, ctx.scene.frame_preview_start, ctx.scene.frame_preview_end)
        print('WINDOW_BARS_OK', flush=True)

    if 'toolbox' in cases:
        key = 'display.toolbox'
        check({key: True})
        tools, = (r for owner in win.global_areas if owner.type == 'TOPBAR'
                  for r in owner.regions if r.type == 'TOOLS')
        width = tools.width
        assert width > 1 and win.axismeld_toolbox_visible
        left = min(a.x for a in win.screen.areas)
        assert tools.x + tools.width <= left
        assert invoke(key) == {'FINISHED'}
        yield from wait()
        check({key: False})
        assert not win.axismeld_toolbox_visible and min(a.x for a in win.screen.areas) < left
        assert invoke(key, hot=True) == {'FINISHED'}
        yield from wait()
        check({key: True})
        assert win.axismeld_toolbox_visible and tools.width == width
        assert min(a.x for a in win.screen.areas) == left
        bpy.ops.screen.screenshot(filepath=str(ROOT/'shown.png'))
        print('WINDOW_TOOLBOX_OK', width, flush=True)

    if 'repeat' in cases:
        area, region = area_region()
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.ed.undo_push(message='Repeat baseline') == {'FINISHED'}
            assert bpy.ops.mesh.primitive_cube_add('EXEC_DEFAULT', True, size=3, location=(3, 2, 1)) == {'FINISHED'}
            before = len(ctx.scene.objects)
            recent = runtime.recent.items()
            # screen.repeat_last returns CANCELLED after success. Check geometry, never retry.
            status = runtime.dispatch(ctx, 'edit.repeat_native')
            assert len(ctx.scene.objects) == before + 1, (status, before, len(ctx.scene.objects))
            assert tuple(ctx.active_object.location) == (3, 2, 1)
            assert runtime.recent.items() == recent
            undone = bpy.ops.ed.undo()
            assert undone == {'FINISHED'} and len(ctx.scene.objects) == before, (
                undone, len(ctx.scene.objects), before)
        print('WINDOW_REPEAT_OK', flush=True)

    if 'repeat_transform' in cases:
        area, region = area_region()
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.object.select_all(action='DESELECT')
            cube = bpy.data.objects['Cube']
            ctx.view_layer.objects.active = cube
            cube.select_set(True)
            assert bpy.ops.ed.undo_push(message='Repeat transform baseline') == {'FINISHED'}
            assert bpy.ops.object.duplicate_move(
                'EXEC_DEFAULT', True, TRANSFORM_OT_translate={'value': (2, 0, 0)}) == {'FINISHED'}
            assert tuple(ctx.active_object.location) == (2, 0, 0)
            before = len(ctx.scene.objects)
        yield from wait()
        pos = region.x+region.width//2, region.y+region.height//2
        for key, value, shifted in (
                ('MOUSEMOVE', 'NOTHING', False), ('LEFT_SHIFT', 'PRESS', True), ('D', 'PRESS', True),
                ('D', 'RELEASE', True), ('LEFT_SHIFT', 'RELEASE', False)):
            win.event_simulate(type=key, value=value, x=pos[0], y=pos[1], shift=shifted)
            yield from wait(3)
        with ctx.temp_override(window=win, area=area, region=region):
            assert len(ctx.scene.objects) == before + 1 and tuple(ctx.active_object.location) == (4, 0, 0), (
                before, len(ctx.scene.objects), tuple(ctx.active_object.location),
                [op.bl_idname for op in ctx.window_manager.operators][-4:])
            status = bpy.ops.ed.undo()
            assert status == {'FINISHED'} and len(ctx.scene.objects) == before
            assert tuple(ctx.active_object.location) == (2, 0, 0)
        print('WINDOW_REPEAT_TRANSFORM_OK', flush=True)

    if {'open_pref', 'open_editors', 'open_outliner', 'panel_copy'}.intersection(cases):
        before = {w.as_pointer() for w in ctx.window_manager.windows}
        area, region = area_region()
        original = win.screen.as_pointer(), area.as_pointer(), area.spaces.active.as_pointer()
        view_matrix = area.spaces.active.region_3d.view_matrix.copy()

        def close_child(expected):
            yield from wait(12)
            children = [w for w in ctx.window_manager.windows if w.as_pointer() not in before]
            assert len(children) == 1, (expected, [a.ui_type for w in children for a in w.screen.areas])
            child = children[0]
            target, = child.screen.areas
            assert target.ui_type == expected, (expected, target.ui_type)
            if expected == 'VIEW_3D':
                view = target.spaces.active
                assert child.scene == win.scene and view.as_pointer() != original[-1]
                assert view.region_3d.view_matrix == view_matrix
                view.region_3d.view_distance *= 0.6
                yield from wait(3)
                assert view.region_3d.view_matrix != view_matrix
            window = next(r for r in target.regions if r.type == 'WINDOW')
            with ctx.temp_override(window=child, area=target, region=window):
                assert bpy.ops.wm.window_close() == {'FINISHED'}
            yield from wait(9)
            assert {w.as_pointer() for w in ctx.window_manager.windows} == before
            assert (win.screen.as_pointer(), area.as_pointer(), area.spaces.active.as_pointer()) == original
            assert view_matrix == area.spaces.active.region_3d.view_matrix
            assert not win.modal_operators

        if 'panel_copy' in cases:
            from bl_ui import space_axismeld_dock as dock
            with ctx.temp_override(window=win, area=area, region=region):
                workspace['axismeld_layout_locked'] = 1
                assert not dock.panel_copy_available(ctx)
                workspace['axismeld_layout_locked'] = 0
                menus = json.loads(runtime.snapshot(ctx))['menus']
                assert runtime.dispatch(ctx, 'panel.tear_off_copy') == {'CANCELLED'}
            group = next(n for g in menus for n in g['children'] if n['id'] == 'pane.panels')
            assert next(n['enabled'] for n in group['children'] if n['command'] == 'panel.tear_off_copy')
            center = region.x+region.width//2, region.y+region.height//2
            bounds = (region.x, region.y, region.width, region.height)
            native_fixture_surface((0, 0, win.width, win.height))
            blf.size(0, ctx.preferences.ui_styles[0].widget.points)
            title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['Panels']
            item = point(page(title, group['children'], bounds, 'maya.pane.panels.tear_off_copy'))
            for key, value, pos in (
                    ('MOUSEMOVE', 'NOTHING', center), ('SPACE', 'PRESS', center),
                    ('MOUSEMOVE', 'NOTHING', point(title)), ('LEFTMOUSE', 'PRESS', point(title)),
                    ('MOUSEMOVE', 'NOTHING', item), ('LEFTMOUSE', 'RELEASE', item)):
                win.event_simulate(type=key, value=value, x=pos[0], y=pos[1])
                yield from wait(4)
            assert {w.as_pointer() for w in ctx.window_manager.windows} == before
            win.event_simulate(type='SPACE', value='RELEASE', x=item[0], y=item[1])
            yield from close_child('VIEW_3D')
            print('PANEL_COPY_OK', flush=True)

        if 'open_pref' in cases:
            prefs = ctx.preferences
            previous = prefs.view.use_axismeld_blender_ui
            prefs.active_section = 'KEYMAP'
            assert invoke('preferences.preferences', hot=True) == {'FINISHED'}
            yield from close_child('PREFERENCES')
            assert prefs.active_section == 'INTERFACE' and previous == prefs.view.use_axismeld_blender_ui
            print('WINDOW_PREFERENCES_OK', flush=True)

        if 'open_editors' in cases:
            workspace['axismeld_layout_locked'] = 1
            for key, expected in [('editor.graph', 'FCURVES'), ('editor.dopesheet', 'DOPESHEET')]:
                assert invoke(key, hot=True) == {'FINISHED'}
                yield from close_child(expected)
                assert workspace['axismeld_layout_locked'] == 1
                print('WINDOW_EDITOR_OK', expected, flush=True)
            workspace['axismeld_layout_locked'] = 0

        if 'open_outliner' in cases:
            restored = yield from fold_outliner()
            area, region = area_region()
            with ctx.temp_override(window=win, area=area, region=region):
                menus = json.loads(runtime.snapshot(ctx))['menus']
            windows = next(n for g in menus for n in g['children'] if n['id'] == 'common.windows')
            row = next(n for n in windows['children'] if n['command'] == 'editor.outliner')
            assert row['enabled'] and 'Outliner' in row['label'] and 'New Window' not in row['label'], row
            center = region.x + region.width//2, region.y + region.height//2
            bounds = (region.x, region.y, region.width, region.height)
            native_fixture_surface((0, 0, win.width, win.height))
            blf.size(0, ctx.preferences.ui_styles[0].widget.points)
            title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['Windows']
            item = point(page(title, windows['children'], bounds, row['id']))
            for key, value, pos in (
                ('MOUSEMOVE', 'NOTHING', center), ('SPACE', 'PRESS', center),
                ('MOUSEMOVE', 'NOTHING', point(title)), ('LEFTMOUSE', 'PRESS', point(title)),
                ('MOUSEMOVE', 'NOTHING', item), ('LEFTMOUSE', 'RELEASE', item), ('SPACE', 'RELEASE', item),
            ):
                win.event_simulate(type=key, value=value, x=pos[0], y=pos[1])
                yield from wait(5)
            yield from wait(12)
            restored()
            assert (win.screen.as_pointer(), area.as_pointer(), area.spaces.active.as_pointer()) == original
            assert not win.modal_operators
            out, = [a for a in win.screen.areas if a.type == 'OUTLINER']
            with ctx.temp_override(window=win, area=out):
                assert bpy.ops.screen.axismeld_dock(action='DUPLICATE') == {'CANCELLED'}
                assert not bpy.ops.screen.area_dupli.poll()
            # Keep the original space in native history. It must not count as a live tab.
            out.type = 'TEXT_EDITOR'
            yield from wait(10)
            assert not any(a.type == 'OUTLINER' for a in win.screen.areas)
            with ctx.temp_override(window=win, area=area, region=region):
                token = menu.source_token(ctx)
                assert menu.run(ctx, 'action', 'editor.outliner', token) == {'FINISHED'}
            yield from wait(12)
            child, = [w for w in ctx.window_manager.windows if w.as_pointer() not in before]
            assert child.parent == win and child.workspace == workspace
            target, = child.screen.areas
            assert target.type == 'OUTLINER'
            target.spaces.active.filter_text = 'Camera'
            floating = child.as_pointer(), target.as_pointer(), target.spaces.active.as_pointer()
            print('OUTLINER_CREATED', floating, flush=True)
            for route in ('hotbox', 'shelf', 'shortcut', 'type-menu', 'panel'):
                with ctx.temp_override(window=win, area=area, region=region):
                    if route == 'hotbox':
                        result = runtime.dispatch(ctx, 'editor.outliner')
                    elif route == 'shelf':
                        result = bpy.ops.screen.axismeld_open_editor('EXEC_DEFAULT', False, editor='OUTLINER')
                    elif route == 'shortcut':
                        result = bpy.ops.screen.space_type_set_or_cycle(space_type='OUTLINER')
                    elif route == 'type-menu':
                        # Same property the area header's editor selector changes.
                        area.ui_type = 'OUTLINER'
                        assert area.type == 'VIEW_3D' and area.ui_type == 'VIEW_3D'
                        result = None
                    else:
                        result = runtime.dispatch(ctx, 'panel.outliner')
                    if route != 'type-menu':
                        assert result == {'FINISHED'}, (route, result)
                yield from wait(8)
                assert {w.as_pointer() for w in ctx.window_manager.windows} == before | {floating[0]}
                current, = [(w, a) for w in ctx.window_manager.windows for a in w.screen.areas
                            if a.type == 'OUTLINER']
                w, a = current
                assert (w.as_pointer(), a.as_pointer(), a.spaces.active.as_pointer()) == floating
                assert a.spaces.active.filter_text == 'Camera' and out.type == 'TEXT_EDITOR'
                assert (win.screen.as_pointer(), area.as_pointer(), area.spaces.active.as_pointer()) == original
                print('OUTLINER_REUSED', route, floating, flush=True)
            yield from close_child('OUTLINER')
            with ctx.temp_override(window=win, area=out):
                out.ui_type = 'OUTLINER'
            yield from wait(10)
            assert out.type == 'OUTLINER'
            print('WINDOW_OUTLINER_OK', flush=True)

    if 'settings' in cases:
        before = {w.as_pointer() for w in ctx.window_manager.windows}
        for name, section in (('hotkey_editor', 'KEYMAP'), ('color_settings', 'THEMES'),
                              ('plug_in_manager', 'ADDONS')):
            assert invoke('preferences.'+name, hot=(section == 'THEMES')) == {'FINISHED'}
            yield from wait(10)
            assert ctx.preferences.active_section == section
            child, = [w for w in ctx.window_manager.windows if w.as_pointer() not in before]
            area = next(a for a in child.screen.areas if a.type == 'PREFERENCES')
            region = next(r for r in area.regions if r.type == 'WINDOW')
            with ctx.temp_override(window=child, area=area, region=region):
                assert bpy.ops.wm.window_close() == {'FINISHED'}
            yield from wait()
            assert {w.as_pointer() for w in ctx.window_manager.windows} == before
        assert invoke('preferences.shelf_editor', hot=True) in ({'FINISHED'}, {'INTERFACE'})
        yield from wait()
        bpy.ops.screen.screenshot(filepath=str(ROOT/'shelf-editor.png'))
        yield from tap('ESC')
        print('WINDOW_SETTINGS_OK', flush=True)

    if 'timeline' in cases:
        timeline, header = area_region('DOPESHEET_EDITOR', 'HEADER')
        _, body = area_region('DOPESHEET_EDITOR')
        height, header_height = timeline.height, header.height
        assert win.axismeld_time_slider_visible, (timeline.x, timeline.y, timeline.width, height)
        check({'display.time_slider': True})
        assert invoke('display.time_slider') == {'FINISHED'}
        yield from wait()
        assert timeline.height < height and header.height == header_height and body.height <= 1, (
            height, timeline.height, header_height, header.height, body.height)
        assert not win.axismeld_time_slider_visible
        check({'display.time_slider': False, 'display.range_slider': True})
        assert invoke('display.range_slider', hot=True) == {'FINISHED'}
        yield from wait(3)
        with ctx.temp_override(window=win, area=timeline, region=header):
            assert not space_time._maya_range_visible(ctx)
        assert invoke('display.range_slider') == {'FINISHED'}
        yield from wait(3)
        bpy.ops.screen.screenshot(filepath=str(ROOT/'timeline.png'))
        assert invoke('display.time_slider', hot=True) == {'FINISHED'}
        yield from wait()
        assert timeline.height == height and body.height > 1, (height, timeline.height, body.height)
        print('WINDOW_TIMELINE_OK', height, header_height, flush=True)

    if 'group' in cases:
        from axismeld import window_elements
        assert not window_elements.can_restore(ctx)
        assert invoke('display.restore_ui', hot=True) == {'CANCELLED'}
        assert invoke('display.command_line') == {'FINISHED'}
        assert bpy.ops.screen.axismeld_bar(element='TABS') == {'FINISHED'}
        yield from wait()
        timeline, header = area_region('DOPESHEET_EDITOR', 'HEADER')
        height = timeline.height
        assert workspace['axismeld_hidden_bars'] == 12

        def geometry():
            return (timeline.height, timeline.y, max(a.y + a.height for a in win.screen.areas),
                    {k: win.screen[k] for k in win.screen.keys() if k.startswith('axismeld_dock_extent')})

        heights = [geometry()]
        assert invoke('display.hide_ui', hot=True) == {'FINISHED'}
        yield from wait()
        assert (workspace['axismeld_hidden_bars'], win.axismeld_time_slider_visible,
                win.axismeld_toolbox_visible) == (63, False, False)
        assert header.height > 1
        heights.append(geometry())
        bpy.ops.screen.screenshot(filepath=str(ROOT/'all-hidden.png'))
        assert invoke('display.show_ui') == {'FINISHED'}
        yield from wait()
        assert (workspace['axismeld_hidden_bars'], win.axismeld_time_slider_visible,
                win.axismeld_toolbox_visible) == (4, True, True)
        heights.append(geometry())
        assert invoke('display.restore_ui', hot=True) == {'FINISHED'}
        yield from wait()
        assert workspace['axismeld_hidden_bars'] == 12 and not window_elements.can_restore(ctx)
        assert win.axismeld_time_slider_visible and win.axismeld_toolbox_visible
        assert height == timeline.height, (*heights, geometry())
        # Force failure after the geometry changes. No state may leak or become the restore point.
        original = window_elements._set_bars
        try:
            window_elements._set_bars = lambda _mask: {'CANCELLED'}
            assert invoke('display.hide_ui') == {'CANCELLED'}
        finally:
            window_elements._set_bars = original
        yield from wait()
        assert not window_elements.can_restore(ctx)
        assert workspace['axismeld_hidden_bars'] == 12 and win.axismeld_time_slider_visible
        assert win.axismeld_toolbox_visible and timeline.height == height
        assert invoke('display.command_line') == {'FINISHED'}
        assert bpy.ops.screen.axismeld_bar(element='TABS') == {'FINISHED'}
        yield from wait()
        print('WINDOW_GROUP_OK', flush=True)

    if 'side' in cases:
        from bl_ui import space_axismeld_dock as dock
        area, region = area_region()
        windows = len(ctx.window_manager.windows)
        props, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
        prop_space = props.spaces.active.as_pointer()
        props.spaces.active.context = 'OBJECT'
        yield from wait()
        assert invoke('properties.channel', hot=True) == {'FINISHED'}
        yield from wait(12)
        assert dock._current(props) == 'Channel Box'
        settings = None
        for action, target, hot in (('attribute', 'Attribute Editor', True), ('channel', 'Channel Box', False),
                                    ('tool_settings', 'Tool', True), ('tool_settings', 'Tool', False)):
            with ctx.temp_override(window=win, area=area, region=region):
                key = 'properties.' + action
                if hot:
                    result = runtime.dispatch(ctx, key)
                else:
                    result = menu.run(ctx, 'action', key, menu.source_token(ctx))
            yield from wait(9)
            assert result == {'FINISHED'}, (key, result)
            assert props.type == 'PROPERTIES' and props.spaces.active.as_pointer() == prop_space
            if target == 'Tool':
                current = tool_tab(area)
                if settings is not None:
                    assert settings == current
                settings = current
                assert dock._current(props) == 'Channel Box' and len(ctx.window_manager.windows) == windows
            elif target == 'Channel Box':
                assert dock._current(props) == target and dock._current(area) == 'Attribute Editor'
            else:
                assert dock._current(area) == target, (key, result, dock._current(area))
        workspace['axismeld_layout_locked'] = 1
        width = dock._sidebar(area).width
        assert invoke('properties.channel', hot=True) == {'FINISHED'}
        yield from wait()
        assert width == dock._sidebar(area).width and dock._current(props) == 'Channel Box'
        workspace['axismeld_layout_locked'] = 0
        area.spaces.active.show_region_ui = False
        yield from wait(10)
        workspace['axismeld_layout_locked'] = 1
        assert invoke('properties.attribute', hot=True) == {'CANCELLED'}
        assert not area.spaces.active.show_region_ui and len(ctx.window_manager.windows) == windows
        workspace['axismeld_layout_locked'] = 0
        assert invoke('properties.channel', hot=True) == {'FINISHED'}
        yield from wait()
        print('WINDOW_SIDE_OK', flush=True)

    if 'shade' in cases:
        area, region = area_region()
        view = area.spaces.active
        shading = view.shading
        assert shading.type == 'SOLID' and view.overlay.show_overlays
        for key, target, prop in (('display.wire_overlay', view.overlay, 'show_wireframes'),
                                  ('display.backface_culling', shading, 'show_backface_culling'),
                                  ('view.shadows', shading, 'show_shadows')):
            before = getattr(target, prop)
            assert invoke(key, hot=True) == {'FINISHED'} and getattr(target, prop) != before, key
            assert invoke(key, hot=True) == {'FINISHED'} and getattr(target, prop) == before
        assert invoke('view.flat_lighting', hot=True) == {'FINISHED'} and shading.light == 'FLAT'
        assert invoke('view.default_lighting', hot=True) == {'FINISHED'} and shading.light == 'STUDIO'
        assert invoke('display.xray', hot=True) == {'FINISHED'} and shading.show_xray
        assert invoke('view.shadows', hot=True) == {'CANCELLED'}
        assert invoke('display.xray', hot=True) == {'FINISHED'} and not shading.show_xray
        shading.type = 'WIREFRAME'
        assert invoke('display.backface_culling', hot=True) == {'CANCELLED'}
        assert invoke('view.default_lighting', hot=True) == {'CANCELLED'}
        shading.type = 'SOLID'
        yield from wait()
        print('WINDOW_SHADE_OK', flush=True)

    if 'camera' in cases:
        area, region = area_region()
        view = area.spaces.active
        rv = view.region_3d
        camera = ctx.scene.camera
        transform = camera.matrix_world.copy()
        rv.view_perspective = 'PERSP'
        assert invoke('view.persportho', hot=True) == {'FINISHED'}
        yield from wait()
        assert rv.view_perspective == 'ORTHO'
        assert invoke('view.side', hot=True) == {'FINISHED'}
        yield from wait(14)
        local = camera.copy()
        ctx.collection.objects.link(local)
        view.use_local_camera = True
        view.camera = local
        rv.view_perspective = 'CAMERA'
        local.hide_select = True
        yield from wait()
        with ctx.temp_override(window=win, area=area, region=region):
            before = set(ctx.selected_objects)
            assert runtime.dispatch(ctx, 'view.select_camera') == {'CANCELLED'}
            assert runtime.dispatch(ctx, 'view.persportho') == {'CANCELLED'}
            assert set(ctx.selected_objects) == before
        local.hide_select = False
        yield from wait()
        assert invoke('view.select_camera', hot=True) == {'FINISHED'}
        with ctx.temp_override(window=win, area=area, region=region):
            assert set(ctx.selected_objects) == {local}, [o.name for o in ctx.selected_objects]
        assert ctx.scene.camera == camera and camera.matrix_world == transform
        print('WINDOW_CAMERA_OK', flush=True)

    if 'masks' in cases:
        area, region = area_region()
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.object.select_all(action='DESELECT')
            camera = ctx.scene.camera
            camera.select_set(True)
            ctx.view_layer.objects.active = camera
            assert runtime.dispatch(ctx, 'selection.face_mode') == {'CANCELLED'}
            assert ctx.mode == 'OBJECT'
            camera.select_set(False)
            cube = bpy.data.objects['Cube']
            cube.select_set(True)
            ctx.view_layer.objects.active = cube
        for idx, domain in enumerate(('vertex', 'edge', 'face')):
            key = 'selection.' + domain + '_mode'
            with ctx.temp_override(window=win, area=area, region=region):
                menus = json.loads(runtime.snapshot(ctx))['menus']
                select = next(n for g in menus for n in g['children'] if n['id'] == 'common.select')
                masks = next(n for n in select['children'] if n['id'] == 'maya.common.select.components')
                entry = next(n for n in masks['children'] if n['id'].endswith('.' + domain))
                assert entry['command'] == key and entry['enabled'], entry
                if idx == 0:
                    assert menu.run(ctx, 'command', key, menu.source_token(ctx)) == {'FINISHED'}
                else:
                    assert runtime.dispatch(ctx, key) == {'FINISHED'}
            yield from wait()
            assert ctx.mode == 'EDIT_MESH' and tuple(ctx.tool_settings.mesh_select_mode) == tuple(
                n == idx for n in range(3))
        assert invoke('selection.face_mode', hot=True) == {'FINISHED'} and ctx.mode == 'EDIT_MESH'
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.object.mode_set(mode='OBJECT')
        print('WINDOW_MASKS_OK', flush=True)

    if 'lock' in cases:
        area, region = area_region()
        command = 'workspace.disable_docking_undocking'
        other = [(w, w.get('axismeld_layout_locked')) for w in bpy.data.workspaces if w != workspace]
        for current in (False, True):
            with ctx.temp_override(window=win, area=area, region=region):
                menus = json.loads(runtime.snapshot(ctx))['menus']
                windows = next(n for g in menus for n in g['children'] if n['id'] == 'common.windows')
                items = next(n['children'] for n in windows['children'] if n['id'] == WORKSPACE_MENU)
                row = next(n for n in items if n['command'] == command)
                assert row['indicator'] == 'checkbox' and row['checked'] is current and row['enabled']
                assert ws._layout_lock(ctx)[1] is current
                if current:
                    assert runtime.dispatch(ctx, 'panel.outliner') == {'CANCELLED'}
                    assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
                else:
                    assert runtime.dispatch(ctx, command) == {'FINISHED'}
            yield from wait()
            assert bool(workspace.get('axismeld_layout_locked')) != current
            assert all(w.get('axismeld_layout_locked') == value for w, value in other)
        pos = region.x + region.width//2, region.y + region.height//2
        for key, value in (('MOUSEMOVE', 'NOTHING'), ('SPACE', 'PRESS'), ('ESC', 'PRESS'),
                           ('ESC', 'RELEASE'), ('SPACE', 'RELEASE')):
            win.event_simulate(type=key, value=value, x=pos[0], y=pos[1])
            yield from wait(3)
            if key == 'SPACE' and value == 'PRESS':
                assert 'VIEW3D_OT_axismeld_hotbox' in [op.bl_idname for op in win.modal_operators]
        assert not win.modal_operators
        print('WINDOW_LOCK_OK', flush=True)

    if 'filters' in cases:
        area, region = area_region()
        view = area.spaces.active
        overlay = view.overlay
        prior = (overlay.show_bones, overlay.show_motion_paths, overlay.show_overlays)
        protected = (view.show_object_select_surf, view.show_object_select_armature,
                     tuple((o.name, o.hide_viewport, o.hide_get(), o.select_get()) for o in ctx.scene.objects))
        assert invoke('display.viewport_none', hot=True) == {'FINISHED'}
        assert not view.show_object_viewport_surf and not view.show_object_viewport_curve
        assert invoke('display.viewport_surf', hot=True) == {'FINISHED'}
        assert view.show_object_viewport_surf and not view.show_object_viewport_curve
        assert invoke('display.viewport_joints', hot=True) == {'FINISHED'}
        assert (overlay.show_bones, overlay.show_motion_paths) == (not prior[0], prior[1])
        assert invoke('display.viewport_motion_trails', hot=True) == {'FINISHED'}
        assert invoke('display.viewport_all', hot=True) == {'FINISHED'}
        yield from wait()
        assert view.show_object_viewport_surf and view.show_object_viewport_curve
        assert (overlay.show_bones, overlay.show_motion_paths, overlay.show_overlays) == (
            not prior[0], not prior[1], prior[2])
        assert protected == (view.show_object_select_surf, view.show_object_select_armature,
                             tuple((o.name, o.hide_viewport, o.hide_get(), o.select_get()) for o in ctx.scene.objects))
        print('WINDOW_FILTERS_OK', flush=True)

    if 'through' in cases:
        from bl_ui import space_axismeld_dock as dock
        area, region = area_region()
        view = area.spaces.active
        rv = view.region_3d
        original = ctx.scene.camera
        local = original.copy()
        local.location.x += 1.5
        ctx.collection.objects.link(local)
        yield from wait()
        matrices = original.matrix_world.copy(), local.matrix_world.copy()
        obj = ctx.active_object
        light = next(o for o in ctx.scene.objects if o.type == 'LIGHT')
        clips = (view.clip_start, view.clip_end)
        saved = (obj.matrix_world.copy(), light.matrix_world.copy(), original.data.clip_start, original.data.clip_end)
        show = 'view.look_through_selected'
        assert obj.type == 'MESH'
        light.select_set(True)
        assert invoke(show, hot=True) == {'CANCELLED'}
        light.select_set(False)
        assert invoke(show, hot=True) == {'FINISHED'}
        yield from wait(16)
        assert view.use_local_camera and view.camera == obj and rv.view_perspective == 'CAMERA'
        assert ctx.scene.camera == original and clips == (view.clip_start, view.clip_end)
        rv.view_perspective = 'PERSP'
        view.use_local_camera = False
        obj.select_set(False)
        light.select_set(True)
        ctx.view_layer.objects.active = light
        yield from wait(6)
        assert 'CANCELLED' not in invoke(show + '.options', hot=True)
        yield from wait(5)
        obj.select_set(True)
        x, y = region.x + region.width//2, region.y + region.height//2
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='RET', value=value, x=x, y=y)
        yield from wait(6)
        assert rv.view_perspective == 'PERSP' and clips == (view.clip_start, view.clip_end)
        obj.select_set(False)
        assert 'CANCELLED' not in invoke(show + '.options', hot=True)
        yield from wait(6)
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='RET', value=value, x=x, y=y)
        yield from wait(16)
        assert rv.view_perspective == 'CAMERA' and view.use_local_camera and view.camera == light
        assert ctx.scene.camera == original and clips == (view.clip_start, view.clip_end)
        assert saved == (obj.matrix_world, light.matrix_world, original.data.clip_start, original.data.clip_end)
        rv.view_perspective = 'PERSP'
        view.use_local_camera = False
        print('WINDOW_LAMP_MESH_OK', flush=True)
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.object.select_all(action='DESELECT')
            local.select_set(True)
            ctx.view_layer.objects.active = local
            view.lock_camera = True
            assert runtime.dispatch(ctx, 'view.look_through_selected') == {'CANCELLED'}
            view.lock_camera = False
            token = dock._panel_token(ctx, area)
            assert bpy.ops.view3d.axismeld_look_through_selected(
                token=token, camera_uid=str(original.session_uid)) == {'CANCELLED'}
        assert not view.use_local_camera and ctx.scene.camera == original
        assert invoke('view.look_through_selected', hot=True) == {'FINISHED'}
        yield from wait(18)
        assert rv.view_perspective == 'CAMERA' and view.use_local_camera and view.camera == local
        assert ctx.scene.camera == original and matrices == (original.matrix_world, local.matrix_world)
        rv.view_perspective = 'PERSP'
        view.use_local_camera = False
        print('WINDOW_THROUGH_OK', flush=True)

    if 'panels' in cases or 'panel_stroke' in cases:
        from bl_ui import space_axismeld_dock as dock
        area, region = area_region()
        original = area.spaces.active.as_pointer()
        spaces = tuple(a.as_pointer() for a in win.screen.areas)

        def restore(editor):
            yield from wait(10)
            assert area.ui_type == editor and dock._has_view(area), (editor, area.ui_type)
            assert tuple(a.as_pointer() for a in win.screen.areas) == spaces
            with ctx.temp_override(window=win, area=area):
                assert bpy.ops.screen.axismeld_change_panel(
                    editor='VIEW_3D', token=dock._panel_token(ctx, area)) == {'FINISHED'}
            yield from wait()
            assert area.type == 'VIEW_3D' and area.spaces.active.as_pointer() == original

        if 'panels' in cases:
            workspace['axismeld_layout_locked'] = 1
            assert invoke('panel.outliner', hot=True) == {'CANCELLED'}
            workspace['axismeld_layout_locked'] = 0
            for key, editor in [('panel.graph_editor', 'FCURVES'), ('panel.dope_sheet', 'DOPESHEET')]:
                assert invoke(key, hot=True) == {'FINISHED'}
                yield from restore(editor)
            print('WINDOW_PANELS_OK', flush=True)

        if 'panel_stroke' in cases:
            restored = yield from fold_outliner()
            area, region = area_region()
            with ctx.temp_override(window=win, area=area, region=region):
                menus = json.loads(runtime.snapshot(ctx))['menus']
            panels = next(n for group in menus for n in group['children'] if n['id'] == 'pane.panels')
            views = {n['id'].rsplit('.', 1)[1]: [child['command'] for child in n['children']
                                                 if child['id'].startswith('panel.axis.')]
                     for n in panels['children']}
            assert views['perspective'] == ['view.perspective'] and len(views['orthographic']) == 6
            center = region.x+region.width//2, region.y+region.height//2
            bounds = (region.x, region.y, region.width, region.height)
            native_fixture_surface((0, 0, win.width, win.height))
            blf.size(0, ctx.preferences.ui_styles[0].widget.points)
            title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['Panels']
            parent_id = 'maya.pane.panels.panel'
            parent = page(title, panels['children'], bounds, parent_id)
            items = next(n['children'] for n in panels['children'] if n['id'] == parent_id)
            outliner = page(parent, items, bounds, parent_id+'.outliner')
            assert next(n['enabled'] for n in items if n['id'] == parent_id+'.outliner')
            print('PANEL_PATH', center, point(title), point(parent), point(outliner), flush=True)
            for key, value, pos in (
                ('MOUSEMOVE', 'NOTHING', center), ('SPACE', 'PRESS', center),
                ('MOUSEMOVE', 'NOTHING', point(title)), ('LEFTMOUSE', 'PRESS', point(title)),
                ('MOUSEMOVE', 'NOTHING', point(parent)), ('MOUSEMOVE', 'NOTHING', point(outliner)),
                ('LEFTMOUSE', 'RELEASE', point(outliner)), ('SPACE', 'RELEASE', point(outliner)),
            ):
                win.event_simulate(type=key, value=value, x=pos[0], y=pos[1])
                yield from wait(18 if pos == point(parent) else 5)
                if key == 'SPACE' and value == 'PRESS':
                    assert 'VIEW3D_OT_axismeld_hotbox' in [op.bl_idname for op in win.modal_operators]
            yield from wait(12)
            restored()
            assert area.type == 'VIEW_3D' and area.spaces.active.as_pointer() == original
            assert tuple(a.as_pointer() for a in win.screen.areas) == spaces
            assert not win.modal_operators and not dock._panel_requests
            print('WINDOW_PANEL_STROKE_OK', flush=True)

    if 'display_keys' in cases:
        area, region = area_region()
        pos = region.x+region.width//2, region.y+region.height//2
        view = area.spaces.active
        overlay = view.overlay

        def alt_key(key):
            for kind, value in [('LEFT_ALT', 'PRESS'), (key, 'PRESS'), (key, 'RELEASE'), ('LEFT_ALT', 'RELEASE')]:
                win.event_simulate(type=kind, value=value, x=pos[0], y=pos[1],
                                   alt=kind != 'LEFT_ALT' or value == 'PRESS')
                yield from wait(2)
            yield from wait()

        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=pos[0], y=pos[1])
        yield from wait()
        mesh = view.show_object_viewport_mesh
        lock = view.show_object_select_mesh
        wire = overlay.show_wireframes
        assert view.shading.type == 'SOLID' and overlay.show_overlays
        for value in (False, True):
            yield from alt_key('TWO')
            assert (view.show_object_viewport_mesh == mesh) == value, view.show_object_viewport_mesh
            assert view.show_object_select_mesh == lock
            yield from alt_key('FIVE')
            assert (overlay.show_wireframes == wire) == value and view.shading.type == 'SOLID'
        overlay.show_overlays = False
        yield from alt_key('FIVE')
        assert overlay.show_wireframes == wire and not overlay.show_overlays
        overlay.show_overlays = True
        print('WINDOW_DISPLAY_KEYS_OK', flush=True)

    if 'lights' in cases:
        area, region = area_region()
        shading = area.spaces.active.shading
        engine = ctx.scene.render.engine
        initial = shading.color_type, shading.use_scene_lights_render, shading.use_scene_world
        for key, mode, lights in (('FOUR', 'WIREFRAME', None), ('FIVE', 'SOLID', None),
                                  ('SIX', 'MATERIAL', False), ('SEVEN', 'MATERIAL', True),
                                  ('SIX', 'MATERIAL', False), ('FIVE', 'SOLID', None)):
            yield from tap(key)
            assert shading.type == mode, (key, shading.type)
            if lights is not None:
                assert shading.use_scene_lights == lights
                with ctx.temp_override(window=win, area=area, region=region):
                    menus = json.loads(runtime.snapshot(ctx))['menus']
                    group = next(n for g in menus for n in g['children'] if n['id'] == 'pane.lighting')
                    row = next(n for n in group['children'] if n['command'] == 'view.scene_lights')
                    assert row['enabled'] and row['checked'] == lights, row
            if key == 'SEVEN':
                assert invoke('view.scene_lights', hot=True) == {'FINISHED'} and shading.use_scene_lights
        assert invoke('view.scene_lights', hot=True) == {'CANCELLED'}
        assert initial == (shading.color_type, shading.use_scene_lights_render, shading.use_scene_world)
        assert ctx.scene.render.engine == engine
        print('WINDOW_LIGHTS_OK', flush=True)
    print('WORKSPACE_MENU_OK', flush=True)


def test():
    prefs = ctx.preferences
    prefs.view.show_tooltips = False
    prefs.view.language = 'en_US'
    win, = ctx.window_manager.windows
    preset = next(Path(p)/'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p)/'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(26)
    view, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    props, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
    nav, = (r for r in props.regions if r.type == 'NAVIGATION_BAR')
    assert nav.alignment == 'RIGHT' and nav.width > 1 and props.x >= view.x + view.width - 2
    assert not props.spaces.active.show_properties_tool and not view.spaces.active.show_region_ui
    if os.getenv('AXM_CONTROLS'):
        yield from window_controls(win, os.environ['AXM_CONTROLS'].split())
        return
    original = win.workspace
    region, menus, windows, menu = window_state(win, 'GENERAL')
    center = region.x+region.width//2, region.y+region.height//2
    bounds = (region.x, region.y, region.width, region.height)
    native_fixture_surface((0, 0, win.width, win.height))
    blf.size(0, prefs.ui_styles[0].widget.points)
    title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['Windows']
    parent = page(title, windows['children'], bounds, WORKSPACE_MENU)
    model = page(parent, menu['children'], bounds, WORKSPACE_MENU + '.modeling_standard')
    print('WORKSPACE_PATH', center, point(title), point(parent), point(model), flush=True)

    def event(key, value, pos):
        win.event_simulate(type=key, value=value, x=pos[0], y=pos[1])
        yield from wait()

    def tap(key):
        for state in ('PRESS', 'RELEASE'):
            yield from event(key, state, center)

    if os.getenv('AXM_MENU_ONLY'):
        assert bpy.ops.workspace.axismeld_workspace_profile(action='PRESET', target='MODELING') == {'FINISHED'}
    else:
        yield from event('MOUSEMOVE', 'NOTHING', center)
        yield from event('SPACE', 'PRESS', center)
        assert 'VIEW3D_OT_axismeld_hotbox' in [op.bl_idname for op in win.modal_operators]
        yield from event('MOUSEMOVE', 'NOTHING', point(title))
        yield from event('LEFTMOUSE', 'PRESS', point(title))
        yield from event('MOUSEMOVE', 'NOTHING', point(parent))
        yield from wait(15)
        yield from event('MOUSEMOVE', 'NOTHING', point(model))
        yield from event('LEFTMOUSE', 'RELEASE', point(model))
        yield from event('SPACE', 'RELEASE', point(model))
    yield from wait(30)
    assert win.workspace != original and not win.screen.is_animation_playing, win.workspace.name
    region, *_ = window_state(win, 'MODELING')
    if not os.getenv('AXM_MENU_ONLY'):
        print('WORKSPACE_SPACE_OK', flush=True)
    center = region.x+region.width//2, region.y+region.height//2
    count = len(bpy.data.workspaces)
    menu_id = bar._MENU_NAMES[WORKSPACE_MENU]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    with ctx.temp_override(window=win, area=area, region=region):
        assert bpy.ops.wm.call_menu(name=menu_id) in ({'INTERFACE'}, {'FINISHED'})
    yield from wait()
    yield from tap('HOME')
    if os.getenv('AXM_MENU_ONLY'):
        bpy.ops.screen.screenshot(filepath=str(ROOT/'menu.png'))
    yield from tap('RET')
    yield from wait(26)
    assert win.workspace == original and len(bpy.data.workspaces) == count, win.workspace.name
    region, *_ = window_state(win, 'GENERAL')
    print('WORKSPACE_MENU_RETURN_OK', flush=True)
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    file = ws._root() / 'workspaces.json'
    before = file.read_bytes() if file.exists() else None
    with ctx.temp_override(window=win, area=area, region=region):
        assert runtime.dispatch(ctx, 'workspace.save_current_workspace_as') == {'RUNNING_MODAL'}
    yield from wait()
    yield from tap('ESC')
    yield from tap('ESC')
    assert (file.read_bytes() if file.exists() else None) == before and not ws._current(win.workspace)
    print('WORKSPACE_MENU_OK', flush=True)


bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
steps = test()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1)
