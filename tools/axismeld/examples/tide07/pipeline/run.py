"""Run a project step in an isolated background process. Use a writable project copy."""
import argparse, os, tempfile, sys, subprocess
from pathlib import Path
P=Path(__file__).resolve().parent
ap=argparse.ArgumentParser()
ap.add_argument('binary',type=Path)
ap.add_argument('step')
ap.add_argument('args',nargs='*')
opt=ap.parse_args()
file=P/(opt.step+'.py')
assert file.is_file() and file.resolve().parent==P
with tempfile.TemporaryDirectory(prefix='tide07_') as d:
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('BLENDER_', 'PYTHONPATH','PYTHONHOME'))}
    for name in ['CONFIG','SCRIPTS','DATAFILES','EXTENSIONS','RESOURCES']:
        root=Path(d)/name
        root.mkdir()
        env['BLENDER_USER_'+name]=str(root)
    env.update(PYTHONDONTWRITEBYTECODE='1',TEMP=d,TMP=d,TMPDIR=d,PYTHONUTF8='1')
    cmd=[str(opt.binary.resolve(strict=True)),'--background','--factory-startup','--offline-mode','--disable-autoexec','--threads','24','--python-exit-code','1','--python',str(file),'--',*opt.args]
    raise SystemExit(subprocess.call(cmd,env=env,cwd=P.parent))
