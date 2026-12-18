# 中心区域右键弹出功能菜单集

[Autodesk Hotbox](https://help.autodesk.com/cloudhelp/2020/ENU/Maya-Customizing/files/GUID-750C1AEB-1247-4900-ADDC-C7B6B73A9D39.htm) 说明该项把已选功能菜单集从横排改为中心右键弹出。[Customize the hotbox](https://help.autodesk.com/cloudhelp/2022/ENU/Maya-Customizing/files/GUID-F182139D-1E00-44E6-9D79-4AF053860EDA.htm) 把这种访问方式与功能菜单集的显隐分开。Maya 2026 的 startup/HotboxControlsMenu.mel 第 136–139 行以 hotBox -rmb 切换，createGlobalOptVars.mel 第 123 行默认关闭，HotboxMenus.mel 第 239 行单独恢复。

## 约定

- 配置层提供 MenuSnapshot::center_rmb_popups，默认 false。只在主热盒首次接收快照和成功刷新时处理。工具按键、视窗右键、空白右键、直接标记菜单保持现状。
- 开启时取 rows 勾选且实际存在的 modeling、rigging、animation、fx、rendering 一级目录，顺序沿用 rows。一个集合直接打开其菜单，多集合先选组。仅移动已获准目录，保持全部原 ID、图标、选项、命令和上下文限制。无可用集合沿用用户右键。所有样式生效，Center Zone Only 采用原有空白命中范围。
- 仅在计算布局时暂用过滤后的行与有效右键，Common 和 Pane 保持旧显隐。此举同时满足原生中心入口的白名单与椭圆主布局条件。布局后立即恢复真实勾选与按键，用户设置、左右手势偏好和横排配置独立保存。沿用原生热盒按下、悬停、松开、越界退回和失败保护，不引入第二套操作器。

待验默认及自定义右键、禁用右键、零/一/多菜单集、三款样式、热盒内切换刷新、关闭后恢复、菜单窄窗及中英文、深层选项与悬停返回、视区右键和工具独立入口。编译与实窗验证延后。
