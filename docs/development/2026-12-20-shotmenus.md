# R822 Visualize 菜单的网格动作快照

顶栏和空格热盒的动画工作流都读取 build_workspace_menubar。仅在 menubar.animation.visualize 的两个现有叶节点和创建行的附属选项格上提供 action。按 Maya 参考 ID 和运行时命令同时匹配。保留原路径、行序、分隔标题及姿态 Motion Paths 入口。失配时不自动追加到别处。

- create_animation_snapshot 对应 AnimationSnapshot，路由 animation.create_snapshot。
- create_animation_snapshot.options 对应 AnimationSnapshotOptions，路由 animation.create_snapshot.options。只在已有父行与参数格均匹配时接入，不以正文兜底。
- update_snapshot 对应 UpdateSnapshot，路由 animation.update_snapshot。标明只更新暂停的所选副本。

menubar_actions 使用纯值元数据，加入 OBJECT_WINDOWS 和 ACTION_OPTIONS，运行时才加载 animation_snapshots。顶栏经 menubar_runtime.editor_stamp 核对来源与动作对象，热盒经 hotbox_workflow 的父子绑定和实时可用性检查，沿用既有关闭和派发。三个命令各自进入已实现的确认对话框，正文和参数格都不在点击时直接生成数据。修改菜单的求值开关、总注册、翻译和工作流许可表由主线整合。
