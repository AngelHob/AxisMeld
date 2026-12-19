# 窗口 · 灯光编辑器

Maya 2026 的 WindowMenu.mel 与 defaultRunTimeCommands.mel 通过 OpenLightEditor 打开独立灯光管理界面。接入 maya.common.windows.rendering_editors.light_editor，命令 window.light_editor。保留 Arnold 同名入口、Blender 当前灯光数据页以及仅针对工作室照明的偏好页。

Blender 的 properties_data_light.py 提供单灯的原生属性。仓内没有逐灯集中编辑面板。对照 [Gaffer](https://github.com/gregzaal/Gaffer) 的[入口与许可](https://github.com/gregzaal/Gaffer/blob/master/__init__.py)，GPL-2.0-or-later，依赖自身操作器、偏好、HDRI 管理和更新模块。此处直接使用 Blender RNA 和已有属性表弹窗模式，无需引入插件、节点遍历或常驻刷新。

## 操作与边界

* 仅限来源 Maya 视区的物体模式。弹窗快照当前视层中的 Light 物体，按物体名和灯光数据名筛选、分页。打开时最多浏览前 50,000 个物体或收录 512 盏灯，截断时明示范围，可主动读取全层。菜单不扫描对象。只为当前页绘制单元格。名称或数据身份改变时旧行失效，重新打开刷新。关闭不写配置、不接管选择。
* 颜色与能量直接使用 Light.color、Light.energy，保留原生拾色器、单位、撤销和属性上下文。启用色温的颜色为色调，太阳光强度为 W/m²，其他为 W，不折算曝光或替换灯光节点。每次编辑即时生效，关闭保留已提交的修改。不是渲染层覆盖管理或其他渲染器的专用灯光编辑。
* 两个属性格分别声明 axismeld_light_cell='1'。配套的 interface_handlers.cc 单元格保护由公共层接入，只对有此标记的灯光颜色和能量屏蔽 Alt 向其它选中数据写入及跨行拖动。原生多选传播见 interface_ops.cc 中 OB_DATA_SUPPORT_ID 分支。未合入该保护前不可宣称单格编辑隔离已经成立。
* 共享灯光数据、库链接或覆盖、有动画或驱动的灯光数据，以及当前视区不可见的灯光均只读，保留原生完整属性页。共享使用者按数据块引用计算，单个对象跨场景引用仍遵循 Blender 原生语义。只在用户点击行内选择按钮时重新查询来源视区可选列表，按物体和灯光数据双重身份定位，不能按名称替补，不强行开启集合或解除隐藏。选择命令有独立撤销。

集中验收时关注多选 Alt 和纵向拖动、颜色弹出与撤销、色温和太阳光、共享只读、重命名失效、隐藏与局部视图、超过首批上限的检索。开发阶段未执行。
