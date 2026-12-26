"""Compare helper keys with the real SwiftPM descriptions in a disposable checkout."""
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter

if sys.argv[1:]:
    sys.path.insert(0, str(Path("packages/TelegramHost").resolve()))
    import build
    graph = Path(sys.argv[1])
    warm = graph.exists()
    known = json.loads(graph.read_text(encoding='utf-8')) if warm else {}
    def describe(folder):
        if not warm:
            known[str(folder)] = build.LinkedSources.ask(folder)
        return known[str(folder)]
    bundles = set()
    started = perf_counter()
    keys = build.fingerprints(build.LinkedSources(describe, bundles=bundles))
    elapsed = perf_counter() - started
    if not warm:
        graph.write_text(json.dumps(known), encoding='utf-8')
    print(json.dumps([elapsed, {n:v for (_,n),v in keys.items()}, sorted(bundles), len(known)]))
    sys.exit(0)

assert os.environ.get('GITHUB_ACTIONS') == 'true'
windows = sys.platform == 'win32'
previous, current = '83b4eb2e4452aebb6d22d0c10c5a703e28bef7ca','411869a86767ef95c17ab6398cb04ed27016e7f1'
loom = Path('packages/Loom')
assert subprocess.check_output(['git','-C',loom,'rev-parse','HEAD'],text=True).strip() == current
assert subprocess.check_output(['git','rev-parse','HEAD:packages/Loom'],text=True).strip() == current
tools = ['core-xprojects/stamp.py','packages/TelegramHost/build.py','packages/TelegramHost/linked.py']
versions = ['dd729431c','c0913b9af']
def select(version):
    subprocess.run(['git','restore','--source='+version,'--',*tools],check=True)
def read(version,graph):
    select(version)
    lines = subprocess.check_output([sys.executable, '-IB', __file__, graph],text=True).splitlines()
    if len(lines)>1:
        print(*lines[:-1],sep='\n')
    seconds,keys,bundles,count = json.loads(lines[-1])
    assert len(keys)==(15 if windows else 16) and all(keys.values()), [n for n,v in keys.items() if not v]
    return round(seconds,4), (keys,bundles,count)
def changes(old,new):
    return sorted(k for k,v in new[0].items() if v != old[0][k])
def compare(case,graph):
    times = {v:[] for v in versions}
    _, ref = read(versions[0],graph)
    _, same = read(versions[1],graph)
    print('graph',case,'helpers',len(ref[0]),'SwiftPM descriptions',ref[2],'different keys',changes(ref,same))
    assert ref == same
    for pair in range(4):
        for version in versions[::1 if pair%2==0 else -1]:
            elapsed,values = read(version,graph)
            assert values == ref
            times[version].append(elapsed)
    for v,t in times.items():
        print('timing',case,v,t,'median %.4f range %.4f..%.4f' % (median(t),min(t),max(t)))
    return ref

print('Native file markers for the manifests. No native libraries built.')
for folder, names in {
    'ffmpeg/build/x64':['include/libavformat/avformat.h','include/libavcodec/avcodec.h'],
    'loom-media/build':['loom_media.lib' if windows else 'libloom_media.a'],
    'tinyasr/build/windows' if windows else 'tinyasr/build/linux':['tinyasr.lib' if windows else 'libtinyasr.a'],
}.items():
    target=Path('core-xprojects')/folder
    target.mkdir(parents=True,exist_ok=False)
    for name in names:
        item=target/name
        item.parent.mkdir(parents=True,exist_ok=True)
        item.touch()
    (target/'stamp').write_text('fixture')

with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp)
    graph=work/'graph.json'
    before=compare('unchanged',graph)
    screen=Path('packages/ChatUI/Sources/ChatUI/LoomChatRows.swift')
    original=screen.read_bytes()
    try:
        screen.write_bytes(original+b'\n')
        assert compare('ChatUI',graph)==before
    finally:
        screen.write_bytes(original)
    program = Path('packages/DocumentXPC/Sources/DocumentService/tmp')
    program.mkdir()
    try:
        source = program/'Local Value.swift'
        source.write_text('let localValue = "one"\n')
        subprocess.run(['git','check-ignore','-v',source.as_posix()], check=True)
        other=work/'source.json'
        _,a=read(versions[0],other)
        _,b=read(versions[1],other)
        assert any('Local Value.swift' in s for d in json.loads(other.read_text(encoding='utf-8')).values() for t in d['targets'] for s in t.get('sources',[]))
        print('added source, changed helpers before and after',changes(before,a),changes(before,b))
        assert a == before and changes(before,b) == ['DocumentService']
        source.write_text('let localValue = "two"\n')
        _,c=read(versions[0],other)
        _,d=read(versions[1],other)
        print('edited source, changed helpers before and after',changes(a,c),changes(b,d))
        assert a == c and changes(b,d) == ['DocumentService']
    finally:
        shutil.rmtree(program)
    subprocess.run(['git','-C',loom,'checkout','--detach',previous],check=True)
    try:
        past=compare('Loom-83b4eb2',work/'past.json')
        print('different helpers between pinned revisions',changes(past,before))
    finally:
        subprocess.run(['git','-C',loom,'checkout','--detach',current],check=True)
        select('HEAD')
