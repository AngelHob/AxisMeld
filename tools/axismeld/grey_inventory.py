# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only inventory of menu placements. Never calls bpy or an operator."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace


# Human-reviewed starting points only. A different target or scope is not a binding.
LEADS = {
    'maya.common.windows.relationship_editors.display_layers': (
        'menubar_actions.py:window.display_layers', '当前视层集合成员编辑，先核对与关系编辑器的区别'),
    'maya.common.windows.relationship_editors.partitions': (
        'modeling_common.py:selection.object_partition', '仅本地物体快速集互斥分区'),
    'maya.common.windows.workspaces.delete_current_workspace': (
        'space_axismeld_workspaces.py:config.remove', '只可删除已保存的自定义布局记录，不能删当前内建页'),
    'maya.pane.show.viewport.construction_planes': (
        'modeling_common.py:display.hide_construction_planes', '现有隐藏作用于视层，不能直接替代独立视区筛选'),
    'maya.pane.show.viewport.hud': (
        'space_view3d.py:overlay.show_text', '只覆盖原生部分文字，需核对其他 HUD'),
}


def index(nodes):
    for n in nodes:
        yield n
        yield from index(n.get('children', ()))
        if n.get('options'):
            yield n['options']


def discover(root):
    sys.path.insert(0, str(root / 'scripts/modules'))
    from axismeld import (hotbox_runtime, hotbox_sets, hotbox_workflow, hotbox_zones,
                          maya_menu_reference, menubar_actions, menubar_native,
                          menubar_runtime, tutorial_rows, viewport_actions, workspace_menu_catalog)
    from axismeld.modeling_registry import SPECS
    from axismeld.maya_menu_catalog import HELD_MENU_ROWS
    from axismeld.workflows import rendering
    from axismeld.workflows.workspaces import (MENU_LINK_PRESETS, PRESETS, WORKSPACE_COMMANDS,
                                               WORKSPACE_MENU, WORKSPACE_ROWS, _file_rows, window_items)

    workspace = workspace_menu_catalog.build_workspace_menubar()
    visible = set().union(*workspace['sets'].values())
    roots = [n for n in workspace['menus'] if n['id'] in visible]
    refs = {n['id']: n for n in index(maya_menu_reference.REFERENCE_MENUS)}
    work = {v: k for k, v in WORKSPACE_COMMANDS.items()}
    workspace_options = {row + '.options' for row, (action, target) in WORKSPACE_ROWS.items()
                         if action == 'PRESET' and target in MENU_LINK_PRESETS}
    rows = []
    # _backend() itself imports bpy for M3 and the core adapter. Use its pure rosters.
    mr = menubar_runtime
    top_commands = {*SPECS, *mr.CORE_COMMANDS, *mr.TRANSFORM_OPTIONS, *mr.edit_keys.ROWS,
                    *mr.edit_by_type.COMMANDS, *mr.file_workflows.COMMANDS,
                    hotbox_sets.CREATE, hotbox_sets.EDITOR, mr.window_preview.PLAY,
                    mr.window_preview.OPTIONS, *mr.window_preferences.COMMANDS,
                    *mr.viewport_hud.COMMANDS, *viewport_actions.COMMANDS}
    quick = 'maya.common.select.quick_select_sets'
    recent = 'maya.common.edit.recent_commands_list'
    help_root = 'maya.menubar.help.'
    help_omit = {help_root + key for key in ('maya_help', 'quick_tour', 'youtube_learning_channel',
                                             'advance', 'autodesk_app_store', 'about_maya',
                                             'services_and_support.autodesk_account')}
    replacements = {**work, recent: 'AXISMELD_MT_recent_commands', quick: 'sets.quick_select',
                    rendering.ENGINE_SELECTOR: 'engine_selector',
                    help_root + 'search': 'wm.search_operator', help_root + 'feedback': 'wm.axismeld_feedback'}
    replacements.update({rid: 'wm.axismeld_local_tutorial.' + topic for rid, topic in tutorial_rows.ROWS.items()})
    replacements.update({help_root + leaf: 'wm.url_open' for leaf in (
        'scripting_reference.mel_command_reference',
        'scripting_reference.python_command_reference', 'scripting_reference.node_and_attribute_reference',
        'services_and_support.release_notes_updates', 'services_and_support.support_center')})
    source = {n['id']: n for n in index(workspace['menus'])}
    for key in menubar_actions.LEGACY_EDITORS:
        alias = 'menubar.action.' + key
        source[alias] = dict(source[menubar_actions.WINDOW_EDITOR_ROWS[key]], id=alias)

    # Space's fixed list additions do not read RNA; OBJECT indicates one supported
    # Quick Select context. Do not simulate operator polls or host window lists.
    hot = hotbox_runtime._catalog_with_recent(include_empty_rmb=True)
    prior = {n['id']: n['kind'] for n in index(hot)}
    viewport_actions.insert_lists(None, hot)
    hotbox_sets.insert(SimpleNamespace(mode='OBJECT'), hot)
    hotbox_zones.attach(None, hot, {})
    extras, _, appearances = hotbox_workflow._blueprint()

    def visit(n, surface, group, path=(), option=False, parent=''):
        placement = n.get('id', '')
        ref = appearances.get(placement, n)
        rid = ref.get('id') or placement
        if surface == 'top' and (rid in help_omit or rid in {
                'menubar.command.edit.repeat_native', 'menubar.command.edit.adjust_last_operation'}):
            return
        original = refs.get(rid, {})
        label = n.get('label', '')
        path += (label,)
        kind = n['kind']
        children = n.get('children', ())
        if rid == menubar_actions.ANIMATION_MENU or (rid == menubar_actions.PANEL_MENU and surface == 'space'):
            children = menubar_actions.clip_rows(children, hotbox=surface != 'top',
                                                 panel=rid == menubar_actions.PANEL_MENU)
        if surface == 'top' and rid == help_root + 'feedback':
            # The feedback operator replaces the old four-entry Maya directory.
            children, kind = (), 'help_operator'
        if rid == WORKSPACE_MENU:
            if surface == 'top':
                children = window_items(children)
            elif surface == 'space':
                children = _file_rows(children)
                seen = {child['id'] for child in children}
                if WORKSPACE_MENU + '.factory_workspaces' in seen:
                    children.extend(dict(id=ident, kind='command', label=PRESETS[target][0], children=[])
                                    for ident, (action, target) in WORKSPACE_ROWS.items()
                                    if action == 'PRESET' and ident not in seen)
        if surface == 'top' and rid in rendering.ENGINE_MENUS:
            children = [entry if 'kind' in entry else dict(source[entry['id']], options=None)
                        for entry in rendering.ENGINE_MENUS[rid]]
        key = next((ref.get(k) for k in ('native_key', 'action_key', 'command', 'group_key',
                                         'host', 'skin_operation') if ref.get(k)), '')
        dispatch = n.get('command', '')
        evidence = ''
        if surface == 'top' and rid in replacements:
            evidence = 'bl_ui/space_axismeld_menubar.py:_draw_item/_menu_nodes'
            key = replacements[rid]
        if surface == 'top' and option and rid in workspace_options:
            evidence = 'bl_ui/space_axismeld_workspaces.py:draw_window_item -> menu_options.draw_option'
            key = 'workspace.axismeld_workspace_menu_link'
        if surface == 'top' and (rid == 'maya.common.display.polygons.texture_border_edges' or
                rid in {'maya.common.select.convert_selection.' + suffix for suffix in
                        ('to_uv_shell', 'to_uv_shell_border', 'to_uv_perimeter')}):
            evidence = 'uv_editor/viewport.py:handles/draw_item (conditional)'
            key = 'uv.viewport.' + rid.rsplit('.', 1)[-1]
        if dispatch in hotbox_runtime.TARGET_SELECTION and rid in hotbox_runtime.COMPONENT_MENU_COMMANDS:
            evidence = 'AXM_context_modeling.hh + hotbox_runtime.TARGET_SELECTION'
        if surface == 'gesture' and rid == 'context.empty.complete_tool':
            # The idle radial row has no pending tool. Placement owns its own completion ring.
            evidence = 'view3d_axismeld_hotbox.cc:completion_event (placement only)'
            key = 'placement.complete'
        if surface == 'space' and rid in work:
            evidence = 'bl_ui/space_axismeld_workspaces.py:populate_hotbox'
            key = work[rid]
        if surface == 'space' and rid in (recent, quick):
            evidence = 'hotbox_runtime._catalog_with_recent / hotbox_sets.insert'
            key = 'recent.items' if rid == recent else hotbox_sets.SELECT
        if surface == 'space' and prior.get(rid) == 'disabled' and kind == 'command':
            evidence = 'viewport_actions.insert_lists'
        if rid == rendering.ENGINE_SELECTOR:
            children = ()
        if kind == 'menu' and children and not evidence:
            pass
        elif kind != 'separator' or label:
            cell = 'option' if option else ('heading' if kind in {'menu', 'separator'} else 'action')
            status = ('dynamic' if evidence else 'heading' if cell == 'heading' else
                      'gap' if kind == 'disabled' else 'wired')
            if kind == 'command' and not evidence:
                if surface == 'top' and n.get('command') not in top_commands:
                    status = 'inspect-dispatch'
                elif surface in {'space', 'gesture'} and dispatch not in hotbox_runtime.SUPPORTED_COMMANDS:
                    status = 'inspect-dispatch'
            if surface == 'top' and kind == 'action' and key not in menubar_actions.ACTIONS:
                status = 'inspect-dispatch'
            rtc = ref.get('maya_command') or original.get('maya_command', '')
            item = dict(surface=surface, group=group, path=' > '.join(path), id=rid,
                        slot=placement, cell=cell, kind=kind, rtc=rtc, key=key, parent=parent,
                        status=status, evidence=evidence, reason=n.get('reason', ''))
            if rid in HELD_MENU_ROWS:
                item['held'] = True
            if key in SPECS:
                item['operators'] = [call.operator for call in SPECS[key].calls]
            elif key in menubar_native._OPERATORS:
                item['operators'] = [menubar_native._OPERATORS[key]]
            rows.append(item)
        for child in children:
            visit(child, surface, group, path, kind != 'menu' and child.get('id', '').endswith('.options'), key)
        if n.get('options'):
            visit(n['options'], surface, group, path, True, key)

    for n in roots:
        visit(n, 'top', n['id'])
    for n in hot:
        for child in n['children']:
            area = 'gesture' if n['id'] == 'internal' or child['id'].startswith(('tools.', 'context.')) else 'space'
            visit(child, area, child['id'])
    for key, menu in extras.items():
        visit(menu, 'workflow', key)

    # Keep substitutions where the old ID disappears auditable, not as unbound rows.
    for rid, key in (('maya.pane.view.camera_settings.safe_title', viewport_actions.SAFE_AREAS),
                     (viewport_actions.LISTS['view.bookmark_list'][0] + '.edit_bookmarks', 'view.bookmark_list')):
        if rid in prior and not any(r['surface'] == 'space' and r['id'] == rid for r in rows):
            for row in rows:
                if row['surface'] == 'space' and row['key'] == key:
                    row['replaces'] = rid
                    row['evidence'] = 'viewport_actions.insert_lists'
                    break
    return rows, SPECS


def separate_scope(r):
    """Classify ownership consistently for connected and pending menu entries."""
    rid, cell, group = r['id'], r['cell'], r['group']
    if cell == 'heading':
        return 'structure'
    if r.get('held') or rid.endswith('.preserve_children'):
        return 'user-hold'
    if group == 'modeling.uv' or '.mapping.' in rid or rid.endswith('.texture_border') or re.search(
            r'(?i)(?:^|[ ._>/-])(?:uvs?|uvset|uvmap|udim|preserve_uv|texture_border_edges)(?:$|[ ._>/-])',
            rid + ' ' + r['path']):
        return 'uv'
    if (re.search(r'(?i)(?:^|[ ._>/-])(?:fbx|usd[a-z]?|alembic|obj|gltf|glb|dae|ma|mb|max|'
                    r'file_translators|export|import|interoperability|send_to|atom|offline_file|'
                    r'game_exporter|live_link|illustrator|materialx)(?:$|[ ._>/-])',
                    rid + ' ' + r['path']) or rid.startswith('maya.common.file.references')):
        return 'formats-review'
    if rid.startswith('context.component_menu.time_editor.') or r['surface'] == 'workflow' or group.startswith(('menubar.rigging', 'menubar.fx',
                                                        'menubar.animation', 'menubar.rendering')):
        return 'specialist'
    return ''


def classify(rows, specs, root):
    # M3's reviewed identities are hints only; a match cannot make a grey slot executable.
    inventory = root / 'docs/maya-mapping/2026-09-14-m3-modeling-coverage.json'
    audit = {a['identity']: a for a in json.loads(inventory.read_text(encoding='utf8'))['maya_actions']}
    by_id, by_rtc, native = defaultdict(set), defaultdict(set), defaultdict(set)
    for key, spec in specs.items():
        for identity in spec.maya:
            native[identity].add(key)
    for r in rows:
        if r['status'] in {'dynamic', 'wired'} and r['key']:
            target = r['surface'] + ':' + r['key']
            by_id[r['cell'], r['id']].add(target)
            if r['rtc']:
                by_rtc[r['cell'], r['rtc']].add(target)
    for r in rows:
        if r['status'] not in {'gap', 'inspect-dispatch', 'heading'}:
            continue
        rid, cell, rtc, group = (r[k] for k in ('id', 'cell', 'rtc', 'group'))
        evidence = sorted(by_id[cell, rid])
        aliases = sorted(by_rtc[cell, rtc])
        operators = sorted(native[rtc]) if rtc else []
        if evidence:
            r['same_row'] = evidence
        if aliases:
            r['same_rtc'] = aliases
        if operators:
            r['registry'] = {key: sorted({call.operator for call in specs[key].calls}) for key in operators}
        if rtc in audit:
            r['m3'] = audit[rtc]['classification']
        if (separate := separate_scope(r)):
            bucket = separate
        elif r['status'] == 'inspect-dispatch':
            bucket = 'dispatch'
        elif rid in LEADS:
            r['review'] = LEADS[rid]
            bucket = 'lead'
        elif evidence:
            bucket = 'same-row'
        elif aliases or operators:
            bucket = 'same-rtc'
        elif cell == 'option' and r['parent']:
            bucket = 'option-with-body'
        elif cell == 'option':
            bucket = 'option-without-body'
        elif r['surface'] == 'gesture':
            bucket = 'gesture'
        elif group.startswith('pane.'):
            bucket = 'pane'
        elif rid.startswith(('maya.common.edit.delete_', 'maya.common.modify.evaluate_nodes.')):
            bucket = 'destructive'
        elif group.startswith(('common.', 'center.')):
            bucket = 'primary'
        else:
            bucket = 'modeling'
        r['bucket'] = bucket


def report(rows, limit):
    lines = ['# 主界面灰项复核', '',
             '以下为未接的界面位置或需核对的派发，不能加总为缺失功能数。主菜单与热盒同 ID 合并展示。'
             '具体上下文、宿主注册和原生轮询均未实测。完整分流与原始理由见 inventory.json。', '']
    for bucket, title in (
            ('dispatch', '分派需核对'), ('same-row', '同一行在另一层有入口'),
            ('lead', '原生能力线索，先核范围，不可直接替换'),
            ('same-rtc', '同 RTC 有可复用候选，仍需核对选择范围'),
            ('gesture', '交互与标记菜单'), ('pane', '视区热盒'),
            ('primary', '主页面与交互'), ('modeling', '建模'), ('option-with-body', '正文已接的参数格'),
            ('option-without-body', '待正文明确的参数格'), ('user-hold', '按用户决定保灰'),
            ('uv', 'UV 另行处理'), ('formats-review', '格式与导入导出待分流'),
            ('destructive', '需评估批量删除或求值影响'), ('specialist', '专业菜单集'),
            ('structure', '标题、分隔或待动态填充的目录')):
        groups = defaultdict(list)
        for r in rows:
            if r.get('bucket') == bucket:
                groups[r['id'], r['cell']].append(r)
        if not groups:
            continue
        lines += ['## ' + title, '']
        for family in list(groups.values())[:limit]:
            r = family[0]
            anchors = r.get('same_row') or r.get('same_rtc') or list(r.get('registry', {}))
            if 'review' in r:
                anchors = list(r['review'])
            text = ' / '.join(dict.fromkeys(x['surface'] for x in family)) + ' · ' + r['path']
            lines.append('- ' + text.replace('\n', ' ') + ' [' + r['cell'] + '] ' +
                         chr(96) + r['id'] + chr(96) + (' → ' + ', '.join(anchors) if anchors else ''))
        lines.append('')
    lines.extend(['## 已由另一层替换的静态位置（跳过开发）', ''])
    seen = set()
    for r in rows:
        ev = r.get('evidence')
        if ev and (ev, r['surface']) not in seen:
            seen.add((ev, r['surface']))
            lines.append('- ' + r['surface'] + ' · ' + r['path'] + ' → ' + ev)
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--limit', type=int, default=12, help='Markdown examples per section, JSON is complete')
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    rows, specs = discover(args.root.resolve())
    classify(rows, specs, args.root)
    args.output.mkdir(parents=True, exist_ok=False)
    fields = ['bucket', 'surface', 'cell', 'path', 'id', 'rtc', 'parent', 'reason']
    with (args.output / 'pending.tsv').open('x', encoding='utf8') as stream:
        stream.write('\t'.join(fields) + '\n')
        for row in rows:
            if row.get('bucket') and row['bucket'] != 'structure':
                stream.write('\t'.join(' '.join(str(row.get(k, '')).split()) for k in fields) + '\n')
    with (args.output / 'inventory.json').open('x', encoding='utf8') as out:
        json.dump(rows, out, ensure_ascii=False, indent=1)
    (args.output / 'priority.md').write_text(report(rows, args.limit), encoding='utf8')


if __name__ == '__main__':
    main()
