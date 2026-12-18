# M5 两个工作区先后回收浮动分类

## 尚未连起来的验收路径

- RET-24 的 tests/python/axismeld_sidebar_return.py 在同一个工作区把通道盒浮动，属性编辑器拖入大纲页组，另测同组返回。axismeld_docking_events.py 的 categories 直接关闭通道盒浮窗，保存的是大纲和属性编辑器组合。
- RET-10 的 axismeld_workspace_identity.py 切换工作区后关闭或重建图片、文本子窗，核对子屏幕身份。RET-25 的恢复上次布局涉及合页和连续恢复。以上用例没有同时覆盖两个工作区各自的原生浮动分类先后回到侧栏、随后独立加载工程。
- scripts/startup/bl_ui/space_axismeld_workspaces.py 的 _remember 记录当前子屏幕，_finish 按会话身份重新关联或关闭余窗。source/blender/editors/screen/screen_dock.cc 的 dock_transfer 在 Sidebar 目标上激活对应分类并收回其临时视图。若这两条路径交接出错，用户可能遇到另一工作区的浮窗丢失、回收后又出现或内容错位。本项系覆盖缺口，尚无证据说明产品存在缺陷。

## 单一交叉场景

1. 在隔离默认 Maya 工作区中，常规使用通道盒、FX 使用属性编辑器，分别为主视图设置 37、73 毫米镜头。使用原测试的右侧分类鼠标事件真实拖出，每次检查 modal 进入、原侧栏隐藏、唯一子窗的实际面板绘制、子屏幕和编辑器身份。子窗的系统窗口句柄可重用，不能作为持久身份。
2. 返回常规，核对通道盒对应原屏幕，拖动浮窗手柄回隐藏的侧栏。再切 FX 验证仍然是原属性编辑器浮窗。切回常规确认已回收的浮窗没有重现。回 FX 拖回属性编辑器。每个回并都验证主窗口区域和编辑器不被替换、相应面板重新绘制、宽度恢复、无多余子窗。
3. 保存两套布局所在的临时工程，退出。另起独立进程、用户配置与私有桌面，用 load_ui=True 载入工程，复核 FX → 常规 → FX。跨进程仅比较可持久化的名称、角色、区域类型、镜头、分类和宽度。检查项目摘要未变。记录 events.jsonl、两个进程日志和 result.json。--reopen 可用原来通过保存阶段的输出目录，仅跑第二步宿主。
4. 本测试用单台显示器上的模拟鼠标事件，工作区切换调用工作区预设操作器。项目加载与个人会话分开，不测试物理跨屏或同名工作区改名。复用既有测试辅助函数，导入时取消它们的定时器，不运行原套件。

```powershell
python -I -B tests/python/axismeld_dock_roundtrip.py --blender $exe --fixtures tests/python --output "$work/dock01"
python -I -B tests/python/axismeld_dock_roundtrip.py --blender $exe --fixtures tests/python --output "$work/dock02" --reopen "$work/dock01"
```


## 实测

`dock-roundtrip-20261218/work/run01` 在开发版 28 上的 save、reopen 两个进程均通过。常规与特效的两个浮窗分别回收，切换后没有另一个工作区的空窗口复活。重开已保存工程后两套布局仍各自唯一，分类保持原位置。窗口输入由私有桌面注入，不覆盖跨显示器 DPI 或实体鼠标。
