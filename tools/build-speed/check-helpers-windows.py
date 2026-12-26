import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

host = Path('packages/TelegramHost')
if len(sys.argv) > 1:
    sys.path.insert(0, str(host.resolve()))
    import build
    trace = []
    def describe(folder):
        start = time.perf_counter()
        answer = build.LinkedSources.ask(folder)
        trace.append([folder.name, round(start - zero, 3), round(time.perf_counter() - start, 3)])
        return answer
    bundles = set()
    zero = time.perf_counter()
    keys = build.fingerprints(build.LinkedSources(describe, bundles=bundles))
    elapsed = time.perf_counter() - zero
    print(json.dumps([elapsed, {name: key for (_, name), key in keys.items()}, sorted(bundles), trace]))
    sys.exit()

base = 'fe58075ac954b4180f66e981bad6f444c4e06644'
def sample(which):
    for name in ('linked.py', 'build.py'):
        path = host / name
        path.write_bytes(subprocess.check_output(['git', 'show', f'{which}:{path.as_posix()}']))
    raw = subprocess.check_output([sys.executable, '-IB', __file__, 'once'], text=True).splitlines()
    print(*raw[:-1], sep='\n')
    duration, keys, bundles, trace = json.loads(raw[-1])
    print(which[:9], round(duration, 3), len(keys), len(bundles), len(trace))
    assert len(keys) == 15 and all(keys.values()), [k for k,v in keys.items() if not v]
    return duration, keys, bundles, trace

print('Manifest-only fixture for the native file existence checks. No app or libraries built.')
for folder, files in {
    'ffmpeg/build/x64': ['include/libavformat/avformat.h', 'include/libavcodec/avcodec.h'],
    'loom-media/build': ['loom_media.lib' if sys.platform == 'win32' else 'libloom_media.a'],
    'tinyasr/build/windows' if sys.platform == 'win32' else 'tinyasr/build/linux': ['tinyasr.lib' if sys.platform == 'win32' else 'libtinyasr.a'],
}.items():
    root = Path('core-xprojects') / folder
    root.mkdir(parents=True, exist_ok=False)
    for leaf in files:
        entry = root / leaf
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.touch()
    (root / 'stamp').write_text('benchmark-only')
before = sample(base)
after = sample('HEAD')
print('Serial', before[3])
print('Concurrent', after[3])
assert before[1:3] == after[1:3]
expected = sorted(item[0] for item in before[3])
assert len(expected) == len(set(expected))
for label, file in [('unchanged', None), ('screen', 'packages/ChatUI/Sources/ChatUI/LoomChatRows.swift'), ('shared', 'packages/PlatformServices/Sources/PlatformServices/AudioResampler.swift')]:
    if file:
        path = Path(file)
        original = path.read_bytes()
        path.write_bytes(original + b'\n')
    times = {base: [], 'HEAD': []}
    old = None
    for pair in range(3):
        for ref in ([base, 'HEAD'] if pair % 2 == 0 else ['HEAD', base]):
            elapsed, keys, bundles, trace = sample(ref)
            assert sorted(t[0] for t in trace) == expected
            if old is None:
                old = keys, bundles
            assert old == (keys, bundles)
            times[ref].append(elapsed)
    changed = [k for k in keys if keys[k] != before[1][k]]
    print(label, 'changed helpers', changed)
    assert bool(changed) == (label == 'shared')
    for ref, values in times.items():
        print(label, ref[:9], 'median/min/max', *(round(x, 3) for x in (statistics.median(values), min(values), max(values))))
    if file:
        path.write_bytes(original)
