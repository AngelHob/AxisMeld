# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use a disposable package, config and AM_MARKING_ROOT, in background mode."""

from copy import deepcopy
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace

import bpy
from axismeld import hotbox_runtime, marking_editor as editor, marking_files, marking_templates
from axismeld.marking_profile import CUSTOM

C = bpy.context
root = Path(os.environ['AM_MARKING_ROOT']).resolve()
assert bpy.app.background and Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
art = Path(tempfile.mkdtemp(dir=root))
C.preferences.use_preferences_save = False
base = hotbox_runtime.marking_settings()
initial = deepcopy(base)
preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
              if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
assert bpy.utils.keyconfig_set(str(preset))
configs = C.window_manager.keyconfigs
km = configs.user.keymaps['3D View']
for op in ('wm.axismeld_command', 'wm.search_menu'):
    item = km.keymap_items.new(op, 'F10', 'PRESS', ctrl=True, alt=True)
    if op == 'wm.axismeld_command':
        item.properties.command = 'hotbox.personal_1'
configs.update()
warnings = []
text = editor._direct_key(C, 1, False, warnings)
assert 'F10' in text and any('wm.search_menu' in w for w in warnings), (text, warnings)
print('CONFLICT', text, warnings, flush=True)

# Exercise the real editor methods, using only a stand-in for the popup host.
wm = SimpleNamespace(invoke_props_dialog=lambda *args, **kwargs: {'RUNNING_MODAL'}, keyconfigs=configs)
context = SimpleNamespace(preferences=C.preferences, window_manager=wm)
klass = editor.WM_OT_axismeld_marking_editor
methods = {key: val for key, val in vars(klass).items() if callable(val) and not key.startswith('__')}
Draft = type('Draft', (), methods)
for language in ('en_US', 'zh_HANS'):
    C.preferences.view.language = language
    C.preferences.view.use_translate_interface = True
    draft = Draft()
    for key in klass.__annotations__:
        if key.startswith('row_') or key.startswith('append_'):
            setattr(draft, key, False)
    assert draft.invoke(context, None) == {'RUNNING_MODAL'}
    draft.page = '1'
    draft.check(context)
    draft.caption_1_N = '顶'
    draft.check(context)

    def click(field):
        setattr(draft, field, True)
        assert draft.check(context)
        assert not getattr(draft, field)

    start = draft._snapshot(1)
    click('swap_direction_N')
    click('swap_direction_SE')
    assert draft._snapshot(1)[1][3] == start[1][0]
    assert draft._snapshot(1)[1][0] == start[1][3]
    click('undo_ring')
    assert draft._snapshot(1) == start
    click('redo_ring')
    assert draft.caption_1_SE == '顶'
    click('swap_direction_NE')
    draft.lower_list = True
    draft.check(context)
    assert draft._swap_source is None
    rows = ((draft.item_1_N, 'a'), None, (draft.item_1_NE, 'b'))
    draft._set_rows(1, rows)
    draft._remember(1)
    click('swap_row_0')
    click('swap_row_2')
    assert draft._snapshot(1)[2] == rows[::-1]
    click('undo_ring')
    assert draft._snapshot(1)[2] == rows
    click('swap_row_0')
    click('swap_row_0')
    assert draft._swap_source is None and draft._snapshot(1)[2] == rows
    draft.page = '2'
    draft.check(context)
    click('copy_from_1')
    assert draft._snapshot(2) == draft._snapshot(1)
    assert hotbox_runtime.marking_settings() == initial

path = art / '模板.axmtemplate'
assert bpy.ops.wm.axismeld_marking_template_export(
    filepath=str(path), slot=CUSTOM[0], template_name='副本') == {'FINISHED'}
assert bpy.ops.wm.axismeld_marking_template_preview(filepath=str(path)) == {'CANCELLED'}
preview = marking_files.WM_OT_axismeld_marking_template_preview
op = SimpleNamespace(filepath=str(path), slot=CUSTOM[2], report=lambda *args: None)
assert preview.invoke(op, context, None) == {'RUNNING_MODAL'}
path.write_bytes(path.read_bytes() + b' ')
assert preview.execute(op, context) == {'CANCELLED'}
assert hotbox_runtime.marking_settings() == initial
assert preview.invoke(op, context, None) == {'RUNNING_MODAL'}
op._base['transparency'] = -1
assert preview.execute(op, context) == {'CANCELLED'}
assert hotbox_runtime.marking_settings() == initial
assert preview.invoke(op, context, None) == {'RUNNING_MODAL'}
assert preview.execute(op, C) == {'FINISHED'}
expected = marking_templates.place(initial, op._menu, op.slot)
assert hotbox_runtime.marking_settings() == expected
hotbox_runtime.apply_marking(C, expected, initial)
assert hotbox_runtime.marking_settings() == initial
print('AXISMELD_013_MARKING_BACKGROUND_PASS')
