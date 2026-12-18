# 创建多边形的单次手势参数

Maya 2026 defaultRunTimeCommands.mel 的 CreatePolygonToolOptions 设置 polyKeepFacetsPlanar 并开工具属性，polyCreateFacetValues.mel 提供 maximumNumberOfPoints 等参数。AxisMeld 沿用原 mesh.axismeld_create_polygon，保留经过三维游标的视图平面、首次主动点按、点回起点闭合、Enter 确认和 Esc 放弃。参数只应用于本次手势，不切用户工具，不保存偏好，不启用额外快捷键。

mesh.create_polygon.options 打开参数窗。确认时按 menubar_runtime 原视区令牌重新定位，并核对目标集合，启动同一个原生交互。外层只负责启动，不添加撤销步。Q/W/E/R 继续使用原生手势已有的三点以上确认、少于三点丢弃规则。限制点数时仅对已点击提交的角点计数，3–512 点达到上限用原生手势确认，鼠标悬停不计数。提前手动结束仍有效。

placement 默认为 VIEW。XY/XZ/YZ 取过游标的世界坐标平面，用原生视图射线求交。SURFACE 在确认时按角点像素调用 Blender 面吸附，限定同一个可见网格对象，所有点都必须命中。只投射角点，不做贴面细分；点可能不共面，预览仍为屏幕线框。遇到缺失命中、无效投影、重复或退化角点在创建数据前取消。reverse 反转面环和对应边，保留顶点编号。原有视图平面不启用任何射线吸附。无需更改通用手势、场景吸附配置和已有创建热键。

待集中实机验收。三点自动闭合，四点时切工具，取消未满三点，反向后顶点编号不变，侧视平行平面拒绝，表面命中与落空分别处理，默认入口不继承选项。
