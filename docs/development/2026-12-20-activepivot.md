# XYZ 数值栏的网格活动元素轴心

相对旋转和缩放新增 ACTIVE_ELEMENT。BMesh Python 的 select_history.active 仅返回末项，故按 bmesh_marking.cc 的 BM_select_history_active_get 补上活动面规则。末项是点或边时采用该点或边。末项是面或历史为空时优先采用已选活动面，否则仅允许有效末面。无有效来源、末项已失效、隐藏或未选时停止输入，不降级到中点或物体原点。

按 BM_editselection_center 在编辑网格局部取点本身、边两端中点或 BMFace.calc_center_median()，再按 calculateCenterActive 用活动编辑物体矩阵得到统一世界轴心。多网格只在活动编辑物体本身有选区时开放，不从其他物体猜来源。沿用原世界增量到各网格局部矩阵的换算与回滚。

重绘只查已有目标列表。聚焦和提交时在原选点快照上附加活动物体、BMesh、历史末项、活动元素和组成顶点的会话身份与中心，不保留 BMesh 引用，不写元素索引，不清理历史。换活动项即使位置相同也放弃旧草稿。移动、已有轴心、局部视图、比例编辑和镜像限制保持。各自原点依赖 transform_convert_mesh_islands_calc 的原生分岛及中心计算，当前 Python 无直接等价接口，本次不开放。

待验点、边、不规则面、无历史但有活动面、同一选区替换活动项、多物体不同矩阵、无来源拒绝及撤销。
