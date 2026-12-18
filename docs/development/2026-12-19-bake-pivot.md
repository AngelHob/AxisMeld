# 烘焙自定义枢轴方向

Maya 2026 的 startup/defaultRunTimeCommands.mel 把 ZeroPivot 交给 xform -ztp。Blender 的 D 直接移动原点，没有独立旋转与缩放枢轴偏移。CenterPivot 和 origin_set 都不能替代该操作，保留灰项。[Align-Origin](https://github.com/vanaf1979/Align-Origin) 也只提供几何位置对齐，不引入外部代码。

others/performBakeCustomToolPivot.mel 和 bakeCustomToolPivot.mel 可独立烘焙方向。只提供“烘焙自定义枢轴方向…”这一子集，使用 W/E/R 当前有效的命名自定义方向。保留原点、世界几何及工具设置，不提供 Maya 的位置、层级补偿或选项对话框。明确确认后由原生 TFM_ALIGN 和 D 同类的仅原点数据补偿执行，限定本次调用，不临时改场景设置。局部旋转和顶点坐标会变化，Generated/Object 纹理与局部属性可能受影响。

仅单选本地单用户单位缩放的静态网格，复用 D 的安全条件。拒绝层级、共享、实例、动画、驱动、约束、修改器、形态键、外部数据引用和无效方向。弹窗前后重取来源、对象、变换、工具和方向，变化即拒绝。命令不重放。

待验 W/E/R 独立方向和默认槽继承、非零旋转下世界顶点和原点不动、确认后一次撤销、取消及确认前改选、外部驱动和实例保护、D 与普通 Align 不变。尚未编译或运行。
