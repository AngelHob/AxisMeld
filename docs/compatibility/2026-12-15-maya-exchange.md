# Maya 2026.2 双向静态 FBX 验收

2026-12-15 · [验证设计](../development/2026-12-15-maya-exchange.md)

本轮候选程序与 Maya 2026.2 的原生 FBX 插件完成 **7 项接收端比对**。Blender 的 6 次导入均逐角核对边索引、检查日志并对副本网格再次校验。没有面角边诊断，二次校验全部无需修正。Maya 导入、导出及进程日志均未见错误或警告。

## 最终程序复验

最终 `native-run` 的可执行文件 SHA-256 为 `8632f5f66ad7e1833fc81c5a1cecede8081bb0d8624437dcc10e7693d82fae45`。使用单独副本和新配置重跑全部路径，**7 项再次通过**。下表所列的文件重新生成。除进程号外，九份场景观测与初测完全一致，七组最大误差也与下文数值表一致。六次导入二次校验均无需修正，日志未见面角边诊断。

| 最终复验文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| blender.fbx | 16476 | `532970b870c7d4b6351ddcc3c9a2fe1d5cdedcd6abc4ff57061cde5898e39f7f` |
| roundtrip.fbx | 24416 | `25fa9c0dbdbfb22f1871cb32a7c64cbab1c504bcd3ec04e69f21a60aa9118b1f` |
| native.fbx | 22944 | `904ef48c354b8edd88c5d97180d83246aaf93c56e72527bc607804edbbcefd72` |

最终证据在 `gui-2026-12-15-production/verified-8632f5f6/maya-exchange/`。在该目录执行 `python -B compare.py r01` 可复核。最终 `r01/summary.json` 的 SHA-256 为 `5084ca688457048e4172a42a8203d395664e54790dbefe4fe63dbf93aea9f446`。此处的同级 `trial-run` 是为复用原始脚本而保存的最终程序副本，脚本内容和初测完全相同。

## 样件与环境

- Windows。AxisMeld 0.1.0-dev，Blender 5.4.0 Alpha。隔离配置、工厂启动、离线、禁自动执行。测试时 `blender.exe` 的 SHA-256 为 `f10b921392d47f92945b7c7107b94df47768df151001143486b43a5dd1d9b658`。
- Maya 使用单独的 mayapy，API 20260200，fbxmaya 2020.3.9，空场景、独立配置。使用内置 FBX 命令重置导入和导出设置，导出选中的单个模型。所有路径均使用真实 FBX 文件。
- Blender 构建 TravelPrism，带 PrismUV、CopperRed、LakeBlue。Maya 在新场景用 MFnMesh 独立构建 NativeWedge，带 map1、SlateGray、MossGreen。两件都使用平移、旋转、非等比缩放，含 6 个顶点、9 条边、2 个三角面、3 个四边面、18 个面角。两材质逐面交替。
- 以世界坐标比对，将 Maya 厘米坐标 (x, y, z) 映射为 Blender 米坐标 (x, −z, y) / 100。按最近位置进行顶点一一匹配。检查无向边集合、面绕序、每个角的边和法线、UV、每个面的材质分配、色值和 UV 层名。允许重编号和同一面循环移位。

## 数值结果

表中取所有分量的最大绝对误差。所有路径 UV 和 RGB 分量误差均为 0。所有面绕序、边、材质名称、逐面分配、UV 层名一致。

| 接收路径 | 位置误差（米） | 单位法线误差 |
| --- | ---: | ---: |
| Blender → Maya | 4.29e−7 | 9.65e−8 |
| Blender 自回读，默认 | 9.54e−7 | 1.19e−7 |
| Blender 自回读，Legacy | 9.54e−7 | 1.19e−7 |
| Blender → Maya → 默认 | 9.54e−7 | 1.19e−7 |
| Blender → Maya → Legacy | 9.54e−7 | 1.19e−7 |
| Maya 独建 → 默认 | 3.33e−7 | 1.59e−7 |
| Maya 独建 → Legacy | 1.02e−7 | 8.80e−8 |

Blender 原始样件按面使用平面着色，未逐边设置锐边标志。交换后 9 条边均为显式硬边，逐角法线符合上表。Maya 将 Blender 材质接收为 Phong，Maya 独建样件使用 Lambert。RGB 一致仅代表基色属性，未检验渲染外观、材质网络、贴图、蒙皮和动画。

## 初测证据与复验

| 文件 | 格式版本 | 字节数 | SHA-256 |
| --- | ---: | ---: | --- |
| blender.fbx | 7400 | 16476 | `e0b815600ba3157056e9c5ad17f2944b17a909c496fdaecdee3d7e4c7e61b340` |
| roundtrip.fbx | 7700 | 24336 | `5d77683efec7878b51dc7b1fc0d75ed0ba6e2deffd9694a2be5b0987c5215b4b` |
| native.fbx | 7700 | 22880 | `49a57692b47a1a601d4491014d2eb9cbf521a1d7a0c66687ed133e3f4c771dc6` |

构建证据目录为 `gui-2026-12-15-production/maya-exchange/`，独立于源码仓库。`r01` 内有原始数据、日志和 `summary.json`。在证据目录运行以下命令可复核历史数据或用空的新编号整批重测。脚本使用本机源码目录、同级 `trial-run` 和 Maya 2026 的默认安装位置。重测文件可能包含不同创建时间，按数据比对判断结果。

```powershell
python -B compare.py r01
python -B run.py r02 export control maya receive
python -B compare.py r02
```
