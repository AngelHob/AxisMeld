# R834 按帧删除抖动缓存的范围

暂不为 Delete Per-Point Skin Jiggle Cache 或 Delete Muscle Jiggle Cache 分配通用删除命令。Maya 2026 cMuscle.mel 第 3281 行和 cMuscleSplineUI.mel 第 1772 行处理不同节点上的指定帧或独立控制值。Blender 的 physics_pointcache.cc 中 free_bake 和 remove 分别处理烘焙与完整缓存槽。现有 SOFT_BODY、Cloth 及 PC2 数据没有这两类独立身份。复用清除整份缓存会影响其他点和其他帧。保留原生缓存面板及 PC2 解除文件引用。

查到的 [Blender 肌肉工具](https://github.com/Himadri-Tech/Blender-Add-ons/blob/main/README.md)另有其骨架与烘焙体系，不能安全认领当前工程中已有的两类目标。没有引入依赖。只有具备专属标识、可精确寻址目标和范围，以及可恢复的原生处理路径后才接入这两个原行。

仅开发，交互验收随首版统一安排。
