# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe one three-point Multi-Cut preview across two factory Maya workspaces."""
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
    parser.add_argument('--timeout', type=int, default=240)
    args = parser.parse_args()
    fixtures = args.fixtures.resolve(strict=True)
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(fixtures))
    import axismeld_maya_knife_duplicate as knife
    import axismeld_monitor_runner as runner
    private = runner.run_private

    def dispatch(argv, env, log, timeout):
        if (argv[-2] != '-command' or 'axismeld_maya_knife_duplicate' not in argv[-1]
                or env['AXISMELD_PANEL_CASE'] != 'duplicate' or env['AXISMELD_KNIFE_MODE'] != 'direct'):
            raise RuntimeError('Unexpected private launcher')
        env['AXISMELD_LAYOUT_DIR'] = str(here)
        argv[-1] = """python("import os,sys;sys.path.insert(0,os.environ['AXISMELD_LAYOUT_DIR']);import axismeld_maya_knife_workspace as p;p.start()")"""
        return private(argv, env, log, timeout=timeout)

    argv = [sys.argv[0], '--maya', str(args.maya), '--fixtures', str(fixtures), '--output',
            str(args.output.resolve()), '--timeout', str(args.timeout), '--cut-face']
    with patch.object(sys, 'argv', argv), patch.object(runner, 'run_private', dispatch):
        knife.launch()


def start():
    sys.path.insert(0, os.environ['AXISMELD_PANEL_FIXTURES'])
    import axismeld_maya_isolate_panel as host
    host.guard()
    from axismeld_maya_isolate_panel import require
    import axismeld_maya_duplicate_panel as duplicate
    import axismeld_maya_knife_duplicate as knife
    import axismeld_maya_knife_check as check
    from maya import cmds as c
    import maya.api.OpenMaya as om

    schedule = host.start

    class PreviewReady(Exception):
        pass

    def current():
        return c.workspaceLayoutManager(query=True, current=True)

    def safe():
        require(not host.W.QApplication.activeModalWidget() and not host.W.QApplication.activePopupWidget()
                and not c.file(query=True, sceneName=True), 'Unexpected UI or scene')

    # The base driver installs its Probe subclass just before host.start instantiates it.
    def install():
        class Layout(duplicate.DuplicatePanel):
            def key(self, label, letter, ctrl=False):
                require((label, letter, ctrl) == ('ctrl-D', 'D', True), 'Unexpected base action')
                raise PreviewReady

            def classify(self, label, row):
                row['workspace'] = current()
                self.flush()
                meshes = check.visible(row)
                require(len(meshes) == 1, 'Expected one visible mesh')
                (pair, shape), = meshes.items()
                require(pair == self.identity, 'Visible transform or shape changed')
                cut = shape['vertices'] != 7
                check.check_mesh(shape, cut, label)
                row['geometry'] = 'bend' if cut else 'original'
                self.flush()

            def switch(self, label, target):
                self.step = label
                safe()
                require(current() != target, 'Layout already active')
                self.widget = None
                self.log('switch', old=current(), target=target)
                c.workspaceLayoutManager(setCurrent=target)
                yield 450
                ready = yield from self.stable_layout(1)
                safe()
                row = self.state()
                row['visiblePanels'] = ready
                for path, shape in row['shapes'].items():
                    mesh = om.MFnMesh(om.MSelectionList().add(path).getDagPath(0))
                    shape.update(points=[[p.x, p.y, p.z] for p in mesh.getPoints(om.MSpace.kWorld)],
                                 loops=[list(mesh.getPolygonVertices(i)) for i in range(mesh.numPolygons)],
                                 lines=[list(mesh.getEdgeVertices(i)) for i in range(mesh.numEdges)])
                self.result['states'][label] = row
                self.classify(label, row)
                require(row['workspace'] == target, 'Native workspace did not change')
                return ready

            def run(self):
                try:
                    yield from super().run()
                except PreviewReady:
                    pass
                else:
                    raise RuntimeError('Preview handoff missing')
                self.step = 'validate-preview'
                data = self.result
                data.update(workspace='pending', sentDuplicate=False, scenario='workspace',
                            baseScript=data['script'], script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
                self.flush()
                check.check_hover(data)
                commands = {e['phase']: e['commands'] for e in data['events']}
                require(not any('key' in e or e.get('truncated') for e in data['events'])
                        and all([cmd for cmd in commands[p] if cmd.startswith('dR_multiCut')] ==
                                ['dR_multiCutPointCmd;'] for p in check.POINTS), 'Not a clean three-point preview')
                states = data['states']
                self.identity, = check.visible(states['initial'])
                self.classify('preview', states['preview'])
                require(states['preview']['geometry'] == 'original' and current() == 'General',
                        'Expected uncommitted General preview')
                yield from self.switch('away', 'Modeling - Standard')
                ready = yield from self.switch('returned', 'General')
                self.step = 'restore-viewport'
                if self.primary not in ready:
                    require(len(ready) == 1, 'Ambiguous viewport after return')
                    self.primary = ready[0]
                self.widget = self.viewport()
                c.setFocus(self.primary)
                self.widget.setFocus()
                yield 400
                safe()
                focused = yield from self.record('focused')
                self.classify('focused', focused)
                safe()
                require(current() == 'General' and self.widget.hasFocus(), 'Not focused on restored viewport')
                after = yield from super().key('after-Q', 'Q')
                self.classify('after-Q', after)
                require(current() == 'General', 'Unexpected layout after Q')
                data.update(workspace='observed', duplicate='observed')
                self.flush()

        with patch.object(duplicate, 'DuplicatePanel', Layout):
            schedule()

    with patch.object(host, 'start', install):
        knife.start()


if __name__ == '__main__':
    launch()
