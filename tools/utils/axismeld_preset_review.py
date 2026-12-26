# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#93 离线审计。只消费授权提取的键位事实 CSV，不执行 Maya 或加载 bpy。"""

import argparse
import collections
import csv
import hashlib
import json
import io
from pathlib import Path
import runpy

if not __debug__:
    raise SystemExit('Run without -O to keep the reference assertions enabled.')
root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--facts', type=Path, default=root / 'docs/reference/2026-12-23-maya-key-facts.csv')
parser.add_argument('--output', type=Path, default=root / 'docs/compatibility')
parser.add_argument('--check', action='store_true', help='Report drift without writing any files.')
args = parser.parse_args()
audit = runpy.run_path(str(root / 'tools/utils/axismeld_input_audit.py'))
keys = audit['keymap']
base = audit['load_base']()
preset = keys.preset_keymaps(base, audit['baseline_bindings']())
from _axismeld_input_audit_api.maya_shortcuts import keyboard_chord

with args.facts.open(encoding='utf-8-sig', newline='') as fp:
    maya = list(csv.DictReader(fp))
assert len(maya) == 459
assert (
    hashlib.sha256(args.facts.read_text(encoding='utf-8').encode()).hexdigest()
    == '9aa56a4a6b4af13dde9b7bf905962e93a81f7bb9b7379e511a674ac18ae1537c'
)
for i, m in enumerate(maya, 1):
    m['ref'] = 'M%03d' % i
by_key = collections.defaultdict(list)
for m in maya:
    by_key[m['event'], m['phase']].append(m)

# 已逐对检查的命令意图。不能从当前按键反推命令，按键改动应触发待查。
COMMANDS = {
    'create.repeat_under_mouse': 'RepeatLastActionAtMousePosition',
    'display.displacement_preview': 'ToggleDisplacement',
    'display.frame_all_panes': 'FrameAllInAllViews',
    'display.frame_children_all': 'FrameSelectedInAllViews',
    'display.frame_selected_all': 'FrameSelectedWithoutChildrenInAllViews',
    'display.hide_selected': 'HideSelectedObjects',
    'display.hide_unselected': 'HideUnselectedObjects',
    'display.isolate': 'ToggleIsolateSelect',
    'display.isolate_selected': 'SelectIsolate',
    'display.preview_level_down': 'SmoothingLevelDecrease',
    'display.preview_level_up': 'SmoothingLevelIncrease',
    'display.show_components': 'ShowAllPolyComponents',
    'display.show_last_hidden': 'ShowLastHidden',
    'display.show_selected': 'ShowSelectedObjects',
    'display.toggle_visibility': 'ToggleVisibilityAndKeepSelection',
    'display.viewport_curve': 'ToggleNurbsCurvesOptionCmd',
    'display.viewport_image_planes': 'ToggleImagePlaneOptionCmd',
    'display.viewport_mesh': 'TogglePolygonsOptionCmd',
    'display.wire_overlay': 'ToggleWireframeOnShadedCmd',
    'edit.bake_selected': 'DeleteHistory',
    'edit.copy_objects': 'CopySelected',
    'edit.cut_objects': 'CutSelected',
    'edit.duplicate': 'Duplicate',
    'edit.duplicate_repeat_transform': 'DuplicateWithTransform',
    'edit.duplicate_special': 'DuplicateSpecial',
    'edit.group': 'Group',
    'edit.parent': 'Parent',
    'edit.paste_objects': 'PasteSelected',
    'edit.redo': 'Redo',
    'edit.undo': 'Undo',
    'edit.unparent': 'Unparent',
    'file.create_reference': 'CreateReference',
    'hotbox.display_rows': 'FullHotboxDisplay',
    'hotbox.open': 'ShowHotbox',
    'material.assign_new': 'AssignNewMaterial',
    'mesh.bevel_edges': 'BevelPolygon',
    'mesh.edge_rotate_ccw': 'PolySpinEdgeBackward',
    'mesh.edge_rotate_cw': 'PolySpinEdgeForward',
    'mesh.extrude_region': 'PolyExtrude',
    'mesh.preview_base': 'LowQualityDisplay',
    'mesh.preview_both': 'MediumQualityDisplay',
    'mesh.preview_smooth': 'HighQualityDisplay',
    'mesh.show_smooth_proxy': 'SmoothingDisplayShowBoth',
    'mesh.smooth_proxy.options': 'SmoothProxy',
    'mesh.toggle_smooth_proxy': 'SmoothingDisplayToggle',
    'panel.next_arrangement': 'NextViewArrangement',
    'panel.previous_arrangement': 'PreviousViewArrangement',
    'selection.clear': 'SelectNone',
    'selection.convert_edge': 'ConvertSelectionToEdges',
    'selection.convert_face': 'ConvertSelectionToFaces',
    'selection.convert_vert': 'ConvertSelectionToVertices',
    'selection.edge_mode': 'SelectEdgeMask',
    'selection.face_mode': 'SelectFacetMask',
    'selection.grow': 'GrowPolygonSelectionRegion',
    'selection.grow_along_loop': 'GrowLoopPolygonSelectionRegion',
    'selection.invert': 'InvertSelection',
    'selection.multi_component': 'SelectMultiComponentMask',
    'selection.select_all': 'SelectAll',
    'selection.shrink': 'ShrinkPolygonSelectionRegion',
    'selection.shrink_along_loop': 'ShrinkLoopPolygonSelectionRegion',
    'selection.toggle_component': 'SelectToggleMode',
    'selection.vertex_face_pick': 'SelectVertexFaceMask',
    'selection.vertex_mode': 'SelectVertexMask',
    'selection.walk_down': 'PickWalkDown',
    'selection.walk_left': 'PickWalkLeft',
    'selection.walk_right': 'PickWalkRight',
    'selection.walk_up': 'PickWalkUp',
    'surface.subdiv_copy': 'CreateSubdivSurface',
    'surface.subdiv_copy.options': 'CreateSubdivSurfaceOptions',
    'time.next_frame': 'NextFrame',
    'time.next_key': 'NextKey',
    'time.play_pause': 'PlaybackToggle',
    'time.prev_frame': 'PreviousFrame',
    'time.prev_key': 'PreviousKey',
    'time.select_next_key': 'SelectNextKey',
    'time.select_prev_key': 'SelectPreviousKey',
    'time.start': 'GoToMinFrame',
    'tool.component_mask': 'SelectComponentToolMarkingMenu',
    'tool.mesh_knife': 'dR_multiCutTool',
    'tool.mesh_poly_build': 'dR_quadDrawTool',
    'tool.polygon_mask': 'SelectPolygonToolMarkingMenu',
    'tool.recent': 'NonSacredTool',
    'tool.select': 'SelectToolOptionsMarkingMenu',
    'transform.move': 'TranslateToolWithSnapMarkingMenu',
    'transform.pixel_down': 'MoveDown',
    'transform.pixel_left': 'MoveLeft',
    'transform.pixel_right': 'MoveRight',
    'transform.pixel_up': 'MoveUp',
    'transform.rotate': 'RotateToolWithSnapMarkingMenu',
    'transform.scale': 'ScaleToolWithSnapMarkingMenu',
    'transform.show_manipulator': 'ShowManipulators',
    'transform.universal_tool': 'UniversalManip',
    'view.create_camera_from_view': 'CreateCameraFromView',
    'view.cycle_background': 'CycleBackgroundColor',
    'view.cycle_rig_display': 'CycleDisplayMode',
    'view.default_view': 'GoToDefaultView',
    'view.focus_panel': 'ToggleFullScreenMode',
    'view.focus_selected': 'FrameSelectedWithoutChildren',
    'view.manipulator_larger': 'IncreaseManipulatorSize',
    'view.manipulator_smaller': 'DecreaseManipulatorSize',
    'view.material_preview': 'DisplayShadedAndTextured',
    'view.maximize_panel': 'ToggleZoomInMode',
    'view.menu_set_animation': 'ShowAnimationUI',
    'view.menu_set_fx': 'ShowDynamicsUI',
    'view.menu_set_modeling': 'ShowModelingUI',
    'view.menu_set_rendering': 'ShowRenderingUI',
    'view.menu_set_rigging': 'ShowRiggingUI',
    'view.persportho': 'CameraModeToggle',
    'view.redo_view_change': 'RedoViewChange',
    'view.scene_lights': 'DisplayLight',
    'view.search_commands': 'SearchEngine',
    'view.shaded': 'DisplayShaded',
    'view.swap_attribute_channel': 'ShowAttributeEditorOrChannelBox',
    'view.undo_view_change': 'UndoViewChange',
    'view.use_default_material': 'ToggleUseDefaultMaterial',
    'view.walk': 'WalkTool',
    'view.wireframe': 'DisplayWireframe',
    'window.main_menubar': 'ToggleMainMenubar',
    'window.model_bars': 'ToggleModelEditorBars',
    'window.pane_menubars': 'TogglePanelMenubar',
}
GLOBAL = {
    'node.view_selected': 'FrameSelectedWithoutChildren',
    'wm.read_homefile': 'NewScene',
    'wm.open_mainfile': 'OpenScene',
    'wm.quit_blender': 'Quit',
    'wm.save_as_mainfile': 'SaveSceneAs',
    'screen.repeat_last': 'RepeatLast',
    'asset.catalog_undo': 'Undo',
    'ed.undo': 'Undo',
    'asset.catalog_redo': 'Redo',
    'ed.redo': 'Redo',
    'anim.keyframe_insert': 'SetKey',
    'outliner.id_copy': 'CopySelected',
    'outliner.id_paste': 'PasteSelected',
    'pose.copy': 'CopySelected',
    'pose.paste': 'PasteSelected',
    'armature.parent_set': 'Parent',
    'armature.parent_clear': 'Unparent',
    'wm.splash': 'AppHome',
    'mesh.dissolve_mode': 'DeletePolyElements',
    'anim.axismeld_previous_camera_cut': 'CutSliderPrevShot',
    'anim.axismeld_next_camera_cut': 'CutSliderNextShot',
    'anim.axismeld_playback_fallback': 'PlaybackToggle',
    'anim.axismeld_virtual_time': 'TimeDraggerToolActivate',
    'anim.axismeld_editor_scrub': 'TimeDraggerToolActivate',
    'anim.axismeld_key_mark_menu': 'KeyframeTangentMarkingMenu',
    'graph.axismeld_graph_insert': 'InsertKeyToolActivate',
    'action.axismeld_reset_playback_range': 'PlaybackRangeAnimStartEnd',
    'anim.axismeld_camera_frame_drag': 'TogglePanZoomPress',
    'transform.axismeld_hold_hull_length': 'LockCurveLength',
    'transform.axismeld_tweak_hold': 'STRSTweakModeOn',
    'transform.translate': COMMANDS['transform.move'],
    'transform.rotate': COMMANDS['transform.rotate'],
    'transform.resize': COMMANDS['transform.scale'],
}
for group in ['action', 'graph']:
    for op, cmd in [
        ('copy', 'CopySelected'),
        ('paste', 'PasteSelected'),
        ('keyframe_insert', 'SetKey'),
        ('duplicate_move', 'Duplicate'),
        ('select_box', COMMANDS['tool.select']),
    ]:
        GLOBAL[group + '.' + op] = cmd
for group in ['node', 'armature']:
    GLOBAL[group + '.duplicate_move'] = 'Duplicate'
GLOBAL['node.select_box'] = COMMANDS['tool.select']
LOCAL = {
    'Graph Editor': (
        'graphEditor',
        {
            'graph.view_all': 'GraphEditorFrameAll',
            'graph.view_selected': 'GraphEditorFrameSelected',
            'anim.scene_range_frame': 'GraphEditorFramePlaybackRange',
            'graph.view_frame': 'GraphEditorFrameCenterView',
        },
    ),
    'Dopesheet': (
        'dopeSheetPanel',
        {
            'action.view_all': 'DopeSheetFrameAll',
            'action.view_selected': 'DopeSheetFrameSelected',
            'anim.scene_range_frame': 'DopeSheetFramePlaybackRange',
            'action.view_frame': 'DopeSheetCenterCurrentTime',
        },
    ),
    'Outliner': (
        'outlinerPanel',
        {
            'outliner.show_active': 'OutlinerRevealSelected',
            'outliner.item_rename': 'OutlinerRenameSelectedItem',
        },
    ),
    'Node Editor': (
        'nodeEditorPanel',
        {
            'node.clipboard_copy': 'NodeEditorCopy',
            'node.clipboard_paste': 'NodeEditorPaste',
            'node.delete_copy_reconnect': 'NodeEditorCut',
            **{
                'node.axismeld_node_' + op: 'NodeEditor' + cmd
                for op, cmd in {
                    'collapse': 'HideAttributes',
                    'connected': 'ShowConnectedAttrs',
                    'all': 'ShowAllAttrs',
                    'upstream': 'SelectUpStream',
                    'downstream': 'SelectDownStream',
                    'both': 'SelectConnected',
                    'link': 'ConnectSelectedNodes',
                    'zoom_in': 'ToggleZoomIn',
                    'zoom_out': 'ToggleZoomOut',
                }.items()
            },
        },
    ),
    'Sculpt': ('sculptMeshCache', {}),
    'UV Editor': ('polyTexturePlacementPanel', {'uv.copy': 'CopyUVs', 'uv.paste': 'PasteUVs'}),
    'Image': (
        'renderWindowPanel',
        {
            'render.axismeld_previous_render_slot': 'RenderViewPrevImage',
            'render.axismeld_next_render_slot': 'RenderViewNextImage',
        },
    ),
}
TOOLS = {
    'builtin.select_box': 'tool.select',
    'builtin.move': 'transform.move',
    'builtin.rotate': 'transform.rotate',
    'builtin.scale': 'transform.scale',
}
UV = dict(zip(TOOLS, ('SelectUVTool', 'MoveUVTool', 'RotateUVTool', 'ScaleUVTool'), strict=True))
CONTEXT = {'Text', 'Console', 'Font'}
NOTE = {
    'DuplicateSpecial': '沿用特殊复制参数，非关联复制',
    'DeleteHistory': '项目以烘焙所选适配，不等同 Maya 历史栈',
    'TangentAuto': 'AUTO 手柄，切线算法未比对',
    'GraphEditorNormalizedView': '切换归一化，非设置固定模式',
    'NodeEditorCut': '原生剪切会重新连接节点',
    'HideUnselectedObjects': '对象或编辑组件按本模式隐藏未选中',
    'TimeDraggerToolActivate': '虚拟时间/拖动入口，松开另核；不绑定刀具',
    'EnterEditModePress': '编辑轴心，松开另核',
    'RenderViewPrevImage': '渲染槽，非切镜',
    'RenderViewNextImage': '渲染槽，非切镜',
    'SmoothProxy': '项目打开选项；参数与确认方式需另核',
    'SetKey': '按编辑器使用本机关键帧语义',
    'TogglePanZoomPress': '相机画框拖动，非完整 Maya PanZoom',
}


def semantic(s, op, p, event):
    local, direct = LOCAL.get(s, ('', {}))
    if s in ('Object Mode', 'Mesh') and op == 'uv.axismeld_uv_marking_selection':
        return 'global', {'context.components.uv.uv': 'SelectUVMask',
                          'context.components.uv.shell': 'SelectMeshUVShell',
                          'context.convert.uv.uv': 'ConvertSelectionToUVs'}.get(p.get('row'))
    if s == 'Graph Editor' and op == 'graph.axismeld_key_step':
        return 'global', {'INSERT': 'InsertKey', 'TRANSLATE': 'InsertKeyTranslate',
                          'ROTATE': 'InsertKeyRotate', 'SCALE': 'InsertKeyScale',
                          'FORWARD': 'NudgeSelectedKeysForward',
                          'BACKWARD': 'NudgeSelectedKeysBackward'}.get(p.get('action'))
    if s == 'Sculpt' and op == 'paint.mask_flood_fill':
        if p == {'mode': 'INVERT'}:
            return local, 'SculptMeshInvertFreeze'
        if p == {'mode': 'VALUE', 'value': 0.0}:
            return local, 'SculptMeshUnfreezeAll'
    if s == 'Sculpt' and op == 'brush.asset_activate':
        prefix = 'brushes/essentials_brushes-mesh_sculpt.blend/Brush/'
        if p.get('asset_library_type') == 'ESSENTIALS' and p.get('use_toggle') is False:
            for asset, tool in zip(('Mask', 'Draw', 'Smooth', 'Relax Slide', 'Grab', 'Pinch/Magnify',
                                    'Flatten/Contrast'),
                                   ('Freeze', 'Sculpt', 'Smooth', 'Relax', 'Grab', 'Pinch', 'Flatten'),
                                   strict=True):
                if p.get('relative_asset_identifier') == prefix + asset:
                    return local, 'SetMesh' + tool + 'Tool'
    if op in direct:
        return local, direct[op]
    if op == 'graph.handle_type' and s == 'Graph Editor' and p == {'type': 'AUTO'}:
        return local, 'TangentAuto'
    if (
        op == 'wm.context_set_boolean'
        and s == 'Graph Editor'
        and p.get('data_path') == 'space_data.use_normalization'
    ):
        return local, 'GraphEditorNormalizedView' if p['value'] else 'GraphEditorAbsoluteView'
    if s in ('Graph Editor', 'Dopesheet') and p == {'type': 'PROTECT'}:
        act = {
            'anim.channels_setting_enable': 'LockChannel',
            'anim.channels_setting_disable': 'UnlockChannel',
        }.get(op)
        if act:
            return local, ('GraphEditor' if s == 'Graph Editor' else 'DopeSheet') + act
    if op == 'wm.radial_control' and s == 'Sculpt' and p.get('release_confirm') and p.get('axismeld_hold'):
        return local, {
            'tool_settings.sculpt.brush.size': 'SculptMeshActivateBrushSize',
            'tool_settings.sculpt.brush.strength': 'SculptMeshActivateBrushStrength',
        }.get(p['data_path_primary'])
    if op == 'wm.tool_set_by_id':
        if s == 'UV Editor':
            return local, UV.get(p['name'])
        return 'global', COMMANDS.get(TOOLS.get(p['name']))
    if op == 'anim.keyframe_insert_by_name':
        return 'global', {
            'LocRotScale': 'SetKey',
            'Location': 'SetKeyTranslate',
            'Rotation': 'SetKeyRotate',
            'Scaling': 'SetKeyScale',
        }.get(p.get('type'))
    if op == 'transform.transform' and s == 'Dopesheet':
        return 'global', COMMANDS.get(
            {'TIME_TRANSLATE': 'transform.move', 'TIME_SCALE': 'transform.scale'}.get(p.get('mode'))
        )
    if op == 'wm.save_mainfile':
        return 'global', 'IncrementAndSave' if p.get('incremental') else 'SaveScene'
    if op == 'wm.url_open_preset' and p.get('type') == 'MANUAL':
        return 'global', 'Help'
    if op in ('mesh.hide', 'curve.hide', 'pose.hide', 'armature.hide'):
        return 'global', 'HideUnselectedObjects' if p.get('unselected') else 'HideSelectedObjects'
    if op in ('graph.select_all', 'action.select_all', 'node.select_all', 'outliner.select_all'):
        return 'global', {'SELECT': 'SelectAll', 'DESELECT': 'SelectNone', 'INVERT': 'InvertSelection'}.get(
            p.get('action')
        )
    if op in ('view3d.axismeld_pivot', 'view3d.axismeld_component_pivot'):
        return 'global', 'EnterEditMode' if p.get('toggle') else 'EnterEditModePress'
    if op == 'action.axismeld_time_navigation':
        return 'global', {
            'PREV_FRAME': 'PreviousFrame',
            'NEXT_FRAME': 'NextFrame',
            'PREV_KEY': 'PreviousKey',
            'NEXT_KEY': 'NextKey',
            'PLAY': 'PlaybackToggle',
            'START': 'GoToMinFrame',
        }.get(p['command'])
    if op == 'action.axismeld_add_bookmark':
        return 'global', ('Quick' if p['quick'] else '') + 'CreateTimeSliderBookmark'
    if op == 'action.axismeld_frame_bookmark':
        return 'global', {
            'CURRENT': 'FrameTimeSliderBookmark',
            'PREVIOUS': 'FramePreviousTimeSliderBookmark',
            'NEXT': 'FrameNextTimeSliderBookmark',
        }.get(p['relative'])
    if op == 'action.axismeld_jump_bookmark':
        return 'global', {'PREVIOUS': 'PreviousTimeSliderBookmark', 'NEXT': 'NextTimeSliderBookmark'}.get(
            p['direction']
        )
    if op.startswith('view3d.axismeld_walk_control_'):
        return 'global', 'PickWalk' + op.rsplit('_', 1)[1].title()
    if op == 'mesh.axismeld_pick_walk_loop':
        return 'global', 'PickWalk' + event['type'].split('_')[0].title()
    cmd = p.get('command')
    if cmd in COMMANDS and '.axismeld_' in op:
        return ('named-only' if cmd in ('tool.mesh_poly_build', 'tool.mesh_knife') else 'global'), COMMANDS[
            cmd
        ]
    return 'global', GLOBAL.get(op)


def encode(data):
    if isinstance(data, set):
        return sorted(data)
    raise TypeError(type(data))


def dump(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, default=encode, separators=(',', ':'))


def chord(e):
    mods = [m for m in ('ctrl', 'shift', 'alt', 'oskey', 'hyper', 'any') if e.get(m)]
    if e.get('key_modifier', 'NONE') != 'NONE':
        mods.append('held(' + e['key_modifier'] + ')')
    return '+'.join(mods + [e['type']])


def inventory(maps, tag):
    for scope, meta, content in maps:
        if meta.get('modal'):
            continue
        for index, (op, event, data) in enumerate(content['items'], 1):
            p = dict((data or {}).get('properties', ()))
            yield dict(
                id=f'{tag}:{scope}:{index}',
                scope=scope,
                area=dump(meta),
                event=chord(event),
                phase=event['value'],
                operator=op,
                command=p.get('command', ''),
                keyboard=int(keyboard_chord(event)),
                active=int((data or {}).get('active', True)),
                event_json=dump(event),
                data_json=dump(data),
            )


def signature(r):
    return tuple(r[k] for k in ('scope', 'area', 'operator', 'event_json', 'data_json'))


def matching(r):
    return by_key[r['event'], r['phase']] if r['keyboard'] and r['active'] else []


def listing(matches):
    return ' | '.join(f'{m["ref"]}:{m["scope"]}:{m["command"]}@{m["hotkey"]}' for m in matches)


def classify(r):
    s, op = r['scope'], r['operator']
    p = dict((json.loads(r['data_json']) or {}).get('properties', ()))
    if not r['active']:
        return '停用', '占位或默认禁用，不计入工厂有效键', []
    if not r['keyboard']:
        return '指针或设备', '非普通键盘，不与 Maya 键盘声明比对', []
    if s in CONTEXT:
        return '文本焦点', '限本地输入；未检查实窗焦点和传递', []
    scope, expected = semantic(s, op, p, json.loads(r['event_json']))
    if expected:
        matches = [
            m for m in matching(r) if m['scope'] == scope and m['command'] == expected and not m['condition']
        ]
        if len(matches) != 1:
            return '待查', f'预期 {scope}:{expected}，不同键、存在条件或非唯一', []
        if scope == 'global' and any(m['scope'] == LOCAL.get(s, ('',))[0] for m in matching(r)):
            return '待查', 'Maya 同键存在局部优先项', []
        note = NOTE.get(expected, '同一操作意图，范围限此键图，行为未实测')
        if 'MarkingMenu' in expected:
            note = '工具或菜单入口；未确认按住、松开及菜单等价'
        if scope == 'named-only':
            note = '仅有名称命令证据，局部条件未确认'
        if op.startswith('asset.'):
            note = '仅资产目录上下文，不代替全局撤销/重做'
        if op.startswith('view3d.axismeld_return_tool'):
            note = '退出画笔模式后切工具'
        if op == 'node.view_selected':
            note = '仅框显选定节点，非对象子树'
        if 'MarkingMenu' in expected or scope == 'named-only':
            return '部分对应', note, matches
        return ('自研适配' if '.axismeld_' in op else '原生同义'), note, matches
    if op == 'view3d.axismeld_soft_selection':
        return '语义差异', 'B 为软选择。全局声明为调整半径，不以同键确认', []
    if r['event'] == 'A' and (r['command'] == 'view.frame_all' or op.endswith('.view_all')):
        return (
            '语义差异',
            '全局 A 名称含 Fit_All_in_Active_Panel，执行标记菜单。框显意图相关，未确认轻点和菜单',
            [],
        )
    if r['event'] == 'DEL' and (
        op.endswith('.delete')
        or r['command'] == 'edit.delete'
        or (op == 'wm.call_menu' and p.get('name') == 'VIEW3D_MT_edit_armature_delete')
    ):
        return '项目删除入口', '普通 Delete 见项目输入参考；局部 DeleteUVs 不能作证', []
    if op == 'image.view_selected':
        return '局部适配', '框显所选。未将图像编辑器一概等同于 UV 编辑器', []
    if r['event'] in ('ESC', 'RET', 'NUMPAD_ENTER') and op in {
        'node.group_edit',
        'file.cancel',
        'file.execute',
        'render.view_cancel',
        'screen.animation_cancel',
        'mesh.axismeld_connect_tool_commit',
        'transform.axismeld_axis_clear',
    }:
        return '上下文控制', '退出、取消或确认，未判定等同全局工具命令', []
    if op in {
        'mesh.axismeld_quad_hover',
        'mesh.axismeld_quad_draw',
        'screen.axismeld_tab_stroke',
        'mesh.axismeld_knife_dissolve',
        'transform.axismeld_tweak_move',
    }:
        return '工具辅助', '工具内组合或修饰动作；本表不证明完整生命周期', []
    return '待查', '尚无已核对应关系', []


old = list(inventory(base, 'B'))
current = list(inventory(preset, 'F'))
retained = collections.Counter(map(signature, old))
active = collections.defaultdict(list)
hits = collections.defaultdict(list)
partial = set()
for r in current:
    sig = signature(r)
    r['origin'] = '继承原项' if retained[sig] else '新增或调整'
    if retained[sig]:
        retained[sig] -= 1
    if r['active']:
        active[r['event'], r['phase']].append(r)
    kind, note, matched = classify(r)
    r.update(kind=kind, note=note, maya=listing(matched), same_key=listing(matching(r)))
    for m in matched:
        hits[m['ref']].append(r['id'])
        if kind == '部分对应':
            partial.add(m['ref'])

removed = []
for r in old:
    sig = signature(r)
    if not retained[sig]:
        continue
    retained[sig] -= 1
    same = [v for v in active[r['event'], r['phase']] if v['scope'] == r['scope']]
    r.update(
        state='同图替换或另有入口' if same else '同图同阶段留空',
        replacement=' | '.join(v['id'] + ':' + v['operator'] + ':' + v['command'] for v in same),
        same_key=listing(matching(r)),
    )
    removed.append(r)

pending = []
for m in maya:
    candidates = active[m['event'], m['phase']]
    if m['condition']:
        reason = '条件未验'
    elif m['scope'] == 'named-only':
        reason = '仅名称，局部条件未明'
    elif m['ref'] in partial:
        reason = '入口相关，菜单或按住行为未证'
    elif hits[m['ref']]:
        continue
    elif m['phase'] == 'RELEASE':
        reason = '松开阶段未证；可能由模态接管'
    elif m['event'].split('+')[-1] in {'X', 'C', 'V', 'J'} and 'Snap' in m['command']:
        reason = '吸附模态另查'
    elif candidates:
        reason = '有同键，语义或上下文未证'
    else:
        reason = '未见有效非模态同阶段键'
    press_links = [v['id'] for v in active[m['event'], 'PRESS']] if m['phase'] == 'RELEASE' else []
    pending.append(
        {
            k: m[k]
            for k in ('ref', 'event', 'phase', 'scope', 'condition', 'hotkey', 'command', 'named', 'runtime')
        }
        | dict(
            reason=reason,
            press_only=' | '.join(press_links),
            matched=' | '.join(hits[m['ref']]),
            same_key=' | '.join(r['id'] + ':' + r['operator'] + ':' + r['command'] for r in candidates),
        )
    )


# 守住 #93 容易被误记为同义的关键动作，参数变化时要求复核。
def require(scope, event, operator, props=None):
    found = [v for v in active[event, 'PRESS'] if v['scope'] == scope]
    assert len(found) == 1 and found[0]['operator'] == operator, (scope, event, found)
    actual = dict((json.loads(found[0]['data_json']) or {}).get('properties', ()))
    assert actual == (props or {}), (scope, event, actual)
    assert found[0]['maya'], (scope, event, '未匹配')


assert not any('held(D)' in r['event'] for r in current if r['active'])
assert len(active['D', 'PRESS']) == 3
require('Graph Editor', 'D', 'graph.handle_type', dict(type='AUTO'))
require('Object Mode', 'D', 'view3d.axismeld_pivot')
require('Mesh', 'D', 'view3d.axismeld_component_pivot')
for key, normalized in [('THREE', True), ('ONE', False)]:
    require(
        'Graph Editor',
        key,
        'wm.context_set_boolean',
        dict(data_path='space_data.use_normalization', value=normalized),
    )
for scope in ('Graph Editor', 'Dopesheet'):
    require(scope, 'G', 'anim.scene_range_frame')
require('Mesh', 'ctrl+BACK_SPACE', 'mesh.dissolve_mode')
require('Window', 'alt+HOME', 'wm.splash')
for scope, group in [
    ('Graph Editor', 'graph'),
    ('Dopesheet', 'action'),
    ('Node Editor', 'node'),
    ('Outliner', 'outliner'),
]:
    for event, action in [('ctrl+shift+A', 'SELECT'), ('alt+D', 'DESELECT'), ('ctrl+shift+I', 'INVERT')]:
        require(scope, event, group + '.select_all', dict(action=action))
    if group in ('graph', 'action'):
        require(scope, 'T', group + '.view_frame')
        require(scope, 'H', 'anim.channels_setting_enable', dict(type='PROTECT'))
        require(scope, 'J', 'anim.channels_setting_disable', dict(type='PROTECT'))
        require(scope, 'K', 'anim.axismeld_editor_scrub')
assert len(active['K', 'PRESS']) == 8
for scope in ('Pose', 'Armature', 'Object Mode', 'Mesh', 'Curve', 'Lattice'):
    require(scope, 'K', 'anim.axismeld_virtual_time')
assert len(active['alt+H', 'PRESS']) == 3
require('Object Mode', 'alt+H', 'wm.axismeld_command', dict(command='display.hide_unselected'))
for scope in ('Mesh', 'Curve'):
    require(scope, 'alt+H', scope.lower() + '.hide', dict(unselected=True))
    assert not any(v['scope'] == scope for v in active['shift+H', 'PRESS'])
require('Object Mode', 'ctrl+shift+D', 'wm.axismeld_command', dict(command='edit.duplicate_special'))
assert set(s for s, _, _ in base).issubset({s for s, _, _ in preset})


def save(name, rows):
    output = args.output / ('keyboard-' + Path(name).stem + '-012.csv')
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    contents = stream.getvalue()
    if args.check:
        if not output.is_file() or output.read_text(encoding='utf-8') != contents:
            raise SystemExit('Out of date: ' + str(output))
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(contents, encoding='utf-8', newline='\n')


assert all(not n for n in retained.values())
assert len(current) - sum(v['origin'] == '新增或调整' for v in current) == len(old) - len(removed)
assert (
    len(pending) + sum(bool(hits[m['ref']]) and m['ref'] not in partial and not m['condition'] for m in maya)
    == 459
)
save('factory.csv', current)
save('removed.csv', removed)
# This is the non-modal-only comparison. The review accounts for separately
# registered UV actions, gesture ownership, absent contexts and modal transitions.
save('nonmodal-unmatched.csv', pending)
review = runpy.run_path(str(root / 'tools/utils/axismeld_phase_review.py'))
review['audit'](root, maya, active, base, preset, chord, dump, save)
print('facts sha256', hashlib.sha256(args.facts.read_text(encoding='utf-8').encode()).hexdigest())
for name, rows, field in [
    ('factory', current, 'kind'),
    ('removed', removed, 'state'),
    ('pending', pending, 'reason'),
]:
    print(name, len(rows), collections.Counter(r[field] for r in rows))
print('removed keyboard', collections.Counter(r['state'] for r in removed if r['keyboard']))
print('active factory keyboard', sum(r['keyboard'] * r['active'] for r in current))
print('excluded modal entries', sum(len(t['items']) for s, a, t in preset if a.get('modal')))
for r in current:
    if r['kind'] == '待查':
        print(r['id'], r['event'], r['operator'], r['note'])
