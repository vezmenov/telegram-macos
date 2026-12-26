import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter

if len(sys.argv) > 1:
    sys.path.insert(0, str(Path('packages/TelegramHost').resolve()))
    import build
    graph = Path(sys.argv[1])
    warm = graph.exists()
    known = json.loads(graph.read_text(encoding='utf-8')) if warm else {}
    def describe(folder):
        if not warm:
            known[str(folder)] = build.LinkedSources.ask(folder)
        return known[str(folder)]
    bundles = set()
    start = perf_counter()
    result = build.fingerprints(build.LinkedSources(describe, bundles=bundles))
    elapsed = perf_counter() - start
    if not warm:
        graph.write_text(json.dumps(known), encoding='utf-8')
    print(json.dumps([elapsed, {name: key for (_, name), key in result.items()}, sorted(bundles), len(known)]))
    sys.exit()

windows = sys.platform == 'win32'
baseline, candidate = '9586b92d2', 'dec660dec'
stamp = Path('core-xprojects/stamp.py')
versions = {r: subprocess.check_output(['git', 'show', f'{r}:core-xprojects/stamp.py']) for r in (baseline, candidate)}
for folder, names in {
    'ffmpeg/build/x64': ['include/libavformat/avformat.h', 'include/libavcodec/avcodec.h'],
    'loom-media/build': ['loom_media.lib' if windows else 'libloom_media.a'],
    'tinyasr/build/windows' if windows else 'tinyasr/build/linux': ['tinyasr.lib' if windows else 'libtinyasr.a'],
}.items():
    target = Path('core-xprojects') / folder
    target.mkdir(parents=True, exist_ok=False)
    for name in names:
        item = target / name
        item.parent.mkdir(parents=True, exist_ok=True)
        item.touch()
    (target / 'stamp').write_text('measurement-only')

def sample(version, graph, trace=False):
    stamp.write_bytes(versions[version])
    environment = os.environ.copy()
    if trace:
        log = graph.with_name(version + '.log')
        environment['GIT_TRACE'] = log.as_posix()
    raw = subprocess.check_output([sys.executable, '-IB', __file__, str(graph)], env=environment, text=True).splitlines()
    if raw[:-1]:
        print(*raw[:-1], sep='\n')
    seconds, keys, bundles, packages = json.loads(raw[-1])
    if trace:
        print(version, 'ls-files calls', log.read_text(errors='replace').count('built-in: git ls-files'))
    assert len(keys) == (15 if windows else 16) and all(keys.values()), [k for k,v in keys.items() if not v]
    return round(seconds, 4), keys, bundles, packages

with tempfile.TemporaryDirectory() as tmp:
    graph = Path(tmp).resolve() / 'packages.json'
    full = sample(baseline, graph)
    print('SwiftPM packages', full[3], 'helpers', len(full[1]), 'bundles', full[2])
    for ref in versions:
        assert sample(ref, graph, trace=True)[1:] == full[1:]
    for kind, file in [('clean', None), ('ChatUI', 'packages/ChatUI/Sources/ChatUI/LoomChatRows.swift'), ('PlatformServices', 'packages/PlatformServices/Sources/PlatformServices/AudioResampler.swift')]:
        if file:
            path = Path(file)
            original = path.read_bytes()
            path.write_bytes(original + b'\n')
        times = {r: [] for r in versions}
        expected = None
        for pair in range(4):
            for ref in list(versions)[::1 if pair % 2 == 0 else -1]:
                seconds, keys, bundles, packages = sample(ref, graph)
                expected = expected or keys
                assert keys == expected and bundles == full[2] and packages == full[3]
                times[ref].append(seconds)
        changed = [name for name in keys if keys[name] != full[1][name]]
        print(kind, 'changed keys', len(changed), 'of', len(keys))
        assert len(changed) == (len(keys) if kind == 'PlatformServices' else 0)
        for ref, runs in times.items():
            print(kind, ref, 'seconds', runs, 'median', round(median(runs), 4))
        if file:
            path.write_bytes(original)
