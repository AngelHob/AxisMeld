# R716 · Generate 蜡笔笔刷资产

沿用 Maya 2026 startup/defaultRunTimeCommands.mel 的 SaveBrushPreset（19555，saveBrushToShelf）和 ResetTemplateBrush（19332，resetBrush）原行。Blender 对应为另存当前蜡笔笔刷资产副本、从资产库还原当前笔刷。无 Maya 画笔文件、工具架写入、整套统一绘制设置复位或重新绘制。

- 仅在 Generate 当前 Maya 原视区，沿用 generate_draw 的模板笔刷设置条件，要求蜡笔绘制模式、可见独享本地物体、使用笔刷的工具、现有资产及有效弱引用。等热盒释放后，重新识别窗口、视区、模式、活动物体、工具、笔刷和弱引用。只在调用时取 RNA，延续原有笔刷菜单。
- 对照 space_view3d_toolbar.py 的 VIEW3D_MT_brush_context_menu 和 brush_asset_ops.cc，另存只调用 brush.asset_save_as 的 INVOKE_DEFAULT。显式传 LOCAL 预选当前文件，不继承上次库。用户选择可写外部库时由原生操作保存副本和目录并尝试激活；本文件副本随工程保存。asset_edit.cc 的 asset_blendfile_path_for_save 对已存在文件另取带数字的路径。插件不直接写文件，不调用覆盖保存或删除。
- brush.asset_revert 没有 invoke 或撤销标记，且 asset_reload 会重新链接资产。只允许原生 poll 通过、有未保存修改的外部笔刷，确认框展示真实名称、共享影响和失败可能改用默认笔刷。确认时再次核对来源并排除缺失的库文件。仅调用一次原生还原，绝不对已释放的笔刷引用继续访问。不会自行还原统一设置。还原仅限当前加载的笔刷资产，其他共用这支笔刷的入口亦可能受影响。
- 接入由 hotbox_generate 在 generate_draw 延迟路径前分派 SUPPORTED 后缀。available、target、run 同时支持 generate. 前缀，run 已含释放等待，classes 仅注册还原确认框。无需会话缓存及清理。
