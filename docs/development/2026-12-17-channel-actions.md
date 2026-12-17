# 通道盒 · 选择属性行与批量编辑

## 设计依据

Maya 2026 的 generateChannelMenu.mel 提供 Key Selected、Copy / Paste Selected Attribute Values、Lock / Unlock Selected 等动作。channelBoxPasteSelectedAttributeValues.mel 按源属性名称匹配目标。这里接通对象变换行，用 Blender 的 RNA 属性、默认值、动画曲线和撤销栈执行，保留原生数值框、动画菱形、锁按钮与其他模式的布局。

## 交互和边界

同一锁规则也用于通道盒的批量数字录入。关闭 4D 锁且 XYZ 全锁时，四元数 W 或轴角的角度与其余分量一起保护。开启 4D 锁时按独立分量处理。仅修改 AxisMeld 通道盒输入判断，保持 Blender 属性面板、变换和动画求值不变。

- 单击左侧通道名选择一行。Ctrl 增减，Shift 从锚点连续选择，Ctrl+Shift 追加范围。选择仅属于当前视窗、视图层、活动对象和旋转表示，不写工程。对象或模式变化时拒绝执行过期菜单。Blender 撤销会重建视图层指针，因此使用场景会话 ID 与层名标识视图层。
- 标题“编辑”与通道名右键共用一组动作。右击选区外的行只操作该行。可全选、清空选择、设关键帧、复制属性值、粘贴属性值、重置默认值、锁定、解锁。不增加全局快捷键。直接输入批量修改、Alt 单改活动项以及原有增量确认规则沿用现有数值框。
- 复制取活动对象的所选通道值快照，按属性名与分量写入选中可编辑对象，可跨对象粘贴。只在内存保留当前文件内的一份快照，打开文件时清空。角度按 Blender 内部单位保存。欧拉、四元数与轴角互不混写。重置平移与欧拉归零，缩放归一，其他分量取 RNA 默认值。
- 值写入与设帧跳过锁定、驱动、只读和不匹配分量。锁定与解锁只改对应可编辑的锁标记。显式设帧只针对选中分量，数值编辑遵循自动关键帧设置。每次数值或锁变更为一次 Blender 撤销，选择和复制不占撤销步骤。
- 四元数与轴角沿用 Blender 原生 4D 锁模式。关闭时，XYZ 全锁也保护 W / 角度，保留通道盒已显示的显式锁。批量逐分量锁定和解锁仅处理已启用 4D 锁的对象。提供活动物体的原生开关，不自动更改用户设置。
- 自动设帧仅替换已有帧或仅处理已有曲线时，原生 API 可能拒绝插入新键。值已改且未能设帧时明确报告，并保留改值撤销。显式设帧全部失败时取消操作。自动设帧启用关键帧集时，单独通道无法安全映射到该集，操作前提示并取消。
- Blender 的 NLA 混合或条带微调可能将一次四元数分量设帧扩展为四分量设帧（anim_sys.cc 中的 BKE_animsys_nla_remap_keyframe_values）。遇到这种情况时，只有四分量都选中且都允许写入，才允许设帧。自动设帧时在修改属性前执行同一检查，避免先改值再发现会触碰其他通道。普通替换模式、未启用 NLA 的对象和其他变换通道不受影响。
- 仅 AxisMeld 的三维视窗对象模式启用，不改变骨骼、网格编辑模式、原生边栏或内核。暂不做动画剪切、删除曲线以及手势拖动数值。

## 验证

独立 Python 测试覆盖范围选择、旋转分量、锁与驱动排除和粘贴匹配。独立 GUI 测试用隔离配置、真实鼠标事件和测试对象检查交互与 RNA 结果。另复跑原有 axismeld_channel_numeric.py，验证数值框位置与多选录入。验收结果另记，未运行的项目不计通过。

在仓库根目录执行。将 $exe 指向本批可执行文件，$root 指向独立结果目录，两个窗口测试依次运行。测试脚本拒绝复用已有的输出子目录。

```powershell
python -I -B -X utf8 tests/python/axismeld_channel_actions_test.py
python -B tests/python/axismeld_channel_actions.py --blender $exe --output "$root/actions"
python -B tests/python/axismeld_channel_numeric.py --blender $exe --output "$root/numeric"
```
