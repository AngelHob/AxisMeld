# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate the CPU probe inputs. Run with the output folder as sole argument."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import hotbox_runtime as runtime, control_hotbox, marking_profile

VIEW = ROOT / 'source/blender/editors/space_view3d'
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)


def section(source, start, end):
    i = source.index(start)
    return source[i:source.index(end, i)]


# Compile the production value builders, replacing only host types, translation
# flags and utility macros. No Blender context or tool-state reader is available.
mesh = (VIEW / 'view3d_axismeld_mesh_menus.cc').read_text('utf8')
hot = (VIEW / 'view3d_axismeld_hotbox.cc').read_text('utf8')
(OUT / 'builders.inc').write_text(''.join((
    'namespace mesh_menu {\n',
    section(mesh, 'constexpr char bevel[]', 'const char *operator_id'),
    section(mesh, 'bool enabled(', '}  // namespace'),
    section(mesh, 'void build(', 'bool apply('),
    '}\n',
    section(hot, 'struct RingMenuState {', 'struct ConnectCompletion'),
    section(hot, 'template<typename T, std::size_t N> static constexpr Span<T> hotbox_choices', '#include'),
    section(hot, 'static constexpr char loopcut_root[]', 'static bool is_ring_menu'),
    section(hot, 'static std::string_view ring_menu_root', 'static const char *ring_macro_id'),
    section(hot, 'static bool ring_choice_enabled', 'static bool ring_menu_apply'),
)), 'utf8')


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


def literal(text):
    return json.dumps(text, ensure_ascii=False)


def node_cpp(n):
    fields = ','.join(literal(n.get(k, '')) for k in ('id', 'label', 'command', 'reason', 'value'))
    flags = ','.join(literal(n.get(k, '')) for k in ('direction', 'presentation', 'indicator'))
    children = ','.join(node_cpp(c) for c in n['children'])
    return ('{' + fields + ',MenuKind::' + n['kind'].title() + ',' + literal(n['enabled'])
            + ',{' + children + '},' + flags + ',' + literal(n.get('checked', False)) + '}')


settings = deepcopy(runtime.DEFAULT_SETTINGS)
settings['center_buttons']['LEFTMOUSE'] = marking_profile.CUSTOM[0]
menus = settings['marking_menus']
for key, child, slot in zip(marking_profile.CUSTOM, marking_profile.CUSTOM[1:], 'ENS'):
    menus[key]['actions'][slot] = child
for page in menus.values():
    page['rows'] = [{'action': 'zone.action.select_all'}, None, {'action': 'zone.action.deselect_all'}]
    page['labels'] = {'W': 'A deliberately wide name'}
snapshot = runtime.make_snapshot(generation=12, settings=settings)
roots = json.loads(runtime.serialize_snapshot(snapshot))['menus']
nested = {c['id'] for n in walk(roots) if n.get('presentation') == 'radial' for c in n['children']}
pages = [n for n in walk(roots) if n.get('presentation') == 'radial' and n['id'] not in nested]
out = []
for page in pages:
    # For offline roots the unavailable host disables user actions. Keep those
    # flags intact, but permit traversal of otherwise unreachable branch pages.
    for n in walk([page]):
        if n['kind'] == 'menu':
            n['enabled'] = True
    companion = next((c for c in roots if c['id'] == page['id'] + '_menu'), None)
    out.append('probe("snapshot", {' + node_cpp(page) + (',' + node_cpp(companion) if companion else '') + '});')

for zh in (False, True):
    ctx = NS(active_object=NS(data=NS(splines=[NS(points=[1, 2])])),
             space_data=NS(overlay=NS(show_overlays=True)), mode='OBJECT', selected_objects=[])
    with patch.dict(sys.modules, {'bl_ui.space_axismeld_layout': NS(_t=lambda _, en, cn: cn if zh else en)}), \
            patch.object(control_hotbox, '_available', return_value=(True, '')):
        for shape in ('CAD_CURVE', 'CAD_SURFACE', 'CAD_CAGE', 'CURVE', 'BEZIER', 'LATTICE', 'SURFACE'):
            internal = {'id': 'internal', 'children': []}
            control_hotbox.attach(ctx, [internal], shape)
            out.append('probe("' + shape + ('-zh' if zh else '-en') + '", {'
                       + ','.join(map(node_cpp, internal['children'])) + '});')
(OUT / 'snapshot.inc').write_text('\n'.join(out), 'utf8')
print('Serialized radial roots', len(pages), 'CAD/control variants', len(out) - len(pages))
