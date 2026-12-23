# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""End-to-end shelf edits in independent, isolated Blender sessions."""
import argparse
from pathlib import Path
import json
import os
import subprocess
import sys
import traceback


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    subgroup = parser.add_mutually_exclusive_group()
    subgroup.add_argument('--exchange-only', action='store_true', help='Check a single page and the native file dialog')
    subgroup.add_argument('--editor-only', action='store_true', help='Check just the editor and its saved order')
    subgroup.add_argument('--history-only', action='store_true', help='Merged history items and legacy shelf IDs')
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Requires assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1920x1017').split('x')
    if os.name == 'nt':
        from axismeld_monitor_runner import run_private
    steps = (('history',) if args.history_only else ('exchange',) if args.exchange_only else
             ('editor', 'order') if args.editor_only else
             ('edit', 'reopen', 'damaged', 'retention', 'editor', 'order'))
    for step in steps:
        env['SHELF_TEST_STEP'] = step
        log = root / (step + '.log')
        command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
                   '--factory-startup', '--window-border', '--window-geometry', '20', '20',
                   width, height, '--enable-event-simulate', '--python-exit-code', '1', '--python',
                   str(Path(__file__).resolve())]
        if os.name == 'nt':
            info = run_private(command, env, log, timeout=110)
            (root / (step + '.json')).write_text(json.dumps(info, indent=2), encoding='utf8')
            transcript = log.read_bytes()
            failed = info['returncode'] or info['foreground'] or info['samples'] <= 0
        else:
            result = subprocess.run(command, env=env, capture_output=True, timeout=110)
            transcript = result.stdout + result.stderr
            log.write_bytes(transcript)
            failed = result.returncode
        if (failed or ('AXISMELD_SHELF_STEP_PASS ' + step).encode() not in transcript or
                b'Traceback' in transcript or b'BLI_assert' in transcript or not transcript.rstrip().endswith(b'Blender quit')):
            sys.stdout.buffer.write(transcript[-1800:])
            raise SystemExit(1)
        print('PASS', step, flush=True)
    print('AXISMELD_SHELF_PASS')


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
C = bpy.context
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert not bpy.data.filepath and C.preferences.system.ui_scale == 1.0
C.preferences.view.show_splash = False
C.preferences.use_preferences_save = False
C.preferences.view.language = 'zh_HANS'
C.preferences.view.use_translate_interface = True
C.preferences.view.show_tooltips = False


def wait(n=10):
    for _ in range(n):yield
def report(name):
    w=C.window
    print(name,w.workspace.name,w.width,w.height,[(a.type,a.x,a.y,a.width,a.height,[(r.type,r.width,r.height) for r in a.regions if r.width>2 and r.height>2]) for a in w.screen.areas],flush=True)
    bpy.ops.screen.screenshot(filepath=str(root/(name+'.png')))


def check_retention(shelf, tab):
    """Use real operators with duplicate items and an independently edited config."""
    edit = bpy.ops.wm.axismeld_shelf_edit
    drop = bpy.ops.wm.axismeld_shelf_drop
    page = bpy.ops.wm.axismeld_shelf_tab
    ok, cancelled = {'FINISHED'}, {'CANCELLED'}
    file = shelf.path()
    backup = file.with_suffix('.json.bak')
    other = '另一页'
    assert page(tab=tab) == ok
    assert edit(action='separator') == ok
    assert drop(key='rotate') == ok
    entries = ['rotate', '#maya.common.select.all', '|', 'rotate']
    assert shelf.pages()[tab] == entries
    assert edit(action='remove', index=3, expected='rotate') == ok
    assert edit(action='new', name=other) == ok
    assert drop(key='@UV') == ok
    assert edit(action='remove', index=0, expected='@UV') == ok
    assert page(tab=tab) == ok
    assert edit(action='restore', index=0, expected='rotate') == cancelled
    result = edit(action='restore', index=3, expected='rotate')
    print('RESTORE_AFTER_OTHER_PAGE', result, flush=True)
    assert result == ok
    assert shelf.pages()[tab] == entries and not shelf.pages()[other]
    assert edit(action='restore') == cancelled
    assert page(tab=other) == ok
    assert edit(action='restore', index=0, expected='@UV') == ok
    assert shelf.pages()[other] == ['@UV']
    assert json.loads(file.read_bytes())['shelves'] == shelf.pages()

    # Edits, renames and deleting/reusing a name must not resurrect old buttons.
    for action in ('edited', 'renamed', 'deleted'):
        assert edit(action='remove', index=0, expected='@UV') == ok
        if action == 'edited':
            assert edit(action='separator') == ok
            assert edit(action='remove', index=0, expected='|') == ok
        elif action == 'renamed':
            assert edit(action='rename', name='临时名称') == ok
            assert edit(action='rename', name=other) == ok
        else:
            assert edit(action='delete') == ok
            assert edit(action='new', name=other) == ok
        assert edit(action='restore', expected='@UV') == cancelled
        if action == 'edited':
            assert edit(action='restore', expected='|') == ok
            assert shelf.pages()[other] == ['|']
            assert edit(action='remove', index=0, expected='|') == ok
        else:
            assert edit(action='restore') == cancelled
        assert drop(key='@UV') == ok

    assert page(tab=tab) == ok
    assert edit(action='remove', index=3, expected='rotate') == ok
    original = file.read_bytes()
    previous = backup.read_bytes()
    good = list(shelf.pages().items())

    # A rejected restore must leave the undo record and both files intact.
    from _bpy_internal.filesystem.locking import mutex_lock_and_open
    lock, release = mutex_lock_and_open(file.with_name(file.name + '.lock'), 'ab')
    assert lock is not None
    try:
        assert edit(action='restore') == cancelled
        assert shelf.active(C) == tab and list(shelf.pages().items()) == good
        assert (file.read_bytes(), backup.read_bytes()) == (original, previous)
    finally:
        release(lock)
    # A third-party editor may have saved the same buttons with different formatting.
    file.write_bytes(original + b' ')
    assert edit(action='restore') == cancelled
    assert (file.read_bytes(), backup.read_bytes()) == (original + b' ', previous)
    file.write_bytes(original)
    assert edit(action='restore') == ok and shelf.pages()[tab] == entries
    assert edit(action='remove', index=3, expected='rotate') == ok
    assert (file.read_bytes(), backup.read_bytes()) == (original, previous)
    print('SHELF_BUSY_RETRY_PASS', flush=True)

    file.write_bytes(b'{"schema_version":1,')
    assert edit(action='reload') == cancelled
    yield from wait()
    report('retained-after-invalid-reload')
    assert shelf._problem and shelf.active(C) == tab and list(shelf.pages().items()) == good
    assert drop(key='move') == cancelled
    assert edit(action='restore') == cancelled
    assert file.read_bytes() == b'{"schema_version":1,' and backup.read_bytes() == previous
    file.write_bytes(original)
    assert edit(action='reload') == ok
    assert not shelf._problem and shelf.active(C) == tab and list(shelf.pages().items()) == good
    assert edit(action='restore') == cancelled
    assert drop(key='rotate') == ok
    assert shelf.pages()[tab] == entries

    # External tab reordering is a real edit even if all per-tab lists are identical.
    document = json.loads(file.read_bytes())
    document['shelves'] = dict(reversed(list(document['shelves'].items())))
    external = json.dumps(document).encode('utf8')
    previous = backup.read_bytes()
    file.write_bytes(external)
    assert edit(action='remove', index=3, expected='rotate') == cancelled
    assert file.read_bytes() == external and backup.read_bytes() == previous
    assert edit(action='reload') == ok
    assert list(shelf.pages().items()) == list(document['shelves'].items())
    print('SHELF_RETENTION_PASS', flush=True)


def check_editor(shelf, click, ev):
    """Open the actual shelf editor with tabs hidden. Exercise its last row and page controls."""
    edit = bpy.ops.wm.axismeld_shelf_edit
    page = bpy.ops.wm.axismeld_shelf_tab
    ok, cancelled = {'FINISHED'}, {'CANCELLED'}
    file = shelf.path()
    backup = file.with_suffix('.json.bak')
    original = list(shelf.pages())
    state = (C.workspace, C.workspace.tools.from_space_view3d_mode('OBJECT').idname, C.selected_objects)
    tab = 'Animation'
    index = original.index(tab)
    assert 0 < index < len(original) - 1 and page(tab=tab) == ok
    entries = shelf.pages()[tab].copy()
    assert len(entries) == 6
    assert bpy.ops.screen.axismeld_bar(element='TABS') == ok
    yield from wait()

    def tap(key):
        for value in ('PRESS', 'RELEASE'):
            yield from ev(19, 84, key, value)

    def editor():
        yield from click(19, 84)
        # Shelf Tabs, Button Display, Shelf Editor.
        for key in ('HOME', 'DOWN_ARROW', 'DOWN_ARROW', 'RIGHT_ARROW'):
            yield from tap(key)
        yield from wait(12)

    def last_cell_pixels(name):
        import numpy as np
        report(name)
        image = bpy.data.images.load(str(root / (name + '.png')), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (C.window.width, C.window.height)
            data = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(data)
            # Only the lower item rows of the 1x submenu, excluding its page controls.
            return data.reshape(h, w, 4)[::-1, :, :3][290:455, 290:830].mean(axis=2)
        finally:
            bpy.data.images.remove(image)

    yield from editor()
    # The last navigable button is Remove on row six. Locate its actual highlight,
    # then move focus away so only a real mouse hit can remove the item.
    yield from tap('HOME')
    first = last_cell_pixels('shelf-editor-hidden-tabs')
    yield from tap('END')
    last = last_cell_pixels('shelf-editor-remove')
    changed = abs(last - first) > 10 / 255
    rows = (changed.sum(axis=1) >= 6).nonzero()[0]
    cols = (changed.sum(axis=0) >= 6).nonzero()[0]
    assert len(rows) and len(cols), 'No visible highlight on the final Remove cell'
    x0, x1 = int(cols[0]) + 290, int(cols[-1]) + 290
    y0, y1 = int(rows[0]) + 290, int(rows[-1]) + 290
    print('SHELF_REMOVE_CELL', x0, y0, x1, y1, flush=True)
    assert 10 <= x1 - x0 <= 36 and 10 <= y1 - y0 <= 26, (x0, y0, x1, y1)
    yield from tap('HOME')
    yield from click((x0 + x1) // 2, (y0 + y1) // 2)
    yield from wait()
    assert shelf.pages()[tab] == entries[:-1]
    assert edit(action='restore') == ok and shelf.pages()[tab] == entries
    before = file.read_bytes(), backup.read_bytes()
    yield from editor()
    for key in ('HOME', 'DOWN_ARROW', 'DOWN_ARROW', 'RET'):
        yield from tap(key)
    yield from wait()
    report('new-after-dialog')
    yield from tap('ESC')
    yield from wait()
    assert (file.read_bytes(), backup.read_bytes()) == before
    assert list(shelf.pages()) == original and shelf.active(C) == tab

    # Move a built-in page, with the current removal still restorable on that page.
    assert edit(action='remove', index=5, expected=entries[-1]) == ok
    yield from editor()
    yield from tap('HOME')
    yield from tap('RET')
    yield from wait()
    assert shelf.active(C) == tab and list(shelf.pages()).index(tab) == index - 1
    assert edit(action='restore') == ok and shelf.pages()[tab] == entries
    assert edit(action='page_right', tab=tab, index=index - 1) == ok
    assert list(shelf.pages()) == original and shelf.active(C) == tab
    assert edit(action='delete', tab=tab) == cancelled
    assert edit(action='rename', name='测试改名') == cancelled

    # Same order as the Maya shelf editor: insert after, move left/right, delete to previous.
    temp = '临时页'
    assert edit(action='new_after', tab=tab, index=index, name=temp) == ok
    assert shelf.active(C) == temp and list(shelf.pages()).index(temp) == index + 1
    for key in ('move', '|', 'move'):
        assert bpy.ops.wm.axismeld_shelf_drop(key=key) == ok
    assert edit(action='page_left', tab=temp, index=index + 1) == ok
    assert shelf.active(C) == temp and list(shelf.pages()).index(temp) == index
    before = file.read_bytes(), backup.read_bytes()
    assert edit(action='page_right', tab=temp, index=index + 1) == cancelled
    assert edit(action='page_left', tab=tab, index=index + 1) == cancelled
    assert edit(action='new_after', tab=tab, index=index + 1, name='过期') == cancelled
    assert (file.read_bytes(), backup.read_bytes()) == before
    assert edit(action='page_right', tab=temp, index=index) == ok
    assert shelf.pages()[temp] == ['move', '|', 'move']
    assert edit(action='delete') == ok
    assert shelf.active(C) == tab and list(shelf.pages()) == original
    assert page(tab=original[0]) == ok
    assert edit(action='page_left', index=0) == cancelled
    assert edit(action='new_after', index=0, name=temp) == ok
    assert edit(action='page_left', index=1) == ok
    assert edit(action='delete') == ok and shelf.active(C) == original[0]
    assert edit(action='new', name=temp) == ok and list(shelf.pages())[-1] == temp
    assert edit(action='page_right', index=len(original)) == cancelled
    assert edit(action='page_left', index=len(original)) == ok
    assert list(shelf.pages()) == original[:-1] + [temp, original[-1]]

    # A conflicting reorder outside the application cannot be overwritten.
    saved, prior = file.read_bytes(), backup.read_bytes()
    file.write_bytes(prior)
    assert edit(action='page_left', index=len(original) - 1) == cancelled
    assert file.read_bytes() == prior and backup.read_bytes() == prior
    file.write_bytes(saved)
    assert C.workspace['axismeld_hidden_bars'] == 4 and shelf.active(C) == temp
    assert bpy.ops.screen.axismeld_bar(element='TABS') == ok
    yield from wait()
    assert shelf.active(C) == temp and not C.window.modal_operators
    assert (C.workspace, C.workspace.tools.from_space_view3d_mode('OBJECT').idname, C.selected_objects) == state
    (root / 'reordered.json').write_bytes(saved)
    report('shelf-editor-visible-tabs')
    print('SHELF_EDITOR_PASS', flush=True)


def check_exchange(shelf, win):
    """Use the actual file browser and name dialog, without loading another user profile."""
    from axismeld import shelf_config
    edit, file_op = bpy.ops.wm.axismeld_shelf_edit, bpy.ops.wm.axismeld_shelf_file
    page = root / '工具架.axmshelf'
    tab = '本地按钮'
    ok = {'FINISHED'}
    assert edit(action='new', name=tab) == ok
    entries = ['rotate', '|', '|', 'rotate', '#maya.common.select.all']
    for key in entries:
        if key == '|':
            assert edit(action='separator') == ok
        else:
            assert bpy.ops.wm.axismeld_shelf_drop(key=key) == ok
    before = shelf.path().read_bytes()
    original = {k: v.copy() for k, v in shelf.pages().items()}
    assert original[tab] == entries
    token = shelf._revision_token()
    state = (C.workspace, C.workspace.tools.from_space_view3d_mode('OBJECT').idname, list(C.selected_objects))

    def choose(action):
        result = file_op('INVOKE_DEFAULT', action=action, tab=tab, revision=token)
        assert result == {'RUNNING_MODAL'}, (action, result)
        yield from wait(24)
        other, area = next((w, a) for w in C.window_manager.windows
                           for a in w.screen.areas if a.type == 'FILE_BROWSER')
        assert area.spaces.active.active_operator.bl_idname == 'WM_OT_axismeld_shelf_file'
        params = area.spaces.active.params
        params.directory = os.fsencode(str(root) + os.sep)
        params.filename = page.name
        yield from wait(14)
        assert (Path(os.fsdecode(params.directory)) / params.filename).resolve() == page
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=other, area=area, region=region):
            assert bpy.ops.file.execute('EXEC_DEFAULT', False) == ok
        yield from wait(16)
        assert len(C.window_manager.windows) == 1

    def tap(key):
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=key, value=value, x=win.width//2, y=win.height//2)
            yield from wait(4)

    yield from choose('export')
    assert shelf_config.read_page(page, shelf._ALLOWED)[:2] == (tab, entries)
    assert shelf.path().read_bytes() == before
    print('SHELF_FILE_OK', flush=True)
    yield from choose('import')
    yield from tap('ESC')
    yield from tap('ESC')
    assert shelf.path().read_bytes() == before and shelf.pages() == original
    print('SHELF_CANCEL_OK', flush=True)
    yield from choose('import')
    yield from tap('RET')
    if shelf.active(C) == tab:
        yield from tap('RET')
    new = tab + ' 2'
    assert shelf.active(C) == new, (shelf.active(C), list(shelf.pages()))
    assert shelf.pages() == {**original, new: entries}
    assert shelf.path().with_suffix('.json.bak').read_bytes() == before
    assert shelf_config.load(shelf.path(), shelf._DEFAULTS, shelf._ALLOWED) == shelf.pages()
    assert state == (C.workspace, C.workspace.tools.from_space_view3d_mode('OBJECT').idname, list(C.selected_objects))


def run():
    win=C.window
    cfg=next(Path(d)/'AxisMeld_Maya_2026.py' for d in bpy.utils.preset_paths('keyconfig') if (Path(d)/'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(cfg))
    yield from wait()
    old=win.workspace
    print('NEW',bpy.ops.workspace.axismeld_maya_layout(),flush=True)
    yield from wait(22)
    from bl_ui import space_axismeld_shelf as shelf
    left = next(a for a in win.screen.areas if a.type == 'OUTLINER')
    tools = next(r for r in left.regions if r.type == 'TOOLS')
    tool_x = tools.x + tools.width // 2
    move_y = win.height - tools.y - tools.height + 22 + 3 * 31
    rotate_y = move_y + 31
    # Insertion is before the first center strictly to the right of the pointer.
    first_x, stride, item_y = 56, 34, 96
    before_first = first_x - 10
    def info(label):
        print('STATE',label,shelf.active(C),shelf.pages()[shelf.active(C)][:6],len(shelf.pages()[shelf.active(C)]),win.workspace.tools.from_space_view3d_mode("OBJECT").idname,len(C.scene.objects),shelf.path().exists(),flush=True)
    def ev(x,y,key="MOUSEMOVE",val="NOTHING",**kwargs):
        win.event_simulate(type=key,value=val,x=x,y=win.height-y,**kwargs)
        yield from wait(4)
    def click(x,y,**kwargs):
        yield from ev(x,y)
        yield from ev(x,y,'LEFTMOUSE','PRESS',**kwargs)
        yield from ev(x,y,'LEFTMOUSE','RELEASE',**kwargs)
    def drag(x,y,a,b,cancel=False):
        yield from ev(x,y)
        yield from ev(x,y,'MIDDLEMOUSE','PRESS')
        yield from ev((x+a)//2,(y+b)//2)
        yield from ev(a,b)
        if cancel:
            yield from ev(a,b,'ESC','PRESS')
            yield from ev(a,b,'ESC','RELEASE')
        yield from ev(a,b,'MIDDLEMOUSE','RELEASE')
    step = os.environ['SHELF_TEST_STEP']
    file = shelf.path()
    assert file.is_relative_to(root)
    edit = bpy.ops.wm.axismeld_shelf_edit
    drop = bpy.ops.wm.axismeld_shelf_drop
    page = bpy.ops.wm.axismeld_shelf_tab
    ok = {'FINISHED'}
    tab = '我的建模'
    if step == 'history':
        from bl_ui import space_axismeld_menubar as bar
        old = ['#menubar.command.edit.repeat_native', '#menubar.command.edit.adjust_last_operation']
        assert all(k in shelf._ALLOWED for k in old)
        assert edit(action='new', name=tab) == ok
        yield from wait()
        viewport = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in viewport.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=viewport, region=region):
            assert bpy.ops.mesh.primitive_cube_add('EXEC_DEFAULT', True) == ok
        count = len(C.scene.objects)
        history = next(n for n in bar._menu_nodes(C, 'common.edit') if n['label'] == 'History')
        visible = [*bar._menu_nodes(C, 'common.edit'), *bar._menu_nodes(C, history['id'])]
        for native in ('edit.repeat_last', 'edit.adjust_last'):
            assert sum(n.get('native_key') == native for n in visible) == 1
        assert not any('#'+n['id'] in old for n in visible)
        yield from click(87, 13)
        yield from wait()
        report('history-menu')
        yield from click(145, 91, ctrl=True, shift=True)
        yield from wait()
        assert shelf.pages()[tab] == old[:1], shelf.pages()[tab]
        yield from ev(145, 91, 'ESC', 'PRESS')
        yield from ev(145, 91, 'ESC', 'RELEASE')
        yield from click(87, 13)
        yield from ev(154, 134)
        yield from wait(21)
        report('history-submenu')
        # Just left of the submenu. Returning the event to the parent must
        # neither read a deactivated button nor start a shelf drag on Search.
        yield from drag(340, 156, before_first, item_y)
        yield from wait()
        assert shelf.pages()[tab] == old[:1], shelf.pages()[tab]
        print('SHELF_PARENT_RETURN_OK', flush=True)
        for _ in range(2):
            yield from ev(340, 156, 'ESC', 'PRESS')
            yield from ev(340, 156, 'ESC', 'RELEASE')
        yield from click(87, 13)
        yield from ev(154, 134)
        yield from wait(21)
        yield from drag(434, 158, before_first, item_y)
        yield from wait()
        assert shelf.pages()[tab] == old[::-1], shelf.pages()[tab]
        assert len(C.scene.objects) == count
        from axismeld import shelf_config
        saved, _ = shelf_config.load_snapshot(file, shelf._DEFAULTS, shelf._ALLOWED)
        assert saved[tab] == old[::-1]
    elif step == 'exchange':
        yield from check_exchange(shelf, win)
    elif step == 'editor':
        yield from check_editor(shelf, click, ev)
    elif step == 'order':
        saved = (root / 'reordered.json').read_bytes()
        assert file.read_bytes() == saved
        assert list(shelf.pages().items()) == list(json.loads(saved)['shelves'].items())
        assert list(shelf.pages())[-2] == '临时页'
        assert page(tab='临时页') == ok and shelf.active(C) == '临时页'
    elif step == 'retention':
        yield from check_retention(shelf, tab)
    elif step == 'damaged':
        assert shelf._problem and shelf.pages() == shelf._DEFAULTS
        before = file.read_bytes()
        assert drop(key='move') == {'CANCELLED'}
        assert file.read_bytes() == before
        file.write_bytes((root / 'verified.json').read_bytes())
        assert edit(action='reload') == ok
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all']
    elif step == 'reopen':
        assert file.read_bytes() == (root / 'verified.json').read_bytes()
        assert page(tab=tab) == ok
        yield from wait(7)
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all']
        assert len(C.selected_objects) == 1
        yield from click(first_x + stride, item_y)
        assert len(C.selected_objects) == 3, len(C.selected_objects)
        assert edit(action='rename', name='验证') == ok
        assert shelf.active(C) == '验证'
        assert edit(action='delete') == ok
        assert tab not in shelf.pages() and '验证' not in shelf.pages()
        file.write_text('{"schema_version":1,"shelves":{"Broken":["unknown"]}}', encoding='utf8')
    else:
        assert step == 'edit' and not file.exists()
        default = shelf._DEFAULTS['Poly Modeling']
        assert shelf.pages()['Poly Modeling'] == default
        assert drop(key='unregistered') == {'CANCELLED'}
        assert not file.exists()
        yield from drag(tool_x, move_y, before_first, item_y)
        info('drop')
        assert shelf.pages()['Poly Modeling'] == ['move'] + default
        assert file.exists()
        first = file.read_bytes()
        yield from drag(first_x, item_y, first_x + 2 * stride + 10, item_y)
        info('reorder')
        assert shelf.pages()['Poly Modeling'] == default[:2] + ['move'] + default[2:]
        assert file.with_name('shelves.json.bak').read_bytes() == first
        before = file.read_bytes()
        yield from drag(tool_x, rotate_y, before_first, item_y, True)
        yield from drag(tool_x, rotate_y, 452, 433)
        assert file.read_bytes() == before
        assert edit(action='reset') == ok
        assert shelf.pages()['Poly Modeling'] == default
        yield from click(650, 63)
        assert shelf.active(C) == 'Custom'
        assert edit(action='new', name=tab) == ok
        yield from wait()
        yield from drag(tool_x, rotate_y, before_first, item_y)
        assert shelf.pages()[tab] == ['rotate']
        assert win.workspace.tools.from_space_view3d_mode('OBJECT').idname == 'builtin.select_box'
        from bl_ui import space_axismeld_menubar as bar

        def select_all_row(x, label):
            menus = []
            code = bar.draw_menu.__code__

            def observe(frame, event, value):
                if event == 'return' and frame.f_code is code:
                    data = frame.f_locals
                    columns = data.get('columns')
                    first = columns[0][0]['id'] if columns and columns[0] else None
                    menus.append((data['identifier'], first, bool(data.get('grip'))))

            previous = sys.getprofile()
            sys.setprofile(observe)
            try:
                yield from click(172, 13)
            finally:
                sys.setprofile(previous)
            # The optional tear-off strip precedes the first command at 1x UI scale.
            y = 35 + (round(.55 * 22) if menus and menus[-1][2] else 0)
            print('SHELF_MENU', label, menus, x, y, flush=True)
            yield from ev(x, y)
            report(label)
            assert menus and menus[-1][:2] == ('common.select', 'maya.common.select.all'), menus
            return y

        selected = set(C.selected_objects)
        y = yield from select_all_row(230, 'select-add')
        yield from click(230, y, ctrl=True, shift=True)
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all'], shelf.pages()[tab]
        assert set(C.selected_objects) == selected
        y = yield from select_all_row(206, 'select-drag')
        yield from drag(206, y, before_first, item_y)
        assert set(C.selected_objects) == selected
        assert shelf.pages()[tab] == ['#maya.common.select.all', 'rotate', '#maya.common.select.all']
        assert len(C.selected_objects) == 1 and len(C.scene.objects) == 3
        assert edit(action='remove', index=0, expected='#maya.common.select.all') == ok
        assert edit(action='separator') == ok
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all', '|']
        assert edit(action='remove', index=2, expected='|') == ok
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all']
        assert edit(action='right', index=0, expected='rotate') == ok
        assert edit(action='left', index=1, expected='rotate') == ok
        yield from wait()
        yield from click(first_x, item_y)
        assert win.workspace.tools.from_space_view3d_mode('OBJECT').idname == 'builtin.rotate'
        assert shelf.pages()[tab] == ['rotate', '#maya.common.select.all']
        assert json.loads(file.read_bytes())['shelves'] == shelf.pages()
        (root / 'verified.json').write_bytes(file.read_bytes())
        report('my-shelf')
        yield from click(19, 98)
        report('edit-menu')
        yield from ev(19, 98, 'ESC', 'PRESS')
        yield from ev(19, 98, 'ESC', 'RELEASE')
        assert not win.modal_operators
    print('AXISMELD_SHELF_STEP_PASS',step,flush=True)


steps=run()
def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc();sys.stdout.flush();sys.stderr.flush();os._exit(1)
bpy.app.timers.register(tick,first_interval=.6)
