# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#26. Visible Common summary and on-demand access to the original data."""
import os
from pathlib import Path
import sys
import traceback

import bpy
from bl_ui import space_axismeld_channel_links as links, space_axismeld_dock as dock

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def suite():
    win = C.window
    assert win.workspace.get('axismeld_maya_layout')
    props = next(a for a in win.screen.areas if a.type == 'PROPERTIES')
    assert dock.channel_host.is_common(props)
    region = next(r for r in props.regions if r.type == 'WINDOW')
    obj = win.view_layer.objects.active
    root = win.scene.collection
    assert obj.type == 'MESH' and obj.select_get()
    def inputs():
        return {icon: [owner.name for owner in owners]
                for icon, owners in dock._channel_input_groups(root, obj)}

    assert inputs() == {'OUTLINER_COLLECTION': ['Collection'], 'NLA': [], 'MODIFIER': []}
    ordinary = root.children['Collection']
    root.objects.link(obj)
    assert inputs()['OUTLINER_COLLECTION'] == ['Collection']
    ordinary.objects.unlink(obj)
    assert inputs() == {'OUTLINER_COLLECTION': [], 'NLA': [], 'MODIFIER': []}
    props.tag_redraw()
    yield from range(6)
    with C.temp_override(window=win, area=props, region=region):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'root-only.png')) == {'FINISHED'}
    assert root.objects.get(obj.name) == obj
    ordinary.objects.link(obj)
    # A user-created collection may have the same visible name as the master collection.
    ordinary.name = root.name
    assert list(dock._direct_collections(root, obj)) == [root, ordinary]
    assert inputs()['OUTLINER_COLLECTION'] == [ordinary.name]
    ordinary.name = 'Collection'
    rig = bpy.data.objects.new('Main Rig', bpy.data.armatures.new('Armature'))
    root.objects.link(rig)
    obj.parent = rig
    obj.modifiers.new('Modeling history', 'BEVEL')
    obj.shape_key_add(name='Basis')
    assert not inputs()['MODIFIER']
    mod = obj.modifiers.new('Skin', 'ARMATURE')
    mod.object = rig
    obj.shape_key_add(name='Expression')
    obj.shape_key_add(name='Blink')
    keys = obj.data.shape_keys
    keys.name = 'Face'
    assert inputs()['MODIFIER'] == ['Face', 'Skin']
    extras = [obj.modifiers.new(label, kind) for label, kind in
              (('Cluster', 'HOOK'), ('Bend', 'SIMPLE_DEFORM'), ('Cage', 'LATTICE'))]
    extras[1].deform_method = 'BEND'
    extras[1].show_viewport = False
    stacked = [m.name for m in obj.modifiers if m.type != 'BEVEL']
    assert len(stacked) == 4 and set(stacked) == {'Skin', 'Cluster', 'Bend', 'Cage'}, stacked
    assert inputs()['MODIFIER'] == ['Face', *stacked], inputs()
    for extra in extras:
        obj.modifiers.remove(extra)
    group = bpy.data.collections.new('Hero')
    root.children.link(group)
    group.objects.link(obj)
    tracks = obj.animation_data_create().nla_tracks
    track = tracks.new()
    track.name = 'Body'
    other = tracks.new()
    other.name = 'Voice'
    other.mute = True
    assert inputs()['NLA'] == [item.name for item in tracks]
    assert set(inputs()['NLA']) == {'Body', 'Voice'}
    tracks.remove(other)
    mod.name = 'Skin 01'
    keys.name = '表情'
    track.name = 'Walk'
    assert inputs() == {'OUTLINER_COLLECTION': ['Collection', 'Hero'],
                        'NLA': ['Walk'], 'MODIFIER': ['表情', 'Skin 01']}
    driver = obj.driver_add('location', 1)
    driver.driver.expression = '0'
    before = (obj.parent, mod.object, driver.as_pointer(), tuple(C.selected_objects))

    observed = []
    original = links.draw

    def trace(layout, context, token):
        if dock.channel_host.is_common(context.area):
            observed.append('driver panel')
        return original(layout, context, token)

    links.draw = trace
    try:
        props.tag_redraw()
        yield from range(8)
        assert not observed, observed
        with C.temp_override(window=win, area=props, region=region):
            token = dock._channel_token(C)
            assert token
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'common-names.png')) == {'FINISHED'}
            assert bpy.ops.ui.axismeld_find_channel_links(token=token) == {'FINISHED'}
            assert links._view(C) in links._results
            assert bpy.ops.wm.call_menu(name='VIEW3D_MT_axismeld_transform_drivers') in (
                {'FINISHED'}, {'INTERFACE'})
        yield from range(8)
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / 'drivers-menu.png')) == {'FINISHED'}
        for event in ('PRESS', 'RELEASE'):
            win.event_simulate(type='ESC', value=event, x=region.x + 30, y=region.y + 30)
        yield from range(5)
        assert before == (obj.parent, mod.object, driver.as_pointer(), tuple(C.selected_objects))
        tracks.remove(track)
        obj.shape_key_clear()
        obj.modifiers.remove(mod)
        group.objects.unlink(obj)
        assert inputs() == {'OUTLINER_COLLECTION': ['Collection'], 'NLA': [], 'MODIFIER': []}
        props.tag_redraw()
        yield from range(4)
        assert not observed, observed
    finally:
        links.draw = original
    print('AXISMELD_COMMON_NAMES_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
