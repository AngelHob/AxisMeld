# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real Ctrl+D in isolated Maya model panels, only on a fresh private desktop."""
import argparse
import os
from pathlib import Path
import sys
from unittest.mock import patch


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--maya', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--trial', choices=('all', 'default', 'off', 'other'), default='all')
    parser.add_argument('--timeout', type=int, default=240)
    args = parser.parse_args()
    fixtures = args.fixtures.resolve(strict=True)
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(fixtures))
    import axismeld_maya_isolate_panel as host
    import axismeld_monitor_runner as runner
    private = runner.run_private

    def dispatch(argv, env, log, timeout):
        # Retain the stock launcher's profile, desktop, timeout and exit checks.
        host.require(argv[-2] == '-command' and env['AXISMELD_PANEL_CASE'] == 'duplicate', 'Launcher changed')
        env.update(AXISMELD_DUPE_DIR=str(here), AXISMELD_DUPE_TRIAL=args.trial)
        argv[-1] = """python("import os,sys;sys.path.insert(0,os.environ['AXISMELD_DUPE_DIR']);import axismeld_maya_duplicate_isolate as p;p.start()")"""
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
    from axismeld_maya_components_panel import ComponentPanel, snapshot
    from axismeld_maya_isolate_panel import require
    from maya import cmds as c, mel
    import maya.api.OpenMaya as om

    class Probe(ComponentPanel):
        def options(self, panel):
            menu = yield from self.show(panel)
            values = {text: bool(host.item(menu, text).isChecked()) for text in (host.NEW, host.SELECTED)}
            yield from host.close_menus()
            return values

        def observe_state(self, name):
            state = duplicate.DuplicatePanel.state(self)
            state['transforms'] = sorted(c.ls(type='transform', long=True) or [])
            state['undoEnabled'] = c.undoInfo(query=True, state=True)
            state['panels'] = {p: snapshot(p) for p in self.pair}
            state['positions'] = {path: c.xform(path, query=True, worldSpace=True, translation=True)
                                  for path in {s.rpartition('|')[0] for s in state['shapes']}}
            self.log('evidence', phase=name, **state)
            return state

        def focus(self, panel):
            c.setFocus(panel)
            view = host.omui.M3dView()
            host.omui.M3dView.getM3dViewFromModelPanel(panel, view)
            widget = host.wrap(int(view.widget()), host.W.QWidget)
            require(widget.isVisible(), 'Hidden panel')
            widget.setFocus()
            yield 450
            require(c.getPanel(withFocus=True) == panel, 'Wrong panel focus')
            return widget

        def shot(self, panel, name):
            # ComponentPanel.capture expects self.primary. Leave the actual pair fixed.
            old = self.primary
            self.primary = panel
            try:
                yield from self.capture(name)
            finally:
                self.primary = old
            path = self.root / (name + '.png')
            require(path.is_file() and path.stat().st_size > 0, 'Missing capture ' + name)
            return path.name

        def select_face(self):
            c.selectMode(object=True)
            c.select('|Patch', replace=True)
            c.selectMode(component=True)
            c.selectType(allComponents=False)
            c.selectType(polymeshFace=True)
            c.hilite('|Patch', replace=True)
            c.select('|Patch.f[1]', replace=True)
            yield 350

        def trial(self, label, panel, x):
            self.step = label
            row = self.result['cases'][label] = dict(panel=panel, options={}, commands=[])
            isolated = label != 'control'
            for p in self.pair if isolated else ():
                row['options'][p] = yield from self.options(p)
                require(not row['options'][p][host.SELECTED], 'Auto Load Selected Objects changed')
            if label in ('off', 'other'):
                require(not row['options'][self.primary][host.NEW] and row['options'][self.other][host.NEW],
                        'Expected independent panel options')
            if label == 'both-off':
                require(not any(opts[host.NEW] for opts in row['options'].values()), 'Options not off')
            yield from self.select_face()
            widget = yield from self.focus(panel)
            before = row['before'] = self.observe_state('before')
            require(before['selection'] == ['|Patch.f[1]'] and before['components'] and
                    before['masks']['polymeshFace'], 'Expected original face selection')
            if isolated:
                require(all(s['on'] and '|Patch.f[1]' in s['members'] for s in before['panels'].values()),
                        'Lost original face isolation')
            else:
                require(not any(s['on'] for s in before['panels'].values()), 'Control still isolated')

            def seen(command, *_):
                if 'duplicate' in command.lower():
                    row['commands'].append(command.strip()[:180])

            def output(message, kind, *_):
                if kind in (om.MCommandMessage.kWarning, om.MCommandMessage.kError, om.MCommandMessage.kResult):
                    row.setdefault('feedback', []).append(str(message).strip()[:180])

            callback = om.MCommandMessage.addCommandCallback(seen)
            monitor = om.MCommandMessage.addCommandOutputCallback(output)
            try:
                row['trigger'] = 'Ctrl+D'
                self.log('key', target=panel, trigger=row['trigger'])
                host.Test.keyClick(widget, host.Qt.Key.Key_D, host.Qt.KeyboardModifier.ControlModifier)
                yield 950
            finally:
                om.MMessage.removeCallback(monitor)
                om.MMessage.removeCallback(callback)
            after = row['after'] = self.observe_state('after')
            host.save(self.root / 'progress.json', self.result)
            old = {item['uuid'] for item in before['shapes'].values()}
            new = [path for path, item in after['shapes'].items() if item['uuid'] not in old]
            if (isolated and not new and before['undoEnabled'] and before == after and
                    'No object(s) to duplicate' in row.get('feedback', [])):
                row['observation'] = 'no-change'
                row['inPlace'] = yield from self.shot(panel, label + '-unchanged')
                host.save(self.root / 'progress.json', self.result)
                return
            created = any(line.startswith(('duplicate "-rr"', 'eval "duplicate -rr"')) for line in row['commands'])
            require(created and len(new) == 1 and after['selection'] == before['selection'] and
                    after['nextUndo'] in (('Duplicate', 'isolateSelectAutoAddCallback') if isolated else ('Duplicate',)),
                    'No verified Ctrl+D. No fallback used.')
            shape = new[0]
            obj = row['copy'] = shape.rpartition('|')[0]
            require(obj not in before['positions'] and after['shapes'][shape]['faces'] == 3,
                    'Not an independent whole copy')
            row['inPlace'] = yield from self.shot(panel, label + '-in-place')
            y = 3 if label in ('both-off', 'control') else 0
            c.xform(obj, worldSpace=True, translation=(x, y, 0))
            yield 650
            row['moved'] = self.observe_state('moved')
            require(abs(row['moved']['positions'][obj][0] - x) < 1e-4, 'Copy did not move')
            row['views'] = []
            other = next(p for p in self.pair if p != panel)
            for i, p in enumerate((panel, other, panel)):
                phase = f'{label}-{i}-{p}'
                image = yield from self.shot(p, phase)
                row['views'].append(dict(panel=p, image=image, state=self.observe_state(phase)))
            host.save(self.root / 'progress.json', self.result)

        def run(self):
            require(not c.about(batch=True) and c.about(apiVersion=True) == 20260200, 'Expected Maya 2026.2 GUI')
            require(Path(c.internalVar(userAppDir=True)).resolve() == self.root / 'MAYA_APP_DIR', 'Wrong profile')
            require(not c.file(query=True, sceneName=True) and not c.file(query=True, modified=True),
                    'Expected untouched startup scene')
            self.result = dict(duplicate='unobserved', cases={}, defaults={}, api=c.about(apiVersion=True))
            host.wrap(int(host.omui.MQtUtil.mainWindow()), host.W.QMainWindow).showMaximized()
            yield from self.stable_layout(1)
            c.file(new=True, force=True, executeScriptNodes=False)
            yield from self.stable_layout(1)
            mel.eval('setNamedPanelLayout "Four View"')
            ready = yield from self.stable_layout(2)
            self.primary = next((p for p in ready if 'front' in c.modelPanel(p, query=True, camera=True)), ready[0])
            self.other = next(p for p in ready if p != self.primary)
            self.pair = self.primary, self.other
            self.result.update(primary=self.primary, other=self.other)
            c.polyPlane(name='Patch', width=3, height=2, subdivisionsX=3, subdivisionsY=1,
                        axis=(0, 0, 1), constructionHistory=False)
            c.xform('|Patch', worldSpace=True, translation=(-2, 0, 0))
            for p in self.pair:
                c.modelPanel(p, edit=True, camera='front')
                c.modelEditor(p, edit=True, displayAppearance='smoothShaded', wireframeOnShaded=True, grid=False)
            c.setAttr('frontShape.orthographicWidth', 18.0)
            yield from self.stable_layout(2)
            for p in self.pair:
                self.step = 'isolate-' + p
                yield from self.select_face()
                yield from self.invoke(p, host.VIEW)
                self.result['defaults'][p] = yield from self.options(p)
                require(snapshot(p)['members'] == ['|Patch.f[1]'], 'Expected a single face in ' + p)
                yield from self.shot(p, 'baseline-' + p)
            host.save(self.root / 'progress.json', self.result)
            trial = os.environ['AXISMELD_DUPE_TRIAL']
            if trial in ('default', 'all'):
                yield from self.trial('default', self.primary, 2)
                if self.result['cases']['default'].get('observation') == 'no-change':
                    yield from self.trial('same-options', self.primary, 2)
            if trial != 'default':
                yield from self.toggle(host.NEW, False)
                if trial in ('off', 'all'):
                    yield from self.trial('off', self.primary, -6)
                if trial in ('other', 'all'):
                    yield from self.trial('other', self.other, 6)
            if trial == 'all':
                self.primary, self.other = self.other, self.primary
                yield from self.toggle(host.NEW, False)
                self.primary, self.other = self.other, self.primary
                yield from self.trial('both-off', self.primary, -2)
            self.step = 'control'
            for p in self.pair:
                yield from self.invoke(p, host.VIEW)
                require(not snapshot(p)['on'], 'Failed to exit isolation')
            yield from self.trial('control', self.primary, 2)
            self.result['duplicate'] = 'observed'

    # start() constructs the chosen probe synchronously, then schedules its generator.
    with patch.object(duplicate, 'DuplicatePanel', Probe):
        host.start()


if __name__ == '__main__':
    launch()
