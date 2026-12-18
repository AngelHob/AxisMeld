# Maya 视窗 4、5、6、7

依据本机 Maya2026/scripts/startup/hotkeySetup.mel:375–378、namedCommandSetup.mel:334–353、defaultRunTimeCommands.mel:19891–19921、19953–19975、20000–20021。Maya 的 6 设平滑显示、显示纹理与默认灯，7 只设全部灯光。保留现有 4 线框、5 实体及其命令的原行为，5 不覆盖用户选择的实体颜色来源。

6 为固定 view.material_preview，仅当前 3D 视窗设 MATERIAL、use_scene_lights=False。重复按不重建模式。仅允许 EEVEE 和 Cycles 工程，后者 intern/cycles/blender/addon/__init__.py:47 声明 bl_use_eevee_viewport，view3d_draw.cc:1838–1850 的 ED_view3d_engine_type 为 MATERIAL 选择 EEVEE。Workbench 不提供 MATERIAL（rna_space.cc:1773–1790），其他引擎不推断。面独显依赖 SOLID，命中当前面范围时拒绝切换。保留 Scene World、渲染通道、工作台颜色、场景及引擎配置。材质预览使用 Blender 节点和已有环境，可能首次编译着色器；无图像节点、非综合通道、无灯或环境过亮时不保证与 Maya 观感一致。此键不绑定 Hardware Texturing 复选行，避免把单向命令伪装成可逆开关。

7 直接使用已有 view.scene_lights，材质预览开 use_scene_lights，已经打开的受支持渲染视窗沿用 use_scene_lights_render。保持现有灯光菜单和热盒语义，任何按键均不设 RENDERED、不改引擎、不启动渲染操作。7 在实体和线框下不切模式。

仅插入非模态 3D View / VIEW_3D / WINDOW 的裸 SIX、SEVEN；不移除原生或其他编辑器事件，已有同键项排在前面。Industry Compatible 的多机位裸数字在序列编辑器（industry_compatible_data.py:1921–1926），不参与。拒绝的上下文继续传递事件。沿用用户改绑、注销与冲突提示，运行期插件情况未实测。

在隔离主视窗按 4 → 5 → 6 → 7 → 6 → 5，验证模式和场景灯光状态，并保持实体颜色、场景世界、已渲染灯光选项和渲染引擎不变。键图检查覆盖保留已有键、改绑、禁用和序列编辑器。多窗、面独显和其他引擎归 L02、L03。
