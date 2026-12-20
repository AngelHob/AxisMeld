# R813 选中关键帧设范围后找回原播放区间

沿用 time-slider-recall 的“套用选段前”和时间轴右键“将范围设为”。原先选中关键帧行直接调用 action.previewrange_set，跳过本菜单已有的场景身份、播放和编辑权限判断。比如先按声音条截取范围，再按选中关键帧截取，恢复操作仍指向声音条之前的状态。当前 Blender actkeys_previewrange_exec 即使区间相同也会发出通知并返回 FINISHED。

仅替换 Maya 时间轴子菜单该行的调用。沿用 action.axismeld_source_range，从枚举末尾添加 SELECTED_KEYS，不改变已有枚举值。菜单传场景会话 ID，执行前复用 _bookmark_context 和原操作器 poll。以执行当下的原生选中键为准，保留原生关键帧过滤、时间映射、单点扩展和子帧取整，内层 EXEC_DEFAULT 禁止单独撤销，外层统一记一次。成功后复读预览开关和端点，实际改变才将前态写入同场景 _before_selection，保留此前关闭预览时的隐藏端点。重复同值、空选、原操作拒绝、切换场景、只读或播放时不替换恢复记录。

保留原标签、位置和原生描述。原 Blender 摄影表和其他菜单、键位、声音及 NLA 的恢复策略、时间高亮、当前帧和打开文件时的记录均不改。
