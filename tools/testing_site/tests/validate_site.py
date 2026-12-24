#!/usr/bin/env python3
"""Validate only public portal source data; never read the private test ledger."""
from __future__ import annotations

import json
from pathlib import Path
import re
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def main():
    catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8-sig"))
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8-sig"))
    assert catalog["schemaVersion"] == config["schemaVersion"] == 1
    assert config["buildId"] and config["sourceBranch"]
    items = catalog["items"]
    assert items, "The public test catalog must not be empty."
    seen = set()
    groups = set()
    previous_group = None
    for item in items:
        assert re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", item["id"]), item
        assert item["id"] not in seen, item["id"]
        seen.add(item["id"])
        assert isinstance(item["title"], str) and item["title"]
        assert isinstance(item["group"], str) and item["group"]
        family, separator, name = item["group"].partition(" · ")
        assert family in {"热盒", "菜单", "通用", "其他"} and separator and name, item["group"]
        if item["group"] != previous_group:
            assert item["group"] not in groups, f"Category is not contiguous: {item['group']}"
            groups.add(item["group"])
            previous_group = item["group"]
        for field in ("steps", "expected"):
            assert isinstance(item[field], list) and item[field], (item["id"], field)
            assert all(isinstance(value, str) and value for value in item[field])
        assert set(item) <= {"id", "title", "group", "steps", "expected", "isNew", "superseded", "maintainerStatus"}, item["id"]
        assert item.get("maintainerStatus") in {None, "pending", "untested", "tested", "passed", "failed"}
    production_ids = {f"PR-{index:02d}" for index in range(1, 12)}
    assert {key for key in seen if key.startswith("PR-")} == production_ids
    docking_ids = {f"DOCK-{index:02d}" for index in range(1, 21)}
    assert {key for key in seen if key.startswith("DOCK-")} == docking_ids
    assert [item["id"] for item in items if item["id"] in docking_ids] == sorted(docking_ids)
    # The File category precedes the toolbar group in the entry-point catalog.
    bar_ids = ["BAR-12"] + [f"BAR-{index:02d}" for index in range(1, 12)]
    bars = [item for item in items if item["id"].startswith("BAR-")]
    assert [item["id"] for item in bars] == bar_ids
    assert bars[0]["group"] == "菜单 · File 文件"
    assert all(item["group"] == "通用 · 顶栏、工具架与视图菜单" for item in bars[1:])
    retention_groups = {
        "RET-01": "通用 · 面板停靠与选项卡",
        "RET-02": "通用 · 浮窗与多显示器",
        "RET-03": "通用 · 顶栏、工具架与视图菜单",
        "RET-04": "通用 · 全局栏与工作区",
        "RET-05": "通用 · 顶栏、工具架与视图菜单",
        "RET-06": "通用 · 顶栏、工具架与视图菜单",
        "RET-07": "通用 · 面板停靠与选项卡",
        "RET-08": "通用 · 顶栏、工具架与视图菜单",
        "RET-09": "通用 · 全局栏与工作区",
        "RET-10": "通用 · 全局栏与工作区",
        "RET-11": "通用 · 浮窗与多显示器",
        "RET-12": "通用 · 全局栏与工作区",
        "RET-13": "菜单 · Windows 窗口",
        "RET-14": "菜单 · Windows 窗口",
        "RET-15": "通用 · 跨入口操作与回归",
        "RET-16": "通用 · 时间轴与播放范围",
        "RET-17": "通用 · 改键、配置与输入隔离",
        "RET-18": "通用 · 跨入口操作与回归",
        "RET-19": "菜单 · Windows 窗口",
        "RET-20": "菜单 · Windows 窗口",
        "RET-21": "菜单 · Current Pane → Renderer",
        "RET-22": "菜单 · Help 帮助",
        "RET-23": "通用 · Q/W/E/R 工具热盒交互",
        "RET-24": "通用 · 浮窗与多显示器",
        "RET-25": "通用 · 全局栏与工作区",
        "RET-26": "通用 · 顶栏、工具架与视图菜单",
        "RET-27": "通用 · 跨入口操作与回归",
        "RET-28": "热盒 · Shift+RMB Face 建模",
        "RET-29": "通用 · Q/W/E/R 工具热盒交互",
        "RET-30": "菜单 · Windows 窗口",
        "RET-31": "菜单 · Windows 窗口",
        "RET-32": "菜单 · Mesh Display 网格显示",
        "RET-33": "热盒 · RMB 组件切换与对象上下文",
        "RET-34": "菜单 · Windows 窗口",
        "RET-35": "通用 · 顶栏、工具架与视图菜单",
        "RET-36": "通用 · 全局栏与工作区",
        "RET-37": "通用 · Q/W/E/R 工具热盒交互",
        "RET-38": "通用 · 热盒布局、外划与取消",
        "RET-39": "热盒 · RMB 组件切换与对象上下文",
        "RET-40": "菜单 · Mesh Display 网格显示",
        "RET-41": "菜单 · Select 选择",
        "RET-42": "菜单 · Windows 窗口",
        "RET-43": "通用 · 顶栏、工具架与视图菜单",
        "RET-44": "通用 · Q/W/E/R 工具热盒交互",
        "RET-45": "菜单 · Edit 编辑",
        "RET-46": "菜单 · Curves 曲线",
        "RET-47": "通用 · 全局栏与工作区",
        "RET-48": "通用 · Q/W/E/R 工具热盒交互",
        "RET-49": "通用 · 热盒布局、外划与取消",
        "RET-50": "热盒 · RMB 组件切换与对象上下文",
        "RET-51": "通用 · Q/W/E/R 工具热盒交互",
        "RET-52": "菜单 · Windows 窗口",
        "RET-53": "菜单 · Mesh Display 网格显示",
        "RET-54": "其他 · 预览包与公开测试反馈",
        "RET-55": "其他 · 预览包与公开测试反馈",
        "RET-56": "热盒 · Views 视图",
        "RET-57": "通用 · 热盒布局、外划与取消",
        "RET-58": "通用 · Q/W/E/R 工具热盒交互",
        "RET-59": "通用 · Q/W/E/R 工具热盒交互",
        "RET-60": "通用 · 改键、配置与输入隔离",
        "RET-61": "通用 · 跨入口操作与回归",
        "RET-62": "通用 · 时间轴与播放范围",
        "RET-63": "菜单 · Preferences → Keymap 键位设置",
        "RET-64": "通用 · Q/W/E/R 工具热盒交互",
        "RET-65": "菜单 · File 文件",
        "RET-66": "菜单 · Mesh Display 网格显示",
        "RET-67": "其他 · 预览包与公开测试反馈",
        "RET-68": "通用 · 全局栏与工作区",
        "RET-69": "通用 · 热盒布局、外划与取消",
        "RET-70": "通用 · 顶栏、工具架与视图菜单",
        "RET-71": "菜单 · Select 选择",
        "RET-72": "通用 · 跨入口操作与回归",
        "RET-73": "热盒 · Shift+RMB Face 建模",
        "RET-74": "菜单 · Mesh Display 网格显示",
    }
    assert {item["id"]: item["group"] for item in items if item["id"].startswith("RET-")} == retention_groups
    current = [item for item in items if not item["superseded"]]
    assert (len(items), len(current), sum(item["isNew"] for item in items)) == (621, 604, 216)
    assert sum(item["maintainerStatus"] == "pending" for item in current) == 559
    assert sum(item["maintainerStatus"] == "tested" for item in current) == 45
    assert sum(item["maintainerStatus"] == "tested" for item in items) == 47
    recent_ids = production_ids | docking_ids | set(bar_ids) | set(retention_groups)
    for item in items:
        if item["id"] in recent_ids:
            assert item["isNew"] and not item["superseded"] and item["maintainerStatus"] == "pending"
            assert len(item["steps"]) >= 2 and len(item["expected"]) >= 2
    public_text = json.dumps([catalog, config], ensure_ascii=False)
    for pattern in (r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]", r"file://", r"chatgpt\.site", r"localhost", r"127\.0\.0\.1", r"gh[pousr]_[A-Za-z0-9]{20,}", r"github_pat_", r"Bearer\s+[A-Za-z0-9_-]{16,}"):
        assert not re.search(pattern, public_text, re.I), f"Private/local value in public payload: {pattern}"
    if config.get("windowsDownloads") is not None:
        assert config["repoUrl"] == "https://github.com/AngelHob/AxisMeld"
        assert config["releaseUrl"] == config["repoUrl"] + "/releases/tag/" + config["buildId"]
        names = config["windowsDownloads"]
        assert set(names) == {"setup", "zip"}
        assert re.fullmatch(r"AxisMeld-[0-9A-Za-z.-]+-Setup[.]exe", names["setup"])
        assert names["zip"] == "AxisMeld-" + config["buildId"].removeprefix("axismeld-") + "-windows-x64.zip"
        build = config["buildId"].removeprefix("axismeld-").removesuffix("-preview")
        assert names["setup"].lower() == ("AxisMeld-" + build + "-Setup.exe").lower()
    for key in ("repoUrl", "releaseUrl"):
        if config.get(key):
            url = urlparse(config[key])
            assert url.scheme == "https" and url.netloc == "github.com", key
    if "demoBvid" in config:
        assert re.fullmatch(r"BV[A-Za-z0-9]{10}", config["demoBvid"]), "Invalid demo video ID"
    assert config["feedback"]["mode"] in {"github", "external", "disabled"}
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assets = re.findall(r'(?:src|href)="(\./[^"]+)"', html)
    for asset in assets:
        assert (ROOT / asset).exists(), asset
    assert "https://" not in html and "http://" not in html, "Outbound links must come from the checked config."
    app = (ROOT / "app.mjs").read_text(encoding="utf-8")
    assert "innerHTML" not in app and "insertAdjacentHTML" not in app
    assert "PAGE_SIZE = 50" in app
    print(json.dumps({"result": "passed", "items": len(items), "unique_ids": len(seen), "categories": len(groups), "recent": sum(i.get("isNew", False) for i in items), "historical": sum(i.get("superseded", False) for i in items), "historically_tested": sum(i.get("maintainerStatus") == "tested" for i in items), "relative_assets": len(assets)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
