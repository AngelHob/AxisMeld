# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya panel menu observations. Use axismeld_maya_isolate_panel.py --case components."""
import hashlib
import os
from pathlib import Path

import axismeld_maya_isolate_panel as host
from axismeld_maya_isolate_panel import Observation, close_menus, require


def flat(names):
    return sorted(host.c.ls(names, flatten=True, long=True) or []) if names else []


def bookmarks():
    c = host.c
    return {node: dict(uuid=c.ls(node, uuid=True)[0], members=flat(c.sets(node, query=True)))
            for node in c.ls(exactType='objectSet') or []
            if c.sets(node, query=True, text=True) == 'bookmarkModelView'}


def snapshot(panel):
    c = host.c
    enabled = c.modelEditor(panel, query=True, viewSelected=True)
    node = c.isolateSelect(panel, query=True, viewObjects=True) if enabled else None
    return dict(on=enabled, node=node, members=flat(c.sets(node, query=True)) if node else [],
                filtered=c.modelEditor(panel, query=True, filteredObjectList=True))


class ComponentPanel(Observation):
    def state(self):
        panels = {name: snapshot(name) for name in (self.primary, self.other)}
        result = dict(panels=panels, selection=flat(host.c.ls(selection=True, long=True)),
                      bookmarks=bookmarks())
        self.log('state', **result)
        return result

    def observe(self, panel, bookmarks=True):
        # No synthetic bookmarks. The next click opens the menu afresh.
        yield 120

    def capture(self, label):
        c = host.c
        c.setFocus(self.primary)
        yield 280
        require(c.getPanel(withFocus=True) == self.primary, 'Capture has wrong focus')
        filename = self.root / (label + '.png')
        require(not filename.exists() and filename.parent == self.root, 'Unexpected capture file')
        c.refresh(force=True, currentView=True, fileExtension='png', filename=filename.as_posix())
        yield 250
        if filename.is_file():
            self.log('capture', file=filename.name, sha256=hashlib.sha256(filename.read_bytes()).hexdigest())
        else:
            self.log('capture-missing', file=filename.name)

    def run(self):
        from maya import mel
        c = host.c
        require(not c.about(batch=True) and c.about(apiVersion=True) == 20260200, 'Expected Maya 2026.2 GUI')
        require(Path(c.internalVar(userAppDir=True)).resolve() == self.root / 'MAYA_APP_DIR', 'Wrong profile')
        require(not c.file(query=True, sceneName=True) and not c.file(query=True, modified=True),
                'Expected untouched startup scene')
        self.result = dict(components='unobserved', cases={}, reopened={})
        self.log('startup', api=c.about(apiVersion=True))
        host.wrap(int(host.omui.MQtUtil.mainWindow()), host.W.QMainWindow).showMaximized()
        yield from self.stable_layout(1)
        c.file(new=True, force=True, executeScriptNodes=False)
        self.step = 'fixtures'
        mel.eval('setNamedPanelLayout "Four View"')
        ready = yield from self.stable_layout(2)
        self.primary = next((p for p in ready if 'front' in c.modelPanel(p, query=True, camera=True)), ready[0])
        self.other = next(p for p in ready if p != self.primary)
        self.result.update(primary=self.primary, other=self.other)
        c.modelPanel(self.primary, edit=True, camera='front')
        c.setAttr('frontShape.orthographicWidth', 17.0)
        c.modelEditor(self.primary, edit=True, displayAppearance='smoothShaded', wireframeOnShaded=True, grid=False)
        plane = c.polyPlane(name='Patch', width=10, height=6, subdivisionsX=5, subdivisionsY=3,
                            axis=(0, 0, 1), constructionHistory=False)[0]
        require(plane == 'Patch', plane)
        c.move(6.25, 0, 0, c.polyCube(name='Control', constructionHistory=False)[0])
        c.select(clear=True)
        c.setFocus(self.primary)
        yield 500
        face = '|Patch.f[7]'
        edges = flat(c.polyListComponentConversion(face, fromFace=True, toEdge=True))
        verts = flat(c.polyListComponentConversion(face, fromFace=True, toVertex=True))
        require(len(edges) == len(verts) == 4 and not bookmarks(), 'Unexpected sample')
        self.result.update(edges=edges, vertices=verts)
        requested = set(filter(None, os.environ.get('AXISMELD_PANEL_KINDS', '').split(',')))
        cases = [('face', 'polymeshFace', [face]), ('edge', 'polymeshEdge', edges[:1]),
                 ('point', 'polymeshVertex', verts[:1]), ('edge-ring', 'polymeshEdge', edges),
                 ('point-ring', 'polymeshVertex', verts),
                 ('face-pair', 'polymeshFace', ['|Patch.f[6]', '|Patch.f[8]'])]
        yield from self.capture('reference')
        for kind, mask, selected in cases:
            if requested and kind.split('-')[0] not in requested:
                continue
            self.step = kind + '-before'
            c.selectMode(object=True)
            c.select('|Patch', replace=True)
            c.selectMode(component=True)
            c.selectType(allComponents=False)
            c.selectType(**{mask: True})
            c.hilite('|Patch', replace=True)
            c.select(selected, replace=True)
            yield 320
            row = self.result['cases'][kind] = dict(before=self.state())
            require(row['before']['selection'] == flat(selected), row['before'])
            require(not any(p['on'] for p in row['before']['panels'].values()), 'Expected isolation off')
            self.step = kind + '-on'
            row['on'] = yield from self.invoke(self.primary, host.VIEW)
            require(row['on']['panels'][self.primary]['on'] and
                    not row['on']['panels'][self.other]['on'], 'Unexpected panel state')
            yield from self.capture(kind)
            if '-' not in kind:
                self.step = kind + '-bookmark'
                menu = yield from self.show(self.primary, True)
                row['bookmarkEnabled'] = host.item(menu, 'Bookmark Current Objects').isEnabled()
                yield from close_menus()
                if row['bookmarkEnabled']:
                    row['saved'] = yield from self.invoke(self.primary, 'Bookmark Current Objects')
            self.step = kind + '-off'
            row['off'] = yield from self.invoke(self.primary, host.VIEW)
            require(not row['off']['panels'][self.primary]['on'], row['off'])
            require(all(c.getAttr(o + '.visibility') for o in ('Patch', 'Control')), 'Changed visibility')
            host.save(self.root / 'progress.json', self.result)
        require(self.result['cases'], 'No component observations requested')
        self.step = 'saving'
        c.selectMode(object=True)
        c.select(clear=True)
        self.result['saved'] = actual = bookmarks()
        for ext, fmt in (('ma', 'mayaAscii'), ('mb', 'mayaBinary')):
            path = self.root / ('patch.' + ext)
            require(not os.path.lexists(path) and path.parent == self.root, 'Unexpected destination')
            c.file(rename=path.as_posix())
            c.file(save=True, type=fmt, force=False)
            require(path.is_file() and path.stat().st_size > 0, 'No saved scene')
        for ext in ('ma', 'mb'):
            self.step = 'reopen-' + ext
            path = self.root / ('patch.' + ext)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            c.file(new=True, force=True, executeScriptNodes=False)
            require(not bookmarks(), 'Bookmark survived scene reset')
            c.file(path.as_posix(), open=True, force=True, executeScriptNodes=False, loadReferenceDepth='none')
            ready = yield from self.stable_layout(1)
            panel = self.primary if self.primary in ready else ready[0]
            menu = yield from self.show(panel, True)
            names = [host.label(a) for a in host.rows(menu)]
            yield from close_menus()
            self.result['reopened'][ext] = dict(groups=bookmarks(), menu=names, sha256=digest,
                                               viewport=snapshot(panel))
            require(digest == hashlib.sha256(path.read_bytes()).hexdigest(), 'Source changed')
            host.save(self.root / 'progress.json', self.result)
        self.result['components'] = 'observed'
