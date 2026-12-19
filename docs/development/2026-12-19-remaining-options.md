# 交换形态键的两个目标与镜像预览边界

Maya 2026 的 defaultRunTimeCommands.mel 把 SwapBlendShapeOptions 交给 performBlendShapeSwap 1。performBlendShapeSwap.mel 可以在 bsList 显式指定 blendShape 节点，节点选择不写首选项。Blender 一个网格只有一份 Key。复用正文的几何交换，齿轮允许指定同一选中网格内的两个目标，保留原活动键（可以是第三个键或基形），不模拟跨节点交换。正文的首目标仍锁定为活动键。

只在 modeling.deform 既有 Swap 行精确配对 SwapBlendShapeOptions。选项初始两栏为空，须明确选出两个不同且相对同一基形、同遮罩、未锁定、无人依赖的叶键。沿用本地单用户、可见单选、撤销、权重动画白名单及事务。窗口来源、活动键、基形、可用叶身份与遮罩要稳定。选定时记录双方坐标摘要，确认时重读并比对，拒绝非有限、空操作、过期或绕开窗口。只写两组坐标，动画和驱动仍使用原通道，驱动后的外观会随几何交换而改变。

performUnmirrorSmoothProxy.mel 的 assembleCmd 把正负 X/Y/Z 六方向传给 polyUnmirrorSmoothProxy。smooth_proxy.py 的预览只关镜像修改器的视图显示，未按有向半空间重建源网格。关闭后的轴选择没有对应可见结果，故保留现有直接入口及灰色齿轮，不改未选中的预览对象。

待集中实窗检查两份菜单映射、空确认、过期坐标拒绝、非活动键对交换、权重与驱动保留、未选物体不变。
