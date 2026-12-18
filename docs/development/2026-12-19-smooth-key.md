# Maya 视窗平滑预览数字键

本机 Maya 2026 hotkeySetup.mel 371–373、namedCommandSetup.mel、defaultRunTimeCommands.mel 和 setDisplaySmoothness.mel 将 1、2、3 对应 Low、Medium、High，并对多边形设置 polygonObject 1、2、3。smoothingDisplayToggle.mel 的两项代理命令查找相连的 polySmoothProxy、polyToSubdiv 或 nurbsToSubdiv，保持原灰项。

沿用 2026-12-19-smooth-display.md 的三个菜单动作，按键和菜单走同一操作器。1 关闭本会话管理的预览，3 开启或复用它，2 只在编辑态有叠加层时显示笼和细分结果。仅作用于单一合格网格，不接管 NURBS。原生 SUBSURF 保存在工程中且关闭渲染。原件面板、级别、撤销和重开后归属边界沿用原实现。按键不创建其它预览系统。

## 键位边界

Blender 原生及 Industry 的网格 1/2/3 可切点边面，Industry 物体模式还可进入对应子模式。AxisMeld Maya 预设已专门屏蔽这三个裸键，继续在相同范围保留屏蔽，防止物体模式按 2 或改键后意外恢复点边面切换。已绑定的键从未实现保留清单中移出。Ctrl+1、其他修饰键、数字小键盘、原生 Blender 和 Industry 预设不变。

只在 Maya 预设的 Maya 3D 视区响应默认裸键。使用已有配置层的隐式默认让位机制，先前工作室及个人配置对数字的明确绑定优先。两个显式同键仍走既有冲突处理。按默认键时只读检查对应模式有效键表，给用户新增、修改及插件的同键事件让位，不改任何键表。模态中或目标不适用时传递事件，避免干扰变换数值输入。显式改键继续走普通建模命令分发。

## 待集中阶段验收

单一干净网格 3 → 编辑态 2 → 1 → 3 只使用一个视区修改器。检查普通用户修改器不接管、编辑态数字输入、对象态 2 不意外切换模式、个人和插件占用及 Blender 兼容布局。开发阶段未执行。
