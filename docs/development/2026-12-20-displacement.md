# R298 · 选中网格的位移修改器预览

Maya 2026 的 hotkeySetup.mel 第 374 行将 Alt+3 指向位移显示，defaultRunTimeCommands.mel 第 21627–21633 行注册 ToggleDisplacement。参照 [Smooth Mesh](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Customizing/files/GUID-FF35F773-1FC0-4EBA-A64C-6199375F489A.htm)，本入口仅切换 Blender 已有 Displace 的视口开关。它属于物体，会影响显示此物体的各视口及实例并随工程保存。保留原渲染开关、细分、材质、原始网格及转换命令，不预览材质置换，不创建修改器。

仅 Maya 预设及布局的三维窗口、物体模式、停播且支持撤销时接键。以当前视层的实际选区和可选范围为准，略过不可见、不可选、相机过滤、非网格和无位移项。可见目标出现库链接、覆盖、只读、跨场景共用或受控开关即拒绝整批。沿用 cache_view 的动画路径检查，保守拒绝 NLA 轨道和调整模式。缺少目标时让键。

执行时重取选区，沿用 context_history 的批量逐项取反与失败回滚。各修改器独立反转，目标和开关不变时再按一次可恢复原混合状态。不保存选择缓存、不创建计时器，撤销由单一内部操作器负责。快捷键、别名及翻译由上游接线。
