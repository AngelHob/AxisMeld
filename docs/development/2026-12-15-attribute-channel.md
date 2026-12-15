# Ctrl＋A 与属性、通道入口

2026-12-15。用户选择对齐 Maya，继承[菜单集](2026-12-15-menu-sets.md)的原生入口保护和[既有属性导航](2026-10-29-object-property-navigation.md)的窗口、固定目标限制。用户要求保留所有 Blender UI，当前只做交互与界面。

## 操作

- 依据本机 Maya 2026.2 的 hotkeySetup.mel 第 63、264 行，namedCommandSetup.mel 的 OpenOrSwapAEWindow 和 defaultRunTimeCommands.mel 的 ShowAttributeEditorOrChannelBox。当前显示属性时切至通道，否则优先显示属性。全选统一 Ctrl＋Shift＋A。
- 在 AxisMeld Maya 2026 预设的 3D 视窗内容区，对象、编辑网格、编辑骨架、姿态适用。Ctrl＋A 为 view.swap_attribute_channel，专用 axismeld.swap_attribute_channel，不改现有 A 聚焦。Ctrl＋Shift＋A 用 selection.select_all，本机原生选择运算扩展到骨架和姿态。原生选择菜单可取消全选。保留其他模式、权重绘制借用的姿态键图、默认 Blender 及其他编辑器的行为。支持改绑、禁用和快捷键搜索。
- 属性使用本窗口已有、未固定或固定同一活动对象的 Properties。对象和网格用 OBJECT，骨架或姿态优先有活动骨骼的 BONE，其余回到 OBJECT。显示属性时隐藏由通道占用的 Item，保留原生其他侧栏页签。通道使用当前 3D 视窗原生 Item（简中为“条目”）变换栏，必要时展开折叠栏。用户手动选择属性页或改变搜索时尊重当前内容。仅恢复本次导航临时更改且尚未手改的属性页和搜索。
- 已显示 Item 时优先切到属性。只有属性可见时切到 Item。两者都未显示时先显示属性。没有兼容 Properties 的布局直接显示 Item，提示缺少属性编辑器，不取消异对象固定，不新增窗口、不拆分工作区。操作要求可用的活动对象，禁止代选。按窗口、视窗和目标隔离，延迟激活 Item 必须重新核对来源，切换不进撤销栈。
- Maya 菜单集 Windows → General Editors 原有两个指定条目分别单向打开上述属性和通道。菜单保持原位，从捕获的当前视窗调用。仅导航到 Blender 原生内容，不提供 Maya 层管理、节点历史或新建模算法。保留其他同名灰项、选项、原生 Properties 入口和工具页签恢复。

## 验证

检查四模式 Ctrl＋A 往返、Ctrl＋Shift＋A 真实全选、已固定属性、无编辑器、其他模式和默认预设、重复操作、W/E/R 工具面板、双语、改绑与禁用。复测 F2～F6、原生菜单与发布包，保留历史人工记录。

## 界面术语

在姿态模式简中截图和安装包原生词库中确认 Item 的实际页签为“条目”。本批预览包里的三处“项目侧栏”均指这个原生页签。开发分支统一用“条目”指向页签，不改英文标识、RNA 值或用户数据。

[本批验收](../compatibility/2026-12-15-attribute-channel-acceptance.md)记录窗口、选择、属性页和发布包复核。
