# 隔离书签与视图私有数据的导出边界

## 源码审查

space_axismeld_view.register_props 注册 Scene.axismeld_isolate_bookmarks 和 Object.axismeld_isolate_tags 两个隐藏字符串，Scene.axismeld_view_bookmarks 是隐藏 CollectionProperty，条目有名称、令牌、相机指针和视图参数。导出时的独立数据通道是 Blender 用户属性 items() 和系统属性 bl_system_properties_get()。自定义属性允许与注册名称、值格式完全相同。

glTF extras 在写用户字段后又遍历系统属性。隔离目录与对象令牌为可直接转出的字符串，原过滤表未覆盖。视图书签不是普通字符串，能否通过通用转换取决于条目内容和运行时类型。不要依赖转换碰巧失败。在仅系统属性循环、JSON 转换和冲突后缀生成之前按 Scene/Object 与三个确切字段排除，即使数据损坏也不输出。用户属性循环不变。

FBX 的 fbx_data_element_custom_properties 只遍历用户 items()，不额外读取系统字段。当前会因同名运行时 RNA 误删 Object 上用户的 axismeld_isolate_tags。只在有独立系统属性接口时，将该字段并入已有 Object 例外。FBX 不写 Scene 自定义属性，不增加场景数据导出。FBX 这里修的是同名用户字段丢失，不声称已观察到系统字段泄露。

viewport_presets 只保存用户配置目录中的 axismeld/viewport_presets.json。time_bookmarks 只将时段写入原生 timeline_markers 名称。当前两个导出器的自定义属性路径均不枚举这些来源。两者不增加过滤项，也不拦截形似时间书签或预设的用户字符串。

## 验收

python -B tests/python/axismeld_isolation_exports.py --blender <已同步的隔离程序> --output <新目录>。可用 --fixtures 指向含 axismeld_test_environment.py 的目录。只在临时配置中创建真实预设、时间标记、视图和隔离书签。只导出选中的网格，启用 GLB extras 和 FBX 自定义属性。对比仅私有字段与同名用户字段并存的情形。解析 GLB 场景及节点 extras、FBX Model.Properties70，逐项核对键和值，扫描私有名称与令牌。保留输出文件、两个导出器的哈希、事件日志和结果。检查导出前后用户字段、系统目录、视图书签、预设及时间标记不变。本设计仅说明源码路径，实际导出结果由独立后台执行后确认。
