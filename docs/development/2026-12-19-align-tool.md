# 对齐工具

Maya 本机 defaultRunTimeCommands.mel 的 SetAlignTool 进入 alignToolCtx。[Maya 2026 Modify 菜单说明](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-378D7FF6-492F-4DA4-A468-507E6ABF8B58.htm) 描述了以最后选中物体为参考、点图标对齐包围盒和逐次撤销。对应 `maya.common.modify.align_tool`，命令 `transform.align_tool`，操作器 `axismeld.align_tool`。

复用 align_objects_options 的选择限制、世界界限采样和单批位置写入。显示固定活动物体名，按 Blender 世界轴排三行图标。X 左中右、Y 前中后、Z 下中上分别将各物体的最小值、中心或最大值对齐到活动物体的相同位置。按钮标明世界轴和正负方向，不随视角改变。不提供外侧堆叠、场景内常驻控件或平均对齐，原多轴选项格保留。

使用原生一次性弹出菜单，打开时只读取来源和包围盒。每个按钮仅携带同一个视区令牌、固定长度的状态摘要及自身的轴和边界。弹窗不保留 RNA 引用，不注册绘制或轮询回调。移动对象有轴锁时禁用该行，活动参考的轴锁不影响操作。点击后定位原始视区并重新核对完整快照，仅子操作器产生撤销步。Esc 或移开取消时不写入状态。

集中验收留意非对称旋转网格、切换视角后世界轴方向、活动物体不动、锁轴、取消、过期选择和单次撤销。
