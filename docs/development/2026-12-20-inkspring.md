# R781 蜡笔钩挂回弹动画

Maya 2026 paintEffects/makeBrushSpring.mel 从笔画中点上一帧的位置与速度驱动笔刷 uniformForce，loopBrushAnim.mel 则调节湍流和缝隙的时间周期，bakeBrushSpringAnim.mel 对力分量逐帧采样。Blender 蜡笔没有这组笔刷属性。[GitHub SpringBones](https://github.com/artellblender/springbones) 面向姿态骨骼，有逐帧模拟依赖，不用于此处。

## 本机原生方案

以可移除的 Grease Pencil Hook 和独立空物体表现回弹。所有标题按实际动画语义标注。固定起点与持续时间、世界轴偏移、ELASTIC 插值周期，无动态物理、顺播状态或脚本回调。复用 ink_modifier 的选择与图层保护、矩阵绑定，动画和标签只在新控制物体与其动作中。仅当前可见图层的单根开放折线，中心取笔画中点，作用到该层各帧和渲染。原稿、其他物体及已有动画不改。原生 fcurve.cc 的 BEZT_IPO_ELASTIC 允许乱序求值。正文从当前帧开始，24 帧一轮，选项可调。

- 循环只接本命令创建的空物体单通道回弹。首尾归零，CYCLES 向后重复，正文无限，选项指定额外次数。已有其他修改器和已改写的关键帧不接管。
- 烘焙仅作用于同一来源。复制动作，原生 FCurve.bake 在副本上等间距取值，包含循环时先采样后去掉副本中的循环，使用线性键。animrig/intern/fcurve.cc 的 sample_fcurve_segment 直接 evaluate_fcurve，保持播放头和场景范围。正文覆盖原动画或循环至播放范围末尾，选项可指定范围和采样间隔。范围外副本保持首尾值，原动作启用假用户留存，可在动作编辑器重新选择。后续不会把烘焙动作认作弹性源。
- 三项均走确认，复核来源、场景、选区、图层、空物体和曲线。独占原生动作与绑定，拒绝跨场景、共享、驱动、NLA 和歧义关系。操作内失败回收或恢复；恢复不完整时保留原生撤销。
