# W/E/R 保留 UV

[Maya 变换热盒](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-Basics/files/GUID-8BA1A3AA-4C44-4779-8B22-0AAE3627E8EB.htm)有保留 UV 操作，Blender 的[校正面属性](https://docs.blender.org/manual/en/latest/modeling/meshes/tools/tool_settings.html)还涉及颜色等数据。直接切场景开关会影响原有入口。本次仅增加当前 3D 视区 W/E/R 的 UV 选项，原生 BMesh 与 UV 模块保持不变。

- W、E、R 下方伴随菜单共享选择，默认关闭。只处理 Maya 预设下编辑网格的真实工具拖动。按键 G/R/S、脚本、宏、滑移、物体及 UV 编辑器不接管。保留子级继续灰显。
- 当前场景原本开启校正面属性时，以 Blender 场景设置为准，热盒说明作用范围。未启用的场景只对本次 Maya 工具拖动启用 UV 校正。无需改场景标志、活动贴图、接缝或保存流程。
- 复用 Blender 编辑器原有的面投影、插值权重、校正合并、原始面及撤销机制，仅处理受支持的 UV 层。多级雕刻位移和无目标 UV 的网格不参与。沿用原生保持连接选项。对混合选区逐网格判定。
- 用现有 ViewCache 持有视区布尔值，不扩展 .blend 布局。跟随工具切换，关闭视区后释放。只对实际创建校正数据的拖动发送更新并禁止以缺失会话条件的 F9 或重复命令重放。普通变换保持原路。
- 待验含三个入口、原生开关、非均匀网格、旋转缩放、已有顶点色和面角属性、多 UV、多网格、独显、取消和撤销。功能开发阶段不运行。
