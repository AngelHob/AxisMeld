# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run twice against one fresh profile with -- write and -- read respectively."""

import os
from pathlib import Path
import sys

import bpy
from axismeld import hotbox_runtime, marking_editor, marking_templates, runtime
from axismeld.marking_profile import CUSTOM, default_menus

C = bpy.context
root = Path(os.environ['AM_MARKING_ROOT']).resolve()
assert bpy.app.background and runtime.profile_directory().resolve().is_relative_to(root)
C.preferences.use_preferences_save = False
stage = sys.argv[-1]
assert stage in ('write', 'read')
zh = stage == 'write'
C.preferences.view.language = 'zh_HANS' if zh else 'en_US'
C.preferences.view.use_translate_interface = True
hotbox_runtime.reload_settings(C)
base = hotbox_runtime.marking_settings()
path = Path(os.environ['BLENDER_USER_CONFIG']) / '双语.axmtemplate'
expected = default_menus()[CUSTOM[0]]
expected.update(label='双语 Test', labels={'E': '向东'},
                rows=[{'action': 'zone.action.edge', 'label': '边'}, None, {'action': 'zone.action.face'}])
if zh:
    assert base['marking_menus'] == default_menus()
    candidate = marking_templates.place(base, expected, CUSTOM[2])
    hotbox_runtime.apply_marking(C, base, candidate)
    assert bpy.ops.wm.axismeld_marking_template_export(filepath=str(path), slot=CUSTOM[2]) == {'FINISHED'}
loaded, _ = marking_templates.read(path)
assert loaded == expected == hotbox_runtime.marking_settings()['marking_menus'][CUSTOM[2]]
assert marking_editor._row_data(marking_editor._row_values(loaded, zh), 3, zh) == expected['rows']
names, lookup, _ = marking_editor._choices('action', zh)
assert {k: lookup[names[v]] for k, v in loaded['actions'].items()} == expected['actions']
print('AXISMELD_013_MARKING_RESTART_PASS', C.preferences.view.language, path)
