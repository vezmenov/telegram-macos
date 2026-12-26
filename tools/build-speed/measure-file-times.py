"""Fork-only Windows measurement. No changes to build.py or its dependency tree."""
import ctypes
import hashlib
import os
from pathlib import Path
from statistics import median
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path("packages/TelegramHost").resolve()))
import unchanged

class FileStat(ctypes.Structure):
    _fields_ = [(key, ctypes.c_int64) for key in (
        "FileId", "CreationTime", "LastAccessTime", "LastWriteTime", "ChangeTime", "AllocationSize", "EndOfFile"
    )] + [(key, ctypes.c_uint32) for key in ("FileAttributes", "ReparseTag", "NumberOfLinks", "EffectiveAccess")]

query = None
for module in ("kernel32.dll", "api-ms-win-core-file-l2-1-4.dll"):
    try:
        function = ctypes.WinDLL(module, use_last_error=True, winmode=0x800).GetFileInformationByName
    except (AttributeError, OSError):
        print(module, "no by-name API")
        continue
    print(module, "supports GetFileInformationByName")
    function.argtypes = [ctypes.c_wchar_p, ctypes.c_int, ctypes.POINTER(FileStat), ctypes.c_uint32]
    function.restype = ctypes.c_int
    query = function
assert query and ctypes.sizeof(FileStat) == 72

def changed(path):
    data = FileStat()
    if not query(str(path), 0, data, ctypes.sizeof(data)):
        raise ctypes.WinError(ctypes.get_last_error())
    return data.ChangeTime

def overwrite(path, contents):
    previous = path.stat()
    path.write_bytes(contents)
    os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns))

print(sys.version)
with tempfile.TemporaryDirectory(prefix="swift inputs ") as scratch:
    root = Path(scratch)
    source = root / "Chat screen 漢字.swift"
    source.write_bytes(b'print("one")\n')
    before = changed(source)
    info = source.stat()
    first = unchanged.footprint([root])
    overwrite(source, b'print("two")\n')
    now = source.stat()
    second = changed(source)
    print("Same size, mtime, ctime:", info.st_size == now.st_size, info.st_mtime_ns == now.st_mtime_ns, info.st_ctime_ns == now.st_ctime_ns)
    print("Current scan detects edit:", unchanged.footprint([root]) != first)
    print("ChangeTime before and after:", before, second)
    source.read_bytes()
    assert changed(source) == second
    files = [root / (str(i) + ".swift") for i in range(256)]
    for file in files:
        file.write_bytes(b'let a = 1')
    previous = list(map(changed, files))
    for file in files:
        overwrite(file, b'let a = 2')
    after = list(map(changed, files))
    print("Batch with original modification dates, changed:", sum(a != b for a, b in zip(previous, after)), "of", len(files))
    print("Batch with only reads, changed:", sum(a != changed(p) for p,a in zip(files, after)))
    hits = reads = 0
    for i in range(128):
        old = changed(source)
        previous_bytes = source.read_bytes()
        overwrite(source, b'print("one")\n' if i%2==0 else b'print("two")\n')
        hits += old != changed(source)
        reads += previous_bytes != source.read_bytes()
    print("Consecutive in-place writes detected:", hits, "of 128")
    print("Consecutive changed contents:", reads, "of 128")
    assert reads == 128
    # Measure reads of actual checkout files, including the pinned Loom submodule.
    paths = []
    for base, dirs, names in os.walk(Path.cwd()):
        dirs[:] = [d for d in dirs if d not in unchanged.LEFT_OUT]
        paths.extend(os.path.join(base, name) for name in names if name not in unchanged.LEFT_OUT)
    # Skip only dangling links in the two direct read probes. The original
    # production scan still walks the whole tree with its own link handling.
    broken = [p for p in paths if os.path.islink(p) and not os.path.exists(p)]
    print("Links with missing targets:", len(broken))
    paths = sorted(set(paths).difference(broken))
    print("Checkout files, bytes:", len(paths), sum(os.stat(p).st_size for p in paths))
    def dates():
        return [changed(name) for name in paths]
    def contents():
        h = hashlib.sha256()
        for path in paths:
            with open(path, "rb") as f:
                while chunk := f.read(1024 * 1024):
                    h.update(chunk)
        return h.hexdigest()
    def original():
        return unchanged.footprint([Path.cwd()])
    tests = (original, dates, contents)
    reference = {test: test() for test in tests}
    assert all(reference[dates])
    times = {test: [] for test in tests}
    for i in range(4):
        for test in tests[::1 if i%2==0 else -1]:
            start = perf_counter()
            answer = test()
            times[test].append(round(perf_counter() - start, 4))
            assert answer == reference[test]
    for test, sample in times.items():
        print(test.__name__, "seconds", sample, "median", round(median(sample), 4))
