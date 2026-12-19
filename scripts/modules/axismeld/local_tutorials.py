# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local, read-only lessons for the AxisMeld viewport."""

import bpy
from bpy.props import EnumProperty

from .commands import PRESET_NAME
from .hotkey_keyboard import binding_command
from .keymap import command_targets


ROOT = 'maya.menubar.help.interactive_tutorials'
ROWS = {
    ROOT + '.basic_skills': 'BASIC',
    ROOT + '.intro_to_modeling': 'MODEL',
    ROOT + '.intro_to_animation': 'ANIM',
    ROOT + '.intro_to_lighting_and_shading': 'LIGHT',
    ROOT + '.view_all_interactive_tutorials': 'INDEX',
}
_TITLES = {
    'INDEX': ('All', '全部'),
    'BASIC': ('Basics', '基础'),
    'MODEL': ('Modeling', '建模'),
    'ANIM': ('Animation', '动画'),
    'LIGHT': ('Lighting', '灯光与着色'),
}
# Scope is the mode of the exercise, independent of where the Help menu was opened.
_LESSONS = {
    'BASIC': (
        ('Object Mode',
         ('Select and frame', '选择与聚焦'),
         ('Choose Select in the toolbox. Click an object in the viewport.',
          '在工具箱启用选择工具，在视区点选物体。'),
         ('Frame the selection, then frame all to see its surroundings.',
          '聚焦所选物体，再显示全部，比较两次取景的范围。'),
         (('tool.select', 'Select', '选择'), ('view.focus_selected', 'Frame Selected', '聚焦所选'),
          ('view.frame_all', 'Frame All', '显示全部'))),
        ('Object Mode',
         ('Navigate a free view', '调整自由视图'),
         ('Drag in the viewport to orbit, pan or change the distance.',
          '在自由视图中拖动，分别练习环绕、平移和拉近拉远。'),
         ('Watch the grid and axis indicator. Object coordinates stay fixed.',
          '观察网格和轴向指示器。物体的变换数值应保持不变。'),
         (('view.orbit', 'Tumble', '环绕'), ('view.pan', 'Track', '平移'), ('view.dolly', 'Dolly', '推拉'))),
        ('Object Mode',
         ('Switch tools', '切换工具'),
         ('With an object selected, switch tools without dragging.',
          '保持物体选中，依次切换工具，先不要拖动。'),
         ('With gizmos visible, compare the arrows, rings and scale handles.',
          '打开操纵器显示后，比较位移箭头、旋转环和缩放柄。'),
         (('transform.move', 'Move', '移动'), ('transform.rotate', 'Rotate', '旋转'),
          ('transform.scale', 'Scale', '缩放'))),
        ('Object Mode',
         ('Explore the hotbox', '浏览热盒'),
         ('Hold the hotbox shortcut over the viewport. Find the View menu.',
          '将指针放在视区中，按住热盒快捷键，找到视图菜单。'),
         ('Move away from commands before releasing to close without choosing.',
          '先将指针移出命令项再松开，关闭热盒而不选择命令。'),
         (('hotbox.open', 'Hold for Hotbox', '按住显示热盒'),))),
    'MODEL': (
        ('Object Mode',
         ('Start with a mesh', '从网格开始'),
         ('Use a practice scene. Select one editable mesh in Object Mode.',
          '在练习场景的物体模式中，选中一个可编辑网格。'),
         ('Enter component editing. Look for Edit Mode in the viewport header.',
          '切换到组件编辑，确认视区标题栏显示编辑模式。'),
         (('selection.toggle_component', 'Object / Component', '物体 / 组件'),)),
        ('Mesh',
         ('Choose a component', '选择组件'),
         ('Switch between vertices, edges and faces on the same mesh.',
          '在同一网格上切换顶点、边和面。'),
         ('Finish in Face mode and click one visible face with the Select tool.',
          '最后切到面模式，用选择工具点选一个可见面。'),
         (('selection.vertex_mode', 'Vertex', '顶点'), ('selection.edge_mode', 'Edge', '边'),
          ('selection.face_mode', 'Face', '面'))),
        ('Mesh',
         ('Grow a region', '扩展选区'),
         ('Start from a face inside a larger patch of connected faces.',
          '从一片相连面的内部选一个面。'),
         ('Grow once to include neighbors. Shrink to remove a boundary layer.',
          '扩大一次以纳入相邻面，再缩小一次以移除边界一圈。'),
         (('selection.grow', 'Grow', '扩大'), ('selection.shrink', 'Shrink', '缩小'))),
        ('Mesh',
         ('Inspect the surface', '查看网格表面'),
         ('Compare wireframe and shaded views of the same selection.',
          '在同一选区比较线框和实体显示。'),
         ('Return to Object Mode. Display changes do not add or remove faces.',
          '切回物体模式。显示方式的切换不会增删面。'),
         (('view.wireframe', 'Wireframe', '线框'), ('view.shaded', 'Shaded', '实体'),
          ('selection.toggle_component', 'Object / Component', '物体 / 组件')))),
    'ANIM': (
        ('Object Mode',
         ('Locate the current frame', '查看当前帧'),
         ('Open a practice scene with animation. Note the current frame.',
          '使用有动画的练习场景，记下当前帧。'),
         ('Compare the frame number with the playhead on the time slider.',
          '对照时间滑块上的播放头和当前帧数值。'), ()),
        ('Object Mode',
         ('Step one frame', '逐帧查看'),
         ('In the viewport, move forward one frame and then back.',
          '在视区向后走一帧，再回到上一帧。'),
         ('The playhead should return to the frame you noted.',
          '播放头应回到刚才记下的帧。'),
         (('time.next_frame', 'Next Frame', '下一帧'), ('time.prev_frame', 'Previous Frame', '上一帧'))),
        ('Object Mode',
         ('Follow keyframes', '按关键帧跳转'),
         ('Find a section with several visible key marks on the timeline.',
          '在时间轴上找一段有多个可见关键帧标记的区间。'),
         ('Compare a jump to the next key with a single frame step.',
          '比较跳到下个关键帧和只走一帧的差别。'),
         (('time.next_key', 'Next Key', '下一关键帧'), ('time.prev_key', 'Previous Key', '上一关键帧'))),
        ('Object Mode',
         ('Preview playback', '预览播放'),
         ('Find the playback range. Start playback, then pause it.',
          '查看播放范围，启动播放后再暂停。'),
         ('Use the time slider to return to the original frame.',
          '用时间滑块回到最初记下的帧。'),
         (('time.play_pause', 'Play / Pause', '播放 / 暂停'),))),
    'LIGHT': (
        ('Object Mode',
         ('Compare viewport shading', '比较视区着色'),
         ('Use a practice scene with materials and lights. Note the shading mode.',
          '打开有材质和灯光的练习场景，记下视区的着色模式。'),
         ('Start in Solid mode and look at the shape of a surface.',
          '先用实体模式观察表面形状。'),
         (('view.shaded', 'Shaded', '实体'),)),
        ('Object Mode',
         ('Preview a material', '预览材质'),
         ('Choose Material Preview in the viewport. Allow shaders time to load.',
          '在视区选择材质预览，等待着色器加载。'),
         ('Compare material colors and reflections with the Solid view.',
          '对比材质颜色和反射与实体模式的差别。'),
         (('view.material_preview', 'Material Preview', '材质预览'),)),
        ('Object Mode',
         ('Use scene lights', '使用场景灯光'),
         ('Stay in Material Preview and enable scene lights.',
          '保持材质预览，启用场景灯光。'),
         ('Compare shadows and highlights. The result depends on existing lights.',
          '比较阴影和高光。实际效果取决于场景中已有的灯光。'),
         (('view.scene_lights', 'Scene Lights', '场景灯光'),)),
        ('Object Mode',
         ('Return to your view', '恢复观察方式'),
         ('In the shading popover restore the original Scene Lights setting.',
          '在着色弹窗中把场景灯光开关恢复到最初状态。'),
         ('Restore the original shading mode. You do not need to render.',
          '切回最初的着色模式，无需启动渲染。'), ())),
}

_resume = {}
_STEPS = tuple((f'PAGE_{i}', str(i), '') for i in range(1, 5))
_TOPICS = tuple((key, names[0], '') for key, names in _TITLES.items())


def _bindings(context):
    """Read the merged maps once, without retaining any RNA pointers."""
    config = context.window_manager.keyconfigs.user
    result = {}
    if not config:
        return result
    wanted = {}
    for lessons in _LESSONS.values():
        for scope, _, _, _, commands in lessons:
            for key, _, _ in commands:
                for name in command_targets(key):
                    if name in {scope, '3D View', '3D View Generic', 'AxisMeld Hotbox'}:
                        wanted.setdefault(name, set()).add((scope, key))
    for km in config.keymaps:
        if km.name not in wanted or km.is_modal or km.region_type != 'WINDOW':
            continue
        for item in km.keymap_items:
            if not item.active or item.type == 'NONE':
                continue
            command = binding_command(km, item)
            if not command:
                continue
            for scope, key in wanted[km.name]:
                if command.id == key and (text := item.to_string()):
                    result.setdefault((scope, key), set()).add(text)
    return result


def _zh(context):
    return context.preferences.view.use_translate_interface and bpy.app.translations.locale in {'zh_CN', 'zh_HANS'}


class AXISMELD_OT_local_tutorial(bpy.types.Operator):
    bl_idname = 'axismeld.local_tutorial'
    bl_label = 'AxisMeld Interactive Tutorials'
    bl_options = {'INTERNAL'}

    topic: EnumProperty(items=_TOPICS, options={'HIDDEN', 'SKIP_SAVE'})
    step: EnumProperty(items=_STEPS, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME

    @classmethod
    def description(cls, context, properties):
        return ('打开本地分步练习，查看当前绑定。不会自动操作场景。' if _zh(context) else
                'Open local exercises with current bindings. No scene actions run automatically.')

    def invoke(self, context, _event):
        self._keys = _bindings(context)
        self._previous = self.topic
        self.step = _resume.get(self.topic, 'PAGE_1')
        zh = _zh(context)
        return context.window_manager.invoke_props_dialog(
            self, width=530, title='AxisMeld · 本地交互教程' if zh else 'AxisMeld · Local Tutorials',
            confirm_text='记住此步并关闭' if zh else 'Remember Step and Close', translate=False)

    def check(self, context):
        if self.topic != self._previous:
            self._previous = self.topic
            self.step = _resume.get(self.topic, 'PAGE_1')
        return True

    def draw(self, context):
        layout = self.layout
        zh = _zh(context)
        if self.topic == 'INDEX':
            layout.label(text='选择课程，关闭窗口后在 3D 视区练习。' if zh else
                         'Choose a course. Close the guide to practice in the 3D View.', translate=False)
            for topic, lessons in _LESSONS.items():
                page = int(_resume.get(topic, 'PAGE_1')[-1])
                text = f'{_TITLES[topic][zh]}   {page}/4    {lessons[page - 1][1][zh]}'
                layout.prop_enum(self, 'topic', topic, text=text, translate=False)
            return
        row = layout.row(align=True)
        for topic, title in _TITLES.items():
            row.prop_enum(self, 'topic', topic, text=title[zh], translate=False)
        row = layout.row(align=True)
        for key, number, _ in _STEPS:
            row.prop_enum(self, 'step', key, text=number, translate=False)
        scope, title, exercise, result, commands = _LESSONS[self.topic][int(self.step[-1]) - 1]
        box = layout.box()
        mode = (('Object Mode', '物体模式') if scope == 'Object Mode' else ('Edit Mesh', '网格编辑'))[zh]
        box.label(text=f'{mode}   ·   {title[zh]}', icon='VIEW3D', translate=False)
        box.label(text=exercise[zh], translate=False)
        box.label(text=result[zh], translate=False)
        for key, en, cn in commands:
            matches = self._keys.get((scope, key), ())
            if len(matches) == 1:
                binding = next(iter(matches))
            elif matches:
                binding = '多个绑定，请查看键位设置' if zh else 'Multiple bindings · see Keymap'
            else:
                binding = '未找到启用的绑定' if zh else 'No enabled binding found'
            row = layout.row()
            row.label(text=cn if zh else en, translate=False)
            row.label(text=binding, translate=False)
        layout.label(text='关闭后到 3D 视区练习。再次打开本课可继续。' if zh else
                     'Close to practice in the 3D View. Reopen this course to resume.',
                     translate=False, icon='INFO')

    def execute(self, context):
        if self.topic in _LESSONS:
            _resume[self.topic] = self.step
        return {'FINISHED'}


classes = (AXISMELD_OT_local_tutorial,)
