# W/E/R 工具设置中的组件枢轴

参考 [Maya 2026 manipPivot](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Tech-Docs/CommandsPython/manipPivot.html) 的 pinPivot、resetOri 和 reset。仅在 Maya 布局和键图、3D 视图右侧 Tool 区、单个网格编辑时，在移动、旋转、缩放原有方向控件下追加一行。保留 D/Insert 交互，不从面板模拟按键，不扩展到缩放笼和标题栏。

由取消固定操作的原生 poll 判断当前状态。未设置自定义中心时原生固定操作不可用。固定范围限同一编辑网格，改选组件保留世界空间中心。重置方向保留中心，全部重置清除自定义枢轴。按钮直接调用当前 UI 区原生操作，帮助行说明范围，不在 Python 中追踪或改写选择、场景和工具方向。

后续手验仅需对照 W/E/R 中的固定与改选、两类重置、窄栏中英文和非目标模式。
