from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

repo = Path.cwd()
host = Path('packages/TelegramHost')
if len(sys.argv) == 1:
    for tool in ('rustc', 'swift'):
        subprocess.run([tool, '--version'], check=True)
    for version in ('d0869936b', 'fe3116bec'):
        subprocess.run([sys.executable, '-IB', __file__, version], check=True)
    sys.exit()

version = sys.argv[1]
with tempfile.TemporaryDirectory() as td:
    root = Path(td).resolve()
    tree = root / 'checkout'
    stage = root / 'stage'
    stage.mkdir()
    for path in [host / f for f in ('mac.py', 'build.py', 'linked.py', 'requirements.py', 'unchanged.py')] + [Path('tools/package-app/package.py'), Path('core-xprojects/stamp.py')]:
        local = tree / path
        local.parent.mkdir(exist_ok=True, parents=True)
        local.write_bytes(subprocess.check_output(['git', 'show', f'{version}:{path.as_posix()}']))
    data = tree / 'submodules/libprisma/libprisma/grammars.dat'
    data.parent.mkdir(parents=True)
    data.touch()
    sys.path.insert(0, str(tree / host))
    import build
    a, b = root / 'scratch A', root / 'scratch B'
    source = tree / 'main.swift'
    source.write_text('print("warm")\n')
    options = SimpleNamespace(configuration='debug', services=None, sample_account=False)
    name = build.PROGRAM('Telegram')
    def program(scratch):
        return scratch/'debug'/name
    def seed(scratch):
        output = scratch/'debug'
        output.mkdir(exist_ok=True, parents=True)
        key = build.inputs(options, stage, scratch)
        assert key
        subprocess.run(['swiftc',str(source),'-o',str(program(scratch))],check=True,cwd=root)
        build.unchanged.finish(scratch/'last-build.json',key,[output],program(scratch))
    def check(scratch, label, expected):
        result = subprocess.run([sys.executable,'-B',str(host/'build.py'),'--unchecked','--only-app','--engine',str(stage),'--scratch',str(scratch)],capture_output=True,text=True,cwd=tree)
        if not result.returncode:
            assert 'Nothing changed since the last build' in result.stdout
            selected = Path(result.stdout.splitlines()[-1])
            value = subprocess.check_output([str(selected)],text=True).strip()
            print(version, label, 'returned',selected.relative_to(root),'which printed',value)
            assert selected == program(expected) and value=='warm'
        else:
            assert expected is None and '--only-app needs the helpers' in result.stderr, result.stderr[-1000:]
            print(version, label, 'rejected copied record, reached the missing-helper check')
    seed(a)
    shutil.copytree(a,b)
    program(b).unlink()
    check(a, 'unchanged original', a)
    check(b, 'B missing its executable', a if version=='d0869936b' else None)
    seed(b)
    check(b, 'after compiling in B', b)
    check(a, 'original again', a)
