# R121 多边形放置的对象变换

沿用 2026-12-20-polygon-placement 的提交契约。axismeld.m3_polygon_extra 增加隐藏且不继承的 use_placement、placement_location 与 placement_rotation。仅允许明确传入 SOCCER_BALL、PLATONIC、PIPE、HELIX 的非选项调用启用。两个三分量向量均需显式提供且有限，位置是世界中心，旋转是 XYZ 欧拉弧度。默认零向量不能替代漏传参数。混用选项框或错误类型时取消，不回落到游标。

尺寸由既有几何参数表达，保持物体单位缩放。调用方在写 RNA 前判断范围，正十二面体显式使用 DODECA 和 RADIUS。螺旋的 wire 为截面半径，保持半径和圈间净距保护。几何与拓扑仍由 _build 处理。_link 在新物体链接前设置位置及方向，沿用已有选择、活动项和失败清理。放置路径不读写游标。保留默认创建、选项来源核对与 REGISTER / UNDO，不额外推送撤销。

后续集中核对四类物体的倾斜放置、连续创建与重做，显式零位置及零旋转、漏参或非有限值拒绝、普通游标创建和其它形状不受影响。
