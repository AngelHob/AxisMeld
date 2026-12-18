# Shift 右键从物体进入雕刻

Maya 2026 的 defaultRunTimeCommands.mel 第 10471–10481 行先切换 Sculpt 工具，选项再开工具属性。此处只提供 Blender 的进入雕刻和当前笔刷设置。使用 sculpt.sculptmode_toggle，优先沿用已有雕刻笔刷，不替换自选笔刷、调整参数或落笔。只有无笔刷且无已有资产引用时可用 sculpt_brushes 的 Essentials Draw 兜底。已有非笔刷工具或不兼容笔刷时保守拒绝。选项先检查并在切换成功后使用 space_axismeld_dock.menu_panel 的 TOOL 页，遵守布局锁与独立停靠。已有雕刻模式内的各笔刷命令不变。

sculpt_ops.cc 的 object_sculpt_mode_enter 会初始化已有 .sculpt_face_set 中的未设置编号，并按 ME_SCULPT_DYNAMIC_TOPOLOGY 自动重入动态拓扑或改写标志。paint.cc 的 BKE_object_sculpt_use_dyntopo 只看当前运行时 BMesh，物体模式不够。必须先读取由主线提供的只读 Mesh.axismeld_dyntopo_pending。缺接口、有标志、有面组属性、修改器、形态键或非本地单用户网格都拒绝。只处理有面的实心或材质可见网格，沿用 object_modeling_targets 的唯一已选活动目标或空选择捕获目标规则。

allowed 只读。run 捕获原选择与活动项，必要时临时选择指定物体，进入前再次核验。切换、笔刷或工具页失败时先退出本次雕刻，再还原活动项与选择。异常恢复失败报告并返回 FINISHED，为外层保留撤销。原生进入模式自身可能初始化绘画设置和工作区工具，不自建自定义画笔，不手写网格或跨模式保留 BMesh。接口不创建操作器，传入的外层操作器负责目标令牌、撤销和用户报告。

待集中验证空选与单选、锁定侧栏、原有自选笔刷、缺失默认资产、动态拓扑退出后重入拦截、面组保护、失败回滚及首笔撤销。本轮仅开发。
