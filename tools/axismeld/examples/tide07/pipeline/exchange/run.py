"""Build Tide 07 exchanges and verify the relocated result using fresh profiles."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from datetime import datetime


HERE = Path(__file__).resolve().parent
SOURCES = ("assets/Tide07.blend", "textures/HullMark.png")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def profile(root, phase, args):
    profile = root / "profiles" / phase
    profile.mkdir(parents=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(
        ("BLENDER_", "MAYA_", "PYTHON", "AXISMELD_", "AXM_", "TIDE_"))}
    for group in ("RESOURCES", "CONFIG", "SCRIPTS", "EXTENSIONS", "DATAFILES"):
        folder = profile / "user"
        if group != "RESOURCES":
            folder = folder / group.lower()
        folder.mkdir()
        env["BLENDER_USER_" + group] = str(folder)
    for key, name in (("MAYA_APP_DIR", "maya"), ("MAYA_PROJECT", "project"), ("TEMP", "tmp")):
        folder = profile / name
        folder.mkdir()
        env[key] = str(folder)
    frames = range(1, 145) if not args.sample else (1, 2, 19, 30, 55, 77, 96, 105, 120, 144)
    env.update(TMP=env["TEMP"], TMPDIR=env["TEMP"], MAYA_SKIP_USERSETUP_PY="1",
               MAYA_DISABLE_CIP="1", MAYA_DISABLE_ADP="1", MAYA_NO_HOME="1",
               PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", PYTHONIOENCODING="utf-8",
               PYTHONUTF8="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               TIDE_WORK=str(root), TIDE_SCRIPT=str(HERE), TIDE_PHASE=phase,
               TIDE_FRAMES=",".join(map(str, frames)), AXISMELD_MAYAPY=str(args.mayapy))
    return env


def run(root, phase, script, args):
    env = profile(root, phase, args)
    if script.startswith("maya"):
        # Windows mayapy can misdecode non-ASCII script arguments. Only copy our own script.
        local = root / "profiles" / phase / script
        shutil.copyfile(HERE / script, local)
        cmd = [args.mayapy, "-B", script]
        cwd = local.parent
    else:
        cmd = [args.axis, "--background", "--offline-mode", "--disable-autoexec", "--threads", "4",
               "--python-exit-code", "2", "--python", HERE / script]
        cwd = root
    log = root / (phase + ".log")
    print(datetime.now().strftime("%T"), phase, flush=True)
    with log.open("xb") as stream:
        proc = subprocess.run([str(x) for x in cmd], cwd=cwd, env=env,
                              stdout=stream, stderr=subprocess.STDOUT, timeout=750)
    result = log.read_bytes()
    if proc.returncode or b"DCC_OK" not in result or b"Traceback" in result:
        raise RuntimeError(f"Check {log} (exit {proc.returncode})")
    if b"unreleased ID" in result:
        print("Shutdown diagnostics:", log, flush=True)


def signature(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


def main():
    if sys.version_info < (3, 11) or not __debug__ or sys.platform != "win32":
        raise RuntimeError("Requires Windows, Python 3.11+ and enabled assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--axis", required=True, type=Path)
    parser.add_argument("--mayapy", required=True, type=Path)
    parser.add_argument("--project", type=Path, default=HERE.parents[1])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--sample", action="store_true", help="Ten frames only. Omitting this checks all 144.")
    args = parser.parse_args()
    args.axis = args.axis.resolve(strict=True)
    args.mayapy = args.mayapy.resolve(strict=True)
    project = args.project.resolve(strict=True)
    out = args.out.resolve()
    assert args.axis.suffix.lower() == ".exe" and args.mayapy.name.lower() == "mayapy.exe"
    assert not out.exists() and not out.is_relative_to(project)
    out.mkdir(parents=True)
    build, check = out / "prepare", out / "relocated"
    inputs = {name: sha(project / name) for name in SOURCES}
    for name, digest in inputs.items():
        target = build / "src" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project / name, target)
        assert sha(target) == digest

    run(build, "source", "scan.py", args)
    run(build, "export", "export.py", args)
    run(build, "package", "maya_ship.py", args)
    files = signature(build / "delivery")
    shutil.copytree(build / "delivery", check / "delivery")
    shutil.copytree(build / "geometry", check / "geometry")
    assert files == signature(check / "delivery")
    for name in ("blglb", "blfbx", "blma", "blmb"):
        run(check, name, "scan.py", args)
    for name in ("ma", "mb", "fbx"):
        run(check, name, "maya_scan.py", args)
    run(check, "compare", "compare.py", args)

    assert all(sha(project / name) == digest == sha(build / "src" / name)
               for name, digest in inputs.items())
    assert files == signature(build / "delivery")
    assert all(sha(check / "delivery" / name) == digest for name, digest in files.items())
    result = json.loads((check / "measurements.json").read_text(encoding="utf8"))
    result.update(inputs=inputs, sha256=files, axisSha256=sha(args.axis),
                  shutdownWarning="unreleased ID" in (build / "export.log").read_text("utf8", errors="replace"))
    clean = out / "verified" / "exchange"
    shutil.copytree(build / "delivery", clean)
    assert files == signature(clean)
    (clean / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False), "utf8")
    shutil.copyfile(HERE / "README.md", clean / "README.md")
    print("VERIFIED", len(result["frames"]), "frames", clean, flush=True)


if __name__ == "__main__":
    main()
