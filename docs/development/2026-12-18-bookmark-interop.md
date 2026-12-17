# M79 · 保留同名用户属性并避免导出内部面书签

## 两个独立问题

- glTF / GLB 开启自定义属性时，extras.py 先采集用户字段，再读 bl_system_properties_get()。原过滤器对 Object 只识别快速集等旧字段。面目录 axismeld_face_bookmarks 会带出 AMFB1 书签名、成员标识和来源。用户字段同名时，第二轮还会给系统字段加上 .001，依然能看到原目录。
- FBX 的 fbx_data_element_custom_properties 读取用户 items()，同时排除运行时 RNA 名称。当前 Object 已注册 axismeld_face_bookmarks，即使没有写过任何书签，只要用户自定义属性同名，原先可导出的字段就消失。已有私有字段例外中缺少面书签。

## 最小改动

只在 glTF 系统字段分支按 Object 类型、精确键名和 AMFB1: 前缀过滤，不猜普通用户同名同值，不解析大目录，不更改其他系统格式或同名消歧。FBX 仅在宿主有用户与系统分库接口时，允许同名 Object 用户字段按原值导出。保持无该接口旧宿主对 RNA 字段的保守过滤。两处均不依赖菜单注册顺序。此调整不会从工程移除数据，也不会清理此前导出的文件。

## 边界和验收

- 纯 Python 用真实导出函数的语法树与最小宿主替身，在修改前和修改后对照两个问题。含仅有系统目录、同名用户值伪装成同格式、未注册脚本、其他类型、其他系统字段与旧接口。验收到导出器组装字段的边界，实际文件仍需宿主验证。
- 不更改 .blend 读写、属性注册、Mesh 证据、原生交换或第三方导出器。当前 Max 的 objects_only 分支报告跳过面书签，set_members 不在该模式展开面组。glTF 的默认自定义网格输出仅采纳以下划线或 KHR_ 开头的属性；点号开头的证据不在默认导出范围。安装第三方属性钩子时不能推广此结论。
- 基线 extras.py 为 D28250CC3D4461BF1B31D6D2AACB541E11DD605AA8F9F85CF3A7678287117F76，export_fbx_bin.py 为 0F6FD3FCC9960F4AE02D87F675DC8C6560BE17BD48C292E00F4911734B957F17。

## 本次验证

在本阶段 stage 执行以下命令。第一条以修改前的主仓导出函数为输入，4 项中有 2 项出现共 7 个子例失败，分别为 4 条 GLB 目录泄漏、3 条 FBX 用户同名属性遗漏。第二条仅切换导出函数版本，4 项全过。原仓后续若已合入补丁，--baseline 不再代表未修状态。

~~~powershell
python -B -I -X utf8 tests/python/axismeld_bookmark_interop_test.py --repo D:/source/AxisMeld-phase0 --baseline
python -B -I -X utf8 tests/python/axismeld_bookmark_interop_test.py --repo D:/source/AxisMeld-phase0
~~~

脚本加载真实字段转换函数，模拟类型、用户与系统字段分库以及 FBX 最后的属性写出。不加载宿主或访问用户工程。实际生成的 GLB、FBX 与旧宿主回存均未在本轮验证。

当前 lib_id.cc:2904–2907 和 readfile.cc:2361–2363 对非窗口管理器 ID 的系统字段读写独立于 Object 的 Python 注册。space_axismeld_menubar.py:634–643 注册和解绑描述符，不主动遍历清空工程。普通同名用户键与 RNA 扩展类属性不同；第三方脚本恰好注册同名 Object RNA 描述符仍可能发生注册顺序冲突，本次不接管此类扩展。旧软件没有面书签拓扑维护能力，不能保证经过其编辑后原组仍可解析。
