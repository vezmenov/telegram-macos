"""Fork-only comparison on disposable CI runners. Both variants include the concurrent dependency walk."""
from pathlib import Path
from statistics import median
from time import perf_counter
import json
import os
import subprocess
import sys
import shutil
from contextlib import ExitStack

if sys.argv[1:] == ["child"]:
    sys.path.insert(0, str(Path("packages/TelegramHost").resolve()))
    import build
    bundles = set()
    sources = build.LinkedSources(bundles=bundles)
    start = perf_counter()
    keys = build.fingerprints(sources)
    duration = perf_counter() - start
    print(json.dumps([duration, {name: value for (_, name), value in keys.items()}, sorted(bundles), sorted(k.name for k in sources.packages)]))
    sys.exit()

assert os.getenv("GITHUB_ACTIONS") == "true"
windows = sys.platform == "win32"
baseline = "58fff291565d4e894adfa6a6bb4c6c787f6e5e1a"
old_pin = "42315e23ea105ddde85fe1170bf2dbfbb947a71f"
current_pin = "83b4eb2e4452aebb6d22d0c10c5a703e28bef7ca"
loom = Path("packages/Loom")
assert subprocess.check_output(["git", "-C", loom, "rev-parse", "HEAD"], text=True).strip() == current_pin
stamp = Path("core-xprojects/stamp.py")
versions = {"two": subprocess.check_output(["git", "show", baseline + ":" + stamp.as_posix()]), "one": stamp.read_bytes()}
assert versions["two"] != versions["one"]

def sample(label, version):
    stamp.write_bytes(versions[version])
    lines = subprocess.check_output([sys.executable, "-IB", __file__, "child"], text=True).splitlines()
    if len(lines) > 1:
        print(*lines[:-1], sep="\n")
    seconds, keys, bundles, packages = json.loads(lines[-1])
    assert len(keys) == (15 if windows else 16) and all(keys.values()), [k for k,v in keys.items() if not v]
    print(label, version, round(seconds, 4), "helpers", len(keys), "bundles", len(bundles), "SwiftPM packages", len(packages))
    return seconds, (keys, bundles, packages)

def compare(label, expected, repeats=1):
    reference = None
    times = {v: [] for v in versions}
    for i in range(repeats):
        for v in list(versions)[::1 if i % 2 == 0 else -1]:
            elapsed, outputs = sample(label, v)
            if reference is None:
                reference = outputs
            assert reference == outputs, (label, v, "different keys, packages or resource bundles")
            times[v].append(elapsed)
    if expected:
        changed = sorted(name for name, value in reference[0].items() if value != expected[0][name])
        print(label, "changed", changed)
        if label == "screen":
            assert not changed and reference == expected
        if label == "service":
            assert changed == ["DocumentService"]
    for v, runs in times.items():
        print(label, v, "seconds", [round(t, 4) for t in runs], "median", round(median(runs), 4))
    return reference

def compare_edit(label, filename, before, count):
    path = Path(filename)
    original = path.read_bytes()
    try:
        path.write_bytes(original + b"\n")
        compare(label, before, count)
    finally:
        path.write_bytes(original)

print("Native file markers for SwiftPM discovery only. No native code built.")
with ExitStack() as cleanup:
    for folder, files in {
        "ffmpeg/build/x64": ["include/libavformat/avformat.h", "include/libavcodec/avcodec.h"],
        "loom-media/build": ["loom_media.lib" if windows else "libloom_media.a"],
        "tinyasr/build/windows" if windows else "tinyasr/build/linux": ["tinyasr.lib" if windows else "libtinyasr.a"],
    }.items():
        root = Path("core-xprojects") / folder
        root.mkdir(parents=True, exist_ok=False)
        cleanup.callback(shutil.rmtree, root)
        for file in files:
            entry = root / file
            entry.parent.mkdir(parents=True, exist_ok=True)
            entry.touch()
        (root / "stamp").write_text("measurement-only")
    cleanup.callback(stamp.write_bytes, versions["one"])
    before = compare("warmup", None)
    compare_edit("screen", "packages/ChatUI/Sources/ChatUI/LoomChatRows.swift", before, 3)
    compare_edit("service", "packages/DocumentXPC/Sources/DocumentService/main.swift", before, 1)
    cleanup.callback(subprocess.run, ["git", "-C", loom, "checkout", "--detach", current_pin], check=True)
    subprocess.run(["git", "-C", loom, "checkout", "--detach", old_pin], check=True)
    previous = compare("previous_loom", before)
    print("Loom update changed", [k for k in before[0] if before[0][k] != previous[0][k]])
