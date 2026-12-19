# 所选物体的静态变换通道

Maya 2026 的 startup/defaultRunTimeCommands.mel 中 DeleteStaticChannels 调用 performDeleteStaticChannels false。others/performDeleteStaticChannels.mel 默认层级 none，实际执行 delete -staticChannels。只接 Edit → Delete by Type → Static Channels 正文。保留 Options 灰格、Channels 和 Delete All 的现状。顶栏和热盒沿用 edit_by_type 的源视图、松键保护、确认与全局撤销。

Blender 的 clean_fcurve（keyframes_general.cc）按阈值清键，无法证明整条曲线恒定。直接用原生 ActionChannelbag.fcurves.remove（rna_action.cc、animrig/intern/action.cc），不重新采样，不改通道当前值，不删除动作或槽。仅当本地原值、当前求值、每个键与两侧手柄的纵坐标精确相等时才考虑删除。限定有序有限的常量、线性或贝塞尔键和恒定外推。原生移除会一并去掉变空的通道组，确认窗显示物体、通道与空组数量，并说明动作自动范围可能缩短。

最多选 32 个本地物体。仅无父级、无约束和物理驱动的普通单场景物体。只看位置、欧拉旋转和缩放的独立 XYZ 标量。动作要求单用户、单槽、单层单关键帧条带，排除驱动、NLA、循环动作、无法判明的路径、采样和修饰。保护隐藏、静音或锁定的通道与组。每条最多 4096 键，所有者超预算不处理。菜单只预判来源，实际点击才逐键检查。沿用 scale_keys.channel 的原始快照，二次确认重新比较选择、场景时间、动作槽、组和候选曲线。任何源变化均取消，原生调用若异常中断，已成功移除的部分仍留一次撤销。

待集中手验：混合恒定与起伏轴、同值但弯手柄、共享动作与锁定轴、确认中改源，核对撤销恢复通道与空组。
