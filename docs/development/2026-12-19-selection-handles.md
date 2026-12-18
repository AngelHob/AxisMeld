# 选择手柄

Maya 2026 buildDisplayMenu.mel 和 defaultRunTimeCommands.mel 的 ToggleSelectionHandles 执行 toggle -selectHandle，dagMenuProc.mel 用变换节点 displayHandle 控制单个物体。Blender 原点叠加只显示圆点，display.transform_center 为选区共用的只读中心。原生 view3d.select 的中心分支可使用确切 Base 直接点选，避免按最近原点的宽容差误选邻居。

Display → Transform Display 的 display.selection_handles 在 Maya 主窗口的当前 3D 视区临时切换所选物体的小十字。所选全部已标记时移除，否则补齐。空选清空本视区手柄。单区上限 128，使用现有 ViewCache 和场景内对象 session_uid，不写物体属性或位置，不按名称查找，不随文件保存。四视图共用同一 SpaceView3D 的名单，各子视图独立投影。退出布局、改变区域或重开可能清空。工具只适配视觉选择，不提供单独可编辑的 Maya 手柄坐标。

仅物体模式 Q 点选、框选或套索工具使用。按视层可见、可选、裁剪和叠加状态，在投影原点斜上方绘制带短引线的选择十字，无需几何深度命中。相邻标记尝试四个方向，均被占用则隐藏多余手柄。绘制与命中共用同一坐标和顺序，只有十字本身接收普通左键 CLICK，保留原生加减选、循环之外的层级根拾取与选择撤销。引线、空白、拖动框选、变换操作、枚举、中心选择、脚本、其他工具和兼容布局沿用原规则。手柄不随叠加关闭继续截获点击。

只在存在标记且允许显示时遍历当前视层 Base，不读取任何网格点面，不缓存对象指针。无新键图、定时器或新增库。
