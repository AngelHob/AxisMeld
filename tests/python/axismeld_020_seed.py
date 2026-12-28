# SPDX-FileCopyrightText: 2026 AxisMeld contributors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create a real disposable 0.1.19 portable configuration, never use a personal profile."""
import os
from pathlib import Path

import bpy
from axismeld.commands import PRESET_NAME
from bl_ui import space_axismeld_layout as layout

ctx = bpy.context
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
config = Path(bpy.utils.user_resource('CONFIG')).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and bpy.app.background and not bpy.app.online_access
assert config.is_relative_to(root) and not any(config.iterdir())
assert bpy.app.axismeld_version == '0.1.19'
native = os.environ.get('AXISMELD_SEED_NATIVE') == '1'
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False
ctx.preferences.view.use_axismeld_blender_ui = native
ctx.preferences.view.language = 'zh_HANS'
ctx.preferences.view.use_translate_interface = True
ctx.preferences.filepaths.save_version = 17
assert layout._set_keymap(ctx, 'Industry_Compatible' if native else PRESET_NAME)
configs = ctx.window_manager.keyconfigs
configs.user.keymaps['3D View'].keymap_items.new('wm.search_menu', 'F19', 'PRESS', shift=True, alt=True)
configs.update()
assert bpy.ops.wm.save_userpref('EXEC_DEFAULT') == {'FINISHED'}
ctx.scene['previous_axis_settings'] = 19
assert bpy.ops.wm.save_homefile('EXEC_DEFAULT') == {'FINISHED'}
folder = config / 'axismeld'
folder.mkdir(exist_ok=True)
(folder / 'shelf-view.json').write_text('{"schema_version":1,"style":"ICONS"}', encoding='utf8')
(folder / 'shelves.json.lock').write_text('do not copy', encoding='utf8')
(folder / 'unexpected.py').write_text('# do not copy', encoding='utf8')
print('AXISMELD_020_SEED_PASS', native, configs.active.name, flush=True)
