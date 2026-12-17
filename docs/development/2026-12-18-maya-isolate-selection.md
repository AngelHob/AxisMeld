# M69 · Maya 组件独显期间的全选与反选

沿用 M37 的私有桌面、模型面板菜单及 5 × 3 网格。基线 tests/python/axismeld_maya_isolate_panel.py SHA256 为 35EBC1C9949742893A1AFDA573FF85E4225444E31C2FB320D0EDDDA5EB2BD9D3。只新增 selection 分派，保留原模式与默认值。复用原 axismeld_maya_components_panel.py 的 ComponentPanel、flat 和 snapshot，保留原监控、桌面核对、窗口检查和退出流程。

## 操作和证据

- 仅在全新英文 Maya 2026.2、独立配置和空工程运行。四视图稳定后选出两个可见面板，主面板为正交前视。Patch 宽 10 高 6，Control 为独立立方体。参照 M37，从面 7 转出边界的四条边和四个顶点，按原夹具相同的长路径排序取首条。没有书签创建、工程保存、打开外来文件、插件加载或偏好操作。
- 本机 startup/buildSelectMenu.mel 第 40 和 264 行绑定 SelectAll、InvertSelection。startup/defaultRunTimeCommands.mel 第 1679 和 1697 行分别指向 MTselAll 与 invertSelection。使用真实 Show → Isolate Select → View Selected 菜单；选择操作直接调用上述固定运行时命令，并记录其存在、标签和实现摘要，不执行查询返回的脚本文本。反选不可用或命令拒绝时记实。单独调用 maya.cmds.select(all=True) 作为 API 对照。此实验不拖动框选、不模拟热键，也不声称点击了主菜单 Select。
- 每个域和命令各从同一个种子重置。保存进入前、独显开启、命令执行前后、菜单关闭独显后未重置的选择。再从同一种子无隔离运行同一命令。每次保存焦点、组件模式和掩码、全局选择和所属长路径、主副面板过滤与独显集合。按实际独显面转换成各域候选范围，另列所选范围内外成员。拓扑换算只作对照，不当作真实框选可命中范围。空选择、整个物体和场外对象分别记录，不推断为全部组件。选择属于 Maya 全局，不把两视窗写成两份独立选择。
- 未设预期选中数量。每阶段 events.jsonl，完成的试验写 progress.json，结果与启动器状态分离。操作异常、非预期弹窗或 UserSetup 提示不得自动确认。继续使用原退出保护，不改首选项，不绕过校验，不连接已有会话。result.json 不能替代 launcher.json 的成功退出和无抢焦证明。

## 运行

在本阶段 stage 目录执行下列命令。可加 --kinds face 单独观察一个域。传入原仓测试目录提供监控器和 M37 夹具。输出目录必须不存在。

~~~powershell
python -B -I -X utf8 tests/python/axismeld_maya_isolate_panel.py --case selection --maya $maya --fixtures D:/source/AxisMeld-phase0/tests/python --output $newDir
~~~

## 读取结果

cases.<域>.<命令>.isolated.after 是独显中的命令结果，off 是退出瞬间，control.after 是无独显对照。各自 selection 为实际长路径，byOwner.components 为按物体、域归并的编号，objects 不折算成面。reference 是从主面板临时集的实际面成员换算的拓扑对照，无法换算则为 null。命令可用性见 commands；rejected、unavailable 与命令完成后选择为空分开记录。SelectAll 任一对照未执行成功会在完成其他样本后标记失败，其他命令有无拒绝需逐项查看。只有 result.json 中 selection 为 observed 且 launcher.json 显示进程正常退出、未抢前台时，启动器才接受完整流程。

本次已核对 AST、新旧启动参数后的私有环境和退出保护一致；仅用既有 M37 的三份记录及合成数据检查路径和归属分类。未运行 Maya，未取得本轮实际行为。
