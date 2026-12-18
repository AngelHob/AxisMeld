# 空格热盒五区

以本机 Maya 2026 的 HotboxNorthMenu、HotboxSouthMenu、HotboxEastMenu、HotboxWestMenu 和 HotboxCenterMenu 脚本及 Autodesk 的 [Hotbox](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Customizing/files/GUID-750C1AEB-1247-4900-ADDC-C7B6B73A9D39.htm)、[Customize the hotbox](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Customizing/files/GUID-F182139D-1E00-44E6-9D79-4AF053860EDA.htm) 为交互参照。

## 入口

- 空格原地轻点保留单视图和多视图切换。按住时中心按钮与用户左中右键映射不变。主菜单和已展开菜单优先，分隔条、禁用行与已有菜单间的空隙不会穿透到外区。
- 行模式在菜单组外显示四条细引导线。仅区域模式隐藏各行，留中心视图按钮及样式返回操作。仅中心模式在原有整片空白区继续服从中心按钮映射。
- 以视图按钮的实际中心及对角线判区。上下左右区域按下任一常用鼠标键，在鼠标处展开该区菜单。避边由现有弹出环布局负责，回中取消、子环停留、退回父环和释放判定沿用现有手势。光标只经过分区不打开菜单，普通右键和 QWER 不分区。
- 上区切换视图组合，下区调编辑器，右区控制界面并进入属性页子环，左区切换拾取遮罩。没有准确等价项保灰。弹出的菜单按上下文即时取可用性，不把命令塞进“最近使用”。

## 实现边界

区域树仅随普通热盒快照放入 internal 内，避免修改持久偏好和重复顶层菜单。命令及其父项由固定目录同时供 Python 与原生层使用。释放时重新检查上下文，先清理热盒，布局变化交给现有延迟处理。左区使用现有拾取和组件选择命令，层级根只改当前视区。视区和工作区的其他原生入口不变。
