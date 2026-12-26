"""Observe build.py up to its first native build, then time the uninstrumented CLI."""
import json
import os
from pathlib import Path
import runpy
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace

host = Path('packages/TelegramHost').resolve()
if sys.argv[1:2] == ['observe']:
    script = sys.argv[2]
    sys.argv = sys.argv[2:]
    counts = dict(scans=0, tools=[])
    def observe(event, args):
        if event == 'os.scandir':
            counts['scans'] += 1
        elif event == 'subprocess.Popen':
            # On Windows Python gives the command line and may omit the executable.
            command = args[1]
            tool = args[0] or (command.split()[0] if isinstance(command, str) else command[0])
            counts['tools'].append(Path(tool).stem)
    sys.addaudithook(observe)
    try:
        runpy.run_path(script, run_name='__main__')
    finally:
        print(json.dumps(counts))
    raise SystemExit(0)

print(sys.version)
sys.path.insert(0, str(host))
import build

old = host / 'before_test.py'
old.write_bytes(subprocess.check_output(['git','show','2cc568427:packages/TelegramHost/build.py']))
scripts = {'before': old, 'after': host / 'build.py'}
print('Source tree with Loom, libprisma, Telegram-iOS. No app compilation or staged engine.')
print('Main repo and module revisions')
for module in ['.', 'packages/Loom', 'submodules/libprisma', 'submodules/telegram-ios']:
    print(module, subprocess.check_output(['git','-C',module,'rev-parse','HEAD'],text=True).strip())
assert build.GRAMMARS.is_file()
with TemporaryDirectory(prefix='test record ') as temp:
    base = Path(temp).resolve()
    engine, scratch = base / 'engine', base / 'scratch'
    output = scratch / 'debug'
    (engine / 'native').mkdir(parents=True)
    output.mkdir(parents=True)
    app, record = output / build.PROGRAM('Telegram'), scratch / 'last-build.json'
    app.write_bytes(b'example output')
    options = SimpleNamespace(configuration='debug',sample_account=False,services=None)
    before = build.inputs(options, engine, scratch)
    assert before, 'The checkout must have a readable footprint'
    build.unchanged.finish(record, before, [output], app)
    data = record.read_bytes()

    def invoke(label, test, observe=False, hit=False):
        record.write_bytes(data)
        command = [sys.executable, '-IB']
        if observe:
            command += [__file__, 'observe']
        command += [str(scripts[label]), '--unchecked', '--engine', str(engine), '--scratch', str(scratch)]
        if test:
            command.append('--test')
        start = perf_counter()
        result = subprocess.run(command, capture_output=True, text=True, timeout=90)
        elapsed = perf_counter() - start
        if hit:
            assert result.returncode == 0 and 'Nothing changed since the last build' in result.stdout, (result.stderr[-600:],result.stdout[-200:])
            assert record.read_bytes() == data
        else:
            assert result.returncode and 'could not find' in result.stderr and 'Cargo.toml' in result.stderr, result.stderr[-700:]
            assert not record.exists()
        if observe:
            trace = json.loads(result.stdout.splitlines()[-1])
            print('audit',label,'test' if test else 'ordinary',trace)
            if label == 'after' and test:
                assert trace['tools'] == ['cargo'] and trace['scans'] < 10
            else:
                assert trace['tools'][:2] == ['swift','rustc'] and trace['scans'] > 1000
        return elapsed

    for label in scripts:
        invoke(label, False, hit=True)
        invoke(label, True, observe=True)
        invoke(label, True)
        print(label, 'unchanged reused, --test reached Cargo, matching record removed')
    for mode in ['test', 'ordinary-hit']:
        samples = {key: [] for key in scripts}
        for i in range(6):
            for label in list(scripts)[::1 if i%2 == 0 else -1]:
                samples[label].append(invoke(label, mode=='test',hit=mode=='ordinary-hit'))
        for label, times in samples.items():
            print('seconds',mode,label, 'median %.4f range %.4f..%.4f' % (statistics.median(times), min(times), max(times)),[round(t,4) for t in times])
    (engine / 'Chat.swift').write_text('struct NewScreen {}')
    for label in scripts:
        invoke(label, False, observe=True)
        print(label, 'regular build after source edit reached Cargo and removed the record')
old.unlink()
