# 创建物体标注

Maya 2026 本机 startup/ModCreateMenu.mel 和 defaultRunTimeCommands.mel 把 Create → Annotation... 路由至 annotateNode。others/annotateNode.mel 先收文本，others/createAnnotation.mel 在所选 transform 世界包围盒中心创建 locator，挂到目标下，再把有偏移的标注挂到 locator 并选中。这里沿用同一参考行，不增加第二个 Display 项。现有 Text、Locator 和 Annotate 画笔各保留原行为。

使用 Blender 原生 Empty 与 FONT，文字用内置字体并可正常编辑。原有 overlay_relation.hh 的父子关系虚线随两端变化，显示服从用户叠加层和关系线设置；未开启时在对话框明确提示，不替用户强开。文本在创建时按源视图朝向并向右上偏移，跟随父级的平移、旋转和缩放，后续不是始终朝向屏幕的标签。无 Maya 箭头、固定屏幕字号或连续包围盒计算，不从用户文本生成代码、文件名或表达式。

仅支持物体模式的单一本地可见几何物体，非局部视图，活动集合和视图允许创建、选中标注。弹窗核对视区、场景、对象和集合身份以及矩阵、包围盒、朝向。文本非空且单行。确认前不创建数据。原物体既有变换、网格、材质与动画不写入。新建定位器与文字关闭渲染，激活文字。单个原生撤销步骤，失败时仅回收本次新增块并恢复选择。

待验包括源视区与不同视角、中文、取消与过期拒绝、目标移动与编辑文字、关闭关系线提示、一次撤销和重做、目标与新增对象可见性。当前阶段只做开发，CreateAnnotateNode 灰项由统一更新流程处理。
