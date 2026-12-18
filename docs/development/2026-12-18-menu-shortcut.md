# 菜单集改键的模式冲突

离线核对真实 Industry Compatible 键图。将 view.menu_set_rigging 从 F3 改为 BACK_SPACE 后，配置无报错，3D View 中已换键，但 Object Mode 仍有 object.delete（confirm=False），Mesh 仍有 wm.call_menu。Shift+BACK_SPACE 的物体删除还启用了 use_global。space_view3d.cc:395–415、473–488 先登记模式，再登记 3D View Generic 和 3D View。普通可删选中对象满足删除条件时存在误操作风险。未启动宿主，也未执行删除。

runtime.load 用 validate_global_bindings 校验 studio、user、session 每层，profiles.resolve_profiles 捕获 ValueError 并保留前一有效层。原校验只查 Window、Screen、Screen Editing、Frames。新检查仅处理偏离默认的有效菜单集键，查看生成后仍在 3D 视窗内容区的较早模式图、Object Non-modal 和 3D View Generic。只看普通按下可匹配的项，排除禁用、另需按键、非按下、模态及异区域。3D View 自身的原视角允许被替换，不能反向拒绝用户在同层交换菜单集或重用已退让的键。保留工具专用、插件和偏好手改的现有诊断，不改变任何原生命令或分发顺序。

冲突须明确报告按键、菜单命令、模式和原操作并退回上一层。回退后退格仍是原生删除，用户需使用上一层按键。默认配置不增加键图生成，验证不写配置。离线测试用真实 base、临时配置和纯键图样例。仅说明键图相交，不断言操作器每次 poll 都会通过。

## 离线验收

合入后执行 `python -I -B -X utf8 tests/python/axismeld_menu_shortcut_test.py`。临时目录下放置 studio、user 文件，经 load_profiles 验证文件保持原状、诊断和来源一致、前层 F13 恢复、原 F3 视角和退格删除保留。另查 Shift+退格、K、按键修饰、同层释放 W 和无关区域。旧实现有四处断言失败。候选五项通过，既有 axismeld_input_test 和 axismeld_input_audit_test 合计 59 项通过。运行时优先按键名筛出有可能冲突的模式图，只生成这些图的临时副本。状态判断限预设文件及会话，合并后的插件和用户手改继续沿用 live_conflicts。
