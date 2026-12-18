# 面法线翻转并传播

Maya 2026 的 contextPolyToolsFaceMM.mel 第 117 行直接执行 polyNormal 的 normalMode 4，performPolyNormal.mel 第 76 行也对应此模式。[Autodesk 示例](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-Tech-Docs/CommandsPython/polyNormal.html) 仅改变种子所在壳。保留已有 Reverse 与 Conform。新增 normals.reverse_propagate 对应 mesh.axismeld_reverse_propagate，单次 EXEC 与原生撤销，不产生构造历史。

限定普通视图、单个本地可写单用户网格、面域。以所有选面为必须翻转的种子，沿共享边广度遍历。相邻面原先共边同向时翻转标志相反，原先共边反向时标志相同。遇到边界止步，不跨单点接触。含隐藏元素、非流形点或边、重复面、退化法线、互斥种子或不可定向环时在写入前拒绝整批。无种子的壳不参与。按顶点缓存流形判定，避免重复扫描高价点。

只在全部壳预检成功后，临时采用 BM_face_select_set_noflush 扩展需翻的面标志，不做真实选区刷新，不触碰点边、活动面和历史。复用 editmesh_tools.cc 原有 reverse_faces、flip_multires 和自定义角法线重编码，在通知刷新前还原标志。沿用 BMesh 原生面环反转保留角数据及其顶点对应关系，不新建或重写 UV 层。无新增持久数据。

待集成关注单壳多种子、混向相邻面、无关断开壳、隐藏和非流形拒绝、角数据与自定义法线对应，以及单步撤销重做。
