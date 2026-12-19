# R15 通道盒可见性边界与复制到其他选中物体

现有 Visibility 直接反向显示 Object.hide_viewport。rna_object.cc 中它是所有视窗
共用的可动画禁用位。rna_object_api.cc 的 hide_set 则改当前视图层的 BASE_HIDDEN，
没有可沿用的属性动画路径。layer.cc 中不可选择的 Base 会清除 BASE_SELECTED。
两者都会影响原目标集合，无法保证像 XYZ 一样操作后保留选区。保留原控件，不把它
纳入批量、属性剪贴板和变换设帧，也不改 hide_render。

Maya 2026 startup/generateChannelMenu.mel 第 167 行的 Duplicate Values 调用
others/copyAttrValues.mel，以当前通道盒显示的对象为源。仅在通道盒上半区的编辑菜单
补充分量值复制，使用活动物体的高亮可见变换行。直接传给其他已选物体，按 RNA 属性和
分量匹配。无历史节点、连接或驱动复制，不改源、不读写通道剪贴板。保留已有粘贴、
骨骼和右键操作。层编辑器和 Edit Keys 不变。

只在开菜单和执行时准备数据。限物体模式，本地可编辑、可选且可见的多选，拒绝
链接、覆盖、播放、微调和非有限源值。用现有来源及选择签名附加当前帧、子帧、
高亮通道、源数值和自动设帧选项，确认时重新求值比较，过期即取消。复用已有
channel_actions.apply 的 PASTE 分支与结果报告，按锁、驱动、动作保护跳过，
兼容自动设帧和单步撤销。没有额外常驻控件或存储。

待验 channel_duplicate_values 用独立物体记录源值变化、目标切换、局部锁、驱动、
未高亮分量、选择和剪贴板保留。另验中文菜单、撤销与自动关键帧。
