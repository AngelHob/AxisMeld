# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later

"""Fixed File rows in the Space hotbox. No filenames in snapshots or command history."""

from . import export_selection, file_workflows, menubar_native

BINDINGS = {
    **{pair: entry for pair, entry in file_workflows.BINDINGS.items() if entry[0]},
    ('maya.common.file.new_scene', 'NewScene'): (
        'file.new_scene', 'Confirm New Scene using Blender\'s startup file'),
    ('maya.common.file.save_scene', 'SaveScene'): (
        'file.save', 'Confirm Save or choose a name for a new scene'),
    ('maya.common.file.increment_and_save', 'IncrementAndSave'): (
        'file.save_incremental', 'Confirm an incremental save of the current file'),
    ('maya.common.file.save_preferences', 'SavePreferences'): (
        'file.save_preferences', 'Confirm saving the current preferences'),
    ('maya.common.file.import', 'Import'): (
        'file.import', 'Choose an importer from Blender\'s File menu'),
    ('maya.common.file.export_all', 'Export'): (
        'file.export', 'Choose a Blender exporter and check its selection settings'),
    ('maya.common.file.export_selection', 'ExportSelection'): (
        'file.export_selection', export_selection.HINT),
    **{(row, ''): entry for row, entry in file_workflows.RECENT.items()},
    ('maya.common.file.exit', 'Quit'): (
        'file.quit', 'Confirm Exit and keep Blender\'s unsaved file prompt'),
}
ROWS = {value[0]: row for (row, _), value in BINDINGS.items()}
SELECTORS = file_workflows.SELECTORS
ROWS.update(SELECTORS)
ROWS.update(file_workflows.OPTIONS)
WITH_OPTIONS = frozenset({
    *(key.removesuffix('.options') for key in file_workflows.OPTIONS),
    'file.import', 'file.export', 'file.export_selection',
})
_CONFIRM = {
    'file.new_scene': ('New Scene', 'FILE_NEW'),
    'file.save': ('Save Scene', 'FILE_TICK'),
    'file.save_incremental': ('Increment and Save', 'FILE_BACKUP'),
    'file.save_preferences': ('Save Preferences', 'PREFERENCES'),
    'file.quit': ('Exit', 'QUIT'),
}


def valid_row(identifier, command, parent_id, parent_command, children):
    if ROWS.get(command) != identifier:
        return False
    if command in file_workflows.OPTIONS:
        return (not children and parent_id == identifier.removesuffix('.options') and
                parent_command == command.removesuffix('.options'))
    if parent_id != 'common.file' or len(children) != int(command in WITH_OPTIONS):
        return False
    if not children:
        return True
    option = command + '.options'
    if option in file_workflows.OPTIONS:
        return children[0].get('kind') == 'command' and children[0].get('command') == option
    return children[0].get('kind') == 'disabled'


def available(context, command):
    if command not in ROWS or not getattr(context, 'window', None):
        return False, 'Source window is unavailable'
    if command in file_workflows.COMMANDS:
        return file_workflows.available(context, command)
    if command == 'file.export_selection' and not export_selection.available(context):
        return False, export_selection.NO_SELECTION
    if command == 'file.save_incremental' and not getattr(
            getattr(context, 'blend_data', None), 'is_saved', False):
        return False, 'Save the scene before using Increment and Save'
    if getattr(getattr(context, 'window_manager', None), 'is_interface_locked', False):
        return False, 'Interface is locked'
    return True, ''


def _source(context):
    data = context.blend_data
    return (context.scene.session_uid, data.filepath, data.is_saved, data.is_dirty)


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    import bpy
    from bl_ui import space_axismeld_dock
    from .translations import iface

    origin = _source(context)
    selection = export_selection.source(context) if command == 'file.export_selection' else None

    def after_release(ctx, _token):
        if origin != _source(ctx) or not available(ctx, command)[0]:
            return {'CANCELLED'}
        if selection is not None and selection != export_selection.source(ctx):
            return {'CANCELLED'}
        if command in file_workflows.COMMANDS:
            return file_workflows.run(ctx, command)
        if command not in _CONFIRM:
            # Let extensions populate the live File menus. The user still picks
            # the format or file, with the native selector and native prompts.
            name = menubar_native.file_menu(command)
            if not name or not bpy.ops.wm.call_menu.poll():
                return {'CANCELLED'}
            return bpy.ops.wm.call_menu('INVOKE_AREA', False, name=name)

        label, icon = _CONFIRM[command]

        def confirm(menu, current):
            if origin != _source(current) or not available(current, command)[0]:
                return
            if command in {'file.save', 'file.save_incremental'} and current.blend_data.is_saved:
                menu.layout.label(text=bpy.path.basename(current.blend_data.filepath), translate=False)
            menubar_native.draw_native(menu.layout, current, command, text=label, icon=icon)

        ctx.window_manager.popup_menu(confirm, title=iface('File'), icon='FILE_BLEND')
        return {'FINISHED'}

    return space_axismeld_dock._after_hotbox_release(context, after_release, defer=True)
