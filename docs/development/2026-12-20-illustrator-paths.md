# 创建 → Adobe Illustrator 对象

2026-12-20 · R156 · MB-17 / BI-H01

## 工作流

[Maya 2026 的导入入口](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-EF3ED536-7C44-4225-AD4F-2FB0E0DD0362.htm)和[选项说明](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-Basics/files/GUID-C7643B14-3D11-41C9-8674-502369F5F601.htm)区分 Illustrator 8 路径和倒角多边形。保留现有 SVG 曲线和蜡笔命令。使用 CreateIllustratorCurves 及其原行选项，顶栏、热盒和命令目录共用入口。按钮打开选择器，选项入口显示参数。导入前后不更改编辑器模式、原对象数据或源文件。

- 仅接本地 Illustrator 8 文本型 AI 或 EPS。读取已展开的线段和三次贝塞尔，保留每段手柄、开闭和复合路径。先转轮廓再导入文字。现代 PDF 型 AI、通用 PostScript、外部资源、图片、文字形状、剪贴蒙版和任意程序不在范围内。只读路径数据，不执行文档中的程序。
- 曲线输出使用可编辑原生贝塞尔。倒角输出使用 Blender 二维曲线的填充、挤出和倒角并复制求值后的网格，要求闭合轮廓。复合路径在同一个二维曲线内填充，保留孔洞。分开绘制的独立形状分别成对象，按原图相对位置放置。支持按图稿点数换算、整体居中和目标宽度。
- 文件选择期间复核原视窗、工作区、视图层和集合。先解析整份路径，再建立对象。超出预算、无路径、开放线倒角或生成失败时恢复选择并清理本次创建的数据。首批为一次导入，不写外部引用或自动重载。

## 来源与包体

Blender 已有 SVG 导入、贝塞尔样条和曲面网格化，无需重复引入。AI8 部分按 GPL-2.0-or-later 集成 Howard Trickey 的 HWTPYVEC，使用 [vecfile.py](https://github.com/scottvdp/HWTPYVEC/blob/23c8d293f38f9516305370f5617537a70bdbb81f/vec/vecfile.py) 的路径状态、复合路径与手柄处理及 [geom.py](https://github.com/scottvdp/HWTPYVEC/blob/23c8d293f38f9516305370f5617537a70bdbb81f/vec/geom.py) 的几何表示和二维变换。固定上游提交 `23c8d293f38f9516305370f5617537a70bdbb81f`。保留许可，解释本地改动，随本项目提供相应源码。只打包适配后的路径子集，不引入 PDF、SVG、上游网格器、旧版插件面板或外部进程。

集中验收保留 AI8 直线、三次曲线、复合字形、描边开曲线、孤立点、超大输入、PDF 格式提示、取消、撤销、选择恢复与原 SVG 命令。
