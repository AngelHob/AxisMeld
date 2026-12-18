# 建模菜单优先复用原生操作

基线 67f2c3976a6，先完成[第一阶段](2026-12-18-ui-then-modeling.md)再按原生能力接入。目标是让有明确目标的灰色命令在正确的选择下可用，原菜单 ID、快捷键、独立 Blender 变体和未适配选项保持可达。不增加几何算法、场景格式、UV 命令、依赖包或重复的工具栏按钮。

| Maya 主行 | Blender 入口 | 范围 |
|---|---|---|
| 网格 → 分离 | mesh.separate，LOOSE | 物体模式选择单个可写且独占的多边形网格。按顶点连通分开完整面壳。现有编辑态按选择、材质和松散块分离继续可用。不以部分面选择假装 Maya 的按面壳分离 |
| 编辑网格 → 分离组件、删除边或顶点、翻转三角形边 | mesh.split、edge_split、dissolve、edge_rotate | [按域限制](2026-12-18-native-components.md)。缺少适用选择时不执行，保留原生旋转、溶解等入口。Shift＋右键原有翻边、删点方向复用同一命令 |
| 曲面 → 开放/闭合 | curve.cyclic_toggle | [弹窗选择方向](2026-12-18-surface-direction.md)。无界面调用不替用户选择，原有明确 U、V 入口不变 |
| 网格工具 → 雕刻工具 | brush.asset_activate | [内置笔刷](2026-12-18-native-sculpt-brushes.md)。仅在已有雕刻上下文使用资源标识，不切模式、不生成笔触。保留刷子原有参数 |

Maya 操作范围依据 [编辑网格](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-8FF5F5FC-2065-438A-AFC8-65A17FA7842F.htm) 和 [分离多边形壳](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-28F8A2CF-DC7B-4669-96C6-7A06C83EAFA3)。原生差异以具体条件和菜单说明呈现。按真实命令标识分发，不运行捕获的 MEL。主菜单和热盒同步，工具架按原有白名单引用，原生命令保留撤销。

## 第三方筛选

当前批次使用 Blender 已有能力，外部依赖增量为 0。对原生缺少的拟合和非匹配截面问题，先核对 [geomdl](https://github.com/orbingol/NURBS-Python) 的独立 Python 部分和 [TinySpline](https://github.com/msteinbeck/tinyspline) 的曲线范围。另有 [tinynurbs](https://github.com/pradeep-pyro/tinynurbs) 依赖 GLM，[Sverchok](https://github.com/nortikin/sverchok) 是整套节点扩展。候选清单不等于集成。优先保留可编辑样条和权重，核实节点向量、精度、许可与依赖后再选最小子集，不能为了一个入口预装一整套工具。

## 局部验证与限制

开发版 c80c148c3697，使用 tests/python/axismeld_native_modeling.py。可用 --only 只跑 components、shells、loft、direction 或 brushes。首个进程完成组件和两壳分离，随后发现测试中的曲线坐标长度假设不成立。只对剩余三条路径修正坐标读写后继续。笔刷状态统一成菜单所需的二元组后，仅复核笔刷与热盒状态。最终绑定 590 项，原案例以外的命令树仍按旧摘要检查。六菜单未接通的主行从 128 变为 115，计数不含选项框和上下文临时不可用。首版长测见[清单](../compatibility/2026-12-18-deferred-package.md)。

分离操作以 Blender 顶点连通为准。单个连通网格不会产生新物体，不支持隐藏组件、松散边点、共享网格、形态键、库链接和局部视图。拆分后两个独立三角形各保留原始位置。曲面另有[两截面放样](2026-12-18-native-loft.md)。

## 第二批定向验证

同一入口用 --only 指定差异。开发版 bed1d770dde1 完成 normal、weld，后续 b65779b56104 完成 transfer、fillet、weld_select。前者的工具拾取成功路径保持不变，后者修复空白起拖时误移动的问题。运行期间发现切换预设后动态键位为空，改为原生工具键位表，并排除行业兼容预设对该手势的中键替换。焊接依赖命中，只有空白起拖交回 Blender 的选择后备工具。确认弹窗使用 RNA 设值及模拟回车，实体输入和跨窗口另列。

共 594 个建模语义命令。依次按网格、编辑网格、网格工具、网格显示、曲线、曲面计数，未接通的主项为 15、4、21、21、19、31。合计 111。数字表示这些菜单的覆盖情况，不代表支持 Maya 中每种选项或输入。
