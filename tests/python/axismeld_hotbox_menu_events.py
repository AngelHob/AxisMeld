# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Actual opt-in preset Space entry: visible menu and native RMB seven-view acceptance."""
import os
from pathlib import Path
import sys
import traceback
import json
import bpy

sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_geometry_fixture import wait_for_root
import blf

root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
if not Path(bpy.app.tempdir).resolve().is_relative_to(root):
    raise RuntimeError('Only the isolated GUI runner may run this test')
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
artifacts = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', root))
region_receipts = []


class AXISMELD_OT_menu_region_probe(bpy.types.Operator):
    bl_idname = 'axismeld.menu_region_probe'
    bl_label = 'Private region receipt'
    def invoke(self, context, event):
        region_receipts.append((context.area.type, context.region.type, event.mouse_x, event.mouse_y))
        return {'FINISHED'}


def check(value, label):
    if not value:
        raise AssertionError(label)


def settle(count=4):
    for _ in range(count):
        yield


def suite():
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    win = bpy.context.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    if os.environ.get('AXISMELD_TEST_FONT_POINTS'):
        bpy.context.preferences.ui_styles[0].widget.points = float(os.environ['AXISMELD_TEST_FONT_POINTS'])
    icon_probe = bool(os.environ.get('AXISMELD_TEST_ICON_SCALE_PROBE'))
    if icon_probe:
        bpy.context.preferences.view.ui_scale = 2.0
    yield from settle(8)
    cx, cy = region.x + region.width // 2, region.y + region.height // 2
    position = [cx, cy]
    theme_probe = bool(os.environ.get('AXISMELD_TEST_THEME_PROBE'))
    alpha_probe = bool(os.environ.get('AXISMELD_TEST_ICON_ALPHA_PROBE'))
    primary_text_probe = bool(os.environ.get('AXISMELD_TEST_PRIMARY_TEXT'))
    if primary_text_probe:
        colors = bpy.context.preferences.themes[0].user_interface.wcol_menu
        colors.inner = (.4, .4, .4, 1)
        colors.text = (.95, .95, .95)
        from axismeld import hotbox_runtime
        hotbox_runtime.reload_settings(bpy.context, session={
            'schema_version': 1, 'settings': {'transparency': 0}})
    if alpha_probe:
        colors = bpy.context.preferences.themes[0].user_interface.wcol_menu
        colors.inner = colors.inner_sel = (0, 0, 0, 1)
        colors.text = colors.text_sel = (1, 1, 1)
        from axismeld import hotbox_runtime
        hotbox_runtime.reload_settings(bpy.context, session={
            'schema_version': 1, 'settings': {'transparency': 0}})
    if theme_probe:
        # Deliberately distinctive native theme, scoped to this disposable process.
        bpy.context.preferences.themes[0].user_interface.wcol_menu.inner = (.8, .12, .04, 1)
        bpy.context.preferences.themes[0].user_interface.wcol_menu.inner_sel = (.8, .12, .04, 1)
    native_style_probe = bool(os.environ.get('AXISMELD_TEST_NATIVE_STYLE'))
    if native_style_probe:
        bpy.context.preferences.themes[0].user_interface.wcol_menu_back.inner = (.8, .12, .04, 1)

    def event(kind, value='PRESS', x=None, y=None):
        if x is not None:
            position[:] = [int(x), int(y)]
        win.event_simulate(type=kind, value=value, x=position[0], y=position[1])

    def screenshot(name):
        path = artifacts / name
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=str(path))
        print('SCREENSHOT', path, flush=True)
        return path

    event('MOUSEMOVE', 'NOTHING', cx, cy)
    yield from settle()
    before_path = screenshot('menus-before.png')
    event('SPACE')
    yield from wait_for_root(bpy.context)
    path = screenshot('menus-main.png')
    # Common row is at center + 76 logical pixels. A broad strip must visibly change;
    # the old fixed four labels never draw there. Compare real rendered pixels.
    before = bpy.data.images.load(str(before_path), check_existing=False)
    after = bpy.data.images.load(str(path), check_existing=False)
    scale = bpy.context.preferences.system.ui_scale
    a, b = list(before.pixels), list(after.pixels)
    width = after.size[0]
    from axismeld import hotbox_runtime
    from axismeld_hotbox_geometry_fixture import primary_titles

    def live_menus():
        with bpy.context.temp_override(window=win, area=area, region=region):
            return json.loads(hotbox_runtime.snapshot(bpy.context))['menus']

    def input_titles():
        catalog = live_menus()
        blf.size(0, bpy.context.preferences.ui_styles[0].widget.points * scale)
        return primary_titles(catalog, (cx, cy), scale,
                              lambda label: blf.dimensions(0, label)[0] / scale + 20)

    if primary_text_probe:
        titles = input_titles()
        labels = ['File', 'Edit', 'Create', 'Select', 'Modify', 'Display', 'Windows']
        def ink_range(index):
            left, bottom, w, h = titles[labels[index]]
            center = left + w / 2
            # The centered icon+label group puts the text center 10px to the right.
            center += 10*scale
            half_text = blf.dimensions(0, labels[index])[0]/2
            rgb = [b[(yy*width+xx)*4:(yy*width+xx)*4+3]
                   for yy in range(int(bottom+h/2-6*scale), int(bottom+h/2+6*scale))
                   for xx in range(int(center-half_text), int(center+half_text))]
            values = [sum(pixel)/3 for pixel in rgb]
            return min(values), max(values)
        file_ink, normal = ink_range(0)[1], ink_range(3)[1]
        # Sample idle File backdrop below its text, away from rounded edges.
        left, bottom, w, h = titles['File']
        xx, yy = int(left + w/2), int(bottom + h/2 - 10*scale)
        backdrop = sum(b[(yy*width+xx)*4:(yy*width+xx)*4+3])/3
        print('PRIMARY_IDLE_BACKDROP', backdrop, flush=True)
        check(.33 < backdrop < .37, 'primary idle backdrop must darken theme .4 by 13/255 by default')
        check(.60 < file_ink < .65, 'File is now an enabled directory with normal text')
        check(.60 < normal < .65, 'primary normal label must be visible medium grey, not theme white')
        bpy.data.images.remove(before)
        bpy.data.images.remove(after)
        event('SPACE', 'RELEASE')
        yield from settle()
        from axismeld_hotbox_geometry_fixture import primary_placeholder
        with primary_placeholder(hotbox_runtime):
            event('SPACE')
            yield from wait_for_root(bpy.context)
            picture = bpy.data.images.load(str(screenshot('menus-disabled.png')), check_existing=False)
            try:
                b = list(picture.pixels)
                placeholder = ink_range(0)[0]
                print('PRIMARY_TEXT_INK', 'placeholder', placeholder, 'normal', normal, flush=True)
                check(placeholder < .08, 'primary placeholder label must be opaque black')
            finally:
                bpy.data.images.remove(picture)
            event('SPACE', 'RELEASE')
        yield from settle()
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    if alpha_probe:
        blf.size(0, bpy.context.preferences.ui_styles[0].widget.points * scale)
        center_width = blf.dimensions(0, 'AxisMeld')[0]/scale + 60
        side_width = blf.dimensions(0, 'Recent Commands')[0]/scale + 60
        recent_center = cx - (center_width/2 + 83.6 + side_width/2)*scale
        text_width = blf.dimensions(0, 'Recent Commands')[0]
        left = recent_center - (text_width + 20*scale)/2
        def foreground_peak(x0, x1):
            return max(min(b[(y*width+x)*4:(y*width+x)*4+3])
                       for y in range(int(cy-6*scale), int(cy+6*scale))
                       for x in range(int(x0), int(x1)))
        icon_peak = foreground_peak(left, left + 16*scale)
        text_peak = foreground_peak(left + 20*scale, left + 20*scale + text_width)
        check(icon_peak >= text_peak*.8,
              f'disabled icon alpha applied twice: icon={icon_peak}, text={text_peak}')
        event('SPACE', 'RELEASE')
        yield from settle()
        print('PASS disabled icon and text use the same single theme-alpha attenuation', flush=True)
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    if icon_probe:
        blf.size(0, bpy.context.preferences.ui_styles[0].widget.points * scale)
        left = cx - (blf.dimensions(0, 'AxisMeld')[0] + 20 * scale) / 2
        # At 2x the upper half of the center icon must contain rendered foreground.
        # An unscaled 16px icon sits entirely below this band in its reserved 32px slot.
        icon_pixels = 0
        for y in range(int(cy + 2 * scale), int(cy + 7 * scale)):
            for x in range(int(left), int(left + 16 * scale)):
                i = (y * width + x) * 4
                icon_pixels += min(b[i:i+3]) > .65 and sum(abs(a[i+k] - b[i+k]) for k in range(3)) > .3
        check(icon_pixels > 5, f'2x native icon did not scale into its slot: {icon_pixels}')
        event('SPACE', 'RELEASE')
        yield from settle()
        print('PASS 2x native semantic icon occupies the scaled slot', flush=True)
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    if theme_probe:
        themed_pixels = 0
        for y in range(int(cy - 80 * scale), int(cy + 80 * scale)):
            for x in range(int(cx - 100 * scale), int(cx + 100 * scale)):
                i = (y * width + x) * 4
                red, green, blue = b[i:i+3]
                themed_pixels += (red > green * 3 and red > blue * 3 and
                                  sum(abs(a[i+k] - b[i+k]) for k in range(3)) > .2)
        check(themed_pixels > 1500 * scale * scale,
              f'menu must use native theme background, changed red pixels={themed_pixels}')
        print('PASS hotbox uses native theme menu background', flush=True)
        event('SPACE', 'RELEASE')
        yield from settle()
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    changed = 0
    for y in range(int(cy + 67 * scale), int(cy + 85 * scale)):
        for x in range(int(cx - 170 * scale), int(cx + 170 * scale)):
            i = (y * width + x) * 4
            changed += sum(abs(a[i + k] - b[i + k]) for k in range(3)) > .08
    failures = []
    if changed < 1000 * scale * scale:
        failures.append(f'Space main Common directory missing: changed pixels={changed}')
    bpy.data.images.remove(before)
    bpy.data.images.remove(after)
    if os.environ.get('AXISMELD_TEST_OVERLAY'):
        event('SPACE', 'RELEASE')
        yield from settle()
        for requested_scale in (1.0, 2.0):
            bpy.context.preferences.view.ui_scale = requested_scale
            yield from settle(8)
            scale = bpy.context.preferences.system.ui_scale
            region = next(r for r in area.regions if r.type == 'WINDOW')
            cx, cy = region.x + region.width // 2, region.y + region.height // 2
            event('MOUSEMOVE', 'NOTHING', cx, cy)
            yield from settle()
            event('SPACE')
            yield from wait_for_root(bpy.context)
            main = screenshot(f'overlay-{requested_scale}-main.png')
            titles = input_titles()
            def difference(first, second, bounds):
                images = [bpy.data.images.load(str(p), check_existing=False) for p in (first, second)]
                pixels = [list(im.pixels) for im in images]
                w = images[0].size[0]
                x0, y0, x1, y1 = (int(v) for v in bounds)
                changed = sum(sum(abs(pixels[0][(y*w+x)*4+k]-pixels[1][(y*w+x)*4+k])
                                  for k in range(3)) > .08
                              for y in range(y0, y1) for x in range(x0, x1))
                for im in images:
                    bpy.data.images.remove(im)
                return changed
            # A known, unoccluded portion of the first-level File title must not disappear
            # or move with an off-center RMB origin.
            left, bottom, w, h = titles['File']
            row_y = bottom + h / 2
            sample = (left+8*scale, row_y-6*scale, left+24*scale, row_y+6*scale)
            event('MOUSEMOVE', 'NOTHING', cx+12*scale, cy)
            event('RIGHTMOUSE')
            yield from settle()
            held = screenshot(f'overlay-{requested_scale}-held.png')
            check(difference(main, held, sample) == 0,
                  f'{requested_scale}x first-level File disappeared or shifted behind secondary')
            edit_left = titles['Edit'][0]
            check(difference(main, held, (edit_left+15*scale, row_y-5*scale,
                                          edit_left+35*scale, row_y+5*scale)) == 0,
                  'partial button overlap erased unoccluded first-level Edit text')
            event('LEFTMOUSE', 'RELEASE')
            yield from settle()
            other = screenshot(f'overlay-{requested_scale}-other-release.png')
            check(difference(held, other, (cx-220*scale, cy-170*scale,
                                           cx+220*scale, cy+170*scale)) == 0,
                  'non-owning release changed the overlay')
            event('RIGHTMOUSE', 'RELEASE')
            event('MOUSEMOVE', 'NOTHING', cx, cy)
            yield from settle()
            returned = screenshot(f'overlay-{requested_scale}-returned.png')
            check(difference(main, returned, (region.x, region.y, region.x+region.width,
                                              region.y+region.height)) == 0,
                  'neutral owner release did not restore the same live first-level hotbox')
            # Re-entry without releasing Space proves that the original modal survives.
            event('RIGHTMOUSE')
            yield from settle()
            event('MOUSEMOVE', 'NOTHING', cx+90*scale, cy)
            event('RIGHTMOUSE', 'RELEASE')
            yield from settle()
            with bpy.context.temp_override(window=win, area=area, region=region):
                rv = bpy.context.region_data
                check(rv.view_perspective == 'ORTHO' and
                      abs(abs(sum(a*b for a,b in zip(rv.view_rotation, (.5,.5,.5,.5))))-1) < 1e-5,
                      'repeat entry failed to dispatch Right View')
            event('SPACE', 'RELEASE')
            yield from settle()
        print('PASS retained parent, fixed root, owned neutral release and repeat view entry at 1x/2x', flush=True)
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    if os.environ.get('AXISMELD_TEST_DRAG_GUIDE'):
        event('SPACE', 'RELEASE')
        yield from settle()
        for requested_scale in (1.0, 2.0):
            bpy.context.preferences.view.ui_scale = requested_scale
            yield from settle(8)
            region = next(r for r in area.regions if r.type == 'WINDOW')
            scale = bpy.context.preferences.system.ui_scale
            cx, cy = region.x + region.width // 2, region.y + region.height // 2
            # Off-center press distinguishes the real gesture origin from the menu anchor.
            ox, oy = cx + 12 * scale, cy
            event('MOUSEMOVE', 'NOTHING', cx, cy)
            yield from settle()
            event('SPACE')
            yield from settle(8)
            event('MOUSEMOVE', 'NOTHING', ox, oy)
            event('RIGHTMOUSE')
            yield from settle()
            stationary = screenshot(f'guide-{requested_scale}-stationary.png')
            # Empty NE sector: no label/command changes along this short stroke.
            event('MOUSEMOVE', 'NOTHING', ox + 40 * scale, oy + 40 * scale)
            yield from settle()
            dragged = screenshot(f'guide-{requested_scale}-dragged.png')
            def line_pixels(first, second):
                images = [bpy.data.images.load(str(p), check_existing=False) for p in (first, second)]
                w = images[0].size[0]
                pixels = [list(im.pixels) for im in images]
                count = 0
                for offset in range(int(24 * scale), int(37 * scale)):
                    for across in range(-2, 3):
                        i = (int(oy + offset) * w + int(ox + offset) + across) * 4
                        count += sum(abs(pixels[0][i+k] - pixels[1][i+k]) for k in range(3)) > .2
                for im in images:
                    bpy.data.images.remove(im)
                return count
            check(line_pixels(stationary, dragged) > 8 * scale,
                  f'{requested_scale}x missing press-origin drag guide in empty NE corridor')
            event('LEFTMOUSE', 'RELEASE')
            yield from settle()
            other_release = screenshot(f'guide-{requested_scale}-other-release.png')
            check(line_pixels(dragged, other_release) == 0, 'non-owner release removed guide')
            event('MOUSEMOVE', 'NOTHING', ox, oy)
            event('RIGHTMOUSE', 'RELEASE')
            yield from settle()
            # Move again without a held button: zero-length geometry alone must not mask
            # a missing owner-release state transition.
            event('MOUSEMOVE', 'NOTHING', ox + 40 * scale, oy + 40 * scale)
            yield from settle()
            released = screenshot(f'guide-{requested_scale}-released.png')
            check(line_pixels(stationary, released) == 0, 'guide remained after neutral release')
            event('SPACE', 'RELEASE')
            yield from settle()
        from axismeld import hotbox_runtime
        hotbox_runtime.reload_settings(bpy.context, session={
            'schema_version': 1, 'settings': {'center_buttons': {'RIGHTMOUSE': 'common.select'}}})
        for cancellation in ('ESC', 'SPACE'):
            event('MOUSEMOVE', 'NOTHING', cx, cy)
            yield from settle()
            clean = screenshot(f'guide-menu-{cancellation}-clean.png')
            event('SPACE')
            yield from settle(8)
            event('MOUSEMOVE', 'NOTHING', ox, oy)
            event('RIGHTMOUSE')
            yield from settle()
            stationary = screenshot(f'guide-menu-{cancellation}-stationary.png')
            event('MOUSEMOVE', 'NOTHING', ox + 40 * scale, oy + 40 * scale)
            yield from settle()
            dragged = screenshot(f'guide-menu-{cancellation}-dragged.png')
            check(line_pixels(stationary, dragged) > 8 * scale,
                  'ordinary mapped menu missing held-drag guide')
            event(cancellation, 'PRESS' if cancellation == 'ESC' else 'RELEASE')
            yield from settle()
            event('RIGHTMOUSE', 'RELEASE')
            if cancellation == 'ESC':
                event('ESC', 'RELEASE')
                event('SPACE', 'RELEASE')
            yield from settle()
            cancelled = screenshot(f'guide-menu-{cancellation}-cancelled.png')
            check(line_pixels(clean, cancelled) == 0, f'{cancellation} left a ghost guide')
        print('PASS drag guide at 1x/2x, real press origin, owner release, ordinary menus and Esc/Space cleanup',
              flush=True)
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    event('RIGHTMOUSE')
    yield
    event('MOUSEMOVE', 'NOTHING', cx - 90 * scale, cy + 35 * scale)
    yield from settle()
    screenshot('menus-rmb-left-candidate.png')
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    with bpy.context.temp_override(window=win, area=area, region=region):
        rv = bpy.context.region_data
        left = (.5, .5, -.5, -.5)
        if rv.view_perspective != 'ORTHO' or abs(abs(sum(a*b for a,b in zip(rv.view_rotation, left)))-1) > 1e-5:
            failures.append(f'Space+RMB NW must select Left; actual={tuple(rv.view_rotation)}, {rv.view_perspective}')
    event('SPACE', 'RELEASE')
    yield from settle()
    check(not failures, '\n'.join(failures))
    print('PASS actual Space main directory screenshot and RMB NW native Left view', flush=True)
    if os.environ.get('AXISMELD_TEST_VISUAL_ONLY'):
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return

    from axismeld import hotbox_runtime, runtime
    from axismeld.commands import COMMANDS
    hotbox_user = runtime.profile_directory() / 'hotbox_user.json'
    def reset_hotbox_settings():
        hotbox_user.unlink(missing_ok=True)
        hotbox_runtime.reload_settings(
            bpy.context, session={'schema_version': 1, 'settings': {}})
    observed = []
    real_dispatch = hotbox_runtime.dispatch
    def observed_dispatch(context, command, **kwargs):
        result = real_dispatch(context, command, **kwargs)
        observed.append((command, result))
        return result
    hotbox_runtime.dispatch = observed_dispatch
    settings_observed = []
    real_apply_setting = hotbox_runtime.apply_setting
    def observed_setting(context, setting, value):
        result = real_apply_setting(context, setting, value)
        settings_observed.append((setting, value, result))
        return result
    hotbox_runtime.apply_setting = observed_setting

    def locate(x=None, y=None):
        x, y = (cx, cy) if x is None else (x, y)
        event('MOUSEMOVE', 'NOTHING', x, y)
        yield from settle()

    def open_box():
        yield from locate()
        event('SPACE')
        yield

    def close_box():
        event('SPACE', 'RELEASE')
        yield from settle()

    def move(point):
        event('MOUSEMOVE', 'NOTHING', *point)
        yield from settle()

    def click(point, button='LEFTMOUSE'):
        yield from move(point)
        event(button)
        yield
        event(button, 'RELEASE')
        yield from settle()

    def current_pose():
        with bpy.context.temp_override(window=win, area=area, region=region):
            rv = bpy.context.region_data
            return tuple(rv.view_rotation), rv.view_perspective

    directions = (
        (-90, 90, 'view.left', (.5, .5, -.5, -.5)),
        (-190, 35, 'view.left', (.5, .5, -.5, -.5)),
        (-190, -35, 'view.back', (0, 0, .70710678, .70710678)),
        (190, -35, 'view.bottom', (0, 1, 0, 0)),
        (23, 0, 'view.side', (.5, .5, .5, .5)),
        (24, 0, 'view.side', (.5, .5, .5, .5)),
        (25, 0, 'view.side', (.5, .5, .5, .5)),
        (-90, 35, 'view.left', (.5, .5, -.5, -.5)),
        (90, 0, 'view.side', (.5, .5, .5, .5)),
        (0, -70, 'view.front', (.70710678, .70710678, 0, 0)),
        (-90, 0, 'view.top', (1, 0, 0, 0)),
        (-90, -35, 'view.back', (0, 0, .70710678, .70710678)),
        (90, -35, 'view.bottom', (0, 1, 0, 0)),
        (0, 70, 'view.perspective', None),
    )
    # Continuous motion crosses the retained first-level center before reaching a sector.
    # A single large synthetic jump cannot catch an underlying hover stealing the gesture.
    for requested_scale in (1.0, 2.0):
        bpy.context.preferences.view.ui_scale = requested_scale
        yield from settle(8)
        scale = bpy.context.preferences.system.ui_scale
        for dx, dy, command, rotation in directions:
            yield from open_box()
            count, setting_count = len(observed), len(settings_observed)
            event('RIGHTMOUSE')
            yield
            for distance in (1, 3, 6, 10, 15, 30, 50, 70, 90):
                event('MOUSEMOVE', 'NOTHING', cx+dx/90*distance*scale, cy+dy/90*distance*scale)
                yield
            event('RIGHTMOUSE', 'RELEASE')
            yield from settle()
            check(len(observed) == count+1 and observed[-1] == (command, {'FINISHED'}) and
                  len(settings_observed) == setting_count,
                  f'segmented motion ({dx},{dy}) at {scale}x stole {command}: {observed[count:]}')
            yield from close_box()
        yield from open_box()
        count, setting_count = len(observed), len(settings_observed)
        event('RIGHTMOUSE')
        yield
        for distance in (1, 3, 6, 10, 15):
            event('MOUSEMOVE', 'NOTHING', cx+distance*scale, cy)
            yield
        screenshot(f'menus-segmented-near-side-{scale}.png')
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        check(len(observed) == count+1 and observed[-1] == ('view.side', {'FINISHED'}) and
              len(settings_observed) == setting_count,
              f'15 logical pixels at {scale}x must select Side outside the 12px dead zone')
        yield from close_box()
    bpy.context.preferences.view.ui_scale = 1.0
    yield from settle(8)
    scale = bpy.context.preferences.system.ui_scale
    print('PASS segmented seven-direction motion and near 15px Side at 1x/2x', flush=True)
    if os.environ.get('AXISMELD_TEST_SEGMENTED_PROBE'):
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    for button in ('RIGHTMOUSE', 'LEFTMOUSE', 'MIDDLEMOUSE'):
        for dx, dy, command, rotation in directions:
            yield from open_box()
            event(button)
            yield
            event('MOUSEMOVE', 'NOTHING', cx + dx * scale, cy + dy * scale)
            yield
            count = len(observed)
            event(button, 'RELEASE')
            yield from settle()
            check(len(observed) == count + 1 and observed[-1] == (command, {'FINISHED'}),
                  f'{button} {command} must execute exactly once')
            q, projection = current_pose()
            check(projection == ('PERSP' if rotation is None else 'ORTHO'), command + ' projection')
            if rotation:
                check(abs(abs(sum(a*b for a,b in zip(q, rotation))) - 1) < 1e-5,
                      command + ' literal Z-up orientation')
            yield from close_box()
            check(len(observed) == count + 1, 'mouse action followed by Space became tap')
    print('PASS B1/B2 all default mouse buttons: seven actual directions exactly once', flush=True)

    for dx, dy in ((0, 0), (6, 0), (40, 40)):
        yield from open_box()
        original = current_pose()
        count = len(observed)
        setting_count = len(settings_observed)
        event('RIGHTMOUSE')
        yield
        event('MOUSEMOVE', 'NOTHING', cx + dx * scale, cy + dy * scale)
        yield
        event('RIGHTMOUSE', 'RELEASE')
        yield from close_box()
        check(len(observed) == count and current_pose() == original, 'NE/deadzone executed')
        check(len(settings_observed) == setting_count, 'NE/deadzone submitted a setting')
    if os.environ.get('AXISMELD_TEST_DEADZONE_PROBE'):
        print('PASS deadzone/NE dispatched neither commands nor settings; 21 direction positive controls',
              flush=True)
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    for cancel in ('SPACE', 'ESC'):
        yield from open_box()
        count = len(observed)
        original = current_pose()
        event('RIGHTMOUSE')
        yield
        event('MOUSEMOVE', 'NOTHING', cx + 90, cy)
        yield
        event(cancel, 'RELEASE' if cancel == 'SPACE' else 'PRESS')
        yield
        event('RIGHTMOUSE', 'RELEASE')
        if cancel == 'ESC':
            event('SPACE', 'RELEASE')
        yield from settle()
        check(len(observed) == count and current_pose() == original, 'reverse release/Esc committed')
    yield from open_box()
    event('RIGHTMOUSE')
    yield
    event('MOUSEMOVE', 'NOTHING', cx - 90, cy + 90)
    yield
    count = len(observed)
    event('LEFTMOUSE')
    event('LEFTMOUSE', 'RELEASE')
    yield from settle()
    check(len(observed) == count, 'second mouse committed RMB candidate')
    event('RIGHTMOUSE', 'RELEASE')
    yield from close_box()
    check(len(observed) == count + 1 and observed[-1][0] == 'view.left', 'owning mouse lost candidate')

    # Measured public labels provide input positions only; all effects below are literal.
    from axismeld_hotbox_geometry_fixture import ellipse_page, native_list, native_page, native_fixture_surface, style_list
    blf.size(0, bpy.context.preferences.ui_styles[0].widget.points * scale)
    def label_width(label):
        # Every function/directory has one semantic icon; blank slots have none.
        return blf.dimensions(0, label)[0] / scale + (20 if label else 0)

    def state_label_width(label):
        return label_width(label) + 20
    # Controls includes Restore Previous Menu Set Rows and extension-specific
    # entries. Use their real order only for input, retaining literal effects.
    root_menu = next(node for node in live_menus() if node['id'] == 'center')
    controls_menu = next(node for node in root_menu['children'] if node['id'] == 'center.controls')
    control_rows = controls_menu['children']
    control_labels = [node['label'] for node in control_rows]
    control_indices = {node['id']: i for i, node in enumerate(control_rows)}
    control_submenus = [i for i, node in enumerate(control_rows) if node['kind'] == 'menu']
    style_index = control_indices['center.controls.style']
    transparency_index = control_indices['center.controls.transparency']
    control_style_labels = ['Zones and Menu Rows', 'Zones Only', 'Center Zone Only',
                            '', 'Center Zone RMB Popups']
    modeling_control_labels = ['Modeling Only', 'Show/Hide Modeling']
    def midpoint(rect):
        check(rect is not None, 'input attempted an off-page item')
        x, y, w, h = rect
        return x+w/2, y+h/2
    def catalog_page(anchor, identifier):
        # Public authored labels/state/Options determine input positions only.
        # Dispatch, mode, cancellation and pixel expectations remain independent below.
        pending = live_menus()
        while pending:
            node = pending.pop()
            if node['id'] == identifier:
                break
            pending.extend(node['children'])
        else:
            raise AssertionError('Missing public menu: ' + identifier)
        children = node['children']
        has_state = any(child.get('indicator') for child in children)
        widths = {}
        for child in children:
            extra = 0 if child['kind'] == 'separator' else 20 + 20*has_state
            if child['kind'] != 'menu' and child['children']:
                extra += 24
            widths[child['label']] = max(widths.get(child['label'], 0),
                blf.dimensions(0, child['label'])[0]/scale + extra)
        native_fixture_surface((0, 0, win.width, win.height))
        result = native_page(anchor, [child['label'] for child in children], widths.__getitem__,
                            (region.x, region.y, region.width, region.height), scale,
                            submenu_indices=[i for i, child in enumerate(children) if child['kind'] == 'menu'])
        return {child['id']: rect for child, rect in zip(children, result['items'])}

    def shading_targets(anchor):
        rows = catalog_page(anchor, 'pane.shading')
        return [rows['maya.pane.shading.wireframe'], rows['maya.pane.shading.smooth_shade_all']]

    def page(anchor, labels, first=0):
        native_fixture_surface((0, 0, win.width, win.height))
        native_labels = (
            ['Zones and Menu Rows', 'Zones Only', 'Center Zone Only'],
            modeling_control_labels,
            control_style_labels,
            ['0%', '25%', '50%', '75%', '100%'],
        )
        button_labels = ['Left Mouse Button', 'Middle Mouse Button', 'Right Mouse Button']
        mapping_labels = ['Disabled', 'AxisMeld Views', 'Recent Commands', 'Hotbox Controls',
                          'Common', 'Select', 'Modify', 'Current Pane', 'Pane View',
                          'Pane Shading', 'Panels', 'Panel Views', 'Modeling']
        if labels == control_labels:
            return native_page(anchor, labels, state_label_width,
                               (region.x, region.y, region.width, region.height), scale,
                               first=first, submenu_indices=control_submenus)
        if labels in native_labels:
            measure = state_label_width if labels in (control_style_labels, native_labels[3]) else label_width
            return {'items': native_list(anchor, labels, measure,
                                        (region.x, region.y, region.width, region.height), scale)}
        if labels == button_labels:
            return native_page(anchor, labels, label_width,
                               (region.x, region.y, region.width, region.height), scale,
                               first=first, submenu_indices=range(3))
        if labels == mapping_labels:
            return native_page(anchor, labels, state_label_width,
                               (region.x, region.y, region.width, region.height), scale,
                               first=first)
        views = bool(labels and labels[0] == 'Perspective View')
        # view_page owns the semantic slot for full/compact leaves and its Style tail.
        measure = (lambda label: blf.dimensions(0, label)[0] / scale) if views else label_width
        return ellipse_page(anchor, labels, measure,
                            (region.x, region.y, region.width, region.height), scale, first,
                            views=views)
    def popup(anchor, labels, first=0):
        return page(anchor, labels, first)['items']
    if os.environ.get('AXISMELD_TEST_NAVIGATION_PROBE') == 'quad':
        bpy.context.preferences.view.ui_scale = 2.0
        yield from settle(8)
        scale = bpy.context.preferences.system.ui_scale
        blf.size(0, bpy.context.preferences.ui_styles[0].widget.points * scale)
        area.spaces.active.show_region_toolbar = False
        area.spaces.active.show_region_header = False
        area.spaces.active.show_region_tool_header = False
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.view3d.axismeld_view(action='TOGGLE_QUAD')
        yield from settle(8)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        cx, cy = region.x+region.width//2, region.y+region.height//2
        print('ROOMY_QUAD_2X', region.width/scale, region.height/scale, flush=True)
        check(340 <= region.width/scale < 480 and 200 <= region.height/scale < 320,
              'actual quad must exercise compact logical geometry at 2x')
        anchor = (cx-(label_width('AxisMeld')+40)*scale/2, cy-19*scale,
                  (label_width('AxisMeld')+40)*scale, 38*scale)
        labels = ['Perspective View', 'Right View', 'Bottom View', 'Front View',
                  'Back View', 'Top View', 'Left View', '', 'Hotbox Style']
        for index, command in enumerate(('view.perspective', 'view.side', 'view.bottom',
                                          'view.front', 'view.back', 'view.top', 'view.left')):
            yield from open_box()
            if index == 0:
                yield from wait_for_root(bpy.context)
                screenshot('menus-quad-2x-compact-main.png')
            event('RIGHTMOUSE')
            yield
            positions = popup(anchor, labels)
            yield from move(midpoint(positions[index]))
            if index == 0:
                screenshot('menus-quad-2x-seven-views.png')
            count = len(observed)
            event('RIGHTMOUSE', 'RELEASE')
            yield from settle()
            check(len(observed) == count+1 and observed[-1] == (command, {'FINISHED'}),
                  '2x quad visible button ' + command)
            yield from close_box()
        positions = popup(anchor, labels)
        empty_y = midpoint(positions[6])[1]
        empty_x = 2 * midpoint(positions[0])[0] - midpoint(positions[6])[0]
        for empty_point in ((empty_x, empty_y), (region.x + region.width - 10, empty_y)):
            yield from open_box()
            count, original = len(observed), current_pose()
            event('RIGHTMOUSE')
            yield
            yield from move(empty_point)
            screenshot('menus-quad-2x-empty-ne.png')
            event('RIGHTMOUSE', 'RELEASE')
            yield from settle()
            check(len(observed) == count and current_pose() == original,
                  'compact hidden Camera direction must remain non-executable')
            yield from close_box()
        print('PASS compact hidden Camera and its outer row remain empty', flush=True)
        original_snapshot = hotbox_runtime.snapshot
        def quad_snapshot(context, **kwargs):
            value = json.loads(original_snapshot(context, **kwargs))
            value['settings']['center_buttons']['RIGHTMOUSE'] = 'common.select'
            value['menus'][0]['children'][3].pop('presentation', None)
            value['menus'][0]['children'][3]['children'] = [
                dict(id=f'quad.{i}', kind='command', label=f'Entry {i:02}',
                     command='view.top' if i == 17 else 'view.front', enabled=True,
                     reason='', children=[]) for i in range(18)]
            return json.dumps(value)
        hotbox_runtime.snapshot = quad_snapshot
        yield from open_box()
        event('RIGHTMOUSE')
        yield
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        labels = [f'Entry {i:02}' for i in range(18)]
        current = page(anchor, labels)
        check(current['capacity'] == 18 and all(current['items']) and
              current['next'] is None and current['previous'] is None,
              'quad complete list must expose all 18 fixed-size rows')
        screenshot('menus-quad-2x-page-first.png')
        count = len(observed)
        event('WHEELDOWNMOUSE')
        event('WHEELUPMOUSE')
        yield from settle()
        check(len(observed) == count, 'wheel over complete list reached dispatcher')
        screenshot('menus-quad-2x-page-last.png')
        count = len(observed)
        yield from click(midpoint(current['items'][17]))
        check(len(observed) == count+1 and observed[-1] == ('view.top', {'FINISHED'}),
              '2x quad complete native list last leaf')
        yield from close_box()
        print('PASS actual 2x quad: all seven visible views and complete long-menu last leaf', flush=True)
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    if os.environ.get('AXISMELD_TEST_NAVIGATION_PROBE') in {'corner', 'latch'}:
        area.spaces.active.show_region_toolbar = False
        area.spaces.active.show_region_header = False
        area.spaces.active.show_region_tool_header = False
        yield from settle(8)
        cx, cy = region.x+2, region.y+2
        anchor = (region.x, region.y, (label_width('AxisMeld')+40)*scale, 38*scale)
        labels = ['Perspective View', 'Right View', 'Bottom View', 'Front View',
                  'Back View', 'Top View', 'Left View', '', 'Hotbox Style']
        if os.environ.get('AXISMELD_TEST_NAVIGATION_PROBE') == 'latch':
            hotbox_runtime.reload_settings(bpy.context, session={
                'schema_version': 1, 'settings': {'center_buttons': {'RIGHTMOUSE': 'pane.shading'}}})
            yield from open_box()
            event('RIGHTMOUSE')
            yield
            event('RIGHTMOUSE', 'RELEASE')
            yield from settle()
            choices = shading_targets(anchor)
            count = len(observed)
            yield from click(midpoint(choices[1]))
            check(len(observed) == count+1 and observed[-1] == ('view.shaded', {'FINISHED'}),
                  'stationary mapped-menu release at the corner reclassified the rebuilt ring')
            yield from close_box()
            print('PASS stationary corner menu entry latches, next fresh leaf click executes', flush=True)
            print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
            return
        yield from open_box()
        event('RIGHTMOUSE')
        yield
        positions = popup(anchor, labels)
        yield from move(midpoint(positions[5]))
        screenshot('menus-corner-visible-top.png')
        count = len(observed)
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        check(len(observed) == count+1 and observed[-1] == ('view.top', {'FINISHED'}),
              'visible corner Top button dispatched its displaced origin sector instead of Top')
        yield from close_box()
        print('PASS inward-clamped visible Top button dispatches Top', flush=True)
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    if os.environ.get('AXISMELD_TEST_NAVIGATION_PROBE'):
        original_snapshot = hotbox_runtime.snapshot
        def navigation_snapshot(context, **kwargs):
            value = json.loads(original_snapshot(context, **kwargs))
            value['settings']['center_buttons']['RIGHTMOUSE'] = 'common.select'
            value['menus'][0]['children'][3].pop('presentation', None)
            if os.environ.get('AXISMELD_TEST_NAVIGATION_PROBE') == 'title':
                value['settings']['center_buttons']['RIGHTMOUSE'] = 'center.controls'
            if os.environ.get('AXISMELD_TEST_NAVIGATION_PROBE') == 'gap':
                value['settings']['style'] = 'center'
            value['menus'][0]['children'][3]['children'] = [
                dict(id=f'nav.{i}', kind='command', label=f'Entry {i:02}',
                     command='view.top' if i == 17 else 'view.front', enabled=True,
                     reason='', children=[]) for i in range(18)]
            return json.dumps(value)
        hotbox_runtime.snapshot = navigation_snapshot
        anchor = (cx-(label_width('AxisMeld')+40)*scale/2, cy-19*scale,
                  (label_width('AxisMeld')+40)*scale, 38*scale)
        labels = [f'Entry {i:02}' for i in range(18)]
        yield from open_box()
        event('RIGHTMOUSE')
        yield
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        if os.environ.get('AXISMELD_TEST_NAVIGATION_PROBE') == 'title':
            controls = popup(anchor, control_labels)
            yield from click(midpoint(controls[style_index]))
            choices = popup(controls[style_index], control_style_labels)
            yield from click(midpoint(choices[2]))
            check(hotbox_runtime.current_settings()['style'] == 'center',
                  'latched child-directory click bounced immediately through its rebuilt child list')
            yield from close_box()
            print('PASS latched child directory click enters and its setting leaf executes', flush=True)
            print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
            return
        current = page(anchor, labels)
        if os.environ.get('AXISMELD_TEST_NAVIGATION_PROBE') == 'gap':
            gap_point = (cx, cy+25*scale)
            count = len(observed)
            yield from move(gap_point)
            event('LEFTMOUSE')
            yield
            yield from move((gap_point[0]+350*scale, gap_point[1]))
            event('LEFTMOUSE', 'RELEASE')
            yield from settle()
            check(len(observed) == count, 'active ellipse gap incorrectly restarted center marking')
            yield from close_box()
            print('PASS active-ring gap cannot restart center-only marking', flush=True)
            print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
            return
        count = len(observed)
        event('WHEELDOWNMOUSE')
        event('WHEELUPMOUSE')
        yield from settle()
        check(len(observed) == count, 'wheel over complete list reached dispatcher')
        screenshot('menus-next-terminal-page.png')
        count = len(observed)
        yield from click(midpoint(current['items'][17]))
        check(len(observed) == count+1 and observed[-1] == ('view.top', {'FINISHED'}),
              'complete list did not retain its last leaf after wheel consumption')
        yield from close_box()
        print('PASS complete list retains all rows and dispatches its last leaf', flush=True)
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return
    titles = input_titles()
    if os.environ.get('AXISMELD_TEST_VIEWPORT_SHOW'):
        show_anchor = titles['Show']
        rows = catalog_page(show_anchor, 'pane.show')
        isolation = 'maya.pane.show.isolate_select'
        viewport = 'maya.pane.show.viewport'

        def send_show(command, *groups, fixed_row=None):
            start = len(observed)
            yield from open_box()
            yield from settle(8)
            yield from move(midpoint(show_anchor))
            event('LEFTMOUSE')
            yield from settle(6)
            items = rows
            for group in groups:
                parent = items[group]
                yield from move(midpoint(parent))
                yield from settle(15)
                items = catalog_page(parent, group)
            yield from move(midpoint(items[fixed_row or 'm3.' + command]))
            screenshot(command + '.png')
            event('LEFTMOUSE', 'RELEASE')
            yield from settle(6)
            yield from close_box()
            if fixed_row:
                check(observed[start:] == [(command, {'RUNNING_MODAL'})],
                      f'Expected a confirmation dialog from {command}, got {observed[start:]}')
                screenshot(command + '-dialog.png')
                event('ESC')
                event('ESC', 'RELEASE')
                yield from settle(8)
                check(not win.modal_operators, 'Dialog or hotbox remained after cancelling')
            else:
                check(observed[start:] == [(command, {'FINISHED'})], f'Expected {command}, received {observed[start:]}')

        view = area.spaces.active
        cube = bpy.data.objects['Cube']
        yield from send_show('display.viewport_none')
        check(not view.show_object_viewport_mesh, 'Mesh still shown')
        yield from send_show('display.viewport_mesh', viewport)
        check(view.show_object_viewport_mesh and not view.show_object_viewport_light, 'Wrong type filter')
        yield from send_show('display.preset_save', fixed_row='maya.pane.show.save_current_selection')
        check(view.show_object_viewport_mesh and not view.show_object_viewport_light, 'Save changed visibility')
        yield from send_show('display.viewport_all')
        check(view.show_object_viewport_light, 'Light still missing')
        yield from send_show('display.isolate', isolation)
        check(view.local_view is not None and cube.local_view_get(view), 'Isolation missing')
        yield from send_show('display.isolate_subtract', isolation)
        check(view.local_view is not None and not cube.local_view_get(view) and cube.select_get(),
              'Selection or empty isolation lost')
        yield from send_show('display.isolate_add', isolation)
        check(cube.local_view_get(view), 'Add missing')
        yield from send_show('display.isolate_load', isolation)
        check(cube.local_view_get(view), 'Load missing')
        group = isolation + '.bookmarks'
        yield from send_show('display.isolation_bookmark', isolation, group,
                             fixed_row=group + '.bookmark_current_objects')
        from axismeld.view_isolation import bookmarks
        check(not bookmarks(bpy.context.scene), 'Cancelled bookmark must not be persisted')
        hotbox_runtime.dispatch = real_dispatch
        hotbox_runtime.apply_setting = real_apply_setting
        print('AXISMELD_PANEL_SHOW_INPUT_PASS', flush=True)
        print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)
        return

    shading = titles['Shading']
    shading_items = shading_targets(shading)
    review_failures = []
    # Releasing anywhere except a title/parent must discard the old executable popup.
    common_labels = ['File', 'Edit', 'Create', 'Select', 'Modify', 'Display', 'Windows']
    with bpy.context.temp_override(window=win, area=area, region=region):
        common = json.loads(hotbox_runtime.snapshot(bpy.context))['menus'][0]['children']
    check([node['label'] for node in common] == common_labels and
          common[0]['id'] == 'common.file' and common[0]['kind'] == 'menu' and common[0]['enabled'],
          'cancellation fixture must address the actual seven-item public Common row')
    shading_nodes = next(node for node in live_menus()[1]['children']
                         if node['id'] == 'pane.shading')['children']
    disabled_id = 'maya.pane.shading.cycle_rig_display_mode'
    disabled_node = next(node for node in shading_nodes if node['id'] == disabled_id)
    check(disabled_node['kind'] == 'command' and not disabled_node['enabled'] and
          disabled_node['command'] == 'view.cycle_rig_display' and disabled_node['reason'], 'cancellation requires an actual unavailable Maya Shading leaf')
    disabled_rect = catalog_page(shading, 'pane.shading')[disabled_id]
    for target, point in (('blank', (cx-300*scale, cy-180*scale)),
                          ('disabled', midpoint(disabled_rect))):
        yield from open_box()
        yield from move(midpoint(shading))
        event('LEFTMOUSE')
        yield
        yield from move(point)
        event('LEFTMOUSE', 'RELEASE')
        yield from settle()
        screenshot(f'menus-cancel-{target}.png')
        count = len(observed)
        yield from click(midpoint(shading_items[0]))
        if len(observed) != count:
            review_failures.append(f'ordinary dropdown {target} release left an executable child')
        yield from close_box()
    yield from open_box()
    count = len(observed)
    yield from click(midpoint(shading))
    yield from move(midpoint(shading_items[0]))
    check(len(observed) == count, 'title release or leaf hover executed without fresh press')
    screenshot('menus-click-shading.png')
    yield from click(midpoint(shading_items[0]))
    check(len(observed) == count+1 and observed[-1][0] == 'view.wireframe' and
          area.spaces.active.shading.type == 'WIREFRAME', 'click browse wireframe failed')
    yield from close_box()
    yield from open_box()
    yield from move(midpoint(shading))
    event('LEFTMOUSE')
    yield
    yield from move(midpoint(shading_items[1]))
    count = len(observed)
    event('LEFTMOUSE', 'RELEASE')
    yield from settle()
    check(len(observed) == count+1 and observed[-1][0] == 'view.shaded' and
          area.spaces.active.shading.type == 'SOLID', 'held drag did not dispatch Solid exactly once')
    yield from close_box()
    print('PASS B4 click browse and held drag dispatch actual shading commands', flush=True)

    # In the disposable unsaved scene Increment and Save cannot run.
    file_id = 'maya.common.file.increment_and_save'
    file_menu = next(node for node in live_menus()[0]['children'] if node['id'] == 'common.file')
    unsaved = next(node for node in file_menu['children'] if node['id'] == file_id)
    check(not bpy.data.is_saved and unsaved['command'] == 'file.save_incremental' and
          not unsaved['enabled'] and unsaved['reason'], 'expected unavailable incremental save')
    yield from open_box()
    count = len(observed)
    file_title = titles['File']
    yield from click(midpoint(file_title))
    file_rows = catalog_page(file_title, 'common.file')
    yield from click(midpoint(file_rows[file_id]))
    screenshot('menus-disabled-file-reason.png')
    yield from close_box()
    check(len(observed) == count and len([r for r in area.regions if r.type == 'WINDOW']) == 1,
          'disabled File item executed or became tap')

    # Close-before mode command: no stale draw pointer and no residual Space playback.
    select = titles['Select']
    select_items = catalog_page(select, 'common.select')
    yield from open_box()
    yield from move(midpoint(select))
    event('LEFTMOUSE')
    yield
    yield from move(midpoint(select_items['maya.common.select.object_component']))
    event('LEFTMOUSE', 'RELEASE')
    yield from settle()
    check(bpy.context.object.mode == 'EDIT', 'mode command did not run before Space release')
    screenshot('menus-mode-change-closed.png')
    yield from close_box()
    check(not win.screen.is_animation_playing, 'residual Space played animation after mode change')
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.object.mode_set(mode='OBJECT')
    yield from settle()

    center = (cx-(label_width('AxisMeld')+40)*scale/2, cy-19*scale,
              (label_width('AxisMeld')+40)*scale, 38*scale)
    # Blender's quad toggle stays in the explicitly separate extension tree.
    hotbox_runtime.reload_settings(bpy.context, session={
        'schema_version': 1, 'settings': {'center_buttons': {'RIGHTMOUSE': 'internal.blender'}}})
    yield from open_box()
    yield from move(midpoint(center))
    event('RIGHTMOUSE')
    yield
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    panel_items = catalog_page(center, 'internal.blender')
    count = len(observed)
    yield from click(midpoint(panel_items['pane.panels.toggle_quad']))
    region = next(r for r in area.regions if r.type == 'WINDOW')
    check(len([r for r in area.regions if r.type == 'WINDOW']) == 4 and
          len(observed) == count+1 and observed[-1][0] == 'view.toggle_quad',
          'actual Blender quad leaf failed to close before destroying its source region')
    yield from close_box()
    check(not win.screen.is_animation_playing, 'quad handoff leaked captured Space')
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.view3d.axismeld_view(action='TOGGLE_QUAD')
    yield from settle()
    region = next(r for r in area.regions if r.type == 'WINDOW')

    # Map center to an ordinary menu and to the root center; null cancels a tap only.
    def settings(mapping):
        hotbox_runtime.reload_settings(bpy.context, session={
            'schema_version': 1, 'settings': {'center_buttons': {'RIGHTMOUSE': mapping}}})
    settings('pane.shading')
    yield from open_box()
    event('RIGHTMOUSE')
    yield
    mapped_items = shading_targets(center)
    yield from move(midpoint(mapped_items[0]))
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    check(area.spaces.active.shading.type == 'WIREFRAME', 'center ordinary mapping became marking')
    yield from close_box()
    settings('center')
    yield from open_box()
    event('RIGHTMOUSE')
    yield
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    root_items = popup(center, ['Recent Commands', 'AxisMeld', 'Hotbox Controls'])
    yield from click(midpoint(root_items[1]))
    yield from settle()
    screenshot('menus-center-root-duplicate-views.png')
    view_items = popup(root_items[1], ['Perspective View', 'Right View', 'Bottom View', 'Front View',
                                     'Back View', 'Top View', 'Left View', '', 'Hotbox Style'])
    yield from click(midpoint(view_items[5]))
    check(observed[-1][0] == 'view.top' and current_pose()[1] == 'ORTHO',
          'root-center duplicate views node did not open its own deeper popup')
    yield from close_box()
    settings(None)
    yield from open_box()
    count = len(observed)
    event('RIGHTMOUSE')
    yield
    event('MOUSEMOVE', 'NOTHING', cx+90, cy)
    yield
    event('RIGHTMOUSE', 'RELEASE')
    yield from close_box()
    check(len(observed) == count, 'null center mapping executed or became short tap')
    reset_hotbox_settings()

    # Center-only applies to blank WINDOW content, retaining actual mouse-press origin.
    # B is far from Space's A origin and all visible center/popup rectangles.
    blank = (cx-230*scale, cy-130*scale)
    hotbox_runtime.reload_settings(bpy.context, session={
        'schema_version': 1, 'settings': {'style': 'center'}})
    for dx, dy, command, rotation in directions:
        yield from open_box()
        yield from move(blank)
        event('RIGHTMOUSE')
        yield
        yield from move((blank[0]+dx*scale, blank[1]+dy*scale))
        count = len(observed)
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        check(len(observed) == count+1 and observed[-1] == (command, {'FINISHED'}),
              f'center blank RMB {command} must use actual press origin and execute exactly once')
        q, projection = current_pose()
        check(projection == ('PERSP' if rotation is None else 'ORTHO'), 'blank ' + command)
        if rotation:
            check(abs(abs(sum(a*b for a,b in zip(q, rotation))) - 1) < 1e-5,
                  'blank ' + command + ' orientation')
        yield from close_box()
        check(len(observed) == count+1, 'center blank release became tap')
    print('PASS center blank RMB seven views use actual press origin', flush=True)

    hotbox_runtime.reload_settings(bpy.context, session={
        'schema_version': 1, 'settings': {'style': 'center', 'center_buttons': {
            'LEFTMOUSE': 'views', 'MIDDLEMOUSE': 'pane.shading', 'RIGHTMOUSE': None}}})
    yield from open_box()
    yield from move(blank)
    count = len(observed)
    event('RIGHTMOUSE')
    yield
    yield from move((blank[0]+90*scale, blank[1]))
    event('RIGHTMOUSE', 'RELEASE')
    yield from close_box()
    check(len(observed) == count, 'center blank null mapping executed or became tap')
    yield from open_box()
    yield from move(blank)
    event('MIDDLEMOUSE')
    yield
    # Keep the native mapped menu latched; moving to the parent center is a return.
    event('MIDDLEMOUSE', 'RELEASE')
    yield from settle()
    screenshot('menus-center-blank-mapped-shading.png')
    # Fresh LMB has views mapping, but an existing actual leaf must win over fallback.
    count = len(observed)
    yield from click(midpoint(mapped_items[1]))
    check(len(observed) == count+1 and observed[-1] == ('view.shaded', {'FINISHED'}) and
          area.spaces.active.shading.type == 'SOLID',
          'center blank ordinary mapping or existing leaf priority failed')
    yield from close_box()
    yield from open_box()
    yield from move(blank)
    count = len(observed)
    event('LEFTMOUSE')
    yield
    yield from move((blank[0], blank[1]-70*scale))
    event('LEFTMOUSE', 'RELEASE')
    yield from close_box()
    check(len(observed) == count+1 and observed[-1][0] == 'view.front',
          'center blank independent LMB views mapping failed')
    # This point lies west of the center. Explicitly leave the outer RMB
    # unbound so that only a regression to center fallback can dispatch Views.
    for style in ('rows', 'zones'):
        hotbox_runtime.reload_settings(bpy.context, session={
            'schema_version': 1, 'settings': {'style': style, 'zone_buttons': {'west.RIGHTMOUSE': None}}})
        current = hotbox_runtime.current_settings()
        check(current['center_buttons']['RIGHTMOUSE'] == 'views' and
              current['zone_buttons']['west.RIGHTMOUSE'] is None, 'outer isolation fixture is invalid')
        yield from open_box()
        yield from move(blank)
        count = len(observed)
        event('RIGHTMOUSE')
        yield
        yield from move((blank[0]+90*scale, blank[1]))
        event('RIGHTMOUSE', 'RELEASE')
        yield from close_box()
        check(len(observed) == count, style + ' blank unexpectedly became central mapping')
    print('PASS center blank independent views/menu/null mappings, leaf priority and rows/zones isolation',
          flush=True)
    reset_hotbox_settings()

    # Style is a tail of the held overlay. Do not release the owning RMB to enter it.
    yield from open_box()
    event('RIGHTMOUSE')
    yield
    central_list = popup(center, ['Perspective View', 'Right View', 'Bottom View', 'Front View',
                                  'Back View', 'Top View', 'Left View', '', 'Hotbox Style'])
    yield from move(midpoint(central_list[8]))
    central_styles = style_list(central_list[8], state_label_width,
                               (region.x, region.y, region.width, region.height), scale)
    if native_style_probe:
        path = screenshot('menus-native-style-background.png')
        image = bpy.data.images.load(str(path), check_existing=False)
        pixels, image_width = list(image.pixels), image.size[0]
        x, y, w, h = central_styles[0]
        # Ordinary menus have one uninterrupted background between rows, including
        # outside the text. Old floating cards expose the viewport in this strip.
        samples = [pixels[(yy*image_width+xx)*4:(yy*image_width+xx)*4+3]
                   for yy in range(int(y-3*scale), int(y-scale))
                   for xx in range(int(x+6*scale), int(x+12*scale))]
        check(samples and all(r > .7 and g < .2 and b < .1 for r, g, b in samples),
              'Style must render a continuous opaque native menu background between rows')
        bpy.data.images.remove(image)
    yield from move(midpoint(central_styles[1]))
    screenshot('menus-fresh-style-drag-candidate.png')
    count = len(observed)
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    with bpy.context.temp_override(window=win, area=area, region=region):
        check(json.loads(hotbox_runtime.snapshot(bpy.context))['settings']['style'] == 'zones' and
              len(observed) == count, 'held Style tail/list must select its setting')
    yield from close_box()
    reset_hotbox_settings()

    yield from open_box()
    event('RIGHTMOUSE')
    yield
    count = len(observed)
    yield from move(midpoint(central_list[8]))
    yield from move(midpoint(central_styles[1]))
    yield from move((cx, cy))
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    with bpy.context.temp_override(window=win, area=area, region=region):
        check(json.loads(hotbox_runtime.snapshot(bpy.context))['settings']['style'] == 'rows' and
              len(observed) == count, 'return from Style to neutral center must cancel without latching')
    yield from close_box()
    reset_hotbox_settings()

    # Backtracking must restore view sectors without needing a fresh mouse press.
    yield from open_box()
    event('RIGHTMOUSE')
    yield
    count = len(observed)
    yield from move(midpoint(central_list[8]))
    yield from move((cx, cy))
    yield from move((cx+15*scale, cy))
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    check(len(observed) == count+1 and observed[-1] == ('view.side', {'FINISHED'}),
          'Style -> center -> short Right gesture did not restore view sectors')
    yield from close_box()

    yield from open_box()
    event('RIGHTMOUSE')
    yield
    count, settings_count = len(observed), len(settings_observed)
    yield from move(midpoint(central_list[9]))
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    check(len(observed) == count and len(settings_observed) == settings_count,
          'empty NE gap must neither dispatch nor fall back to a direction')
    yield from close_box()

    yield from open_box()
    event('RIGHTMOUSE')
    yield
    yield from move(midpoint(central_list[8]))
    yield from move(midpoint(central_styles[1]))
    event('SPACE', 'RELEASE')
    yield from settle()
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    check(len(observed) == count and len(settings_observed) == settings_count and
          not win.screen.is_animation_playing,
          'Space release in Style must cancel without applying a setting or leaking playback')
    print('PASS held Style selection, center backtracking, empty NE gap and Space cleanup', flush=True)

    # Ordinary Controls settings still rebuild the same live hotbox through the native bridge.
    control_width = (label_width('Hotbox Controls') + 40)*scale
    controls = (center[0]+center[2]+83.6*scale, cy-19*scale, control_width, 38*scale)
    control_items = popup(controls, control_labels)
    yield from open_box()
    yield from click(midpoint(controls))
    screenshot('menus-controls-live.png')
    yield from click(midpoint(control_items[style_index]))
    screenshot('menus-controls-style-open.png')
    style_items = popup(control_items[style_index], control_style_labels)
    yield from click(midpoint(style_items[2]))
    with bpy.context.temp_override(window=win, area=area, region=region):
        check(json.loads(hotbox_runtime.snapshot(bpy.context))['settings']['style'] == 'center',
              'actual style leaf did not update settings')
    screenshot('menus-style-center-live.png')
    count = len(observed)
    yield from click(midpoint(shading))
    yield from click(midpoint(shading_items[0]))
    check(len(observed) == count, 'hidden row still dispatched after immediate style rebuild')
    yield from close_box()
    reset_hotbox_settings()
    # The two other short settings lists use their actual Controls parents and setting leaves.
    yield from open_box()
    yield from click(midpoint(controls))
    yield from click(midpoint(control_items[control_indices['center.controls.modeling']]))
    row_items = popup(control_items[control_indices['center.controls.modeling']], modeling_control_labels)
    screenshot('menus-rows-open.png')
    yield from click(midpoint(row_items[1]))
    with bpy.context.temp_override(window=win, area=area, region=region):
        check(json.loads(hotbox_runtime.snapshot(bpy.context))['settings']['rows'] ==
              ['common', 'pane'], 'actual Show/Hide Modeling leaf did not update settings')
    check(settings_observed[-1][:2] == ('row.modeling', 'toggle'),
          'actual Show/Hide Modeling leaf bypassed shared settings dispatch')
    yield from close_box()
    reset_hotbox_settings()

    yield from open_box()
    yield from click(midpoint(controls))
    yield from click(midpoint(control_items[transparency_index]))
    transparency_items = popup(control_items[transparency_index], ['0%', '25%', '50%', '75%', '100%'])
    screenshot('menus-transparency-open.png')
    yield from click(midpoint(transparency_items[3]))
    with bpy.context.temp_override(window=win, area=area, region=region):
        check(json.loads(hotbox_runtime.snapshot(bpy.context))['settings']['transparency'] == 75,
              'actual Transparency leaf did not update settings')
    check(settings_observed[-1][:2] == ('transparency', '75'),
          'actual Transparency leaf bypassed shared settings dispatch')
    yield from close_box()
    reset_hotbox_settings()
    print('PASS visible Modeling and Set Transparency lists changed shared runtime settings', flush=True)

    # AxisMeld mappings belong to Blender Extensions, not Maya Hotbox Controls.
    hotbox_runtime.reload_settings(bpy.context, session={
        'schema_version': 1, 'settings': {'center_buttons': {'LEFTMOUSE': 'internal.blender'}}})
    yield from open_box()
    yield from move(midpoint(center))
    event('LEFTMOUSE')
    yield
    event('LEFTMOUSE', 'RELEASE')
    yield from settle()
    extensions = catalog_page(center, 'internal.blender')
    button_owner = extensions['center.controls.buttons']
    yield from click(midpoint(button_owner))
    button_items = popup(button_owner, ['Left Mouse Button', 'Middle Mouse Button',
                                       'Right Mouse Button'])
    yield from click(midpoint(button_items[2]))
    mapping_labels = ['Disabled', 'AxisMeld Views', 'Recent Commands', 'Hotbox Controls',
                      'Common', 'Select', 'Modify', 'Current Pane', 'Pane View',
                      'Pane Shading', 'Panels', 'Panel Views', 'Modeling']
    mapping_page = page(button_items[2], mapping_labels)
    check(all(mapping_page['items']), 'complete mapping list omitted a choice')
    mapping_items = mapping_page['items']
    screenshot('menus-controls-center-button-open.png')
    yield from click(midpoint(mapping_items[9]))
    with bpy.context.temp_override(window=win, area=area, region=region):
        check(json.loads(hotbox_runtime.snapshot(bpy.context))['settings']['center_buttons']
              ['RIGHTMOUSE'] == 'pane.shading',
              'visible center-button Controls did not persist another registered menu')
    check(json.loads(hotbox_user.read_text(encoding='utf-8')) == {
        'schema_version': 1,
        'settings': {'center_buttons': {'RIGHTMOUSE': 'pane.shading'}},
    }, 'visible center-button Controls did not write a delta-only user layer')
    yield from close_box()
    print('PASS visible Controls center-button click persisted one delta setting', flush=True)

    # A successful leaf is visible and replayable through the session-only Recent menu.
    recent_command = hotbox_runtime.recent.items()[0]
    recent_width = (label_width('Recent Commands') + 40)*scale
    recent_rect = (center[0]-83.6*scale-recent_width, cy-19*scale, recent_width, 38*scale)
    yield from open_box()
    yield from click(midpoint(recent_rect))
    recent_labels = [COMMANDS[command].label for command in hotbox_runtime.recent.items()]
    recent_items = popup(recent_rect, recent_labels)
    screenshot('menus-recent-open.png')
    count = len(observed)
    yield from click(midpoint(recent_items[0]))
    check(len(observed) == count+1 and observed[-1] == (recent_command, {'FINISHED'}),
          'visible Recent did not replay the newest available command')
    yield from close_box()
    print('PASS visible Recent opened and replayed newest currently available command', flush=True)
    reset_hotbox_settings()

    # Changing the live viewport geometry/scale invalidates the captured drawing context.
    preferences = bpy.context.window_manager.keyconfigs.active.preferences
    preferences.hotbox_tap_seconds = 1.0
    yield from open_box()
    count = len(observed)
    bpy.context.preferences.view.ui_scale = 1.25
    yield from settle(8)
    yield from close_box()
    check(len(observed) == count, 'live viewport scale change kept stale drawing/tap context')
    preferences.hotbox_tap_seconds = .4
    bpy.context.preferences.view.ui_scale = 1.0
    yield from settle(8)

    for requested_scale in (1.0, 1.25, 1.5, 2.0):
        content_corners = {}
        bpy.context.preferences.view.ui_scale = requested_scale
        yield from settle(8)
        scale = bpy.context.preferences.system.ui_scale
        check(abs(scale-requested_scale) < .05, 'UI scaling fixture did not apply')
        print('SCALE_RECT', requested_scale, 'area', area.x, area.y, area.width, area.height,
              'region', region.x, region.y, region.width, region.height, flush=True)
        blf.size(0, bpy.context.preferences.ui_styles[0].widget.points * scale)
        yield from open_box()
        yield from settle(20)
        screenshot(f'menus-scale-{requested_scale}-center-main.png')
        yield from close_box()
        # A receipt-only F14 diagnostic identifies the native visual region. Product
        # acceptance below still uses untouched actual Space preset bindings.
        bpy.utils.register_class(AXISMELD_OT_menu_region_probe)
        km = bpy.context.window_manager.keyconfigs.active.keymaps['3D View Generic']
        probe = km.keymap_items.new('axismeld.menu_region_probe', 'F14', 'PRESS')
        yield from settle()
        if requested_scale == 2.0:
            # Earlier scales hide overlaps for their content-corner checks. Restore the
            # toolbar explicitly for this independent rejection regression.
            area.spaces.active.show_region_toolbar = True
            yield from settle(8)
            tool_regions = [candidate for candidate in area.regions
                            if candidate.type == 'TOOLS' and candidate.width > 2
                            and candidate.height > 2]
            check(len(tool_regions) == 1, '2x overlap fixture needs one expanded TOOLS region')
            toolbar = tool_regions[0]
            toolbar_point = (toolbar.x + toolbar.width // 2,
                             toolbar.y + toolbar.height // 2)
            event('MOUSEMOVE', 'NOTHING', *toolbar_point)
            yield from settle()
            received = len(region_receipts)
            event('F14')
            yield
            event('F14', 'RELEASE')
            yield from settle()
            print('OVERLAP_RECEIPT', toolbar_point, region_receipts[received:], flush=True)
            check(len(region_receipts) > received and region_receipts[-1][1] == 'TOOLS',
                  f'2x toolbar interior {toolbar_point} expected TOOLS receipt; '
                  f'observed={region_receipts[received:]}')
            count = len(observed)
            event('SPACE')
            yield
            event('SPACE', 'RELEASE')
            yield from settle()
            check(len(observed) == count, 'Space hotbox must not expand into TOOLS')
            if win.screen.is_animation_playing:
                with bpy.context.temp_override(window=win):
                    bpy.ops.screen.animation_cancel(restore_frame=False)
        area.spaces.active.show_region_toolbar = False
        area.spaces.active.show_region_ui = False
        area.spaces.active.show_region_header = False
        area.spaces.active.show_region_tool_header = False
        yield from settle(8)
        for corner, x, y, sx, sy in (
                ('sw', region.x, region.y, 1, 1),
                ('se', region.x+region.width-1, region.y, -1, 1),
                ('nw', region.x, region.y+region.height-1, 1, -1),
                ('ne', region.x+region.width-1, region.y+region.height-1, -1, -1)):
            for ax, ay in ((0, 0), (1, 0), (0, 1), (1, 1)):
                px, py = x+ax*sx, y+ay*sy
                event('MOUSEMOVE', 'NOTHING', px, py)
                yield from settle()
                received = len(region_receipts)
                event('F14')
                yield
                event('F14', 'RELEASE')
                yield from settle()
                receipt = region_receipts[-1] if len(region_receipts) > received else None
                print('CONTENT_BOUNDARY_RECEIPT', corner, px, py, receipt, flush=True)
                if receipt and receipt[1] == 'WINDOW':
                    content_corners[corner] = (px, py)
                    break
            check(corner in content_corners, 'No WINDOW content within adjacent native boundary pixel')
        km.keymap_items.remove(probe)
        bpy.utils.unregister_class(AXISMELD_OT_menu_region_probe)
        print('GUI matrix uses measured first WINDOW content pixels; pure layout retains literal0/0', requested_scale, flush=True)
        # Use actual viewport boundary coordinates, never a safe inset center substitute.
        # Probe top-corner origin sectors close to the real press, outside its dead zone:
        # the old +/-90 endpoint now intersects a different visible inward-clamped button,
        # which correctly takes precedence over a direction-only sector.
        for corner, x, y, dx, dy, command in (
                ('sw', region.x, region.y, 90, 0, 'view.side'),
                ('se', region.x+region.width-1, region.y, -90, 0, 'view.top'),
                ('nw', region.x, region.y+region.height-1, 15, -15, 'view.bottom'),
                ('ne', region.x+region.width-1, region.y+region.height-1, -15, -15, 'view.back')):
            x, y = content_corners.get(corner, (x, y))
            event('MOUSEMOVE', 'NOTHING', x, y)
            yield from settle()
            print('GUI_CORNER', corner, x, y, flush=True)
            event('SPACE')
            yield from settle()
            check(not win.screen.is_animation_playing, 'actual WINDOW content Space started playback')
            if corner == 'sw':
                yield from wait_for_root(bpy.context)
                screenshot(f'menus-scale-{requested_scale}-corner-main.png')
            event('RIGHTMOUSE')
            yield
            event('MOUSEMOVE', 'NOTHING', x+dx*scale, y+dy*scale)
            yield
            if corner == 'sw':
                yield from settle()
                screenshot(f'menus-scale-{requested_scale}-corner-marking.png')
            count = len(observed)
            event('RIGHTMOUSE', 'RELEASE')
            yield from settle()
            check(len(observed) == count+1 and observed[-1][0] == command,
                  f'scale={scale} true {corner} corner expected exactly one {command}; '
                  f'origin={(x, y)}, observed={observed[count:]}')
            yield from close_box()
            check(not win.screen.is_animation_playing, 'actual content gesture leaked Space playback')
    bpy.context.preferences.view.ui_scale = 1.0
    yield from settle(8)
    scale = bpy.context.preferences.system.ui_scale
    blf.size(0, bpy.context.preferences.ui_styles[0].widget.points * scale)
    print('PASS B9 all four corners: scales1/1.25/1.5/2 measured content boundary', flush=True)

    # Native malformed snapshot must cancel without leaving a handler that steals the next Space.
    real_snapshot = hotbox_runtime.snapshot
    hotbox_runtime.snapshot = lambda _context: '{'
    yield from open_box()
    yield from close_box()
    hotbox_runtime.snapshot = real_snapshot
    yield from open_box()
    event('RIGHTMOUSE')
    yield
    event('MOUSEMOVE', 'NOTHING', cx-90, cy+90)
    yield
    count = len(observed)
    event('RIGHTMOUSE', 'RELEASE')
    yield from close_box()
    check(len(observed) == count+1 and observed[-1][0] == 'view.left',
          'malformed invoke leaked a modal handler')

    # Split only this disposable window to exercise an actual small viewport and row overflow.
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.screen.area_split(direction='VERTICAL', factor=.34)
    yield from settle(8)
    area = min((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.screen.area_split(direction='HORIZONTAL', factor=.42)
    yield from settle(8)
    area = min((a for a in win.screen.areas if a.type == 'VIEW_3D' and a.width < 600),
               key=lambda a: a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    cx, cy = region.x+region.width//2, region.y+region.height//2
    check(480 <= region.width/scale < 600 and 320 <= region.height/scale < 420,
          f'small viewport fixture not within supported bounds: {region.width}x{region.height}')
    print('SMALL_VIEWPORT', region.x, region.y, region.width, region.height, flush=True)
    area.spaces.active.show_region_toolbar = False
    yield from open_box()
    screenshot('menus-small-row-first.png')
    # Main titles are complete; wheel ownership must not zoom the source or
    # dispatch a title where the removed paging controls used to be.
    count, distance = len(observed), region.data.view_distance
    event('WHEELDOWNMOUSE')
    event('WHEELUPMOUSE')
    yield from settle()
    screenshot('menus-small-row-complete.png')
    check(len(observed) == count and region.data.view_distance == distance,
          'wheel over complete main titles dispatched or zoomed')
    yield from close_box()

    # A bounded native-parser fixture provides real overflow at two independent popup owners.
    # No replacement key binding: actual Space still invokes the installed adapter and parser.
    real_snapshot = hotbox_runtime.snapshot
    def long_snapshot(context, **kwargs):
        value = json.loads(real_snapshot(context, **kwargs))
        value['settings']['center_buttons']['RIGHTMOUSE'] = 'common.select'
        parent = value['menus'][0]['children'][3]
        parent.pop('presentation', None)
        def leaf(identifier, label, command):
            return dict(id=identifier, kind='command', label=label, command=command,
                        enabled=True, reason='', children=[])
        child = dict(id='fixture.child', kind='menu', label='Nested Entries', command='',
                     enabled=True, reason='', children=[
                         leaf(f'fixture.child.{i}', f'Child {i:02}', 'view.top' if i == 17 else 'view.front')
                         for i in range(18)])
        parent['children'] = [child] + [leaf(f'fixture.parent.{i}', f'Parent {i:02}', 'view.side')
                                            for i in range(17)]
        return json.dumps(value)
    hotbox_runtime.snapshot = long_snapshot
    yield from open_box()
    event('RIGHTMOUSE')
    yield
    event('RIGHTMOUSE', 'RELEASE')
    yield from settle()
    center = (cx-(label_width('AxisMeld')+40)*scale/2, cy-19*scale,
              (label_width('AxisMeld')+40)*scale, 38*scale)
    parent_labels = ['Nested Entries']+[f'Parent {i:02}' for i in range(17)]
    parent_page = page(center, parent_labels)
    child_anchor = parent_page['items'][0]
    yield from click(midpoint(child_anchor))
    child_labels = [f'Child {i:02}' for i in range(18)]
    child_page = page(child_anchor, child_labels)
    screenshot('menus-small-parent-child-first.png')
    check(all(parent_page['items']) and all(child_page['items']) and
          child_page['back'] is None and child_page['next'] is None,
          'complete nested directories omitted rows or invented navigation')
    count = len(observed)
    # Return through a real parent row, not the removed synthetic Back button.
    yield from move(midpoint(parent_page['items'][1]))
    yield from settle()
    check(len(observed) == count, 'hovering a parent leaf dispatched it')
    screenshot('menus-small-return-parent.png')
    yield from click(midpoint(parent_page['items'][1]))
    check(len(observed) == count+1 and observed[-1] == ('view.side', {'FINISHED'}),
          'parent did not own its leaf after returning from the nested native list')
    yield from click((cx, cy), 'RIGHTMOUSE')
    parent_page = page(center, parent_labels)
    child_anchor = parent_page['items'][0]
    yield from click(midpoint(child_anchor))
    child_page = page(child_anchor, child_labels)
    count = len(observed)
    yield from click(midpoint(child_page['items'][17]))
    check(len(observed) == count+1 and observed[-1] == ('view.top', {'FINISHED'}),
          'reopened child did not own its complete last leaf')
    yield from close_box()
    hotbox_runtime.snapshot = real_snapshot
    print('PASS B9 actual small source, complete main titles and nested owner navigation', flush=True)
    # Small source panes use the whole-window fallback and retain the trigger lifecycle.
    for dimension in ('width', 'height'):
        if dimension == 'height':
            area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'),
                       key=lambda a: a.width*a.height)
            region = next(r for r in area.regions if r.type == 'WINDOW')
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.area_split(direction='VERTICAL' if dimension == 'width' else 'HORIZONTAL',
                                      factor=.5 if dimension == 'width' else .18)
        yield from settle(8)
        candidates = [a for a in win.screen.areas if a.type == 'VIEW_3D']
        area = min(candidates, key=lambda a: a.width if dimension == 'width' else a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        check((region.width/scale < 340 and region.height/scale >= 200) if dimension == 'width'
              else (region.height/scale < 200 and region.width/scale >= 340),
              f'small-source {dimension} fixture must isolate one limit: {region.width}x{region.height}')
        print('SMALL_SOURCE_VIEWPORT', dimension, region.x, region.y, region.width, region.height, flush=True)
        cx, cy = region.x+region.width//2, region.y+region.height//2
        count = len(observed)
        yield from open_box()
        yield from close_box()
        if (len(observed) != count+1 or observed[-1] != ('view.toggle_quad', {'FINISHED'})
                or not area.spaces.active.region_quadviews):
            review_failures.append(f'small-source {dimension} short tap did not toggle quad')
        if area.spaces.active.region_quadviews:
            region = next(r for r in area.regions if r.type == 'WINDOW')
            with bpy.context.temp_override(window=win, area=area, region=region):
                real_dispatch(bpy.context, 'view.toggle_quad')
            yield from settle(8)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        cx, cy = region.x+region.width//2, region.y+region.height//2
        count = len(observed)
        yield from open_box()
        yield from settle(20)
        screenshot(f'menus-unsupported-{dimension}-hold.png')
        yield from close_box()
        check(len(observed) == count and not area.spaces.active.region_quadviews,
              f'small-source {dimension} hold toggled layout')
        yield from open_box()
        event('RIGHTMOUSE')
        yield
        event('SPACE', 'RELEASE')
        yield
        event('RIGHTMOUSE', 'RELEASE')
        yield from settle()
        check(len(observed) == count, f'small-source {dimension} mouse gesture became tap')
        check(not win.screen.is_animation_playing, f'small-source {dimension} leaked Space playback')
    check(not review_failures, '\n'.join(review_failures))
    print('PASS review regression: ordinary cancellation and small-source width/height tap/hold', flush=True)
    hotbox_runtime.dispatch = real_dispatch
    hotbox_runtime.apply_setting = real_apply_setting
    print('PASS B2/B3/B4/B8 cancel, two buttons, disabled, mode cleanup, center remaps', flush=True)
    print('AXISMELD_HOTBOX_MENU_EVENTS_PASS', flush=True)


steps = suite()
def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None

bpy.app.timers.register(tick, first_interval=1)
