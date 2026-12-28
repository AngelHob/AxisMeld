# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Personal workspaces live outside the project. Persist editor layout, never project IDs."""
import json

import bpy
from axismeld.modeling_common import BAR_BITS
from bpy.props import StringProperty
from bpy.types import Menu, Operator
from bpy.app.handlers import persistent

from axismeld import panel_icon_bar, workspace_config as config
from axismeld.workflows.workspaces import (ALL_PRESETS, LEGACY_ROWS, PRESETS, REMOVE_CURRENT, RETIRED_PRESETS,
                                          WORKSPACE_COMMANDS, WORKSPACE_FILES, WORKSPACE_MENU, WORKSPACE_ROWS,
                                          _file_rows, preset, window_items)
from . import space_axismeld_layout as general
from . import space_axismeld_menubar as bar
from . import space_axismeld_workspace_options as menu_options
from .space_outliner import workspace_outliners

_t = general._t
_state = None
_load_error = ''
_pending = {}
_live = {}
_presets = {}
_carry = {}
_flags = ('axismeld_layout_locked', 'axismeld_hidden_bars', 'axismeld_status_collapsed', 'axismeld_quick_mode')
_errors = (OSError, RuntimeError, ReferenceError, ValueError, KeyError, TypeError, AttributeError)


def _root():
    from axismeld.runtime import profile_directory
    folder = profile_directory()
    if not folder:
        raise config.WorkspaceError('No user configuration folder')
    return folder


def _read():
    global _state, _load_error
    if _state is None:
        try:
            _state = config.load(_root())
        except config.WorkspaceError as error:
            _load_error = str(error)
            raise
        # Another running instance may have renamed or deleted a personal
        # snapshot since our last write. Its local project copy remains live.
        for entry in _live.values():
            if entry['profile'] not in _state['profiles']:
                entry['profile'] = ''
        if _state['last'] not in _state['profiles']:
            _state['last'] = ''
        _load_error = ''
    return _state


def _write(state):
    global _state
    try:
        config.save(_root(), state)
    except _errors:
        _state = None
        raise


def _screen_key(screen):
    return screen.session_uid, screen.as_pointer()


def _children(context, parent):
    children = [w for w in context.window_manager.windows
                if w.parent == parent and not w.screen.is_temporary]
    # Reopening an earlier child appends it to the native window list. Keep
    # the original capture order for session comparisons, then any new children.
    screens = _live.get(parent.workspace.session_uid, {}).get('screens')
    if screens and len(children) > 1:
        order = {key: i for i, key in enumerate(screens)}
        children.sort(key=lambda w: order.get(_screen_key(w.screen), len(order)))
    return children


def _capture_screen(context, window):
    manager = context.window_manager
    with context.temp_override(window=window):
        if bpy.ops.workspace.axismeld_capture('EXEC_DEFAULT', False) != {'FINISHED'}:
            raise config.WorkspaceError('Finish the current editor operation before saving')
        try:
            layout = json.loads(manager.axismeld_layout_buffer)
            workspace_outliners(window.screen, layout, capture=True)
            return layout
        finally:
            manager.axismeld_layout_buffer = ''


def _builtin(workspace):
    key = workspace.get('axismeld_builtin')
    if isinstance(key, str) and key in RETIRED_PRESETS:
        return ''
    if isinstance(key, str) and key in ALL_PRESETS:
        return key
    return 'GENERAL' if workspace.name == 'Maya' else ''


def _current(workspace):
    return _live.get(workspace.session_uid, {}).get('profile', '')


def _available(workspace, window):
    # A second main window cannot occupy the same screen. Otherwise Blender
    # duplicates the outgoing screen, giving a UV label to a General layout.
    if window.workspace == workspace:
        return True
    owner = _live.get(workspace.session_uid, {}).get('owner')
    return not any(w != window and not w.parent and
                   (w.workspace == workspace or w.as_pointer() == owner)
                   for w in bpy.context.window_manager.windows)


def _older_startup(workspace):
    # An explicit project owns its UI. Old layouts in startup.blend remain accessible
    # as project data, but must not supply the preset picked on a new release.
    return (not bpy.data.filepath and not bpy.app.factory_startup and
            workspace.get('axismeld_layout_release') != bpy.app.axismeld_version)


def _instance(key, window):
    candidates = [w for w in bpy.data.workspaces if general._tagged(w) and not _older_startup(w) and
                  _builtin(w) == key and not _current(w) and _available(w, window)]
    return next((w for w in candidates if w.session_uid == _presets.get((window.as_pointer(), key))),
                candidates[0] if candidates else None)


def _capture(context, window):
    manager = context.window_manager
    workspace = window.workspace
    children = _children(context, window)
    if len(children) > 16 or any(w.workspace != workspace for w in children):
        raise config.WorkspaceError('Workspace windows are not ready')
    windows = [dict(x=w.x, y=w.y, width=w.width, height=w.height, screen=_capture_screen(context, w))
               for w in children]
    settings = {k: workspace.get(k, 0) for k in _flags if type(workspace.get(k, 0)) is int}
    settings.update(panel_icon_bar.capture(workspace))
    settings['axismeld_status_hidden'] = ' '.join(sorted(general._status_hidden(workspace)))
    return dict(main=_capture_screen(context, window), windows=windows, settings=settings,
                menu=manager.axismeld_viewport_menus, shelf=manager.axismeld_shelf,
                builtin=_builtin(workspace), name=workspace.name)


def _packed(screen):
    if not isinstance(screen, dict) or 'children' in screen:
        raise config.WorkspaceError('Invalid screen')
    value = json.dumps(screen, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    if bpy.ops.workspace.axismeld_layout('EXEC_DEFAULT', False, layout=value, check=True) != {'FINISHED'}:
        raise config.WorkspaceError('Invalid editor layout')
    return value


def _geometry(item):
    values = {k: item[k] for k in ('x', 'y', 'width', 'height')}
    if any(type(n) is not int or not -32768 <= n <= 32767 for n in values.values()):
        raise config.WorkspaceError('Invalid floating window coordinates')
    values['width'] = max(200, values['width'])
    values['height'] = max(150, values['height'])
    return values


def _settings(workspace, settings):
    panel_icon_bar.restore(workspace, settings)
    for key, mask in zip(_flags, (1, sum(BAR_BITS.values()), 0x7fffffff, 3)):
        value = settings.get(key)
        if type(value) is int:
            workspace[key] = value & mask
    buttons = settings.get('axismeld_status_hidden')
    if isinstance(buttons, str):
        workspace['axismeld_status_hidden'] = ' '.join(
            key for key in general._STATUS_KEYS if key in buttons.split())


def _switch_controls(context, data):
    from .space_axismeld_shelf import pages, _redraw
    manager = context.window_manager
    menu = data.get('menu')
    shelf = data.get('shelf')
    if isinstance(menu, str) and (menu == 'MAYA' or menu in bar._SET_LABELS):
        manager.axismeld_viewport_menus = menu
    if shelf == 'Sculpting' and shelf not in pages():
        shelf = 'Poly Modeling'
    if isinstance(shelf, str) and shelf in pages():
        manager.axismeld_shelf = shelf
    _redraw(context)


def _child_key(window):
    # Native workspace changes rebind the screen in place. Limit this token to
    # one pending switch. Ignore replaced or manually moved child windows.
    return (window.as_pointer(), window.stereo_3d_display.as_pointer(),
            window.x, window.y, window.width, window.height)


def _finish(context, parent, data, screens, incoming):
    # The workspace notifier has now bound the existing native child screens.
    # Never target a file dialog, preferences window or unrelated main window.
    _switch_controls(context, data)
    children = _children(context, parent)
    if any(w.workspace != parent.workspace for w in children):
        raise config.WorkspaceError('Workspace windows are not ready')
    # An add-on may already have opened an editor on the new workspace.
    remaining = {_screen_key(w.screen): w for w in children if _child_key(w) in incoming}
    protected = {_screen_key(w.screen) for w in children} - remaining.keys()
    for index, saved in enumerate(data['windows']):
        # A surviving child can own a later screen after another workspace
        # closed the first window. Only portable layouts lack runtime keys.
        key = screens[index] if index < len(screens) else None
        if key in protected:
            continue
        # On first restore Blender has already constructed windows in layout order.
        match = key if key is not None else next(iter(remaining), None)
        child = remaining.pop(match, None)
        if child is not None:
            with context.temp_override(window=child):
                if bpy.ops.wm.axismeld_layout_position.poll():
                    bpy.ops.wm.axismeld_layout_position('EXEC_DEFAULT', False, **_geometry(saved))
            continue
        # Runtime-only links keep pinned images, text and other editor state
        # inside this project. Never take a screen name from the JSON file.
        if key is not None:
            screen = next((s for s in parent.workspace.screens if
                           _screen_key(s) == key and not s.is_temporary), None)
            if screen and bpy.ops.wm.axismeld_layout_window(
                    'EXEC_DEFAULT', False, screen_name=screen.name, **_geometry(saved)) == {'FINISHED'}:
                continue
        before = {w.as_pointer() for w in context.window_manager.windows}
        if bpy.ops.wm.axismeld_layout_window(
                'EXEC_DEFAULT', False, layout=_packed(saved['screen']), **_geometry(saved)) != {'FINISHED'}:
            raise config.WorkspaceError('Could not restore a floating editor')
        opened = [w for w in _children(context, parent) if w.as_pointer() not in before]
        if len(opened) != 1 or len(opened[0].screen.areas) != len(saved['screen']['areas']):
            raise config.WorkspaceError('Floating editor fell back to a single view')
        workspace_outliners(opened[0].screen, saved['screen'])
    # These are newly switched, unused duplicates of the incoming main screen.
    # Their outgoing screens are owned by the previous workspace, not discarded.
    for extra in remaining.values():
        with context.temp_override(window=extra):
            if bpy.ops.wm.window_close.poll():
                bpy.ops.wm.window_close('EXEC_DEFAULT', False)


def _try_capture(context, window):
    # A missing extension may prevent capture. Leave the restore path available.
    try:
        return _capture(context, window)
    except _errors:
        return None


def switch_pending():
    return bool(_pending)


def _complete_switch():
    context = bpy.context
    if context.preferences.view.use_axismeld_blender_ui:
        _pending.clear()
        return None
    windows = {w.as_pointer(): w for w in context.window_manager.windows if not w.parent}
    for token, (uid, data, attempts, owner, incoming) in tuple(_pending.items()):
        window = windows.get(token)
        if window and window.stereo_3d_display.as_pointer() != owner:
            del _pending[token]
            continue
        if window and window.workspace.session_uid != uid and attempts < 40:
            _pending[token] = uid, data, attempts + 1, owner, incoming
            continue
        del _pending[token]
        if not window or window.workspace.session_uid != uid:
            continue
        try:
            with context.temp_override(window=window):
                if incoming is None:
                    # Existing project workspace with no captured layout. No screens to restore.
                    _switch_controls(context, data)
                    continue
                _finish(context, window, data, _live[uid].get('screens', ()), incoming)
        except _errors as error:
            # A small monitor can force a usable single-view fallback. Do not
            # auto-save that incomplete screen over the last restorable layout.
            if incoming is not None:
                _live[uid]['incomplete'] = True
            print('AxisMeld: workspace switch:', error)
        else:
            if _state is not None and data is _state['session']:
                # The new workspace may have an ID suffix or normalized view
                # rotations. Compare future restores with the applied result.
                _live[uid]['restored'] = dict(source=data, owner=token, layout=_try_capture(context, window))
    return .05 if _pending else None


def _schedule(window, workspace, data, profile, screens=(), *, menu=''):
    uid = workspace.session_uid
    # Reset keeps the previous project workspace, but the personal name must
    # resolve only to the newly restored copy, even after another switch.
    if profile:
        for other, entry in _live.items():
            if (other != uid and entry['profile'] == profile and
                    entry.get('owner') in {None, window.as_pointer()}):
                entry['profile'] = ''
    elif _builtin(workspace):
        _presets[window.as_pointer(), _builtin(workspace)] = uid
    # Switching to another preset and back refreshes live data. Keep the
    # originally applied layout separate so an edited layout is still detected.
    _live.setdefault(uid, {}).update(data=data, profile=profile, screens=screens,
                                     owner=window.as_pointer(), incomplete=False)
    incoming = {_child_key(w) for w in _children(bpy.context, window)}
    _queue_switch(window, uid, dict(data, menu=menu) if menu else data, incoming)


def _queue_switch(window, uid, data, incoming):
    _pending[window.as_pointer()] = uid, data, 0, window.stereo_3d_display.as_pointer(), incoming
    if not bpy.app.timers.is_registered(_complete_switch):
        bpy.app.timers.register(_complete_switch, first_interval=.02)


def _remember(context):
    workspace = context.workspace
    if general._tagged(workspace) and not _live.get(workspace.session_uid, {}).get('incomplete'):
        try:
            data = _capture(context, context.window)
        except _errors as error:
            # An editor from a temporarily missing extension must not disable
            # normal project navigation. Leave its native workspace intact.
            print('AxisMeld: keeping the original project workspace:', error)
            return
        screens = [_screen_key(w.screen) for w in _children(context, context.window)]
        entry = _live.setdefault(workspace.session_uid, {})
        entry.update(data=data, profile=entry.get('profile', ''), screens=screens,
                     owner=context.window.as_pointer())


def choose(context, workspace, *, menu=''):
    if context.workspace == workspace:
        return
    if bpy.ops.workspace.axismeld_layout(
            'EXEC_DEFAULT', False, check=True, existing=workspace.name) != {'FINISHED'}:
        return
    _remember(context)
    entry = _live.get(workspace.session_uid)
    context.window.workspace = workspace
    if entry:
        _schedule(context.window, workspace, entry['data'], entry['profile'], entry.get('screens', ()), menu=menu)
    elif menu:
        _queue_switch(context.window, workspace.session_uid, {'menu': menu}, None)


class _LayoutRejected(config.WorkspaceError):
    """The native layout operator already reported why this transfer cannot proceed."""


def _restore(context, data, profile=''):
    window = context.window
    if window.parent or window.as_pointer() in _pending or window.screen.show_fullscreen:
        raise config.WorkspaceError('Workspace switch in progress')
    saved = data['windows']
    if not isinstance(saved, list) or len(saved) > 16 or not isinstance(data.get('settings', {}), dict):
        raise config.WorkspaceError('Invalid workspace')
    _packed(data['main'])
    for item in saved:
        _geometry(item)
    children = [_packed(item['screen']) for item in saved]
    payload = json.dumps(dict(data['main'], children=children), ensure_ascii=False, separators=(',', ':'))
    key = data.get('builtin')
    if not isinstance(key, str) or key not in ALL_PRESETS:
        key = ''
    name = profile or data.get('name') or ('Maya ' + key.title() if key != 'GENERAL' else 'Maya')
    if not isinstance(name, str) or not name.strip() or len(name.encode()) > 255:
        raise config.WorkspaceError('Invalid workspace name')
    before = {ws.session_uid for ws in bpy.data.workspaces}
    if bpy.ops.workspace.axismeld_layout(
            'EXEC_DEFAULT', False, name=name, layout=payload) != {'FINISHED'}:
        raise _LayoutRejected('Workspace layout rejected')
    # The switch is queued. Capture the original only after native validation.
    _remember(context)
    workspace = next(ws for ws in bpy.data.workspaces if ws.session_uid not in before)
    # Only a factory layout or an older unnamed preset needs new defaults.
    # Old personal profiles had no Outliner flags and retain Blender's values.
    layouts = [data['main'], *(child['screen'] for child in saved)]
    for screen, layout in zip(workspace.screens, layouts):
        workspace_outliners(screen, layout, default=layout is data['main'] and bool(key) and not profile)
    if key:
        workspace['axismeld_builtin'] = key
    workspace['axismeld_layout_release'] = bpy.app.axismeld_version
    _settings(workspace, data.get('settings', {}))
    _schedule(window, workspace, data, profile)
    return workspace


def _enabled(context):
    return not (bpy.app.background or bpy.app.factory_startup or
                context.preferences.view.use_axismeld_blender_ui)


def _same_startup(context, session):
    session = config.session_layout(session)
    current = _capture(context, context.window)
    if current == session:
        return True
    # Older snapshots did not record these flags. If everything else matches,
    # keep the actual editors from startup.blend, including their selections.
    from axismeld.workspace_exchange import OUTLINER_FILTERS
    for screen in (current['main'], *(w['screen'] for w in current['windows'])):
        for box in screen['areas']:
            for page in box['spaces']:
                if page['type'] == 'OUTLINER':
                    for key in OUTLINER_FILTERS:
                        page.pop(key, None)
    return current == session


def _fresh_startup(context, session):
    # Always create the native screen. Replaying a serialized preset here can give
    # different split sizes and visible panels than a first launch at the same scale.
    before = {ws.session_uid for ws in bpy.data.workspaces}
    if general._open_maya_workspace(context, fresh=True) != {'FINISHED'}:
        raise config.WorkspaceError('Cannot create the current release layout')
    workspace = next(ws for ws in bpy.data.workspaces if ws.session_uid not in before)
    data = {'windows': [], 'menu': 'MAYA', 'shelf': (session or {}).get('shelf')}
    _schedule(context.window, workspace, data, '')


def restore_startup(context):
    if not _enabled(context) or _live:
        return False
    if bpy.data.filepath and any(general._tagged(w) for w in bpy.data.workspaces):
        return False
    try:
        state = _read()
        session = state['session']
        if not config.may_resume(session, bpy.app.axismeld_version):
            if not bpy.data.filepath and (session or any(
                    general._tagged(w) and _older_startup(w) for w in bpy.data.workspaces)):
                _fresh_startup(context, session)
                return True
            return False
        # Keep a matching startup screen from this release. An older tagged
        # workspace remains project data, even when it has the same dimensions.
        if (general._tagged(context.workspace) and not _older_startup(context.workspace) and
                _same_startup(context, session)):
            _schedule(context.window, context.workspace, session, state['last'])
        else:
            _restore(context, session, state['last'])
        return True
    except _errors as error:
        global _load_error
        _load_error = str(error)
        print('AxisMeld: keeping the original workspace configuration:', error)
    return False


def save_session(context, *, strict=False):
    if not _enabled(context) or _pending or _load_error or not context.window_manager:
        return
    window = next((w for w in context.window_manager.windows
                   if not w.parent and not w.screen.is_temporary and general._tagged(w.workspace)), None)
    if window is None or _live.get(window.workspace.session_uid, {}).get('incomplete'):
        return
    try:
        state = _read()
        data = config.session_for_release(_capture(context, window), bpy.app.axismeld_version)
        profile = _current(window.workspace)
        if data != state['session'] or state['last'] != profile:
            state['session'] = data
            state['last'] = profile
            _write(state)
    except _errors as error:
        if strict:
            raise
        print('AxisMeld: previous workspace kept:', error)


@persistent
def _leaving(_filepath):
    save_session(bpy.context)
    menu_options.clear()
    _pending.clear()
    # Loading without the UI preserves the actual workspace objects while
    # assigning fresh session IDs. Never retain RNA references across a load.
    _carry.clear()
    for workspace in bpy.data.workspaces:
        uid = workspace.session_uid
        if uid in _live:
            key = _builtin(workspace)
            owner = _live[uid].get('owner')
            _carry[workspace.as_pointer(), workspace.name] = (
                _live[uid], key if _presets.get((owner, key)) == uid else '')
    _live.clear()
    _presets.clear()


@persistent
def rebind(_filepath):
    if not _carry:
        return
    for workspace in bpy.data.workspaces:
        record = _carry.get((workspace.as_pointer(), workspace.name))
        if record and general._tagged(workspace):
            entry, key = record
            if entry.get('screens'):
                surviving = {s.as_pointer(): s.session_uid for s in workspace.screens}
                entry['screens'] = [(surviving.get(ptr), ptr) for _, ptr in entry['screens']]
            _live[workspace.session_uid] = entry
            if key:
                _presets[entry.get('owner'), key] = workspace.session_uid
    _carry.clear()


@persistent
def _exiting(user_exit):
    if user_exit:
        save_session(bpy.context)


def register_props():
    bpy.types.WindowManager.axismeld_layout_buffer = StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    bpy.app.handlers.load_pre.append(_leaving)
    bpy.app.handlers.load_post_fail.append(rebind)
    bpy.app.handlers.exit_pre.append(_exiting)


def unregister_props():
    for handler, fn in ((bpy.app.handlers.load_pre, _leaving),
                        (bpy.app.handlers.load_post_fail, rebind),
                        (bpy.app.handlers.exit_pre, _exiting)):
        if fn in handler:
            handler.remove(fn)
    if bpy.app.timers.is_registered(_complete_switch):
        bpy.app.timers.unregister(_complete_switch)
    _pending.clear()
    _live.clear()
    _presets.clear()
    _carry.clear()
    menu_options.clear()
    del bpy.types.WindowManager.axismeld_layout_buffer


def _preset(context, key):
    areas = context.window.screen.areas
    width = max(a.x + a.width for a in areas) - min(a.x for a in areas)
    height = max(a.y + a.height for a in areas) - min(a.y for a in areas)
    layout = preset(key, width, height, context.preferences.system.ui_scale)
    if key == 'MODELING_EXPERT':
        layout['settings'] = {'axismeld_hidden_bars': BAR_BITS['STATUS'] | BAR_BITS['SHELF']}
    elif key == 'RENDERING_EXPERT':
        hidden = ('SHELF', 'RANGE', 'COMMAND', 'HELP')
        layout['settings'] = {'axismeld_hidden_bars': sum(BAR_BITS[name] for name in hidden)}
    return layout


def picker_units(context):
    view = context.preferences.view
    return 8.5 if view.use_translate_interface and view.language.startswith('zh') else 9.7


# The picker and its button share short titles. The Window menu and tooltips
# still describe the editors in each preset.
_PICKER_TITLES = {
    'HAIR_CURVES': ('Hair Curves', '毛发曲线'),
    'INSTANCING': ('Instancing', '实例与分布'),
    'SIMULATION': ('Simulation', '模拟'),
    'MOTION_GRAPHICS': ('Motion Graphics', '运动图形'),
}


_PICKER_ACTIONS = {
    'UPDATE': ('Update Saved', '更新已存工作区'),
    'RENAME': ('Rename Saved…', '重命名已存工作区…'),
    'DELETE': ('Delete Saved…', '删除已存工作区…'),
    'RESET': ('Reset Workspace', '重置当前工作区'),
}


def _picker_title(context, key):
    return _t(context, *_PICKER_TITLES.get(key, ALL_PRESETS[key]))


def _label(context, workspace):
    profile = _current(workspace)
    if profile:
        return profile
    key = _builtin(workspace)
    # Strip only Blender-style numeric suffixes. A user may name a project
    # workspace "Maya.Stage", which should keep its own label.
    name = workspace.name
    base, dot, suffix = name.rpartition('.')
    if dot and len(suffix) >= 3 and suffix.isascii() and suffix.isdigit():
        name = base
    if key and name in {'Maya', 'Maya ' + key.title()}:
        return _picker_title(context, key)
    return workspace.name


_MODE_SAFE = frozenset(ALL_PRESETS)
_MODE_BLOCKED = ('This layout requires unpinned workspaces with default mode settings.',
                 '此布局要求两个工作区均未固定场景，且工作区模式设置为默认值。')


def _mode_safe(context, target):
    # ED_workspace_change switches mode when workspace presets differ. The default
    # workspace setting is OBJECT even when the user is currently sculpting.
    current = context.workspace
    destination = _instance(target, context.window)
    return destination == current or all(
        not ws.use_pin_scene and ws.object_mode == 'OBJECT'
        for ws in (current, destination) if ws is not None)


def _restore_preset(context, key, menu=''):
    layout = _preset(context, key)
    if menu:
        layout['menu'] = menu
    workspace = _restore(context, layout)
    if key != 'RENDERING_EXPERT':
        return
    # Only the newly materialized factory screen, before the switch notifier.
    # Never resolve project IDs from a saved layout or overwrite an existing image.
    try:
        image = bpy.data.images.get('Render Result')
        if (not image or image.library or image.source != 'VIEWER' or image.type != 'RENDER_RESULT' or
                bpy.app.is_job_running('RENDER')):
            return
        pages = [page for screen in workspace.screens for area in screen.areas
                 for page in area.spaces if page.type == 'IMAGE_EDITOR']
        if len(pages) == 1 and pages[0].mode == 'VIEW' and pages[0].image is None:
            pages[0].image = image
    except _errors as error:
        # The switch was already queued. The optional viewer can remain empty.
        print('AxisMeld: cannot display existing Render Result:', error)


def _apply(context, action, target, name):
    global _load_error
    if action == 'PRESET':
        if target not in ALL_PRESETS:
            raise config.WorkspaceError('Unknown workspace preset')
        existing = _instance(target, context.window)
        menu = menu_options.linked(context.window, target)
        if existing:
            choose(context, existing, menu=menu)
        else:
            _restore_preset(context, target, menu)
        return
    if action == 'RESET' and not target:
        _restore_preset(context, _builtin(context.workspace) or 'GENERAL')
        return
    state = _read()
    if action == 'SESSION':
        session = state['session']
        if session is None:
            raise config.WorkspaceError('No previous layout')
        entry = _live.get(context.workspace.session_uid, {})
        if not entry.get('incomplete') and _current(context.workspace) == state['last']:
            expected = config.session_layout(session)
            restored = entry.get('restored')
            if restored and restored['source'] is session and restored['owner'] == context.window.as_pointer():
                expected = restored['layout'] or expected
            if _try_capture(context, context.window) == expected:
                return
        _restore(context, session, state['last'])
        return
    if action in {'OPEN', 'RESET'}:
        if action == 'OPEN':
            existing = next((w for w in bpy.data.workspaces
                             if _current(w) == target and _available(w, context.window)), None)
            if existing:
                choose(context, existing)
                return
        workspace = _restore(context, state['profiles'][target], target)
        _bind_saved(context.window, workspace, state, target)
        return
    if action in {'SAVE', 'UPDATE'}:
        data = _capture(context, context.window)
        profile = config.put(state, target if action == 'UPDATE' else name, data, replace=action == 'UPDATE')
        state['session'] = config.session_for_release(data, bpy.app.axismeld_version)
        _write(state)
        _live[context.workspace.session_uid] = dict(data=data, profile=profile,
                                                    owner=context.window.as_pointer())
        _bind_saved(context.window, context.workspace, state, profile)
    elif action in {'RENAME', 'DELETE'}:
        if action == 'DELETE':
            config.remove(state, target)
            profile = ''
        else:
            profile = config.rename(state, target, name)
        _write(state)
        for entry in _live.values():
            if entry['profile'] == target:
                entry['profile'] = profile
                if not profile:
                    entry.pop('personal', None)
    else:
        raise config.WorkspaceError('Unknown workspace action')
    _load_error = ''
    for area in context.screen.areas:
        area.tag_redraw()


_actions = {
    'SAVE': ('Save Workspace As…', '另存工作区…'),
    'UPDATE': ('Update Saved Workspace', '更新已保存的工作区'),
    'RENAME': ('Rename Saved Workspace…', '重命名已保存的工作区…'),
    'DELETE': ('Delete Saved Workspace…', '删除已保存的工作区…'),
    'RESET': ('Reset Current Workspace', '重置当前工作区'),
    'SESSION': ('Restore Last Layout', '恢复上次布局'),
    'OPEN': ('Open Saved Workspace', '打开已保存的工作区'),
    'PRESET': ('Switch Workspace', '切换工作区'),
}


def _profile_request(context, action, target):
    from . import space_axismeld_workspace_exchange as exchange
    if not exchange._ready(context):
        return None
    state = _read()
    record = None if action == 'SAVE' else state['profiles'].get(target)
    if action != 'SAVE' and record is None:
        return None
    # The shared state can be updated by another window while this dialog is open.
    # Keep the original dictionary, not its address or an equal copy of its contents.
    return (record, action, target, exchange._token(context, state), _root(),
            context.window.stereo_3d_display.as_pointer(), context.scene.session_uid)


def _stale_profile(operator, context):
    operator.report({'WARNING'}, _t(context, 'Workspace or file changed. Reopen the command.',
                                   '工作区或文件已变化，请重新打开命令。'))
    return {'CANCELLED'}


class WORKSPACE_OT_axismeld_workspace_profile(Operator):
    bl_idname = 'workspace.axismeld_workspace_profile'
    bl_label = 'Workspace'
    bl_options = {'INTERNAL'}

    action: StringProperty(options={'SKIP_SAVE'})
    target: StringProperty(options={'SKIP_SAVE'})
    name: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return general.is_maya(context) and not context.screen.show_fullscreen and not _pending

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'PRESET' and properties.target in _MODE_SAFE:
            if not _mode_safe(context, properties.target):
                return _t(context, *_MODE_BLOCKED)
            if properties.target == 'HAIR_CURVES':
                return _t(context, 'Show shaders, properties and attributes for hair curves.',
                          '查看毛发曲线的着色器、属性和数据。')
            if properties.target == 'HAIR_GROOM':
                return _t(context, 'Show the Curves shelf, tool settings, assets and properties without changing mode.',
                          '显示曲线工具架、工具设置、资产和属性，保留当前模式。')
            if properties.target == 'INSTANCING':
                return _t(context, 'Show Geometry Nodes, Assets and the Spreadsheet without adding a modifier.',
                          '显示几何节点、资产和电子表格，不添加修改器。')
            if properties.target == 'SIMULATION':
                return _t(context, 'Show Geometry Nodes, Graph and Properties. No simulation or cache is created.',
                          '显示几何节点、曲线图和属性，不创建模拟或缓存。')
            if properties.target == 'MOTION_GRAPHICS':
                return _t(context, 'Show Shader, Assets and Graph editors with the Animation shelf.',
                          '显示着色器、资产和曲线图编辑器，使用动画工具架。')
            if properties.target == 'RENDERING_EXPERT':
                return _t(context, 'Show the 3D View and image editor for existing results. No render starts.',
                          '显示 3D 视图和用于查看已有渲染结果的图像编辑器，不启动渲染。')
            if properties.target == 'MODELING_EXPERT':
                return _t(context, 'Focus on one 3D View. Use the workspace menu to switch back.',
                          '专注单个 3D 视图，可从工作区菜单切回原布局。')
        if properties.action == 'DELETE':
            return _t(context, 'Delete the personal snapshot only. Keep the project and its open editors.',
                      '仅删除个人布局副本，保留工程和打开的编辑器')
        return _t(context, *_actions.get(properties.action, ('Workspace', '工作区')))

    def draw(self, context):
        self.layout.prop(self, 'name', text=_t(context, 'Name', '名称'), translate=False)

    def invoke(self, context, event):
        title = _t(context, *_actions[self.action])
        wm = context.window_manager
        if self.action in {'SAVE', 'RENAME', 'UPDATE', 'DELETE'}:
            try:
                self._request = _profile_request(context, self.action, self.target)
            except _errors:
                self._request = None
            if not self._request:
                return _stale_profile(self, context)
        if self.action in {'SAVE', 'RENAME'}:
            self.name = self.target if self.action == 'RENAME' else _label(context, context.workspace)
            return wm.invoke_props_dialog(self, width=340, title=title, translate=False)
        if self.action in {'UPDATE', 'DELETE'}:
            return wm.invoke_confirm(self, event, title=title, message=self.target, translate=False)
        return self.execute(context)

    def execute(self, context):
        try:
            # Direct EXEC calls never opened a dialog and keep their existing contract.
            if hasattr(self, '_request'):
                original = self._request
                self._request = None
                current = _profile_request(context, self.action, self.target)
                if (not original or not current or original[0] is not current[0] or
                        original[1:] != current[1:]):
                    return _stale_profile(self, context)
            if self.action in {'SAVE', 'RENAME'}:
                name = config.clean_name(self.name)
                other = self.target if self.action == 'RENAME' else ''
                if any(k != other and k.casefold() == name.casefold() for k in _read()['profiles']):
                    self.report({'WARNING'}, _t(context, 'Workspace name already exists', '工作区名称已存在'))
                    return {'CANCELLED'}
            if self.action == 'PRESET' and self.target in _MODE_SAFE and not _mode_safe(context, self.target):
                self.report({'WARNING'}, _t(context, *_MODE_BLOCKED))
                return {'CANCELLED'}
            _apply(context, self.action, self.target, self.name)
            return {'FINISHED'}
        except _LayoutRejected:
            return {'CANCELLED'}
        except _errors as error:
            print('AxisMeld: workspace:', error)
            self.report({'WARNING'}, _t(context,
                'Could not change the workspace. Check the name, layout or configuration file.',
                '未能更改工作区，请检查名称、布局或配置文件'))
            return {'CANCELLED'}


def _button(layout, context, action, target='', label=None, icon='NONE'):
    op = layout.operator('workspace.axismeld_workspace_profile', text=label or _t(context, *_actions[action]),
                         translate=False, icon=icon)
    op.action, op.target = action, target


def _saved_menu(action):
    def draw(self, context):
        try:
            for name in _read()['profiles']:
                _button(self.layout, context, action, name, name,
                        'CHECKMARK' if name == _current(context.workspace) else 'NONE')
        except config.WorkspaceError:
            self.layout.label(text=_t(context, 'Cannot read workspaces', '无法读取工作区'), icon='ERROR')
    return type('AXISMELD_MT_workspace_' + action.lower(), (Menu,), {
        '__module__': __name__, 'bl_label': _actions[action][0], 'draw': draw})


def _checked_preset(context):
    workspace = context.workspace
    key = _builtin(workspace)
    if key and not _current(workspace) and _instance(key, context.window) == workspace:
        return key
    return ''


def _layout_lock(context):
    return (_t(context, 'Disable Docking/Undocking (Current Layout Lock)', '禁用停靠/取消停靠（锁定当前布局）'),
            context.workspace.get('axismeld_layout_locked') == 1)


def _route_allowed(context, action):
    return (WORKSPACE_OT_axismeld_workspace_profile.poll(context) and bar.enabled(context) and
            (action != 'LOCK' or (context.workspace.is_editable and bpy.ops.workspace.axismeld_layout_lock.poll())) and
            (action != 'RESET' or bool(_builtin(context.workspace) and not _current(context.workspace))))


def _bind_saved(window, workspace, state, name):
    # config.put stores a deep copy. Neither the live layout nor session is that record.
    _live[workspace.session_uid]['personal'] = (
        workspace.session_uid, window.as_pointer(), window.stereo_3d_display.as_pointer(),
        _root(), state['profiles'][name])


def _bound_record(context, *, disk=False):
    from . import space_axismeld_workspace_exchange as exchange
    window = context.window
    if (not window or window.parent or window.screen.is_temporary or _load_error or
            not _state or not _state.revision or not _route_allowed(context, 'DELETE') or
            not context.workspace.is_editable or not context.screen.is_editable):
        return None
    uid = context.workspace.session_uid
    entry = _live.get(uid, {})
    saved = entry.get('personal')
    name = entry.get('profile')
    if (not saved or not name or entry.get('incomplete') or entry.get('owner') != window.as_pointer() or
            saved[:3] != (uid, window.as_pointer(), window.stereo_3d_display.as_pointer()) or
            saved[4] is not _state['profiles'].get(name) or
            any(w != window and not w.parent and _current(w.workspace) == name
                for w in context.window_manager.windows) or
            any(ws.session_uid != uid and _current(ws) == name for ws in bpy.data.workspaces)):
        return None
    if disk:
        root = _root()
        if root != saved[3]:
            return None
        path = root / 'workspaces.json'
        backup = root / 'workspaces.json.bak'
        if (not path.stat().st_mode & 0o222 or
                (backup.exists() and not backup.stat().st_mode & 0o222) or
                config.load(root).revision != _state.revision):
            return None
    return saved, name, exchange._token(context, _state), context.scene.session_uid


def _same_record(context, source):
    if not source:
        return False
    current = _bound_record(context, disk=True)
    return bool(current and current[0] is source[0] and current[1:] == source[1:])


def _forget_current(context, source):
    if not _same_record(context, source):
        return False
    _apply(context, 'DELETE', source[1], '')
    return True


_REMOVE_TITLE = ('Delete Current Saved Layout Record…', '删除当前已保存的布局记录…')
_REMOVE_SCOPE = ('Keep the project, open windows and current layout. This cannot be undone.',
                 '保留工程、打开的窗口和当前布局。删除记录后无法撤销。')
_REMOVE_STALE = ('Saved layout unavailable, read-only or changed. Reopen the menu.',
                 '已保存的布局不可用、只读或已改变，请重新打开菜单。')


class WORKSPACE_OT_axismeld_forget_current_layout(Operator):
    bl_idname = 'workspace.axismeld_forget_current_layout'
    bl_label = 'Delete Current Saved Layout Record'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        try:
            self._source = _bound_record(context, disk=True)
            if self._source:
                return context.window_manager.invoke_props_dialog(
                    self, width=520, title=_t(context, *_REMOVE_TITLE), translate=False,
                    confirm_text=_t(context, 'Delete Saved Record', '删除已保存的记录'), cancel_default=True)
        except _errors:
            pass
        self.report({'WARNING'}, _t(context, *_REMOVE_STALE))
        return {'CANCELLED'}

    def draw(self, context):
        self.layout.label(text=self._source[1], translate=False, icon='WORKSPACE')
        self.layout.label(text=_t(context, *_REMOVE_SCOPE), translate=False, icon='INFO')

    def execute(self, context):
        source = getattr(self, '_source', None)
        self._source = None
        try:
            if _forget_current(context, source):
                return {'FINISHED'}
        except _errors:
            pass
        self.report({'WARNING'}, _t(context, *_REMOVE_STALE))
        return {'CANCELLED'}


def _remove_after_release(context):
    from . import space_axismeld_dock
    source = _bound_record(context)
    if not source:
        return {'CANCELLED'}

    def launch(ctx, _area):
        current = _bound_record(ctx)
        if not current or current[0] is not source[0] or current[1:] != source[1:]:
            return {'CANCELLED'}
        return bpy.ops.workspace.axismeld_forget_current_layout('INVOKE_DEFAULT', False)

    return space_axismeld_dock._after_hotbox_release(context, launch, defer=True)



def draw_window_item(row, context, node):
    action, target = WORKSPACE_ROWS[node['id']]
    row.operator_context = 'INVOKE_DEFAULT'
    if action == 'DELETE_CURRENT':
        row.enabled = bool(_bound_record(context))
        row.operator('workspace.axismeld_forget_current_layout', text=_t(context, *_REMOVE_TITLE),
                     icon='TRASH', translate=False)
        return True
    row.enabled = _route_allowed(context, action)
    if action == 'PRESET' and target in _MODE_SAFE:
        row.enabled = row.enabled and _mode_safe(context, target)
    if action == 'FILE':
        from . import space_axismeld_workspace_exchange as exchange
        exchange.draw_action(row, context, target)
    elif action == 'LOCK':
        label, checked = _layout_lock(context)
        row.operator('workspace.axismeld_layout_lock', text=label, translate=False,
                     icon='CHECKBOX_HLT' if checked else 'CHECKBOX_DEHLT')
    elif action == 'PRESET':
        state = row.row(align=True)
        state.label(text='', icon='RADIOBUT_ON' if _checked_preset(context) == target else 'RADIOBUT_OFF')
        icon = {'MOTION_GRAPHICS': 'GRAPH',
                'HAIR_CURVES': 'CURVES_DATA', 'HAIR_GROOM': 'BRUSH_DATA',
                'INSTANCING': 'OUTLINER_OB_POINTCLOUD', 'SIMULATION': 'MOD_FLUID'}.get(target, bar._icon(node))
        _button(row.row(align=True), context, action, target, _t(context, *PRESETS[target]), icon)
        if target in menu_options.TARGETS:
            return menu_options.draw_option(row.row(align=True), context, target)
    else:
        _button(row, context, action, label=bar.iface(node['label'], bar._caption_context(node)),
                icon='FILE_NEW' if action == 'SAVE' else 'LOOP_BACK')


def populate_hotbox(context, menu):
    """The captured Space menu has section dividers but no factory workspace entries."""
    if not general.is_maya(context) or not bar.enabled(context):
        return
    from . import space_axismeld_workspace_exchange as exchange
    menu['children'] = [node for node in _file_rows(menu['children'])
                        if node['id'] not in LEGACY_ROWS and WORKSPACE_ROWS.get(node['id'], ('',))[0] != 'PRESET']
    checked = _checked_preset(context)
    actions = {node['id']: node for node in menu['children']}
    factory = []
    for command, identifier in WORKSPACE_COMMANDS.items():
        if identifier in LEGACY_ROWS:
            continue
        if command == REMOVE_CURRENT:
            if identifier in actions:
                enabled = bool(_bound_record(context))
                reason = _REMOVE_SCOPE if enabled else (
                    'Save a personal layout or open a saved record in this window first.',
                    '请先在此窗口保存个人布局或打开已保存的记录。')
                actions[identifier].update(kind='command', command=command, enabled=enabled,
                                           label=_t(context, *_REMOVE_TITLE), reason=_t(context, *reason))
            continue
        action, target = WORKSPACE_ROWS[identifier]
        enabled = _route_allowed(context, action)
        if action == 'FILE':
            if identifier not in actions:
                continue
            enabled, reason = exchange.available(context, command)
            actions[identifier].update(kind='command', label=exchange.label(context, command),
                                       command=command, enabled=enabled, reason=reason)
            continue
        if action == 'PRESET':
            entry = dict(id=identifier, label=_t(context, *PRESETS[target]),
                         indicator='radio', checked=checked == target, children=[])
            factory.append(entry)
        else:
            entry = actions[identifier]
            if action == 'LOCK':
                label, locked = _layout_lock(context)
                entry.update(label=label, indicator='checkbox', checked=locked)
        entry.update(kind='command', command=command, enabled=enabled,
                     reason='' if enabled else 'Workspace action unavailable in the current window')
        if enabled and action == 'PRESET' and target in _MODE_SAFE and not _mode_safe(context, target):
            entry.update(enabled=False, reason=_t(context, *_MODE_BLOCKED))
    rows = []
    for entry in menu['children']:
        # Collapse the empty dividers left by Maya's dynamic workspace provider.
        if entry['kind'] == 'separator' and not entry['label']:
            continue
        if entry['id'] == WORKSPACE_MENU + '.module_workspaces':
            rows.append(dict(entry, label=''))
            continue
        rows.append(entry)
        if entry['id'] == WORKSPACE_MENU + '.factory_workspaces':
            rows.extend(factory)
    menu['children'] = rows


def dispatch_hotbox(context, command):
    identifier = WORKSPACE_COMMANDS.get(command)
    if not identifier or getattr(context.area, 'type', '') != 'VIEW_3D' or getattr(context.region, 'type', '') != 'WINDOW':
        return {'CANCELLED'}
    if command == REMOVE_CURRENT:
        return _remove_after_release(context)
    action, target = (LEGACY_ROWS if identifier in LEGACY_ROWS else WORKSPACE_ROWS)[identifier]
    if not _route_allowed(context, action):
        return {'CANCELLED'}
    if action == 'FILE':
        from . import space_axismeld_workspace_exchange as exchange
        return exchange.run(context, target)
    if action == 'LOCK':
        return bpy.ops.workspace.axismeld_layout_lock('EXEC_DEFAULT', False)
    return bpy.ops.workspace.axismeld_workspace_profile('INVOKE_DEFAULT', False, action=action, target=target)


def draw_menu(layout, context, *, extra=False):
    try:
        state = _read()
    except config.WorkspaceError:
        state = None
    active = _current(context.workspace)
    key = _checked_preset(context)
    for identifier, labels in PRESETS.items():
        if extra and ('PRESET', identifier) in WORKSPACE_ROWS.values():
            continue
        linked = identifier in menu_options.TARGETS
        row = layout.row(align=True) if linked else layout
        if linked and not extra:
            # Popup bounds already add three units for the icon, action and submenu margins.
            # The text and gear share one row. Project names can still expand the menu.
            row.ui_units_x = picker_units(context) - 3.25
        if identifier in _MODE_SAFE:
            if not linked:
                row = layout.row(align=True)
            row.enabled = _mode_safe(context, identifier)
        title = _t(context, *labels) if extra else _picker_title(context, identifier)
        _button(row, context, 'PRESET', identifier, title, 'CHECKMARK' if identifier == key else 'NONE')
        if linked:
            menu_options.draw_option(row.row(align=True), context, identifier)
    # Keep project copies, including the layout that was active before a reset.
    defaults = {w for k in PRESETS if (w := _instance(k, context.window))}
    copies = []
    for workspace in bpy.data.workspaces:
        if not general._tagged(workspace) or _current(workspace):
            continue
        if workspace not in defaults and _available(workspace, context.window):
            copies.append(workspace)
    if copies:
        layout.separator()
        bar.section_row(layout, context).label(text=_t(context, 'Project Workspaces', '工程工作区'), translate=False)
        for workspace in copies:
            op = layout.operator('workspace.axismeld_choose_workspace', text=workspace.name, translate=False,
                                 icon='CHECKMARK' if workspace == context.workspace else 'NONE')
            op.name = workspace.name
    layout.separator()
    if _live.get(context.workspace.session_uid, {}).get('incomplete'):
        layout.label(text=_t(context, 'Incomplete layout. Last layout kept.',
                             '布局未完全恢复，已保留上次布局'), translate=False, icon='ERROR')
    if _load_error:
        layout.label(text=_t(context, 'Check workspaces.json', '请检查 workspaces.json'), icon='ERROR')
    if state and state['profiles']:
        layout.menu('AXISMELD_MT_workspace_open', text=_t(context, 'My Workspaces', '我的工作区'),
                    translate=False, icon='WORKSPACE')
    if state and state['session'] and not _load_error:
        _button(layout, context, 'SESSION', icon='RECOVER_LAST')
    if not extra:
        _button(layout, context, 'SAVE', icon='FILE_NEW')
        from . import space_axismeld_workspace_exchange as exchange
        for command in WORKSPACE_FILES:
            exchange.draw_action(layout, context, command, compact=True)
    if state and state['profiles']:
        titles = _actions if extra else _PICKER_ACTIONS
        if active in state['profiles']:
            _button(layout, context, 'UPDATE', active, _t(context, *titles['UPDATE']), icon='FILE_TICK')
        for action in ('RENAME', 'DELETE'):
            layout.menu('AXISMELD_MT_workspace_' + action.lower(), text=_t(context, *titles[action]),
                        translate=False)
    if not extra or active or not _builtin(context.workspace):
        title = None if extra else _t(context, *_PICKER_ACTIONS['RESET'])
        _button(layout, context, 'RESET', active, title, icon='LOOP_BACK')
    layout.separator()


classes = (WORKSPACE_OT_axismeld_workspace_profile, WORKSPACE_OT_axismeld_forget_current_layout, *menu_options.classes,
           *(_saved_menu(action) for action in ('OPEN', 'RENAME', 'DELETE')))
