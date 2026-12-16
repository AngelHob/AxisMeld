# Tide 07 · 潮汐 07

这是一个可以重做的 6 秒水下科考镜头。主场景以米为单位，向上为 Z，前方为 +X。24 fps，1 至 144 帧。请复制完整目录后再开始修改。

## 打开成品

| 文件 | 用途 |
| --- | --- |
| preview/Tide07.mp4 | 1280 × 720 成片，H.264 与双声道 AAC |
| preview/hero_0122.png | 1920 × 1080 第 122 帧 |
| shots/Tide07.blend | 关联资产、飞行控制、三台相机、灯光、海底布景、气泡和合成 |
| assets/Tide07.blend | 可编辑载具库，含 UV、材质、机械臂、软管线性蒙皮和推进器 |
| edit/Tide07_Edit.blend | 三段序列与原始声音。可在视频序列编辑器中修改剪点、混音和输出 |
| exchange/README.md | 潜航器本体的 Maya、FBX、GLB 副本及转换限制 |

在 AxisMeld 里用文件菜单打开镜头，切到动画工作区，进入摄像机视图。拖动时间轴查看三个机位的切换。第 1 至 42 帧为下潜，43 至 102 帧为取样，103 至 144 帧为上浮。可到第 96 帧检查夹爪张开，第 105 帧检查闭合。模型主库与镜头使用同名文件，分属不同子目录。

## 交接制作

1. 在资产库里编辑 Hull_Pressure、Decal_Port 或 RIG_Sub。两个铭牌使用 textures/HullMark.png。骨骼 Shoulder、Elbow 有机械限位。Finger.A、Finger.B 分别控制钳口。Rotor.L、Rotor.R 反向转动。
2. 保存库，重开镜头或重新加载库。在镜头中用 Tide07 • flight 控制路径。采样物的位置已逐帧烘焙，改臂长或飞行曲线后也要更新取样物的轨迹。
3. 在特效工作区选择 Bubble columns 或 Underwater snow 编辑几何节点。在渲染工作区检查灯光和 Finish • cool water 合成组。镜头默认用 Cycles CPU、16 采样、降噪和 AgX。
4. 重渲有变动的帧，保留 render/Tide_0001.png 到 Tide_0144.png 的文件名。在剪辑工程内检查三段图片和 edit/Sonar.wav 后输出成片。切勿单独移动 .blend 或更改纹理相对位置。

## 在空目录复建

以下命令用于 Windows PowerShell，位置为新建的工程目录。源码仓库只提供生成脚本。把本目录下的 pipeline 复制到空目录，先把 $exe 设为 AxisMeld.exe 的绝对路径。普通 Python 需要 Pillow，铭牌使用 Windows Arial Bold。验片需要 FFmpeg 和 ffprobe。默认不需要 Maya，制作 Maya 交换件时另见 pipeline/exchange/README.md。

脚本只用于复建和自动检查，会写入同名输出。二次制作请用副本。运行时先检查每一步的退出码再继续。

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw '请先设置 $exe' }
foreach ($dir in 'assets','textures','shots','render','preview','edit','reports') {
    New-Item -ItemType Directory -Path $dir | Out-Null
}
python -B pipeline/decals.py
python -B pipeline/run.py $exe asset
python -B pipeline/run.py $exe shot
python -B pipeline/run.py $exe validate
python -B pipeline/run.py $exe render hero 1920 56 122
python -B pipeline/run.py $exe render final 1280 16
python -B pipeline/sound.py
python -B pipeline/run.py $exe edit
python -B pipeline/run.py $exe conform output
python -B pipeline/check_media.py
```

单帧测试可用 `python -B pipeline/run.py $exe render proof 768 6 96`。只在通过完整性检查的序列上续算，`render resume 1280 16` 会跳过已有帧。生成脚本使用了 Blender 5.4 开发版 API，旧版和后续主版本需重新核对。

检测记录见 reports。工程外部引用、网格与 UV、变形、切镜和粒子在独立进程检查。成片逐帧解码，对比每张源图、帧数、音频和时长。样例的结果不代表其他项目或插件均已验收。
