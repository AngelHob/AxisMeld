# Windows 中的动画层和非线性动画

Maya 2026 defaultRunTimeCommands.mel 的 AnimLayerRelationshipEditor 打开 animLayerEditor，
CharacterAnimationEditor 打开 clipEditorPanel，TimeEditorWindow 另有独立编辑器。
Blender 使用活动物体的 NLA 轨道和非线性动画编辑器，不实现 Maya 层成员关系或角色剪辑转换。

- Windows → Relationship Editors → Animation Layers 绑定 window.animation_layers。
  在来源 3D 视图打开原生 Panel 弹层，直接调用层编辑器 Anim 页的 _animation_layers。
  仅使用已选活动物体，切换场景、视图层或活动目标后拒绝旧请求。保留无轨道提示及链接、
  覆写和微调时的只读门控。不选中其他物体、不创建轨道，不改侧栏、现有页签、浮窗和布局锁。
- Windows → Animation Editors 保留 Time Editor 的 editor.nla 和原 ID。给 Trax 原行新增
  editor.trax 别名，调用同一原生 NLA 新窗口。只有两个固定 RTC 都在同一菜单成功绑定时，
  顶部和热盒运行时才将两项合为“非线性动画（Time / Trax）”，工具架和目录仍可按原 ID 查找。
  新窗口始终沿用原来的窗口所有权与失败清理，不替换当前编辑器。不改变 Panels 的行为。
- 热盒沿用对象目标和编辑器释放保护。新弹层经窗口与区域校验后才显示。
  原生白名单精确配对行 ID。保留原始参考数据和配置，不添加长期状态。

独立窗口用例复用 R3 API，检查两侧运行时行、轨道目标变化与弹层退出、NLA 新窗归属及原布局。
