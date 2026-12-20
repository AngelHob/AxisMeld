# 帮助菜单 · 脚本参考与项目支持

在 `space_axismeld_menubar._menu_nodes` 的两个现有子目录内，按完整 ID 替换四个尚未接通的叶项。仅保留固定 HTTPS 目标，通过 Blender 的 `wm.url_open` 打开。分离菜单按同一固定目录重取实际行，拒绝传入任意网址。原始 Maya 采集表、计数和原生 Blender Help 不变。

- 脚本参考分别打开 [Python 操作器](https://docs.blender.org/api/5.4/bpy.ops.html) 和 [RNA 类型与属性](https://docs.blender.org/api/5.4/bpy.types.html)。按本机 `scripts/startup/bl_operators/wm.py` 的 `WM_OT_url_open_preset._url_from_api` 使用运行版本主次号。[Blender 5.4 官方索引](https://docs.blender.org/api/5.4/index.html) 同时列出两类，网页工具可检索索引和类型页，但直接访问两子页受限，未实测软件内跳转。保留 Blender Development 下的 API 主页、搜索和原有 MEL 灰项。
- 服务和支持内按现有去品牌规则收起 Autodesk Account。[AxisMeld 发布记录](https://github.com/AngelHob/AxisMeld/releases) 和 [AxisMeld 问题列表](https://github.com/AngelHob/AxisMeld/issues) 均经只读网页查阅。两者区别于原生 Blender 的支持及发布页，也区别于 `axismeld.feedback` 既有确认后打开新议题编辑器的路径。不改登录、反馈内容或项目发布状态。
