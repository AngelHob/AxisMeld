# AxisMeld 下载与反馈

GitHub Pages 部署 index.html、styles.css、app.mjs、favicon.svg、config.json 和 media 下原有演示。HTML 使用直接下载链接，config.json 供版本检查和其他工具读取。发布时更新两处并执行测试。演示仍标注其真实版本。

问题和建议通过 GitHub Issues 提交。网页不收集访客信息，不读取本机旧记录。原手动验收目录只作为历史数据保存在开发仓库，不部署到站点。参见[反馈流程](../../docs/development/2026-12-25-github-feedback.md)。

在本目录运行 `python -B -X utf8 tests/validate_site.py` 检查链接，执行 `node tests/browser_check.mjs <输出目录>` 用桌面和窄屏浏览器检查页面。浏览器用例需要 Playwright 和 Edge，支持通过 PLAYWRIGHT_MODULE 与 BROWSER_EXECUTABLE 指定本机路径。

## 发布时核对源码

网页可以先制作。生成最终便携包后，使用同一份打包结果执行 `python -B -X utf8 tests/validate_site.py --package-summary <打包目录>/summary.json`，核对版本标签和“查看源码”链接。若构建更换了提交，须更新页面再发布。沿用已核过的布局与交互结果，只复查变更部分。发布后的网址应与 GitHub 试用版的源码标签一致。
