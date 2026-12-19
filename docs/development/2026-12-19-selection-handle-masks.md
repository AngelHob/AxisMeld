# 选择手柄的显示和拾取

Maya 2026 的 buildSelectComponentMM.mel 西向 selectType -selectHandle 控制能否拾取。createModelPanelMenu.mel 的 Show → Handles 控制显示。保留已有 Display → Transform Display 负责添加、移除或清除十字标记，三个操作不能互相清空名单。

- 原生 View3D 运行态的两个独立开关。Show → Viewport 和紧凑视图显示菜单共用 display.handle_visibility。关闭时十字及引线隐去，也不截获点击。打开时保留名单。仅显示已有标记，沿用叠加、工具、布局和物体可见性限制。
- 状态行选择遮罩和 Shift＋Q 西向共用 selection.mask_selection_handles。关闭拾取后十字可见，点击穿过该覆盖层，仍可点到实际物体。不是整体禁止物体选择。显示关闭时保留原拾取选择。仍然只在同一 Maya 视区的合法工具和物体模式生效，原生模式无影响。
- 两个开关不影响图像空物体过滤、变换操纵器或其它视图，不写场景。原有选择、撤销和手柄配置不变。沿用当前已绑定的 Show All/None 类型过滤范围，手柄独立于物体类型。
- 待验 Shift＋Q 西、状态行与紧凑 Show 菜单、重叠穿透、多窗口、空选清除及四格视图。
