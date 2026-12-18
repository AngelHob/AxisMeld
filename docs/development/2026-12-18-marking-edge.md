# M4 贴边右键菜单从 UV 返回

现有 hotbox_menu_test.cc 的 DirectionalListsResumeVisibleSiblingsIncludingOuterStrokes 使用中央锚点。axismeld_component_hotbox_events.py 在中央按阶段等待。工具环贴边用例没有覆盖组件菜单 UV 的两行列表与紧接的第二个右键会话。

1. 离线直接编译仓库 hotbox_menu.cc 与正式目录生成器输出。按四角和常用缩放取当前环，确实打开 UV 并在列表内保持，随后取实际仍展示的兄弟中心，在一个采样内收回列表并重新命中物体或顶点。重建下一轮检查路径不串。这个层次只验证布局和状态机，不推断窗口调度。
2. 私有桌面实窗在左下避开工具栏按 RMB，以截图实测显示中心、UV 列及兄弟位置。在面模式从列表直接松回物理按点应取消。再次进列表，直接松至 NE，立即在原物理点再次按 RMB，不等计时器。检查已到物体模式且仅一份新会话。新会话展开 UV 松回 W，检查顶点模式、命令顺序、几何和无残余会话。
3. 仅夹具设置语言、颜色、按键预设和初始模式。事件与截图写入新目录，任何无法识别的几何均停在诊断阶段。功能按既有模式命令验证，不测试禁用 UV 项执行。

## 复跑

组件环的原生判据加入既有 axismeld_hotbox_menu 测试，使用当前目录生成器和通用宽度计算。四个角、100%、125%、150% 三档逻辑视区，分别从 UV 返回物体模式和顶点模式，共 24 条路径。物理按下位置周围的取消范围仍受保护。离线布局不验证字体、光栅化和事件队列。

```powershell
ctest -C Release -R "^axismeld_hotbox_menu$" --output-on-failure
python -I -B -X utf8 tests/python/axismeld_marking_edge.py --blender $exe --fixtures tests/python --output $fresh
```

最后一行在仓库根目录单独串行运行。events.jsonl 保存输入、截图框、模式、实际分发和模态列表。同次投递不代表系统逐条处理必然处于同一帧。六张截图用于区分视觉观测失败和功能失败。

## 宿主结果

开发版左下角连续右键测试通过。关闭列表回起点时未切模式，接着实际分发 mode.object 与 selection.vertex_mode，两项都返回 FINISHED，最后没有残留模态操作。未修改菜单或专用工具的产品代码。
