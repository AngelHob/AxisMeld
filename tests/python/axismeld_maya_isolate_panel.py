# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe two model panels via visible menus in a fresh, private Maya 2026.2 process."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import sys
import time
import traceback


VIEW = 'View Selected'
NEW = 'Auto Load New Objects'
SELECTED = 'Auto Load Selected Objects'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--maya', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=240)
    parser.add_argument('--case', choices=('controls', 'persist', 'duplicate', 'components', 'selection'), default='controls')
    parser.add_argument('--kinds', nargs='+', choices=('point', 'edge', 'face', 'object'))
    args = parser.parse_args()
    if args.kinds and (args.case not in ('duplicate', 'components', 'selection') or len(args.kinds) != len(set(args.kinds))):
        parser.error('Use distinct kinds with --case duplicate, components or selection')
    if args.case == 'selection' and 'object' in (args.kinds or ()):
        parser.error('Use point, edge or face for --case selection')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private

    maya = args.maya.resolve(strict=True)
    require(maya.name.lower() == 'maya.exe' and args.timeout > 0, 'Expected maya.exe and positive timeout')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('MAYA_', 'PYTHON', 'AXISMELD_'))}
    for name in ('MAYA_APP_DIR', 'MAYA_PROJECT', 'MAYA_SCRIPT_PATH', 'MAYA_MODULE_PATH',
                 'MAYA_PLUG_IN_PATH', 'TEMP'):
        (root / name).mkdir()
        env[name] = str(root / name)
    prefs = root / 'MAYA_APP_DIR/2026/prefs'
    prefs.mkdir(parents=True)
    (prefs / 'pluginPrefs.mel').write_text('// no plug-ins\n', encoding='ascii')
    env.update(TMP=env['TEMP'], TMPDIR=env['TEMP'], MAYA_SKIP_USERSETUP_PY='1',
               MAYA_NO_INITIAL_AUTOLOAD_MT='1', MAYA_DISABLE_CIP='1', MAYA_DISABLE_ADP='1',
               MAYA_NO_HOME='1', MAYA_UI_LANGUAGE='en_US', PYTHONDONTWRITEBYTECODE='1',
               PYTHONNOUSERSITE='1', PYTHONUTF8='1', OMP_NUM_THREADS='1',
               AXISMELD_PANEL_CASE=args.case, AXISMELD_PANEL_DIR=str(Path(__file__).resolve().parent),
               AXISMELD_PANEL_KINDS=','.join(args.kinds or ()),
               AXISMELD_PANEL_FIXTURES=str(args.fixtures.resolve(strict=True)))
    command = """python("import os,sys;sys.path.insert(0,os.environ['AXISMELD_PANEL_DIR']);import axismeld_maya_isolate_panel as probe;probe.start()")"""
    argv = [str(maya), '-noAutoloadPlugins', '-proj', env['MAYA_PROJECT'],
            '-log', str(root / 'maya.log'), '-command', command]
    previous = Path.cwd()
    try:
        os.chdir(root)
        status = run_private(argv, env, root / 'process.log', timeout=args.timeout)
    except Exception:
        save(root / 'launcher.json', {'error': traceback.format_exc()})
        raise
    finally:
        os.chdir(previous)
    save(root / 'launcher.json', status)
    require(status['returncode'] == 0 and status['samples'] > 0 and not status['foreground'], str(status))
    result = json.loads((root / 'result.json').read_text(encoding='utf8'))
    keys = ('main', 'auto') if args.case == 'controls' else (args.case,)
    require(all(result[key] == 'observed' for key in keys) and 'failure' not in result, str(result))
    print('MAYA_ISOLATE_PANEL_OBSERVED', root)


def guard():
    from ctypes import wintypes as w
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.GetThreadDesktop.argtypes = [w.DWORD]
    user.GetThreadDesktop.restype = w.HANDLE
    user.GetUserObjectInformationW.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD)]
    desktop = user.GetThreadDesktop(ctypes.windll.kernel32.GetCurrentThreadId())
    name = ctypes.create_unicode_buffer(256)
    needed = w.DWORD()
    require(desktop and user.GetUserObjectInformationW(
        desktop, 2, name, ctypes.sizeof(name), ctypes.byref(needed)), 'Unknown desktop')
    require(name.value.startswith('AxisMeldTest_') and name.value == os.environ['AXISMELD_TEST_DESKTOP'],
            'Refusing to operate outside the assigned test desktop')
    return Path(os.environ['MAYA_APP_DIR']).resolve(strict=True).parent


def start():
    global c, omui, Qt, W, Test, wrap, timer
    root = guard()
    from maya import cmds as c, OpenMayaUI as omui
    from PySide6.QtCore import Qt, QTimer as timer
    from PySide6 import QtWidgets as W
    from PySide6.QtTest import QTest as Test
    from shiboken6 import wrapInstance as wrap

    if os.environ.get('AXISMELD_PANEL_CASE') == 'duplicate':
        sys.path.append(os.environ['AXISMELD_PANEL_FIXTURES'])
        from axismeld_maya_duplicate_panel import DuplicatePanel
        probe = DuplicatePanel(root)
    elif os.environ.get('AXISMELD_PANEL_CASE') == 'components':
        from axismeld_maya_components_panel import ComponentPanel
        probe = ComponentPanel(root)
    elif os.environ.get('AXISMELD_PANEL_CASE') == 'selection':
        sys.path.append(os.environ['AXISMELD_PANEL_FIXTURES'])
        from axismeld_maya_isolate_selection import SelectionPanel
        probe = SelectionPanel(root)
    else:
        probe = Observation(root)
    steps = probe.run()

    def windows():
        popup = W.QApplication.activePopupWidget()
        modal = W.QApplication.activeModalWidget()
        return dict(popup=popup.metaObject().className() if popup else None,
                    modal=modal.metaObject().className() if modal else None,
                    checksum=bool(modal and 'UserSetup Checksum' in modal.windowTitle()),
                    windows=[w.metaObject().className() for w in W.QApplication.topLevelWidgets()
                             if w.isVisible()])

    def shutdown(attempt=0):
        try:
            probe.log('shutdown', attempt=attempt, **windows())
            popup = W.QApplication.activePopupWidget()
            if attempt < 5 and isinstance(popup, W.QMenu) and not W.QApplication.activeModalWidget():
                Test.keyClick(popup, Qt.Key.Key_Escape)
                timer.singleShot(150, lambda: shutdown(attempt + 1))
                return
            for delay in (3000, 12000, 30000):
                timer.singleShot(delay, lambda: probe.log('quit-pending', **windows()))
            c.evalDeferred('import maya.cmds as _axm_cmds; _axm_cmds.quit(force=True)')
        except Exception:
            save(root / 'shutdown-error.json', {'error': traceback.format_exc()})
            c.quit(force=True)

    def advance():
        try:
            modal = W.QApplication.activeModalWidget()
            if modal:
                raise RuntimeError('Unexpected modal window ' + modal.metaObject().className())
            delay = next(steps)
        except StopIteration:
            pass
        except Exception:
            save(root / 'failure.json', {'step': probe.step, 'error': traceback.format_exc()})
            probe.result['failure'] = probe.step
        else:
            timer.singleShot(delay, advance)
            return
        save(root / 'result.json', probe.result)
        timer.singleShot(200, shutdown)

    probe.log('scheduled')
    c.evalDeferred(lambda: timer.singleShot(4500, advance), lowestPriority=True)


def label(action):
    return action.text().split('\t')[0].replace('&', '').strip()


def rows(menu):
    require(menu.isVisible(), 'Menu is not visible')
    return [a for a in menu.actions() if a.isVisible() and not a.isSeparator() and
            menu.actionGeometry(a).intersects(menu.rect())]


def item(menu, text):
    matches = [a for a in rows(menu) if label(a) == text]
    require(len(matches) == 1, (text, [label(a) for a in rows(menu)]))
    return matches[0]


def rect(widget):
    pos = widget.mapToGlobal(widget.rect().topLeft())
    return [pos.x(), pos.y(), widget.width(), widget.height()]


def bar_for(panel, report=None):
    viewport = omui.M3dView()
    omui.M3dView.getM3dViewFromModelPanel(panel, viewport)
    view = wrap(int(viewport.widget()), W.QWidget)
    if report is not None:
        report.update(view=rect(view), visible=view.isVisible())
    require(view.isVisible(), 'Hidden viewport ' + panel)
    point = view.mapToGlobal(view.rect().center())
    bars = []
    for bar in W.QApplication.allWidgets():
        if not isinstance(bar, W.QMenuBar) or not bar.isVisible():
            continue
        if not {'View', 'Show'} <= {label(a) for a in rows(bar)}:
            continue
        local = bar.mapFromGlobal(point)
        if 0 <= local.x() < bar.width() and local.y() >= bar.height():
            bars.append((local.y(), bar))
    require(bars, 'No visible Show menu for ' + panel)
    bars.sort(key=lambda pair: pair[0])
    require(len(bars) == 1 or bars[0][0] < bars[1][0], 'Ambiguous menu bar')
    if report is not None:
        report['bar'] = rect(bars[0][1])
    return bars[0][1]


def click(widget, action):
    require(action.isEnabled(), 'Disabled ' + label(action))
    Test.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                    widget.actionGeometry(action).center())


def close_menus():
    for _ in range(5):
        popup = W.QApplication.activePopupWidget()
        if popup is None:
            return
        require(isinstance(popup, W.QMenu), 'Unexpected popup')
        Test.keyClick(popup, Qt.Key.Key_Escape)
        yield 90
    require(W.QApplication.activePopupWidget() is None, 'Popup remained open')


class Observation:
    def __init__(self, root):
        self.root = root
        self.step = 'startup'
        self.result = {'main': 'unobserved', 'auto': 'unobserved'}

    def log(self, kind, **payload):
        data = dict(kind=kind, step=self.step, time=time.monotonic(), **payload)
        with (self.root / 'events.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(data, ensure_ascii=False), file=stream, flush=True)

    def stable_layout(self, minimum):
        previous = None
        repeats = 0
        for _ in range(22):
            yield 500
            visible = set(c.getPanel(visiblePanels=True) or [])
            samples = {}
            ready = []
            for panel in sorted(visible.intersection(c.getPanel(type='modelPanel') or [])):
                sample = samples[panel] = {}
                try:
                    bar_for(panel, sample)
                except RuntimeError as error:
                    sample['error'] = str(error)
                else:
                    if all(samples[name]['bar'] != sample['bar'] for name in ready):
                        ready.append(panel)
            repeats = repeats + 1 if previous == samples else 1
            previous = samples
            self.log('layout', panels=samples, repeats=repeats)
            if len(ready) >= minimum and repeats >= 4:
                return ready
        raise RuntimeError('No stable visible panel layout')

    def state(self):
        panels = {}
        for panel in (self.primary, self.other):
            panels[panel] = dict(on=c.modelEditor(panel, query=True, viewSelected=True),
                                 filtered=c.modelEditor(panel, query=True, filteredObjectList=True))
        self.log('state', panels=panels, focus=c.getPanel(withFocus=True), selected=c.ls(selection=True, long=True))
        return panels

    def popup(self, panel, expected):
        menu = W.QApplication.activePopupWidget()
        require(isinstance(menu, W.QMenu) and menu.isVisible(), 'Missing popup for ' + expected)
        visible = [dict(text=label(a), enabled=a.isEnabled(), checkable=a.isCheckable(),
                        checked=a.isChecked()) for a in rows(menu)]
        self.log('menu', panel=panel, anchor=expected, rows=visible)
        item(menu, expected)
        return menu

    def show(self, panel, bookmarks=False):
        self.log('opening', panel=panel, bookmarks=bookmarks)
        require(W.QApplication.activePopupWidget() is None, 'Unexpected popup before Show')
        expected = {panel} if self.step.startswith('reopen-') else {self.primary, self.other}
        require(expected <= set(c.getPanel(visiblePanels=True) or []),
                'Chosen panel pair is no longer visible')
        c.setFocus(panel)
        yield 140
        require(c.getPanel(withFocus=True) == panel, 'Wrong panel focus')
        placement = {}
        bar = bar_for(panel, placement)
        self.log('placement', panel=panel, **placement)
        click(bar, item(bar, 'Show'))
        yield 320
        menu = self.popup(panel, 'Isolate Select')
        path = [('Isolate Select', VIEW)]
        if bookmarks:
            path.append(('Bookmarks', 'Bookmark Current Objects'))
        for text, expected in path:
            action = item(menu, text)
            require(action.isEnabled(), 'Disabled ' + text)
            menu.setActiveAction(action)
            yield 350
            if W.QApplication.activePopupWidget() == menu:
                Test.keyClick(menu, Qt.Key.Key_Right)
                yield 300
            menu = self.popup(panel, expected)
        return menu

    def observe(self, panel, bookmarks=True):
        menu = yield from self.show(panel, bookmarks)
        if bookmarks:
            for name in ('SetA', 'SetB'):
                item(menu, name)
        yield from close_menus()

    def invoke(self, panel, text):
        bookmark = text in ('SetA', 'SetB', 'Bookmark Current Objects')
        menu = yield from self.show(panel, bookmark)
        target = item(menu, text)
        signals = []
        step = self.step

        def triggered(checked=False):
            if step == self.step:
                signals.append(bool(checked))
                self.log('signal', panel=panel, text=text, checked=bool(checked))

        self.log('click', panel=panel, text=text)
        target.triggered.connect(triggered)
        click(menu, target)
        yield 550
        panels = self.state()
        require(len(signals) == 1, (text, signals))
        yield from close_menus()
        yield from self.observe(panel, bookmark)
        return panels

    def toggle(self, text, enabled):
        self.step = text + '-' + str(enabled)
        menu = yield from self.show(self.primary)
        target = item(menu, text)
        require(target.isCheckable(), text)
        change = target.isChecked() != enabled
        yield from close_menus()
        if change:
            yield from self.invoke(self.primary, text)
            menu = yield from self.show(self.primary)
            require(item(menu, text).isChecked() == enabled, 'Toggle did not persist ' + text)
            yield from close_menus()
        self.state()

    def persist(self):
        """Observe an actual menu-created set. A successful open alone proves nothing."""
        import hashlib
        primary = self.primary
        self.step = 'isolate-for-save'
        c.select('SampleC', replace=True)
        yield 450
        state = yield from self.invoke(primary, VIEW)
        require(state[primary]['on'] and state[primary]['filtered'] == ['SampleC'], state)

        def groups():
            return {node: dict(uid=c.ls(node, uuid=True)[0],
                               members=sorted(c.sets(node, query=True) or []))
                    for node in c.ls(exactType='objectSet') or []
                    if c.sets(node, query=True, text=True) == 'bookmarkModelView'}

        self.step = 'create-in-menu'
        original = groups()
        yield from self.invoke(primary, 'Bookmark Current Objects')
        actual = groups()
        extra = actual.keys() - original.keys()
        require(len(extra) == 1, actual)
        created, = extra
        require(actual[created]['members'] == ['SampleC'], actual)
        self.log('created', bookmark=created, role='bookmarkModelView', groups=actual)
        self.result.update(created=created, groups=actual, reopened={})
        save(self.root / 'result.json', self.result)
        # Use two freshly created files in this process' private directory only.
        for ext, kind in (('ma', 'mayaAscii'), ('mb', 'mayaBinary')):
            self.step = 'save-' + ext
            path = self.root / ('created-in-panel.' + ext)
            require(not os.path.lexists(path) and path.parent == self.root, 'Unexpected destination')
            c.file(rename=path.as_posix())
            c.file(save=True, type=kind, force=False)
            require(path.is_file() and path.stat().st_size > 0, 'No saved scene')
        for ext in ('ma', 'mb'):
            self.step = 'reopen-' + ext
            path = self.root / ('created-in-panel.' + ext)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            c.file(new=True, force=True, executeScriptNodes=False)
            require(not groups(), 'Empty scene retained a bookmark')
            c.file(path.as_posix(), open=True, force=True, executeScriptNodes=False, loadReferenceDepth='none')
            ready = yield from self.stable_layout(1)
            require(actual == groups(), (actual, groups()))
            panel = primary if primary in ready else ready[0]
            menu = yield from self.show(panel, bookmarks=True)
            visible = [label(item(menu, entry)) for entry in actual]
            yield from close_menus()
            require(digest == hashlib.sha256(path.read_bytes()).hexdigest(), 'File changed while reading')
            self.result['reopened'][ext] = dict(panel=panel, sha256=digest, visible=visible, groups=groups())
            save(self.root / 'result.json', self.result)
        self.result['persist'] = 'observed'

    def run(self):
        require(not c.about(batch=True) and c.about(apiVersion=True) == 20260200, 'Expected Maya 2026.2 GUI')
        require(Path(c.internalVar(userAppDir=True)).resolve() == self.root / 'MAYA_APP_DIR', 'Wrong profile')
        require(not c.file(query=True, sceneName=True) and not c.file(query=True, modified=True),
                'Expected untouched startup scene')
        self.log('startup', api=c.about(apiVersion=True), language=os.environ['MAYA_UI_LANGUAGE'])
        wrap(int(omui.MQtUtil.mainWindow()), W.QMainWindow).showMaximized()
        yield from self.stable_layout(1)
        c.file(new=True, force=True, executeScriptNodes=False)
        self.step = 'new-scene'
        yield from self.stable_layout(1)
        self.step = 'four-view'
        from maya import mel
        mel.eval('setNamedPanelLayout "Four View"')
        yield from self.stable_layout(2)
        for index, suffix in enumerate('ABC'):
            obj = c.polyCube(name='Sample' + suffix, constructionHistory=False)[0]
            c.move(3 * (index - 1), 0, 0, obj)
            if suffix != 'C':
                name = 'Set' + suffix
                require(c.sets(obj, name=name, text='bookmarkModelView') == name, name)
        c.select(clear=True)
        self.step = 'fixtures'
        ready = yield from self.stable_layout(2)
        self.primary = 'modelPanel4' if 'modelPanel4' in ready else ready[0]
        self.other = next(panel for panel in ready if panel != self.primary)
        require(bar_for(self.primary) != bar_for(self.other), 'Expected two distinct menu bars')
        self.result.update(primary=self.primary, other=self.other)
        self.log('paired', primary=self.primary, other=self.other)
        if os.environ['AXISMELD_PANEL_CASE'] == 'persist':
            yield from self.persist()
            return
        self.step = 'defaults'
        initial = self.state()
        for panel in (self.primary, self.other):
            require(not initial[panel]['on'], 'Expected isolation off')
            yield from self.observe(panel)
        for panel, obj in ((self.other, 'SampleB'), (self.primary, 'SampleC')):
            self.step = 'enable-' + panel
            c.select(obj, replace=True)
            yield 400
            states = yield from self.invoke(panel, VIEW)
            require(states[panel]['on'], 'Failed to isolate ' + panel)
        yield from self.observe(self.other)
        for index, suffix in enumerate('ABBA'):
            self.step = 'bookmark-%d-%s' % (index + 1, suffix)
            yield from self.invoke(self.primary, 'Set' + suffix)
        self.step = 'after-sequence'
        yield from self.observe(self.other)
        if self.state()[self.primary]['on']:
            self.step = 'disable'
            states = yield from self.invoke(self.primary, VIEW)
            require(not states[self.primary]['on'], 'Isolation stayed on')
        self.step = 'bookmark-B-while-off'
        states = yield from self.invoke(self.primary, 'SetB')
        if states[self.primary]['on']:
            self.step = 'disable-again'
            yield from self.invoke(self.primary, VIEW)
        self.step = 'reenable-C'
        c.select('SampleC', replace=True)
        yield 350
        states = yield from self.invoke(self.primary, VIEW)
        require(states[self.primary]['on'], 'Failed to re-enable isolation')
        yield from self.observe(self.primary)
        yield from self.observe(self.other)
        self.result['main'] = 'observed'
        save(self.root / 'result.json', self.result)

        yield from self.toggle(SELECTED, False)
        for enabled in (False, True):
            yield from self.toggle(NEW, enabled)
            suffix = 'On' if enabled else 'Off'
            self.step = 'create-' + suffix
            c.polyCube(name='Created' + suffix, constructionHistory=False)
            yield 750
            self.state()
            self.step = 'duplicate-' + suffix
            c.duplicate('SampleC', name='Copy' + suffix)
            yield 750
            self.state()
        yield from self.toggle(SELECTED, True)
        for obj in ('SampleA', 'SampleB', None):
            self.step = 'select-' + (obj or 'clear')
            if obj:
                c.select(obj, replace=True)
            else:
                c.select(clear=True)
            yield 650
            self.state()
        yield from self.toggle(SELECTED, False)
        self.step = 'manual-selection-C'
        c.select('SampleC', replace=True)
        yield 650
        self.state()
        for panel in (self.primary, self.other):
            yield from self.observe(panel)
        self.result['auto'] = 'observed'


if __name__ == '__main__':
    launch()
