# R650 对象的大纲隐藏与行颜色

采用 Object.id.system_properties 内的 _axismeld_object_outliner 组。仅显式写入非默认值时建立，两个 int 字段 schema=0x414D4F31（AMO1）和 state。state 低 24 位存 sRGB 0xRRGGBB，高两位分别存自定义颜色启用、仅大纲隐藏。默认 #FFB340，两开关独立关闭。取消隐藏或停用着色保留另一个开关和 RGB，普通用户自定义属性空间不受影响。

ED_axismeld_outliner.hh 的只读访问器只查已存在的组，缺失时按默认值。遇到同名异构、版本不同、扩展字段或未知位均不解释、不写入。RNA 的三个属性共用可编辑判断，另提供只读 axismeld_outliner_editable，供批量操作预检。仅本地原始、未覆盖的主数据库物体允许写，复核后只替换相应位。RNA 颜色为三通道 COLOR_GAMMA，按最近的 8 位值量化。设置完成只通知 NC_SPACE | ND_SPACE_OUTLINER，禁用动画和依赖图更新。显示过滤及绘制由上层按布局决定，原生物体颜色、可见性及渲染均不写。
