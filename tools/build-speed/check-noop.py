import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

root = Path.cwd()
measure = Path('tools/build-speed/measure.py')
host = Path('packages/TelegramHost')
old = subprocess.check_output(['git','show','HEAD~2:tools/build-speed/measure.py'])
for tool in ['swift', 'rustc']:
    subprocess.run([tool, '--version'], check=True)
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp).resolve()
    os.chdir(work)
    for path in [host / f for f in ('mac.py', 'build.py', 'linked.py', 'requirements.py', 'unchanged.py')] + [measure, Path('tools/package-app/package.py'), Path('core-xprojects/stamp.py')]:
        path.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(root / path, path)
    data = Path('submodules/libprisma/libprisma/grammars.dat')
    data.parent.mkdir(parents=True)
    data.touch()
    sys.path.insert(0, str(host.resolve()))
    import build
    engine = (work/'stage')
    engine.mkdir()
    scratch = (host/'.build').resolve()
    out = scratch/'debug'
    out.mkdir(parents=True)
    program = out / build.PROGRAM('Telegram')
    source = Path('main.swift')
    source.write_text('print("warm")\n')
    subprocess.run(['swiftc', str(source), '-o', str(program)], check=True)
    assert subprocess.check_output([str(program)]).strip() == b'warm'
    options = SimpleNamespace(configuration='debug', services=None, sample_account=False)
    record = scratch/'last-build.json'
    def seed():
        key = build.inputs(options, engine, scratch)
        assert key
        build.unchanged.finish(record,key,[out],program)
    def check():
        result = subprocess.run([sys.executable,'-B',str(host/'build.py'),'--only-app','--unchecked','--engine',str(engine)],capture_output=True, text=True)
        if 'Nothing changed since the last build' not in result.stdout:
            print('control failed:',result.stdout[-400:],result.stderr[-400:])
            raise SystemExit(1)
    for version, data, explicit in [('baseline, explicit scratch output',old,True), ('baseline, default output',old,False), ('candidate, default output',(root/measure).read_bytes(),False)]:
        measure.write_bytes(data)
        seed()
        check()
        logdir = scratch/'external' if explicit else work if data == old else scratch/'measurements'
        args = ['--out',str(logdir)] if explicit else []
        run = subprocess.run([sys.executable,'-B',str(measure),'noop','--engine',str(engine),'--build-arg=--unchecked','--runs','3',*args],capture_output=True,text=True)
        assert run.returncode == 0,run.stderr[-600:]
        rows = [json.loads(s) for s in (logdir/'results.jsonl').read_text().splitlines()]
        logs = [Path(row['log']).read_text() for row in rows]
        hits = sum('Nothing changed since the last build' in log for log in logs)
        print(version, 'warm record hits:', hits, 'out of', len(rows), 'status:',[row['status'] for row in rows])
        if not hits:
            print('miss reached helper check:', logs[0][-300:])
        assert len(rows) == 3 and hits == (0 if data == old and not explicit else 3)
    source.write_text('print("edited")\n')
    assert not build.unchanged.program(record, build.inputs(options,engine,scratch))
    print('Swift source edit still invalidates the record')
    os.chdir(root)
