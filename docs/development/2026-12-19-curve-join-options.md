# 曲线、曲面连接与生成选项

Maya 2026 的 defaultRunTimeCommands.mel 将四个选项分别交给 attachCrvToolScript、attachSrfToolScript、filletCurveToolScript、fitBsplineToolScript 的模式 3。按本地菜单行和 RTC 成对识别，Attach Without Moving 不借用 Attach 的选项。保留原正文与快捷键，独立的选项操作不进入最近命令。

## 连接副本

编辑单个可写单用户静态物体，恰好两条同类型开放 Poly 或普通 NURBS 各选一个端点，或两张开放 NURBS 各选完整 U 起始/末尾列，V 向数量相同。仅处理匹配的材质、阶数、端点和采样设置。拒绝隐藏点、自动变形、形态键及高成本控制网。曲面要求至少三行，原生 editcurve.cc 的 is_u_selected 跳过首尾行。复制时列计数使用 char，V 不超过 127。禁止重合端点与不明确的曲面接边方向。

选项始终保留原件，在同一编辑物体内用 curve.duplicate 复制两张完整控制网，仅在副本恢复接边选择，再用 curve.make_segment 连接。结果按局部偏移放置并全选，零偏移与原件重叠。原生可能翻转控制网、重算节点和阶数，不承诺相切或跨物体焊接。若中途失败，只清理由本次复制且身份确定的样条并恢复原选区。若回滚不完整则明确提示并保留撤销。

## 圆角与拟合

物体模式下沿用 curve_fillet 的双 Poly 线段半径及原生 curve.axismeld_fit_bspline 的局部容差。选项附加仅对新结果生效的 U 采样，同时设置 Curve 和单条 Spline。采样不改控制点、半径或拟合容差，新数据未指定渲染采样时渲染继承该值。原物体和原材料保留。

四个入口均先保存原视图及输入，确认时复查，取消无写入。嵌套操作禁用独立撤销步，由外层操作统一撤销。待集中验收原件和结果选择、非单位权重、偏移、采样、来源变更拒绝与撤销。
