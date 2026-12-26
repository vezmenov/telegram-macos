"""Isolated Windows checkout. The digest of each read variant must match."""
import hashlib
import os
from pathlib import Path
from statistics import median
import sys
import tempfile
from time import perf_counter

sys.path[:0] = [str(Path("packages/TelegramHost").resolve()), os.environ["RUNNER_TEMP"]]
import unchanged
import original_record

def comparison(probes, rounds=4, same=False):
    reference = {label: fn() for label, fn in probes.items()}
    if same:
        assert len(set(reference.values())) == 1
    times = {label: [] for label in probes}
    for i in range(rounds):
        for label in list(probes)[::1 if i % 2 == 0 else -1]:
            start = perf_counter()
            result = probes[label]()
            times[label].append(round(perf_counter() - start, 4))
            assert result == reference[label], label
        print("round", i + 1, {label: values[-1] for label, values in times.items()})
    for label, values in times.items():
        print("timing", label, values, "median", round(median(values), 4))

def read(size):
    h = hashlib.sha256()
    for path in files:
        with open(path, "rb") as stream:
            while block := stream.read(size):
                h.update(block)
    return h.hexdigest()

def reuse(size):
    h = hashlib.sha256()
    view = memoryview(bytearray(size))
    for path in files:
        with open(path, "rb", buffering=0) as stream:
            while n := stream.readinto(view):
                h.update(view[:n])
    return h.hexdigest()

print(sys.version)
with tempfile.TemporaryDirectory(prefix="rapid saves ") as temp:
    source = Path(temp) / "Chat.swift"
    source.write_bytes(b'print("one")\n')
    info = source.stat()
    variants = {"original": original_record, "candidate": unchanged}
    previous = {k: v.footprint([temp]) for k,v in variants.items()}
    count = {k: 0 for k in variants}
    for n in range(128):
        source.write_bytes(b'print("two")\n' if n % 2 == 0 else b'print("one")\n')
        os.utime(source, ns=(info.st_atime_ns,info.st_mtime_ns))
        for key, module in variants.items():
            value = module.footprint([temp])
            count[key] += value != previous[key]
            previous[key] = value
    print("Same-size edits detected out of 128:", count)
    assert count["candidate"] == 128

root = Path.cwd()
files, missing = [], 0
for folder, dirs, names in os.walk(root):
    dirs[:] = [d for d in dirs if d not in unchanged.LEFT_OUT]
    for name in names:
        if name in unchanged.LEFT_OUT:
            continue
        path = os.path.join(folder, name)
        if os.path.islink(path) and not os.path.exists(path):
            missing += 1
        else:
            files.append(path)
files.sort()
print("Files / bytes / excluded broken links in direct reads:",len(files),sum(os.stat(p).st_size for p in files),missing)
comparison({"old-footprint":lambda:original_record.footprint([root]),"new-footprint":lambda:unchanged.footprint([root])})
comparison({"read-1024K":lambda:read(1024*1024), "read-256K":lambda:read(256*1024),
            "read-64K":lambda:read(64*1024), "reused-1024K":lambda:reuse(1024*1024),
            "reused-256K":lambda:reuse(256*1024)},same=True)
print("All direct read variants had identical bytes.")
