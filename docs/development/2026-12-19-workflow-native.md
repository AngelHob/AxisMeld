# 热盒专业菜单集的原生入口

沿用 2026-12-15-menu-sets.md、2026-09-17-rigging-workspace.md 的真实顶栏目录。调用者在原 3D 视区从固定目录重新取得 _menu_nodes 的原始父节点，传给 hotbox_workflow_native.available(context, node, options=False) 和 run(context, node, options=False)。本模块不接收热盒 JSON 作为命令，不存 RNA 引用，不查找其他视区，不设置主菜单集。运行前重新求取目标和原生 poll。未知类型、失效上下文、外来 ID 和无对应选项的请求均拒绝，尤其不能退回执行主体。

- native 限专业目录里已有动画键、播放和渲染输出。原播放开关、JACK 禁反播与序列场景条件由顶栏和热盒共用。单帧不启用写盘，动画走原生渲染，混缩保留文件选择，播放沿用渲染播放器设置。只允许固定界面锁定属性。不开放 File、Help 和任意 RNA。
- skin_weight 复用 context_error，主体显式指定和顶栏相同的默认参数。只有匹配的 skin_weight_options 才走原生选项弹窗。子操作负责撤销。
- rigging_native 抽出顶栏已有宿主和上下文判断，复用真实菜单及 Weight Paint 切换。animation_native 使用 workflows.animation.NATIVE_MENUS 中允许的原生宿主。engine_selector 打开原顶栏 Render Using 菜单，读取可用引擎，打开时不切换引擎。
- native_group 仅提供已在工作区审定的非 UV 分组，已有 include 不扩为整份源菜单。原生子项保留自身 poll 和参数，不接受脚本指定操作器或参数。按需加载 bpy 和 bl_ui。

保留现有顶栏绘制和注册。调用方在关闭热盒后派发，保留子操作器状态，不登记可重复历史。集中阶段待验包括播放中的重复 Play、反播、权重主体与选项分离、姿态及绑骨上下文、引擎选择与真实渲染输出的进入和取消、错误 ID 和菜单来源。开发阶段不执行。
