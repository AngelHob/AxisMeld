# 面独显中的真实副本与只读取样

交付分两个增量。第一份供 Workbench 实体和场景深度，第二份仅开放两个只读吸管。依赖 ED_axismeld_masked_copy.hh 的 copy_candidate、copy_mask 和 copy_revision。历史、登记与变换吸附分别由对应模块负责。本方案不改变 Base、Object 局部位、共享 Mesh、材质、原件编辑权限及文件数据。

## 绘制

1. 沿用当前 draw_axismeld_isolate_begin 的原件检查和 drawing_mask，包括 SELECT_OBJECT 与 SELECT_OBJECT_MATERIAL。新增的 DrawMasked 仅由明确支持的循环返回。普通对象、无会话、编辑 ID、仅活动物体深度和外部回调均保留既有规则。候选需无局部位，去掉局部视图的 View3D 临时浅拷贝再次检查原生可见性，保留类型、用户过滤、局部集合、隐藏与选择限制。
2. 仅在直接对象提交时验证副本实体、模式、非实例、非选中、无前置、无 GPU 细分或替代网格及 ED 身份拓扑。检查不通过则跳过，不进入无过滤分支。普通求值 Mesh 也可有 geometry_set_eval，不能仅凭非空排除。只在同步该对象时临时切到其独立批次代理，矩阵和资源句柄沿用本体。原件全闭包快速路径必须仍能受理副本。单独记录 64 位副本修订以重置 Workbench 历史，不改变书签会话号。
3. 代理共享常规提取后的 VBO。用副本自身角三角形、原生面范围、材质索引、角边和角点重建 IBO。面闭包不含松散边点，无效槽按原生钳位，保留稀疏空材质槽。仅缓存到本次 DRWContext 结束，避免多窗互串。选中轮廓的邻接线、阴影、透视穿透、重拓扑等不在支持范围。

## 取样

ED_view3d_give_base_under_cursor 同时被 object_modes 和数据块吸管调用，ED_view3d_give_object_under_cursor 还供 object_add、object_relations、view3d_dropboxes 使用。材料槽接口还服务于 object_relations 的赋材质。热盒用 nearest_selectable 入口。保留以上原签名和行为。只为 eyedropper_datablock 与 eyedropper_color 的 Cryptomatte 调用新增显式采样入口，用独立过滤枚举将权限传到该次 DRW 选择循环，GPU 查询周期仍包在 mixed_bones_object_selectbuffer 内。只反查实际命中的 ID，检查原 Base 除局部位外仍可选、身份有效；不授予通用选中资格。

## 验收边界

离线检查只证明候选可解析和调用闭环。宿主需对照两个独显区域和完整区域，移动、负缩放副本，前景显示与排除面下放置后景，验证实体与两种吸管、深度、线叠加、空槽、凹面、松散元素、同帧 X-Ray、重做、主对象无关点击及热盒。验证双后端和临时关系退出。编辑 ID 维持原有非编辑前景策略。
