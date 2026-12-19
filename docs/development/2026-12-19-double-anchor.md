# R57 · Shift 双击规则环的两端

在 editmesh_select.cc 的 edbm_select_loop_invoke 之前插入 pick.cc.inc。需要 UI_axismeld_dock.hh、BKE_global.hh、DNA_userdef_types.h 和 BLI_string.hh。调用方仅在 extend 且非 toggle、非 deselect、非指定索引重放时尝试，返回 false 原样走原生 loop 路径。

industry_compatible_data.py 的 Shift 单击为 toggle，首次点击新元素后 EDBM_select_pick 将其追加到 bm->selected。双击只接受与当前真实拾取相同的历史尾项，紧邻前一项就是起点。二者必须都可见、已选、同域、不同，面模式还须与 act_face 相符。首击去选、框选无历史、历史有断层、第二击落到其他元素均不猜测。Ctrl 双击是原生去选，首击不能保证追加命中记录，保留原生。Ctrl+Shift 按下仍走最短路径。

仅主 Maya 布局及预设、单一活动编辑物体与单域，拒绝本地视图、组件独显和拾取约束。普通深度拾取调用 EDBM_unified_findnearest。透视穿透显示下同坐标重拾可能触发循环和未选优先，因此仅在 X-Ray 下复用其对应单域 EDBM_*_find_nearest_ex，关闭两项偏置。历史与拾取证据矛盾即回退，不更改选区、历史、活动面或模式。返回的指针仅供本次同步调用。
