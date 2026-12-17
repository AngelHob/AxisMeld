# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run only through axismeld_maya_isolate_panel.py --case selection."""
import hashlib
import os
from pathlib import Path
import re

import axismeld_maya_isolate_panel as host
from axismeld_maya_components_panel import ComponentPanel, bookmarks, flat, snapshot
from axismeld_maya_isolate_panel import require


MASKS = dict(face='polymeshFace', edge='polymeshEdge', point='polymeshVertex')
DOMAIN = dict(f='face', e='edge', vtx='point')
COMPONENT = re.compile(r'(.+)\.(f|e|vtx)\[([0-9]+)\]')


def classify(paths):
    """Keep owner-only entries distinct from actual component selections."""
    result = dict(components={}, objects=[], other=[])
    for path in paths:
        match = COMPONENT.fullmatch(path)
        if match:
            owner, kind, index = match.groups()
            result['components'].setdefault(owner, {}).setdefault(DOMAIN[kind], []).append(int(index))
        else:
            result['other' if '.' in path else 'objects'].append(path)
    for domains in result['components'].values():
        for indices in domains.values():
            indices.sort()
    return result


def scope(members):
    if not members or not all(re.fullmatch(r'\|Patch\.f\[[0-9]+\]', x) for x in members):
        return None
    convert = host.c.polyListComponentConversion
    return dict(face=members, edge=flat(convert(members, fromFace=True, toEdge=True)),
                point=flat(convert(members, fromFace=True, toVertex=True)))


def compare(selected, reference):
    if reference is None:
        return None
    actual = set(selected)
    ranges = set().union(*reference.values())
    return dict(inside=sorted(actual & ranges), outside=sorted(actual - ranges))


def command_info(name):
    c = host.c
    if name == 'select-all':
        return dict(route='api', call='maya.cmds.select(all=True)', available=True)
    entry = dict(route='runtime', call=name, available=bool(c.runTimeCommand(name, exists=True)))
    if entry['available']:
        body = c.runTimeCommand(name, query=True, command=True) or ''
        entry.update(label=c.runTimeCommand(name, query=True, label=True),
                     sha256=hashlib.sha256(body.encode('utf8')).hexdigest())
    return entry


class SelectionPanel(ComponentPanel):
    def state(self):
        c = host.c
        panels = {name: snapshot(name) for name in (self.primary, self.other)}
        selected = sorted(c.ls(selection=True, long=True, flatten=True) or [])
        state = dict(panels=panels, focus=c.getPanel(withFocus=True), selection=selected,
                     byOwner=classify(selected), highlighted=sorted(c.ls(hilite=True, long=True) or []),
                     objectMode=c.selectMode(query=True, object=True),
                     componentMode=c.selectMode(query=True, component=True),
                     mask={k: c.selectType(query=True, **{flag: True}) for k, flag in MASKS.items()},
                     visibility={k: c.getAttr(k + '.visibility') for k in ('Patch', 'Control')})
        self.log('state', **state)
        return state

    def seed(self, kind, member):
        c = host.c
        c.setFocus(self.primary)
        c.selectMode(object=True)
        c.select('|Patch', replace=True)
        c.selectMode(component=True)
        c.selectType(allComponents=False)
        c.selectType(**{MASKS[kind]: True})
        c.hilite('|Patch', replace=True)
        c.select(member, replace=True)
        yield 320
        state = self.state()
        require(not any(p['on'] for p in state['panels'].values()), 'Unexpected initial isolation')
        require(state['focus'] == self.primary and state['selection'] == [member] and state['componentMode']
                and state['mask'][kind], 'Unexpected seed')
        return state

    def execute(self, name, reference):
        from maya import mel
        c = host.c
        c.setFocus(self.primary)
        yield 200
        before = self.state()
        require(before['focus'] == self.primary and not host.W.QApplication.activePopupWidget(), 'Lost focus')
        self.log('command', name=name, route=self.result['commands'][name]['route'])
        record = dict(before=before, status='completed')
        try:
            if name == 'SelectAll':
                mel.eval('SelectAll;')
            elif name == 'InvertSelection':
                mel.eval('InvertSelection;')
            elif name == 'select-all':
                c.select(all=True)
            else:
                raise ValueError(name)
        except RuntimeError as exc:
            record.update(status='rejected', error=str(exc))
            self.log('command-rejected', name=name, error=str(exc))
        yield 420
        record['after'] = after = self.state()
        record['vsIsolatedTopology'] = compare(after['selection'], reference)
        return record

    def trial(self, name, kind, member, row):
        prefix = kind + '-' + name
        self.step = prefix + '-before'
        row['before'] = yield from self.seed(kind, member)
        self.step = prefix + '-on'
        row['on'] = on = yield from self.invoke(self.primary, host.VIEW)
        require(on['panels'][self.primary]['on'] and not on['panels'][self.other]['on'], 'Isolation not local')
        row['reference'] = reference = scope(on['panels'][self.primary]['members'])
        self.step = prefix + '-isolated'
        row['isolated'] = yield from self.execute(name, reference)
        self.step = prefix + '-off'
        active = row['isolated']['after']['panels'][self.primary]['on']
        row['exitBy'] = 'View Selected' if active else 'already off'
        if active:
            row['off'] = yield from self.invoke(self.primary, host.VIEW)
        else:
            row['off'] = self.state()
        require(not any(p['on'] for p in row['off']['panels'].values()), 'Isolation still active')
        row['afterExitVsIsolatedTopology'] = compare(row['off']['selection'], reference)
        self.step = prefix + '-control'
        row['reset'] = yield from self.seed(kind, member)
        row['control'] = yield from self.execute(name, reference)

    def face_union(self):
        """Record display and checkmarks independently, never manufacture menu state."""
        self.step = 'union-fixtures'
        c = host.c
        manual = '|Patch.f[0]'
        targets = {'SetA': ['|Patch.f[6]', '|Patch.f[7]'], 'SetB': ['|Patch.f[7]', '|Patch.f[8]']}
        result = self.result['faceUnion'] = dict(status='unobserved', manual=manual, targets=targets, steps=[])
        require(not bookmarks(), 'Expected no existing bookmarks')
        c.selectMode(object=True)
        c.select(clear=True)
        for name, members in targets.items():
            require(c.sets(members, name=name, text='bookmarkModelView') == name, name)
        yield 300
        result['groups'] = actual = bookmarks()
        require({name: row['members'] for name, row in actual.items()} == targets and
                len({row['uuid'] for row in actual.values()}) == 2, actual)
        result['before'] = yield from self.seed('face', manual)
        host.save(self.root / 'progress.json', self.result)
        for index, action in enumerate((host.VIEW, 'SetA', 'SetB', 'SetA', 'SetB')):
            self.step = f'union-{index}-{action}'
            row = dict(action=action, checks={})
            result['steps'].append(row)
            row['state'] = state = yield from self.invoke(self.primary, action)
            host.save(self.root / 'progress.json', self.result)
            if not index:
                require(state['panels'][self.primary]['on'] and not state['panels'][self.other]['on'],
                        'Expected manual isolation in primary panel only')
            for panel in (self.primary, self.other):
                self.step = f'union-{index}-checks-{panel}'
                menu = yield from self.show(panel, True)
                checks = row['checks'][panel] = {}
                for name in targets:
                    entry = host.item(menu, name)
                    checks[name] = dict(checkable=entry.isCheckable(), checked=entry.isChecked(),
                                        enabled=entry.isEnabled())
                self.log('checks', panel=panel, action=action, checks=checks)
                host.save(self.root / 'progress.json', self.result)
                yield from host.close_menus()
        result['status'] = 'observed'
        host.save(self.root / 'progress.json', self.result)

    def run(self):
        from maya import mel
        c = host.c
        self.result = dict(selection='unobserved', cases={}, marquee='not tested')
        require(not c.about(batch=True) and c.about(apiVersion=True) == 20260200, 'Expected Maya 2026.2 GUI')
        require(Path(c.internalVar(userAppDir=True)).resolve() == self.root / 'MAYA_APP_DIR', 'Wrong profile')
        require(not c.file(query=True, sceneName=True) and not c.file(query=True, modified=True),
                'Expected untouched startup scene')
        self.log('startup', api=c.about(apiVersion=True))
        host.wrap(int(host.omui.MQtUtil.mainWindow()), host.W.QMainWindow).showMaximized()
        yield from self.stable_layout(1)
        c.file(new=True, force=True, executeScriptNodes=False)
        self.step = 'fixtures'
        mel.eval('setNamedPanelLayout "Four View"')
        ready = yield from self.stable_layout(2)
        self.primary = next((p for p in ready if 'front' in c.modelPanel(p, query=True, camera=True)), ready[0])
        self.other = next(p for p in ready if p != self.primary)
        c.modelPanel(self.primary, edit=True, camera='front')
        c.setAttr('frontShape.orthographicWidth', 17.0)
        c.modelEditor(self.primary, edit=True, displayAppearance='smoothShaded', wireframeOnShaded=True, grid=False)
        plane = c.polyPlane(name='Patch', width=10, height=6, subdivisionsX=5, subdivisionsY=3,
                            axis=(0, 0, 1), constructionHistory=False)[0]
        control = c.polyCube(name='Control', constructionHistory=False)[0]
        require(plane == 'Patch' and control == 'Control', 'Unexpected fixture names')
        c.move(6.25, 0, 0, control)
        c.select(clear=True)
        c.setFocus(self.primary)
        yield 500
        face = '|Patch.f[7]'
        adjacent = scope([face])
        require(len(adjacent['point']) == len(adjacent['edge']) == 4 and not bookmarks(), 'Bad plane fixture')
        seeds = {kind: paths[0] for kind, paths in adjacent.items()}
        commands = {name: command_info(name) for name in ('SelectAll', 'InvertSelection', 'select-all')}
        self.result.update(primary=self.primary, other=self.other, seeds=seeds, commands=commands)
        self.log('commands', **commands)
        require(commands['SelectAll']['available'], 'Maya SelectAll unavailable')
        requested = set(filter(None, os.environ.get('AXISMELD_PANEL_KINDS', '').split(',')))
        for kind, member in seeds.items():
            if requested and kind not in requested:
                continue
            cases = self.result['cases'][kind] = {}
            for name, info in commands.items():
                row = cases[name] = {}
                if info['available']:
                    yield from self.trial(name, kind, member, row)
                else:
                    row['status'] = 'unavailable'
                host.save(self.root / 'progress.json', self.result)
        require(self.result['cases'] and not c.file(query=True, sceneName=True), 'Unexpected observation state')
        for cases in self.result['cases'].values():
            require(all(cases['SelectAll'][k]['status'] == 'completed' for k in ('isolated', 'control')),
                    'SelectAll did not complete. Inspect progress.json')
        self.result['selection'] = 'observed'

        host.save(self.root / 'progress.json', self.result)
        yield from self.face_union()
