# 0.1.4 主菜单的明确操作对象

## #40 对账与边界

按 candidate-actions.csv 的 target_required 过滤出 38 个键，逐项比对 context_hotbox.TARGET_COMMANDS、已发布的顶部菜单和各自 provider。保留现有右键操作的目标解析和菜单。不把悬停、临时选择或鼠标最后经过的对象带进顶部菜单，不为 context.select_target 添加入口。

| 现有等价入口 | 上下文键 | 取舍 |
| --- | --- | --- |
| Display / Object Display 的 display.bounds 与 display.hide_bounds | context.object.bounds | 已有明确打开与关闭操作，不再加切换 |
| Mesh Display 的 color.attribute_editor 与 color.attribute_active | context.color_editor、context.color_sets | 保留原生颜色属性面板和活动色集选择器 |
| Modify 的 modify.paint_color_attribute | context.paint_color_attribute | 共用 axismeld.paint_color_attribute，已有颜色与权重的选择入口 |
| UV / UV Set Editor | context.uv_set_editor | 现有 viewport 的 map_list 动作与该入口一致 |

其余 33 项按来源分组。Modify 放对象、网格属性、数值分布、数值浏览、集合实例 5 项，修改器直接链接、输入/引用方的选择、启停、浏览、完整表共 11 项。Rendering 的 Lighting/Shading 放六个材质命令，Texturing 放 3D Paint。Modeling 的 UV 复用已有 UV 选择与链接检查 provider 两项。Animation 的 Playback 按是否包含父片段分开，每组有精确、全部、任意、无交集四种 NLA 源匹配。无 UV、动画或材质后端改写。

## 来源、复核与执行

- 子菜单绘制从当前窗口的 menubar_runtime 解析 3D WINDOW，使用其活动对象。物体模式要求可见、可选、已经选中的活动对象，网格编辑只开放原有面材质能力，要求同一编辑对象和可见面。其他模式保留带原因的禁用项。
- 保存来源 token 与按命令绑定的身份摘要。复核窗口、场景、工作区、视层、视口、模式、对象、数据块，材质另核对材质槽与面选择，NLA 复核其可见选区。一个菜单内共享只读预检与选择缓存，执行一律重新获取，不存 RNA 引用。材质赋值限制单个目标，避免选中其他对象时赋给整批。
- 只允许明确列举的键。重新核验通过后调用现有 provider.run，保留子操作器预览、确认、取消和撤销。菜单包装层不注册自己的撤销，不继承子操作器的模态或弹窗所有权。错误来源、未绑定、过期或不支持均取消，无候选回退。
- 离线检查入口分区、去重、来源变更、同名替换、数据替换、选择变化、禁用和模态返回。实测需用隔离 Maya 配置，检查多视口、菜单过期、材质确认与取消。

## 本轮检查

- `axismeld_application_subjects_test.py` 9 项、`axismeld_context_entries_test.py` 5 项和 `axismeld_menubar_runtime_test.py` 15 项离线通过。覆盖 38 键互斥分区与现有等价入口、可见性及相机隐藏、上下文覆盖、同名对象、换数据块、材质槽、多选、NLA 选区、同数量不同面、旧令牌、禁用及子操作器返回。
- 实窗入口 `application_subjects_events:factory=0:geometry=30,30,1620,960`。使用 Maya 隔离桌面注册后的真实操作器，检查各组预检、没有选中时拒绝绑定、额外目标或改选、旧视口、切模式、替换所选单面后取消，最后打开新建材质对话框并用 Esc 退出。此测试直接提交菜单属性，不覆盖每一行的实际鼠标点击。

## Common 入口复核

首轮 g2/04-application_subjects_events 实窗通过。默认单个网格时 31 个上下文条目可绑定，收藏夹为空与不足两个 UV 集的两项说明条件。改选、旧来源、相同数量的不同面均拒绝，正常显示新建材质对话框并能取消。

Common 已有通道框、属性编辑器、单独修改器与材质属性等入口，但通道的编辑/显示菜单、显示层与动画层各自的操作菜单尚缺顶部路径。拟复用 Common 的真实弹出菜单和页签切换。每次只绑定当前来源视口关联的已打开 Common 区域，排除固定、隐藏、歧义、已关闭和过期区域。通道另校验行选择与对象目标，显示层复核其集合行状态，动画复核活动对象。菜单入口只改变界面，后续操作仍由原菜单和原生操作器检查，不仿造右击、拖动或数据编辑动作。

## 增补复测

`g4/01-application_subjects_events` 输出 AXISMELD_APPLICATION_SUBJECTS_PASS。在原 33 个 context 键之外固定增加 3 个 Common 界面入口，目录构造不读取场景，子菜单展开时才做只读检查。三项传入旧凭据均取消，正常输入均可展开二级菜单。检查 common.channels.png 中的 Edit，包括通道值、名称、属性和驱动；common.display_layers.png 中的 Options，包括排序、视图层和本地集合；common.animation_layers.png 中的 Options，包括层顺序、按钮位置和无轨道禁用状态。新建材质弹窗取消后材质总数和原活动物体未变。离线 axismeld_application_subjects_test.py 9 项通过。仅验证真实操作器与上述菜单，未逐一触发二级菜单中的数据操作或所有插件自定义扩展。
