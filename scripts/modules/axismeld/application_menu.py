# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""The application bar is a projection. Viewport sets and saved shelf IDs stay intact."""
from dataclasses import dataclass
import re

from . import cad_catalog, normal_menu

SHARED = ('common.file', 'common.edit', 'common.create', 'common.select',
          'common.modify', 'common.display', 'common.windows')
HELP = 'menubar.help'
EXTENSIONS = {
    'application.sculpt': ('Sculpt', '雕刻'),
    'application.geometry': ('Geometry Nodes', '几何节点'),
    'application.drivers': ('Drivers', '驱动器'),
    'application.actions': ('Animation Editors', '动画编辑器'),
    'application.pose': ('Pose', '姿态'),
    'application.drawing': ('Drawing', '二维绘图'),
    'application.compositing': ('Compositing', '合成与后期'),
}


@dataclass(frozen=True)
class Topic:
    owner: str
    en: str
    zh: str
    # An empty tuple requests a window context. Names can be concrete editor subtypes.
    editors: tuple = ('VIEW_3D',)


# Editor selection is local to the current window. Don't use the 3D viewport as
# a substitute for a missing UV, compositor, graph or other specialized editor.
TOPICS = {
    'files': Topic('common.file', 'File Operations', '文件操作', ()),
    'exchange': Topic('common.file', 'Import and Export', '导入与导出', ()),
    'project': Topic('common.file', 'Scene and Project', '场景与项目', ()),
    'assets': Topic('common.file', 'Assets', '资产', ('ASSETS', 'FILE_BROWSER')),
    'browser': Topic('common.file', 'File Browser', '文件浏览器', ('FILE_BROWSER',)),
    'edit': Topic('common.edit', 'Editing and History', '编辑与历史', ()),
    'settings': Topic('common.edit', 'Preferences and Extensions', '偏好设置与扩展', ('PREFERENCES',)),
    'collection': Topic('common.create', 'Collections', '集合操作'),
    'font': Topic('common.create', 'Text Objects', '文本物体'),
    'object_select': Topic('common.select', 'Object Selection', '物体选择'),
    'objects': Topic('common.modify', 'Object Operations', '物体操作'),
    'modifiers': Topic('common.modify', 'Modifier Stack', '修改器堆栈'),
    'transform': Topic('common.modify', 'Transform Operations', '变换操作'),
    'viewport': Topic('common.display', '3D View Operations', '三维视图操作'),
    'windows': Topic('common.windows', 'Window and Layout', '窗口与布局', ()),
    'outliner': Topic('common.windows', 'Outliner Commands', '大纲视图命令', ('OUTLINER',)),
    'properties': Topic('common.windows', 'Properties Commands', '属性编辑器命令', ('PROPERTIES',)),
    'text': Topic('common.windows', 'Text Editor', '文本编辑器', ('TEXT_EDITOR',)),
    'console': Topic('common.windows', 'Python Console', 'Python 控制台', ('CONSOLE',)),
    'log': Topic('common.windows', 'Info Editor', '信息编辑器', ('INFO',)),
    'navigation': Topic('common.display', '2D Navigation', '二维导航',
                        ('GRAPH_EDITOR', 'DOPESHEET_EDITOR', 'NLA_EDITOR', 'NODE_EDITOR', 'SEQUENCE_EDITOR')),
    'other': Topic('common.windows', 'Other Registered Commands', '其他已注册命令'),
    'mesh': Topic('modeling.edit_mesh', 'Mesh Operations', '网格操作'),
    'attributes': Topic('modeling.mesh', 'Geometry and Attributes', '几何体与属性'),
    'curve': Topic('modeling.curves', 'Curve Operations', '曲线操作'),
    'surface': Topic('modeling.surfaces', 'Surface Operations', '曲面操作'),
    'sculpt': Topic('application.sculpt', 'Sculpt Operations', '雕刻操作'),
    'brush': Topic('application.sculpt', 'Brushes and Strokes', '笔刷和笔画'),
    'uv': Topic('modeling.uv', 'UV Editor Commands', 'UV 编辑器命令', ('UV',)),
    'nodes': Topic('application.geometry', 'Geometry Node Commands', '几何节点命令', ('GeometryNodeTree',)),
    'table': Topic('application.geometry', 'Spreadsheet', '电子表格', ('SPREADSHEET',)),
    'armature': Topic('menubar.rigging.skeleton', 'Armature Editing', '编辑骨架'),
    'weights': Topic('menubar.rigging.skin', 'Weight Paint and Groups', '权重绘制与顶点组'),
    'deform': Topic('modeling.deform', 'Lattice and Shape Keys', '晶格与形态键'),
    'constraint': Topic('menubar.rigging.constrain', 'Constraint Operations', '约束操作'),
    'drivers': Topic('application.drivers', 'Driver Operations', '驱动器操作', ('DRIVERS', 'GRAPH_EDITOR', 'PROPERTIES')),
    'keys': Topic('menubar.animation.key', 'Keying and Animation', '插帧与动画',
                  ('VIEW_3D', 'DOPESHEET_EDITOR', 'GRAPH_EDITOR')),
    'markers': Topic('menubar.animation.playback', 'Timeline Markers', '时间标记',
                     ('TIMELINE', 'DOPESHEET_EDITOR', 'GRAPH_EDITOR', 'SEQUENCE_EDITOR')),
    'audio': Topic('menubar.animation.audio', 'Sound Operations', '声音操作', ('SEQUENCE_EDITOR', 'PROPERTIES')),
    'graph': Topic('application.actions', 'Graph Editor', '曲线编辑器', ('GRAPH_EDITOR',)),
    'sheet': Topic('application.actions', 'Dope Sheet and Actions', '摄影表与动作', ('DOPESHEET_EDITOR',)),
    'nla': Topic('application.actions', 'Nonlinear Animation', '非线性动画', ('NLA_EDITOR',)),
    'pose': Topic('application.pose', 'Pose and Pose Library', '姿态与姿态库'),
    'drawing': Topic('application.drawing', 'Grease Pencil Commands', '蜡笔命令'),
    'particles': Topic('menubar.fx.nparticles', 'Particle Systems', '粒子系统'),
    'rigid': Topic('menubar.fx.fields_solvers', 'Rigid Bodies', '刚体'),
    'paint_fx': Topic('menubar.fx.effects', 'Dynamic Paint', '动态绘画'),
    'fluid': Topic('menubar.fx.fluids', 'Fluid Operations', '流体操作'),
    'hair': Topic('menubar.fx.nhair', 'Hair Curves and Grooming', '毛发曲线与梳理'),
    'cache': Topic('menubar.cache', 'Point and File Caches', '点缓存与文件缓存', ('PROPERTIES', 'VIEW_3D')),
    'material': Topic('menubar.rendering.lighting_shading', 'Materials and World', '材质与世界环境'),
    'shader': Topic('menubar.rendering.lighting_shading', 'Shader Nodes', '着色节点', ('ShaderNodeTree',)),
    'colors': Topic('menubar.rendering.texturing', 'Vertex Colors', '顶点色'),
    'paint': Topic('menubar.rendering.texturing', 'Texture Paint', '纹理绘制', ('VIEW_3D', 'IMAGE_EDITOR')),
    'image': Topic('menubar.rendering.texturing', 'Image Editor', '图像编辑器', ('IMAGE_EDITOR',)),
    'render': Topic('menubar.rendering.render', 'Rendering and Output', '渲染与输出', ()),
    'compositor': Topic('application.compositing', 'Compositor Nodes', '合成节点', ('CompositorNodeTree',)),
    'sequence': Topic('application.compositing', 'Video Sequencer', '视频序列编辑器', ('SEQUENCE_EDITOR',)),
    'tracking': Topic('application.compositing', 'Movie Clips and Tracking', '影片剪辑与跟踪', ('CLIP_EDITOR',)),
    'mask': Topic('application.compositing', 'Mask Editing', '遮罩编辑', ('MASK', 'CLIP_EDITOR', 'IMAGE_EDITOR')),
}

# Core Blender operator names and their user-facing groups. Third-party namespaces
# can appear during a session. Give those a discoverable home without guessing.
_NAMESPACES = {
    'file': 'browser', 'asset': 'assets', 'project': 'project', 'scene': 'project',
    'ed': 'edit', 'ui': 'edit', 'script': 'edit', 'extensions': 'settings', 'preferences': 'settings',
    'screen': 'windows', 'workspace': 'windows', 'buttons': 'properties', 'info': 'log',
    'view3d': 'viewport', 'view2d': 'navigation', 'gizmogroup': 'viewport',
    'geometry': 'attributes', 'mball': 'surface', 'pointcloud': 'attributes', 'paintcurve': 'brush',
    'lattice': 'deform', 'anim': 'keys', 'marker': 'markers', 'sound': 'audio',
    'action': 'sheet', 'poselib': 'pose', 'grease_pencil': 'drawing', 'gpencil': 'drawing',
    'particle': 'particles', 'boid': 'particles', 'rigidbody': 'rigid', 'dpaint': 'paint_fx',
    'curves': 'hair', 'sculpt_curves': 'hair', 'ptcache': 'cache', 'cachefile': 'cache',
    'world': 'material', 'palette': 'paint', 'cycles': 'render', 'sequencer': 'sequence',
    'clip': 'tracking', 'spreadsheet': 'table',
    **{key: key for key in ('collection', 'font', 'transform', 'outliner', 'text', 'console',
                           'mesh', 'curve', 'surface', 'sculpt', 'brush', 'uv', 'armature',
                           'constraint', 'graph', 'nla', 'pose', 'fluid', 'paint', 'image', 'mask', 'render')},
}
_PREFIXES = {
    'object': (('constraint_', 'constraint'), ('constraints_', 'constraint'), ('pose_', 'pose'),
               ('vertex_group_', 'weights'), ('shape_key_', 'deform'), ('modifier_', 'modifiers'),
               ('geometry_nodes_', 'attributes'), ('material_', 'material'), ('select_', 'object_select'),
               ('collection_', 'collection'), ('particle_', 'particles'), ('', 'objects')),
    'paint': (('weight_', 'weights'), ('vertex_', 'colors'), ('mask_', 'sculpt'), ('hide_show', 'sculpt'),
              ('visibility_', 'sculpt'), ('', 'paint')),
    'wm': (('window_', 'windows'), ('console_', 'windows'), ('tool', 'edit'), ('search_', 'edit'),
           ('batch_rename', 'edit'), ('xr_', 'viewport'), ('', 'files')),
}
_PY_ID = re.compile(r'[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*')


def topic_for(key):
    if not _PY_ID.fullmatch(key):
        return None
    namespace, name = key.split('.')
    if namespace in {'axismeld', 'nproto'} or name.startswith('axismeld_'):
        return None
    if namespace.startswith(('import_', 'export_')) or (namespace == 'wm' and
            ('_import' in name or '_export' in name)):
        return 'exchange'
    if namespace in {'anim', 'graph'} and 'driver' in name:
        return 'drivers'
    if namespace == 'node':
        if name.startswith(('shader_', 'material_')):
            return 'shader'
        if name.startswith(('backimage_', 'file_output_', 'cryptomatte_', 'compositor_')) or 'composit' in name:
            return 'compositor'
        return 'nodes'
    if namespace in _PREFIXES:
        return next(value for prefix, value in _PREFIXES[namespace] if name.startswith(prefix))
    return _NAMESPACES.get(namespace, 'other')


# Keyboard holds and gestures depend on the original cursor, target and release.
# A menu click can explain them and locate their real bindings, never synthesize one.
GESTURES = {
    'context.component_hotbox': ('Component Menu', '组件菜单'),
    'context.conversion_hotbox': ('Convert Mesh Selection', '转换网格选择'),
    'context.create_hotbox': ('Create in Empty Space', '在空白处创建'),
    'context.modeling_hotbox': ('Modeling Menu', '建模菜单'),
    'context.tool_hotbox': ('Current Tool Menu', '当前工具菜单'),
    'create.repeat_under_mouse': ('Repeat at Pointer', '在指针处重复创建'),
    'hotbox.open': ('View Hotbox', '视图热盒'),
    **{f'hotbox.personal_{i}': (f'Custom Menu {i}', f'自定义菜单 {i}') for i in range(1, 5)},
    'panel.next_arrangement': ('Next View Arrangement', '下一个视图布局'),
    'panel.previous_arrangement': ('Previous View Arrangement', '上一个视图布局'),
    'time.virtual_slider': ('Virtual Time Slider', '虚拟时间滑块'),
    'tool.component_mask': ('Component Mask', '组件遮罩'),
    'tool.polygon_mask': ('Polygon Mask', '多边形遮罩'),
    'transform.edit_pivot': ('Edit Pivot', '编辑轴心'),
    'view.orbit': ('Tumble', '旋转视图'),
    'view.pan': ('Track', '平移视图'),
    'view.dolly': ('Dolly', '推拉视图'),
}

_EDITOR_LINKS = {
    'application.geometry': ('editor.geometry_nodes', 'editor.geometry_groups'),
    'application.actions': ('editor.graph', 'editor.dopesheet', 'editor.nla', 'editor.shape'),
    'application.compositing': ('editor.compositor', 'editor.sequencer'),
    'menubar.rendering.lighting_shading': ('editor.shader', 'editor.shader_groups'),
}


def _attach_shortcuts(roots):
    def actions(node):
        if node.get('action_key'):
            yield node
        for child in node.get('children', ()):
            yield from actions(child)

    # Share execution semantics with Windows. The entry IDs still identify
    # distinct locations for detached menus and shelf commands.
    editors = {item['action_key']: item for item in actions(roots['common.windows'])}
    for owner, keys in _EDITOR_LINKS.items():
        links = [dict(editors[k], id=f'application.link.{k}') for k in keys]
        roots[owner]['children'][:0] = links
    roots['modeling.mesh_display']['children'].append(
        dict(id='application.normals', kind='menu', label='Normal Toolkit', label_zh='法线工具箱',
             children=list(normal_menu.rows())))
    roots['common.modify']['children'].append(dict(id='application.tools', kind='application_tools',
                                                   label='All Blender Tools', label_zh='全部 Blender 工具'))
    roots['common.edit']['children'].append(dict(id='application.gestures', kind='menu',
                                                 label='Viewport Gestures', label_zh='视口手势',
                                                 children=[dict(id='application.gesture.' + key, kind='gesture',
                                                                command=key, label=en, label_zh=zh)
                                                           for key, (en, zh) in GESTURES.items()]))


def _group(owner, en, zh, rows):
    slug = re.sub(r'[^a-z0-9]+', '_', en.lower()).strip('_')
    children = [dict(id=f'application.{kind}.{key}', kind=kind, label=label, command=key)
                for kind, key, label in rows]
    return dict(id=f'application.group.{owner}.{slug}', kind='menu', label=en, label_zh=zh,
                children=children)


def _native_rows(rows):
    """Project old rows without mutating the reference tree used by saved shelves."""
    result = []
    pending = None
    for row in rows:
        key = row.get('command')
        if (row['id'] in cad_catalog.HIDDEN_ROWS or key in cad_catalog.REPLACEMENTS or
                key in cad_catalog.RETIRED):
            continue
        if row['kind'] == 'separator':
            if not pending or row.get('label'):
                pending = row
            continue
        if row['kind'] == 'menu' and row.get('children'):
            children = _native_rows(row['children'])
            if not children:
                continue
            row = dict(row, children=children)
        if key in cad_catalog.NATIVE_CAPTIONS:
            row = dict(row, label=cad_catalog.NATIVE_CAPTIONS[key])
        if pending and (result or pending.get('label')):
            result.append(pending)
        result.append(row)
        pending = None
    return result


def _attach_nurbs(roots):
    # A single primary command for each kernel action. Blender-only spline and
    # control-net operations stay reachable without a second competing loft, trim, etc.
    for name, groups in cad_catalog.SECTIONS.items():
        root = roots['modeling.' + name]
        native = _native_rows(root['children'])
        rows = []
        for index, (en, zh, keys) in enumerate(groups):
            section = f'application.section.{name}.{index}'
            items = []
            for key in keys:
                label, chinese, icon, _ = cad_catalog.ITEMS[key]
                items.append(dict(id='application.cad.' + key, kind='cad', command=key,
                                  label=label, label_zh=chinese, icon=icon))
            if name == 'surfaces' and keys[0] in {'cad_planar', 'cad_boolean_union'}:
                rows.append(dict(id=section, kind='menu', label=en, label_zh=zh, children=items))
            else:
                rows.append(dict(id=section, kind='separator', label=en if len(keys) > 1 else '',
                                 label_zh=zh if len(keys) > 1 else ''))
                rows.extend(items)
        rows.append(dict(id=f'application.original.{name}', kind='menu', children=native,
                         label='Blender Curves' if name == 'curves' else 'Blender Surfaces',
                         label_zh='Blender 原生曲线' if name == 'curves' else 'Blender 原生曲面'))
        root['children'] = rows

    # Preserve all unrelated dynamic groups and untouched provider rows.
    # The FX menu also captured the former curve-smoothing approximation.
    hair = roots['menubar.fx.nhair']
    hair['children'] = [dict(row, children=_native_rows(row['children']))
                        if row['id'] == 'maya.menubar.fx.nhair.modify_curves' else row
                        for row in hair['children']]
    create = roots['common.create']
    create['children'] = [_project_curve_tools(row) for row in create['children']
                          if row.get('command') not in cad_catalog.REPLACEMENTS]
    windows = roots['common.windows']
    editors = next(row for row in windows['children'] if row['id'] == 'maya.common.windows.modeling_editors')
    windows['children'][windows['children'].index(editors)] = dict(editors, children=[
        *editors['children'],
        dict(id='application.open_cad', kind='open_cad', label='CAD Tools', label_zh='CAD 工具'),
        dict(id='axismeld.curves.nurbs_proto', kind='nurbs_panel', label='NURBS Proto', icon='CURVE_NCURVE'),
    ])


def _project_curve_tools(row):
    if row['id'] != 'maya.common.create.curve_tools':
        return row
    return dict(row, children=_native_rows(row['children']))


def _sets(source):
    # Derive the five existing sets, keeping all module-owned roots. The captured
    # viewport footer is not a sixth module and should not leak into the bar.
    assigned = {'menubar.mash', 'menubar.cache', 'menubar.arnold'}
    common = set(SHARED) | assigned | {HELP}
    extra = {
        'MODELING': ('application.sculpt', 'application.geometry'),
        'RIGGING': ('application.drivers',),
        'ANIMATION': ('application.actions', 'application.pose', 'application.drawing'),
        'FX': ('menubar.mash', 'menubar.cache'),
        'RENDERING': ('menubar.arnold', 'application.compositing'),
    }
    return {role: (*SHARED, *(k for k in old if k not in common), *extra[role], HELP)
            for role, old in source.items()}


def install(catalog, providers):
    """Compose one private UI snapshot. Never rebuild trees in response to selection."""
    roots = _sets(catalog['sets'])
    by_id = {menu['id']: dict(menu, children=list(menu.get('children', ()))) for menu in catalog['menus']}
    for key, (en, zh) in EXTENSIONS.items():
        if key in by_id:
            raise ValueError('Duplicate application menu ' + key)
        node = dict(id=key, label=en, label_zh=zh, kind='menu', children=[])
        by_id[key] = node
    visible = set().union(*roots.values())
    if not visible <= by_id.keys():
        raise ValueError('Missing application root ' + repr(visible - by_id.keys()))
    _attach_shortcuts(by_id)
    for provider in providers:
        for owner, en, zh, rows in provider.contributions():
            if owner not in visible:
                raise ValueError('Unknown application menu owner ' + owner)
            by_id[owner]['children'].append(_group(owner, en, zh, rows))
    for key, topic in TOPICS.items():
        by_id[topic.owner]['children'].append(dict(id='application.native.' + key, kind='application_native',
                                                  topic=key, label=topic.en, label_zh=topic.zh))
    _attach_nurbs(by_id)
    from . import application_shortcuts
    application_shortcuts.attach(by_id)
    catalog['menus'] = tuple(by_id.values())
    return roots
