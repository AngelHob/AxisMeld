# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Standalone CPython. Check both Boolean choices and all unaffected declarations."""

from itertools import product
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import patch


def run():
    assert __debug__ and 'bpy' not in sys.modules
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
    props = NS(BoolProperty=lambda **kw: None, EnumProperty=lambda **kw: None)
    with patch.dict(sys.modules, {'bpy': NS(types=NS(Operator=object)), 'bpy.props': props, 'bmesh': NS(),
                                  'axismeld.custom_axis': NS(text=lambda _ctx, en, _zh: en)}):
        from axismeld import face_output_options as output, modeling_adapter as adapter
        from axismeld.context_modeling_hotbox import MODEL_MENU_COMMANDS
        from axismeld.workspace_menu_catalog import build_workspace_menubar

        edit, obj = NS(mode='EDIT_MESH'), NS(mode='OBJECT')
        commands = ('mesh.duplicate_faces', 'mesh.extract_faces')
        assert {adapter.resolve(edit, cmd).operator for cmd in commands} == {'mesh.duplicate', 'mesh.separate'}
        protected = ('mesh.duplicate_components', 'mesh.duplicate_whole', 'edit.duplicate', 'edit.duplicate_special',
                     'mesh.duplicate_faces.options', 'mesh.extract_faces.options')
        before = [(ctx, cmd, adapter.resolve(ctx, cmd)) for cmd in protected for ctx in (edit, obj)]
        assert adapter.resolve(edit, 'mesh.duplicate_components').finish_edit
        assert adapter.resolve(edit, 'edit.duplicate').operator == 'object.axismeld_duplicate_from_edit'
        assert adapter.resolve(obj, 'edit.duplicate').operator == 'object.duplicate'
        for dup, ext in product((None, False, True), repeat=2):
            for cmd, action, value in zip(commands, ('DUPLICATE', 'EXTRACT'), (dup, ext)):
                output._remember(action, value)
                call = adapter.resolve(edit, cmd)
                assert adapter.resolve(obj, cmd) is None
                if value is None:
                    assert call == adapter.SPECS[cmd].calls[0]
                else:
                    assert call.operator == 'mesh.axismeld_face_output' and call.undo and not call.invoke
                    assert dict(call.kwargs) == {'action': action}
                    assert output._session[action][1] is value
            assert all(adapter.resolve(ctx, cmd) == original for ctx, cmd, original in before)
        tree = build_workspace_menubar()
        pending = [n for n in tree['menus'] if n['id'] in tree['sets']['MODELING']]
        found = set()
        while pending:
            node = pending.pop()
            pending.extend(node.get('children', ()))
            if node.get('command') in commands:
                cmd = node['command']
                stem = 'duplicate' if cmd == commands[0] else 'extract'
                assert node['id'] == 'maya.modeling.edit_mesh.' + stem
                assert node['options']['command'] == cmd + '.options'
                assert MODEL_MENU_COMMANDS['context.modeling_face_menu.' + stem] == cmd
                found.add(cmd)
        assert found == set(commands)
    print('AXISMELD_018_FACE_ROUTES_PASS')


if __name__ == '__main__':
    run()
