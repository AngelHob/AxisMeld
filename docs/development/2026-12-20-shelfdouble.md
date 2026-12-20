# R570 工具架按钮双击命令

参考 [Maya Shelf Editor](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Customizing/files/GUID-58C25080-5864-4709-BE3A-0543E9D1FCF2.htm)。本层只保存每个按钮可选的双击命令 ID，主动作仍由 key 确定，执行和手势判定留给 UI。读取与编辑均按 allowed.double_choices(key) 精确匹配，未提供白名单时只允许无设置，禁止分隔符附带命令。双击与右键菜单分别替换，新项重新校验两者并复制菜单列表，不修改原项或撤销快照。

整包和单页共享规范化。仅有实际双击命令时写 schema 4，保留原外观字段及可选 popup，缺省省略 double_click。移除最后的双击设置后根据剩余数据回落到 1、2 或 3。拒绝空字段、未知字段、低版本夹带新字段和无必要的高版本声明。原有原子写、锁、修订保护与复制排序路径不变。legacy 先完整校验，再仅导出主动作和分隔符，省略外观、右键和双击设置。
