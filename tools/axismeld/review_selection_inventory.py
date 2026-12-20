# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review two check_interface_inventory.py exports offline against the Selection baseline.

This verifies registry destinations, not visibility, eligibility or successful execution.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path


SELECTION = 'c058c5840b92ad9a5b09a70836c9a78c455bde28e95655ab0c1c2e1cd10ed971'
TABLES = ('commands', 'menu_actions', 'panels', 'tools', 'shelf', 'hotbox_commands',
          'menu_ids', 'menu_entries', 'shortcuts')
TANGENTS = 'maya.modeling.curves.bezier_curves.tangent_options.'
STEREO = 'maya.menubar.rendering.stereo.'
EDITORS = 'maya.common.windows.general_editors.'


def migrations():
    # Only these exact IDs. Keep a distinction between a menu heading and a bound action.
    for key in ('menubar.flow', 'maya.menubar.flow.flow_wedging',
                'maya.menubar.flow.flow_wedging.create_new_job',
                'maya.menubar.flow.flow_wedging.open_job_monitor', 'maya.menubar.flow.open_web_monitor',
                'maya.modeling.generate.cloud_services', 'maya.modeling.generate.character_generator',
                'maya.modeling.generate.recap'):
        yield key, '云服务及空分组退役', []
    yield 'maya.menubar.help.services_and_support.autodesk_account', '收起 Autodesk 账户入口', []

    # maya_menu_catalog.visible_children collapses the duplicated plug-in capture.
    for plain, suffix, children in (
            ('break_links', '9e77557b21', {}), ('cameras', '1a42d5c08a', {}),
            ('links', 'c36787da9e', {}), ('make_links', 'a2e3b286d6', {}),
            ('create', 'fc2dd94212', {'multi_stereo_rig': 'create.multi_stereo_rig',
                                      'stereo_camera': 'create.stereo_camera'}),
            ('editors', '191d05fa7a', {'custom_multi_rig': 'window.stereo_group_editor',
                                       'custom_stereo_rig': 'window.stereo_editor'})):
        old = f'{STEREO}{plain}_{suffix}_2'
        yield old, '立体相机重复分组或占位行合并', [STEREO + plain]
        for child, action in children.items():
            yield old + '.' + child, '立体相机重复子项合并', [f'{STEREO}{plain}.{child}={action}']

    for prefix, old, new in (
            ('maya.common.display.transform_display.', 'scale_pivots', 'rotate_pivots=display.transform_center'),
            ('maya.common.select.all_by_type.', 'dynamic_constraints', 'rigid_constraints=selection.rigid_constraints'),
            ('maya.common.select.all_by_type.', 'nparticles', 'particles=selection.particle_emitters')):
        yield prefix + old, '相同 Blender 操作合并', [prefix + new]

    yield TANGENTS + 'even_anchor_tangents', '区分持续锁定与一次等长', [
        'menubar.command.curve.lock_anchor_tangents=curve.lock_anchor_tangents',
        'menubar.command.curve.even_anchor_tangents=curve.even_anchor_tangents']
    yield TANGENTS + 'uneven_anchor_tangents', '区分解除等长和自由手柄', [
        'menubar.command.curve.unlock_anchor_tangents=curve.unlock_anchor_tangents',
        TANGENTS + 'break_anchor_tangents=curve.handle_free']
    yield 'menubar.command.curve.handle_aligned', '对齐手柄移入平滑切线', [
        TANGENTS + 'smooth_anchor_tangents=curve.handle_aligned']
    for suffix, target in (
            ('2f1e11a4bf7dc1de', 'maya.common.file.create_reference=file.link'),
            ('a8a62a2e289dd9e0', 'maya.common.windows.home=help.splash'),
            ('e34af14477e307ac', 'maya.common.file.optimize_scene_size=file.cleanup')):
        yield 'menubar.native.' + suffix, '原生操作移入标准菜单', [target]
    yield 'menubar.section.f038ed2896a0483b', 'Scripting 目录并入常规编辑器', [
        EDITORS + 'script_editor=editor.text', EDITORS + 'command_shell=editor.console']


# Old actions come from the pinned export. Name the new action and the exact
# fallback menu for the former action (default: its standalone Blender entry).
REBIND = {
    'maya.common.create.polygon_primitives.platonic_solid': ('mesh.create_platonic', ''),
    'maya.common.display.frame_selection_with_children_in_all_views': (
        'display.frame_children_all', 'maya.common.display.frame_selection_in_all_views'),
    'maya.common.display.hide.hide_unselected_cvs': ('display.hide_unselected_surface_cvs', ''),
    'maya.common.modify.convert.smooth_mesh_preview_to_polygons': (
        'object.smooth_preview_mesh', 'maya.common.modify.convert.nurbs_to_polygons'),
    TANGENTS + 'smooth_anchor_tangents': ('curve.handle_aligned', 'maya.modeling.curves.bezier_curves.anchor_presets.bezier'),
    **{'maya.modeling.deform.prune_membership.' + name: ('deform.prune_' + name, '')
       for name in ('cluster', 'lattice', 'wire')},
    'maya.modeling.edit_mesh.split_mesh_with_projected_curve': ('mesh.split_projected_copy', ''),
    'maya.modeling.edit_mesh.wedge': ('mesh.wedge_face', ''),
    'maya.modeling.mesh.retopologize': ('mesh.retopologize_copy', ''),
    'maya.modeling.mesh.smooth_proxy.crease_tool': ('tool.mesh_crease', ''),
    'maya.modeling.mesh.unsmooth': ('mesh.object_unsmooth', ''),
    'maya.modeling.mesh_display.color_set_editor': ('color.attribute_editor', ''),
    'maya.modeling.mesh_tools.append_to_polygon': ('tool.mesh_append', 'maya.modeling.mesh_tools.quad_draw'),
    'maya.modeling.mesh_tools.crease_tool': ('tool.mesh_crease', ''),
    'maya.modeling.mesh_tools.hide_modeling_toolkit': ('display.modeling_toolkit', ''),
}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if not key or not value or key in result:
            raise ValueError(f'Empty or duplicate key/value: {key!r}')
        result[key] = value
    return result


def load(path):
    raw = path.read_bytes()
    data = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(data, dict) or set(data) != set(TABLES):
        raise ValueError(f'Unexpected inventory schema: {path}')
    for name, values in data.items():
        if (not isinstance(values, list) or not all(isinstance(v, str) and v for v in values)
                or len(values) != len(set(values))):
            raise ValueError(f'Invalid or duplicate entries: {path} / {name}')
        values.sort()
    bindings = unique(row.split('=', 1) for row in data['menu_entries'])
    if not bindings.keys() <= set(data['menu_ids']):
        raise ValueError(f'Binding without a menu ID: {path}')
    normalized = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    return data, bindings, dict(path=str(path.resolve()), sha256=sha256(raw).hexdigest(),
                                normalizedSha256=sha256(normalized).hexdigest())


def review(previous, candidate):
    old, before, baseline = load(previous)
    if baseline['normalizedSha256'] != SELECTION:
        raise ValueError('Not the reviewed Selection inventory')
    new, after, current = load(candidate)
    errors, counts, moved, changed = [], {}, [], []
    for name in TABLES:
        missing = sorted(set(old[name]) - set(new[name]))
        counts[name] = dict(previous=len(old[name]), current=len(new[name]), missing=missing)
        if name not in {'menu_ids', 'menu_entries'}:
            errors.extend(f'{name}: {key}' for key in missing)

    rules = {key: (reason, targets) for key, reason, targets in migrations()}
    for key in counts['menu_ids']['missing']:
        if key not in rules:
            errors.append('Unknown missing menu: ' + key)
            continue
        reason, targets = rules[key]
        moved.append(dict(previous=key, action=before.get(key), reason=reason, destinations=targets))
        for target in targets:
            if target not in new['menu_entries' if '=' in target else 'menu_ids']:
                errors.append(f'{key}: missing destination {target}')

    for row in counts['menu_entries']['missing']:
        key, action = row.split('=', 1)
        if key in REBIND:
            expected, fallback = REBIND[key]
            retained = (fallback or 'menubar.command.' + action) + '=' + action
            changed.append(dict(menu=key, previous=action, current=after.get(key), preservedAt=retained))
            if after.get(key) != expected or retained not in new['menu_entries']:
                errors.append(f'{key}: require {expected} and {retained}')
        elif key not in rules or key in new['menu_ids']:
            errors.append('Unknown binding change: ' + row)
    unreachable = sorted(set(before.values()) - set(after.values()))
    errors.extend('Unreachable old action: ' + action for action in unreachable)
    return dict(status='FAIL' if errors else 'PASS', previous=baseline, candidate=current,
                tables=counts, migrations=moved, rebindings=changed, unreachable=unreachable, errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('previous', 'candidate', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = review(args.previous, args.candidate)
        with args.output.open('x', encoding='utf-8', newline='\n') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(result['status'], *result['errors'], sep='\n')
    return int(bool(result['errors']))


if __name__ == '__main__':
    raise SystemExit(main())
