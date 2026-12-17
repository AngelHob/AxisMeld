# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real Ctrl+D in a factory Maya model panel. Run axismeld_maya_isolate_panel.py --case duplicate."""
import os
from pathlib import Path

import axismeld_maya_isolate_panel as host
from axismeld_maya_isolate_panel import Observation, require


class DuplicatePanel(Observation):
    def viewport(self):
        view = host.omui.M3dView()
        host.omui.M3dView.getM3dViewFromModelPanel(self.primary, view)
        widget = host.wrap(int(view.widget()), host.W.QWidget)
        require(widget.isVisible(), 'Expected visible viewport')
        return widget

    def state(self):
        from maya import cmds as c
        import maya.api.OpenMaya as om

        focus = host.W.QApplication.focusWidget()
        selected = c.ls(selection=True, flatten=True, long=True) or []
        snap = dict(selection=selected, highlighted=c.ls(hilite=True, long=True) or [],
                    objects=c.selectMode(query=True, object=True),
                    components=c.selectMode(query=True, component=True), tool=c.currentCtx(),
                    masks={k: c.selectType(query=True, **{k: True}) for k in ('polymeshVertex', 'polymeshEdge',
                                                                            'polymeshFace')},
                    focus=focus.metaObject().className() if focus else None, panel=c.getPanel(withFocus=True),
                    nextUndo=c.undoInfo(query=True, undoName=True), nextRedo=c.undoInfo(query=True, redoName=True),
                    shapes={}, sets={})
        for name in sorted(c.ls(type='mesh', dag=True, long=True, allPaths=True) or []):
            mesh = om.MFnMesh(om.MSelectionList().add(name).getDagPath(0))
            snap['shapes'][name] = dict(vertices=mesh.numVertices, edges=mesh.numEdges, faces=mesh.numPolygons,
                                        intermediate=bool(c.getAttr(name + '.intermediateObject')),
                                        transform=c.ls(name.rpartition('|')[0], uuid=True)[0],
                                        uuid=c.ls(name, uuid=True)[0])
        for name in sorted(c.ls(exactType='objectSet') or []):
            if c.sets(name, query=True, text=True) == 'gCharacterSet':
                snap['sets'][name] = sorted(c.sets(name, query=True) or [])
        self.log('state', **snap)
        return snap

    def edit_menu(self):
        bars = [bar for bar in host.W.QApplication.allWidgets()
                if isinstance(bar, host.W.QMenuBar) and bar.isVisible() and
                {'File', 'Edit', 'Create'} <= {host.label(a) for a in host.rows(bar)}]
        require(len(bars) == 1, ('Expected one main menu bar', len(bars)))
        bar, = bars
        host.click(bar, host.item(bar, 'Edit'))
        yield 500
        panel = self.popup('Edit', 'Duplicate')
        entry = host.item(panel, 'Duplicate')
        self.log('item', enabled=entry.isEnabled(), shortcut=entry.shortcut().toString())
        host.click(panel, entry)
        yield 750
        require(host.W.QApplication.activePopupWidget() is None, 'Unexpected popup after Duplicate')

    def run(self):
        from maya import cmds as c
        import maya.api.OpenMaya as om
        import axismeld_maya_face_duplicate as sample
        import axismeld_maya_isolate_members as iso

        sample.iso = iso
        require(not c.about(batch=True) and c.about(apiVersion=True) == 20260200, 'Expected Maya 2026.2 GUI')
        require(Path(c.internalVar(userAppDir=True)).resolve() == self.root / 'MAYA_APP_DIR', 'Wrong profile')
        require(not c.file(query=True, sceneName=True) and not c.file(query=True, modified=True),
                'Expected untouched startup scene')
        self.log('startup', api=c.about(apiVersion=True), language=os.environ['MAYA_UI_LANGUAGE'])
        host.wrap(int(host.omui.MQtUtil.mainWindow()), host.W.QMainWindow).showMaximized()
        yield from self.stable_layout(1)
        self.result = {'duplicate': 'unobserved', 'cases': {}}
        requested = set(filter(None, os.environ.get('AXISMELD_PANEL_KINDS', '').split(',')))
        for kind, mask in (('face', 'polymeshFace'), ('point', 'polymeshVertex'),
                           ('edge', 'polymeshEdge'), ('object', None)):
            if requested and kind not in requested:
                continue
            self.step = kind + '-scene'
            target = sample.build(c, om)
            c.sets(['|Panel'], name='Whole', text=iso.QUICK)
            self.primary = (yield from self.stable_layout(1))[0]
            c.select('|Panel', replace=True)
            if mask:
                c.selectMode(component=True)
                c.selectType(allComponents=False)
                c.selectType(**{mask: True})
                c.hilite('|Panel', replace=True)
                c.select(target[kind], replace=True)
            c.setFocus(self.primary)
            view = self.viewport()
            view.setFocus()
            yield 550
            self.step = kind + '-before'
            before = self.state()
            require(len(before['selection']) == 1 and before['components'] == bool(mask), before)
            require(before['panel'] == self.primary and before['focus'], 'Panel not focused')
            self.step = kind + '-Ctrl+D'
            series = self.result['cases'][kind] = {'before': before, 'attempts': []}
            # Observe the actual command as well as the key event. If an isolated
            # desktop misses the key, record the visible menu route separately.
            def seen(command, *_):
                if 'duplicate' in command.lower():
                    self.log('duplicate-command', direct=command.strip(' ;') == 'Duplicate')

            callback = om.MCommandMessage.addCommandCallback(seen)
            try:
                self.step = kind + '-Ctrl+D'
                widget = self.viewport()
                host.Test.keyClick(widget, host.Qt.Key.Key_D, host.Qt.KeyboardModifier.ControlModifier)
                yield 950
                after = self.state()
                series['attempts'].append(after)
                series['trigger'] = 'Ctrl+D'
                if (after['shapes'] == before['shapes'] and after['selection'] == before['selection'] and
                        after['nextUndo'] == before['nextUndo']):
                    self.log('no-change', kindName=kind)
                    self.step = kind + '-menu'
                    series['trigger'] = 'Edit > Duplicate'
                    yield from self.edit_menu()
                    after = self.state()
                    series['attempts'].append(after)
                series['after'] = after
            finally:
                om.MMessage.removeCallback(callback)
            if after['shapes'] == before['shapes']:
                continue
            self.step = kind + '-undo'
            c.undo()
            yield 550
            series['undo'] = self.state()
            self.step = kind + '-redo'
            c.redo()
            yield 550
            series['redo'] = self.state()
        require(all('redo' in row for row in self.result['cases'].values()), 'Duplicate was not observed')
        self.result['duplicate'] = 'observed'
