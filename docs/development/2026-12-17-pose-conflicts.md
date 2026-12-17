# 姿态热盒空格键冲突诊断

新 WM 路由只延迟 Maya 预设姿态模式的原生 Frames 播放项，保留已有插件顺序。旧诊断只给四类建模键表关联 hotbox.open。work/pose-audit/a 的隔离后台实测显示，Pose 中插入 wm.search_menu 裸空格后，预设诊断和实时诊断均未提示。读取的 keymap.py SHA-256 与主仓基线相同。

## 处理范围

1. 仅提示潜在冲突。用户与插件仍可借助 poll 或 PASS_THROUGH 放行，不执行操作器、不改快捷键、不保存配置。静态预设审计只知道输入绑定与插件图，所以只在原始裸空格绑定下将 Pose 和对应姿态工具键表加入 hotbox.open 的潜在范围。保留 Armature、W、修饰键和其他命令旧约。
2. 实时偏好显示每次读取有效的合并键表与当前未合并预设，不缓存 RNA 引用。只给原生 Frames 裸空格播放和 AxisMeld Hotbox 原装项同时成立的具体热盒条目扩展 Pose 范围。校验映射名称、空间、区域、正 ID、启用状态、用户修改标记、事件与修饰、重复、原生属性。显式设置 reverse 或 sync 即使值为假也视为改动。遵循 WM 对热盒第一条匹配的判断。Frames 先前的插件仍可能放行，检查原生候选是否存在即可。
3. 现有建模、通用视图、菜单、面板冲突诊断和用户禁用过滤继续生效。新增诊断只提示 Pose 可能拦截，未试图从偏好界面推断实际工作区、窗口、当前模态或第三方运行结果。帮助条目需要另行说明姿态短按播放切换。

## 验证

在独立目录叠加仓库模块，运行原有 axismeld_input_test.py 及新增无 bpy 模拟键表单测。复核改键、禁用、属性、无效 ID、添加插件、失效后恢复、重复读取无副作用和错误区域。用工厂启动隔离后台补查实际 Blender RNA 预设与合并键表，临时插件仅存在于测试进程，不保存配置。窗口事件验证由主线程串行完成。

## 复核结果

仓库基线 keymap.py 的 SHA-256 起始为 29AA29D9，axismeld_input_test.py 为 BB3C13FB。先在原基线增加测试，34 项中 3 项复现漏报。独立副本修补后 34 项全过。运行无 bpy 单测可将本副本覆盖到独立源码树，再执行 python -B tests/python/axismeld_input_test.py。

work/pose-audit/d/events.log 为独立候选进程只加载该诊断模块的真实 RNA 对照。Pose 的裸空格 wm.search_menu 与 hotbox.open 在两种诊断中各出现一次。Frames 显式 reverse、sync 分别设为真或假时均取消 Pose 警告。Frames 和 AxisMeld Hotbox 分别停用、改为 F20 也不再警告，恢复后重新出现。对照程序的临时改动只用于构造输入，未写用户配置。没有运行窗口事件测试。
