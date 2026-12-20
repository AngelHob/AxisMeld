# R386 粒子标记与实例的独立显示

沿用[当前视窗子分类](2026-12-20-role-visibility.md)和[个人显示预设](2026-12-20-rolepresets.md)。在 Viewport 与 Playblast 原 nParticles、Particle Instancers 行共用表中追加位 8、9，保持旧八位顺序。前者只过滤旧式发射粒子标记，后者只过滤粒子生成的实例。两个开关均不写发射器、实例原物体、毛发曲线、粒子系统或渲染设置。作为独立显示类别，不假设所有实例都是网格。

- 物体模式沿用 Maya 视区的现有命令分发和热盒勾选。根据原生 axismeld_hidden_roles 的整数范围识别完整八位或十位。旧宿主的两项新命令不可用且不勾选。显示全部只清已支持位，隐藏全部保留子项状态。
- 个人预设继续使用 v1，允许仅类型、类型加图像及完整八位、类型加图像及完整十位。按本机能力保存。应用时只改预设明确包含的位，旧八位预设不改粒子显示，未知位原样保留。旧宿主能读混合文件并保留十位记录，不能部分应用包含未知能力的十位预设。拒绝其他残缺组合，保留原有文件锁、备份和失败回滚。
- 顶栏显式分组、拍屏掩码能力及 C++ 绘制由主线接入。两个命令为 display.viewport_nparticles 与 display.viewport_particle_instancers，拍屏沿用 playblast.nparticles 和 playblast.particle_instancers。
