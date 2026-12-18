# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe Multi-Cut, Ctrl+D and Undo on a disposable Maya 2026.2 private desktop."""
import argparse
import hashlib
import os
from pathlib import Path
import sys
from unittest.mock import patch


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--maya', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--control', action='store_true', help='Explicit Q before Ctrl+D')
    parser.add_argument('--cut-face', action='store_true', help='Select the face receiving the stroke')
    parser.add_argument('--exact-edge', action='store_true', help='Use x=+/-2 also with --cut-face')
    parser.add_argument('--finish-after', action='store_true', help='Press Q immediately after Duplicate')
    parser.add_argument('--scenario', choices=('single', 'repeat', 'cancel'), default='single')
    parser.add_argument('--timeout', type=int, default=240)
    args = parser.parse_args()
    if args.scenario != 'single':
        args.finish_after = True
    if args.finish_after and args.control:
        parser.error('Choose only one Q position')
    fixtures = args.fixtures.resolve(strict=True)
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(fixtures))
    import axismeld_maya_isolate_panel as host
    import axismeld_monitor_runner as runner
    private = runner.run_private

    def dispatch(argv, env, log, timeout):
        host.require(argv[-2] == '-command' and env['AXISMELD_PANEL_CASE'] == 'duplicate', 'Launcher changed')
        env['AXISMELD_KNIFE_SCENARIO'] = args.scenario
        env.update(AXISMELD_KNIFE_DIR=str(here), AXISMELD_KNIFE_MODE='control' if args.control else 'direct',
                   AXISMELD_KNIFE_EXACT=str(int(args.exact_edge)),
                   AXISMELD_KNIFE_CUT_FACE=str(int(args.cut_face)), AXISMELD_KNIFE_FINISH=str(int(args.finish_after)))
        argv[-1] = """python("import os,sys;sys.path.insert(0,os.environ['AXISMELD_KNIFE_DIR']);import axismeld_maya_knife_duplicate as p;p.start()")"""
        return private(argv, env, log, timeout=timeout)

    argv = [sys.argv[0], '--maya', str(args.maya), '--fixtures', str(fixtures), '--output', str(args.output),
            '--timeout', str(args.timeout), '--case', 'duplicate']
    with patch.object(sys, 'argv', argv), patch.object(runner, 'run_private', dispatch):
        host.launch()


def start():
    sys.path.insert(0, os.environ['AXISMELD_PANEL_FIXTURES'])
    import axismeld_maya_isolate_panel as host
    host.guard()
    import axismeld_maya_duplicate_panel as duplicate
    from axismeld_maya_isolate_panel import require
    from maya import cmds as c, mel
    import maya.api.OpenMaya as om
    import maya.api.OpenMayaUI as ui
    from PySide6.QtCore import QEvent, QObject, QPoint, QPointF
    from PySide6.QtGui import QMouseEvent
    from time import monotonic

    scenario = os.environ['AXISMELD_KNIFE_SCENARIO']
    exact = os.environ['AXISMELD_KNIFE_EXACT'] == '1'

    class Trace(QObject):
        phase = 'idle'

        def eventFilter(self, obj, ev):
            try:
                if ev.type() in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
                    self.rows.append(dict(phase=self.phase, time=monotonic(), kind=ev.type().name,
                                          local=[ev.position().x(), ev.position().y()],
                                          screen=[ev.globalPosition().x(), ev.globalPosition().y()],
                                          buttons=ev.buttons().value, button=ev.button().value,
                                          modifiers=ev.modifiers().value, spontaneous=ev.spontaneous()))
            except Exception as exc:
                self.rows.append(dict(phase=self.phase, error=str(exc)))
            return False


    cut_face = os.environ['AXISMELD_KNIFE_CUT_FACE'] == '1'
    finish_after = os.environ['AXISMELD_KNIFE_FINISH'] == '1'

    class Probe(duplicate.DuplicatePanel):
        def scene(self):
            quad = c.polyCreateFacet(point=[(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0)],
                                     constructionHistory=False)[0]
            tri = c.polyCreateFacet(point=[(2.4, -.5, 0), (3.3, -.5, 0), (2.4, .5, 0)],
                                    constructionHistory=False)[0]
            c.polyUnite(quad, tri, constructionHistory=False, name='Patch')
            require(c.polyEvaluate('|Patch', face=True) == 2, 'Expected one quad and a detached triangle')
            dag = om.MSelectionList().add('|Patch').getDagPath(0)
            dag.extendToShape()
            mesh = om.MFnMesh(dag)
            size = 4 if cut_face else 3
            index, = [i for i in range(mesh.numPolygons) if len(mesh.getPolygonVertices(i)) == size]
            self.target = '|Patch.f[%d]' % index
            c.selectMode(object=True)
            c.select('|Patch', replace=True)
            c.selectMode(component=True)
            c.selectType(allComponents=False)
            c.selectType(polymeshFace=True)
            c.hilite('|Patch', replace=True)
            c.select(self.target, replace=True)

        def check_focus(self):
            require(self.widget.isVisible() and c.getPanel(withFocus=True) == self.primary and
                    not host.W.QApplication.activeModalWidget() and not host.W.QApplication.activePopupWidget(),
                    'Viewport unavailable or modal window present')

        def record(self, label):
            self.step = label
            row = self.state()
            row['queueEmpty'] = bool(c.undoInfo(query=True, undoQueueEmpty=True))
            for path, shape in row['shapes'].items():
                mesh = om.MFnMesh(om.MSelectionList().add(path).getDagPath(0))
                shape.update(points=[[p.x, p.y, p.z] for p in mesh.getPoints(om.MSpace.kWorld)],
                             loops=[list(mesh.getPolygonVertices(i)) for i in range(mesh.numPolygons)],
                             lines=[list(mesh.getEdgeVertices(i)) for i in range(mesh.numEdges)])
            self.result['states'][label] = row
            self.flush()
            self.check_focus()
            path = self.root / (label + '.png')
            require(path.parent == self.root and not path.exists(), 'Unexpected capture path')
            c.refresh(force=True, currentView=True, fileExtension='png', filename=path.as_posix())
            yield 180
            require(path.is_file() and path.stat().st_size, 'Capture missing: ' + label)
            row['image'] = dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            self.flush()
            return row

        def flush(self):
            host.save(self.root / 'progress.json', self.result)

        def input(self, label, action):
            self.step = label
            self.check_focus()
            item = dict(phase=label, commands=[], feedback=[])
            self.result['events'].append(item)
            self.log('input', phase=label)

            def seen(command, *_):
                value = str(command).strip()
                if any(word in value.lower() for word in ('duplicate', 'cut', 'slice', 'split', 'undo',
                                                           'selecttool', 'settoolto', 'redo', 'mtk')):
                    if len(item['commands']) < 160:
                        item['commands'].append(value[:300])
                    else:
                        item['truncated'] = True

            def output(message, kind, *_):
                if kind in (om.MCommandMessage.kWarning, om.MCommandMessage.kError, om.MCommandMessage.kResult):
                    if len(item['feedback']) < 30:
                        item['feedback'].append(str(message).strip()[:180])

            callbacks = []
            try:
                callbacks.append(om.MCommandMessage.addCommandCallback(seen))
                callbacks.append(om.MCommandMessage.addCommandOutputCallback(output))
                yield from action()
            finally:
                for callback in reversed(callbacks):
                    om.MMessage.removeCallback(callback)
                self.log('action', **item)
                self.flush()
            return (yield from self.record(label))

        def key(self, label, letter, ctrl=False):
            def action():
                self.result['events'][-1]['key'] = dict(letter=letter, ctrl=ctrl)
                mod = host.Qt.KeyboardModifier
                host.Test.keyClick(self.widget, getattr(host.Qt.Key, 'Key_' + letter),
                                   mod.ControlModifier if ctrl else mod.NoModifier)
                yield 900
            return (yield from self.input(label, action))

        def hover(self, p, click, label):
            w = self.widget
            test = host.Test
            qt = host.Qt
            trace = Trace()
            info = dict(tracking=w.hasMouseTracking(), pixel=[p.x(), p.y()], events=[], label=label)
            self.result['hover'].append(info)
            trace.rows = info['events']

            def matches(phase, kind, pixel):
                return [e for e in trace.rows if e['phase'] == phase and e.get('kind') == kind
                        and e['local'] == [pixel.x(), pixel.y()] and e['modifiers'] == 0
                        and (kind != 'MouseMove' or e['buttons'] == 0)]

            w.installEventFilter(trace)
            try:
                trace.phase = 'qt-test'
                test.mouseMove(w, p, 2)
                yield 180
                info['testHits'] = len(matches('qt-test', 'MouseMove', p))
                self.check_focus()
                trace.phase = 'setup'
                tracked = w.hasMouseTracking()
                if not tracked:
                    w.setMouseTracking(True)
                try:
                    # Approach from the interior before settling at the requested pixel.
                    near = p + QPoint(12 if p.x() < w.width() // 2 else -12,
                                      8 if p.y() < w.height() // 2 else -8)
                    for phase, point in (('approach', near), ('target', p)):
                        self.check_focus()
                        trace.phase = phase
                        ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(point),
                                         QPointF(w.mapTo(w.window(), point)), QPointF(w.mapToGlobal(point)),
                                         qt.MouseButton.NoButton, qt.MouseButton.NoButton,
                                         qt.KeyboardModifier.NoModifier)
                        sent = host.W.QApplication.sendEvent(w, ev)
                        info[phase] = dict(sent=bool(sent), accepted=ev.isAccepted(),
                                           hits=len(matches(phase, 'MouseMove', point)))
                        require(info[phase]['hits'] > 0, 'MouseMove not delivered: ' + phase)
                        trace.phase = phase + '-wait'
                        yield 180
                finally:
                    if not tracked:
                        w.setMouseTracking(False)
                if click:
                    self.check_focus()
                    args = (w, qt.MouseButton.LeftButton, qt.KeyboardModifier.NoModifier, p, 5)
                    trace.phase = 'press'
                    test.mousePress(*args)
                    yield 70
                    trace.phase = 'release'
                    test.mouseRelease(*args)
                    yield 240
                    for phase, kind in (('press', 'MouseButtonPress'), ('release', 'MouseButtonRelease')):
                        require(any(e['button'] == qt.MouseButton.LeftButton.value for e in matches(phase, kind, p)),
                                'No viewport ' + kind)
                require(not any('error' in e for e in trace.rows), 'Event trace failed')
            finally:
                w.removeEventFilter(trace)
                self.log('hover', **info)
                self.flush()

        def place(self, label, x, y, click):
            view = ui.M3dView.getM3dViewFromModelPanel(self.primary)
            u, v, inside = view.worldToView(om.MPoint(x, y, 0))
            w, h = self.widget.width(), self.widget.height()
            p = QPoint(round(u*w/view.portWidth()), round((view.portHeight()-1-v)*h/view.portHeight()))
            require(inside and 12 < p.x() < w-12 and 12 < p.y() < h-12, 'Point outside view')
            self.result['clicks'].append(dict(label=label, click=click, world=[x, y], pixel=[p.x(), p.y()],
                                               viewport=[w, h], port=[view.portWidth(), view.portHeight()]))

            return (yield from self.input(label, lambda: self.hover(p, click, label)))

        def run(self):
            require(not c.about(batch=True) and c.about(apiVersion=True) == 20260200, 'Expected Maya 2026.2 GUI')
            require(Path(c.internalVar(userAppDir=True)).resolve() == self.root / 'MAYA_APP_DIR', 'Wrong profile')
            require(not c.file(query=True, sceneName=True) and not c.file(query=True, modified=True),
                    'Expected untouched startup scene')
            mode = os.environ['AXISMELD_KNIFE_MODE']
            keys = c.hotkeySet(query=True, current=True)
            self.result = dict(duplicate='unobserved', mode=mode, api=c.about(apiVersion=True), hotkeys=keys,
                               script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                               states={}, events=[], clicks=[], scenario=scenario,
                               cutFace=cut_face, finishAfter=finish_after,
                               hover=[], exactEdge=exact)
            require(mode in ('direct', 'control') and keys == 'Maya_Default', 'Unexpected hotkeys or mode')
            # The private profile deliberately disables plug-in autoload. Multi-Cut is a
            # command of Maya's own Modeling Toolkit, not part of the core command set.
            plugin = Path(sys.executable).resolve().with_name('plug-ins') / 'modelingToolkit.mll'
            require(plugin.is_file(), 'Missing native Modeling Toolkit')
            if 'modelingToolkit' not in (c.pluginInfo(query=True, listPlugins=True) or []):
                c.loadPlugin(str(plugin), quiet=True)
            require(Path(c.pluginInfo('modelingToolkit', query=True, path=True)).resolve() == plugin,
                    'Unexpected Modeling Toolkit origin')
            yield 450
            self.result['toolkit'] = bool(c.pluginInfo('modelingToolkit', query=True, loaded=True))
            require(self.result['toolkit'] and mel.eval('exists "dR_multiCutTool"'), 'Multi-Cut unavailable')
            host.wrap(int(host.omui.MQtUtil.mainWindow()), host.W.QMainWindow).showMaximized()
            yield from self.stable_layout(1)
            c.file(new=True, force=True, executeScriptNodes=False)
            self.primary = (yield from self.stable_layout(1))[0]
            self.step = 'setup'
            self.result['panel'] = self.primary
            self.scene()
            c.modelPanel(self.primary, edit=True, camera='front')
            c.setAttr('frontShape.orthographicWidth', 9.0)
            c.modelEditor(self.primary, edit=True, displayAppearance='smoothShaded', wireframeOnShaded=True, grid=False)
            c.setFocus(self.primary)
            yield 550
            self.widget = self.viewport()
            self.widget.setFocus()
            c.refresh(force=True)
            yield 350
            require(c.undoInfo(query=True, state=True), 'Undo disabled')
            c.flushUndo()
            before = yield from self.record('initial')
            require(before['selection'] == [self.target] and before['components'] and before['masks']['polymeshFace']
                    and len(before['shapes']) == 1, 'Expected one selected target face on one mesh')
            original, = before['shapes'].values()
            require([original[k] for k in ('vertices', 'edges', 'faces')] == [7, 7, 2], 'Wrong topology')

            def start_tool():
                mel.eval('MultiCutTool;')
                yield 750

            self.step = 'center'
            yield from self.hover(QPoint(self.widget.width() // 2, self.widget.height() // 2), False, 'center')
            active = yield from self.input('tool', start_tool)
            require('multicut' in active['tool'].lower(), 'Expected Multi-Cut')
            edge = 1.99 if cut_face and not exact else 2.0
            for index, (x, y) in enumerate(((-edge, 0), (0, .55), (edge, 0)), 1):
                yield from self.place('point%d' % index, x, y, True)
            preview = yield from self.place('preview', 0, -2, False)
            require(preview['tool'] == active['tool'], 'Lost Multi-Cut before keyboard input')
            if mode == 'control':
                yield from self.key('control-Q', 'Q')
            after = yield from self.key('ctrl-D', 'D', True)
            if scenario == 'repeat':
                after = yield from self.key('ctrl-D2', 'D', True)
            if finish_after and after['tool'] == active['tool']:
                key = 'Escape' if scenario == 'cancel' else 'Q'
                yield from self.key('post-duplicate-' + key, key)
            last = yield from self.key('undo1', 'Z', True)
            if not last['queueEmpty']:
                last = yield from self.key('undo2', 'Z', True)
            if last['tool'] == active['tool']:
                yield from self.key('post-undo-Q', 'Q')
            self.result['duplicate'] = 'observed'
            self.flush()

    with patch.object(duplicate, 'DuplicatePanel', Probe):
        host.start()


if __name__ == '__main__':
    launch()
