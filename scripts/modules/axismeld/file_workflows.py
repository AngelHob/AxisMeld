# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed File rows and option boxes shared by both application menus."""

from . import file_projects, file_references

_ARCHIVE = 'file.archive_scene'
_CLEANUP = 'file.cleanup'
BINDINGS = {
    ('maya.common.file.archive_scene', 'ArchiveScene'): (
        _ARCHIVE, 'Archive the saved .blend and relative images, sounds and fonts. Not a full backup.'),
    ('maya.common.file.optimize_scene_size', 'OptimizeScene'): (
        _CLEANUP, 'Review or purge unused Blender data from the native Clean Up menu'),
    ('maya.common.file.create_reference', 'CreateReference'): (
        file_references.CREATE, 'Link data from a Blender library'),
    ('maya.common.file.reference_editor', 'ReferenceEditor'): (
        file_references.EDITOR, 'Manage linked Blender libraries in a separate Outliner'),
    ('maya.common.file.project_window', 'ProjectWindow'): (file_projects.WINDOW, file_projects.HINT),
    ('maya.common.file.set_project', 'SetProject'): (file_projects.SET_PROJECT, file_projects.SET_REASON),
}
NATIVE = {file_references.CREATE: 'file.link', _CLEANUP: 'file.cleanup'}
LABELS = {
    file_projects.SET_PROJECT: 'Set Project Shortcut (This Session)...',
    'file.recent_projects': 'Recent Projects (This Session)',
    'file.recent_increments': 'Recent Increments (By Filename)',
    _CLEANUP: 'Optimize Scene Size (Unused Data)',
    file_references.CREATE: 'Create Reference (Link)...',
    file_references.EDITOR: 'Reference Editor (Libraries)',
}
ICONS = {
    _ARCHIVE: 'UGLYPACKAGE',
    _CLEANUP: 'ORPHAN_DATA',
    file_references.CREATE: 'LIBRARY_DATA_DIRECT',
    file_references.EDITOR: 'OUTLINER',
    file_projects.WINDOW: 'PROJECT',
    file_projects.SET_PROJECT: 'FILE_FOLDER',
}

RECENT = {
    'maya.common.file.recent_files': (
        'file.recent', 'Choose a recent file in Blender'),
    'maya.common.file.recent_increments': (
        'file.recent_increments', 'Recent files matching the current filename pattern'),
    'maya.common.file.recent_projects': (
        'file.recent_projects', 'Browse files in projects opened during this session'),
}


_RETIRED_TRANSFERS = frozenset('maya.common.file.' + name for name in (
    'send_to_3ds_max', 'send_to_unity', 'send_to_unreal', 'game_exporter',
    'adobe_r_after_effects_r_live_link', 'export_to_offline_file', 'assign_offline_file', 'atom',
))


def visible_file_rows(children):
    """Project both captures without the unimplemented transfer groups or orphan separators."""
    rows = []
    for item in children:
        if item['id'] in _RETIRED_TRANSFERS:
            # Top menu and hotbox captured different sets of send-to targets. Only remove a
            # plain divider before a removed group, never the named Import/Export heading.
            if rows and rows[-1]['kind'] == 'separator' and not rows[-1]['label']:
                rows.pop()
            continue
        rows.append(item)
    return tuple(rows)


def recent(reference):
    if reference.get('kind') == 'menu' and not reference.get('children') and reference.get('maya_command') == '':
        return RECENT.get(reference.get('id'))
    return None


# Original Open and Save As still require a release token. Their option boxes run after release.
SELECTORS = {
    'file.open': 'maya.common.file.open_scene',
    'file.save_as': 'maya.common.file.save_scene_as',
}
_FORMAT_BOXES = {
    ('maya.common.file.import', 'Import'): (
        'file.import', 'Choose import settings before browsing for a file'),
    ('maya.common.file.export_all', 'Export'): (
        'file.export', 'Choose export settings with Selected Objects off'),
    ('maya.common.file.export_selection', 'ExportSelection'): (
        'file.export_selection', 'Choose export settings with Selected Objects on'),
}
_FORMAT_OPTIONS = frozenset(body + '.options' for body, _ in _FORMAT_BOXES.values())
_BOXES = {
    **_FORMAT_BOXES,
    ('maya.common.file.new_scene', 'NewScene'): (
        'file.new_scene', 'Choose a Blender startup template'),
    (SELECTORS['file.open'], 'OpenScene'): (
        'file.open', 'Choose whether to load the interface from the opened file'),
    ('maya.common.file.save_scene', 'SaveScene'): (
        'file.save', 'Set options for this save and confirm the filename'),
    (SELECTORS['file.save_as'], 'SaveSceneAs'): (
        'file.save_as', 'Set Save As options before choosing a filename'),
    ('maya.common.file.archive_scene', 'ArchiveScene'): (
        _ARCHIVE, 'Review archive contents and choose ZIP compression'),
    ('maya.common.file.optimize_scene_size', 'OptimizeScene'): (
        _CLEANUP, 'Open Manage Unused Data without purging'),
    ('maya.common.file.create_reference', 'CreateReference'): (
        file_references.CREATE, 'Choose link settings before browsing a Blender library'),
}
OPTIONS = {body + '.options': row + '.options' for (row, _), (body, _) in _BOXES.items()}
COMMANDS = frozenset({*(key for key, _ in BINDINGS.values() if key), *OPTIONS})


def option(reference, command):
    row, rtc = reference.get('id'), reference.get('maya_command')
    body, hint = _BOXES.get((row, rtc), ('', ''))
    target = reference.get('options') or {}
    native = body in {'file.new_scene', 'file.save'} or (row, rtc) in _FORMAT_BOXES
    if not body or (command != body and not (not command and native)):
        return None
    if target.get('id') == row + '.options' and target.get('maya_command') == rtc + 'Options':
        return body + '.options', hint
    return None


def available(context, command):
    if command not in COMMANDS:
        return False, 'Unknown AxisMeld command'
    import bpy
    if (bpy.app.background or not context.window or context.window.screen != context.screen or
            context.window.scene != context.scene or context.screen.is_temporary):
        return False, 'Source window is unavailable'
    if context.window_manager.is_interface_locked:
        return False, 'Interface is locked'
    if command in file_references.COMMANDS:
        return file_references.available(context, command)
    if command == file_references.CREATE + '.options':
        from . import file_reference_options
        return file_reference_options.available(context)
    if command in {file_projects.WINDOW, file_projects.SET_PROJECT}:
        return file_projects.available(context, command)
    if command in {_ARCHIVE, _ARCHIVE + '.options'}:
        from . import scene_archive
        return scene_archive.available(context)
    if command in _FORMAT_OPTIONS:
        from . import file_format_options
        return file_format_options.available(context, command)
    if command in {'file.save.options', 'file.save_as.options'}:
        from . import file_save_options
        return file_save_options.available(context, command)
    if command == 'file.open.options':
        ready = bpy.ops.wm.open_mainfile.poll()
    elif command == _CLEANUP + '.options':
        ready = bpy.ops.outliner.orphans_manage.poll()
    else:
        ready = bpy.ops.wm.call_menu.poll()
    return (True, '') if ready else (False, 'Native operation is unavailable')


def _open_options(context):
    from .translations import iface
    window = context.window
    scene = context.scene.session_uid
    active = context.preferences.filepaths.use_load_ui

    def draw(menu, current):
        if current.window != window or current.scene.session_uid != scene:
            return
        menu.layout.operator_context = 'INVOKE_AREA'
        for load, label in ((False, 'Keep Current Layout'), (True, 'Load Layout from File')):
            op = menu.layout.operator('wm.open_mainfile', text=label, icon='CHECKMARK' if load == active else 'NONE')
            op.load_ui = load
            op.display_file_selector = True

    context.window_manager.popup_menu(draw, title=iface('Open Scene Options'), icon='FILE_FOLDER')
    return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    import bpy
    if command in file_references.COMMANDS:
        return file_references.run(context, command)
    if command == file_references.CREATE + '.options':
        from . import file_reference_options
        return file_reference_options.run(context)
    if command in {file_projects.WINDOW, file_projects.SET_PROJECT}:
        return file_projects.run(context, command)
    if command in {_ARCHIVE, _ARCHIVE + '.options'}:
        from . import scene_archive
        return scene_archive.run(context, options=command.endswith('.options'))
    if command in _FORMAT_OPTIONS:
        from . import file_format_options
        return file_format_options.run(context, command)
    if command in {'file.save.options', 'file.save_as.options'}:
        from . import file_save_options
        return file_save_options.run(context, command)
    if command == 'file.open.options':
        return _open_options(context)
    if command == _CLEANUP + '.options':
        return bpy.ops.outliner.orphans_manage('INVOKE_DEFAULT', False)
    from . import menubar_native
    key = 'file.new' if command == 'file.new_scene.options' else command
    name = menubar_native.file_menu(key)
    if name:
        return bpy.ops.wm.call_menu('INVOKE_AREA', False, name=name)
    return {'CANCELLED'}
