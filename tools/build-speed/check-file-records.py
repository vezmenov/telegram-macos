"""Measure Windows file records in a disposable checkout. Read only regular files."""
from contextlib import nullcontext
import ctypes
from ctypes import wintypes as w
import hashlib
import msvcrt
import os
from pathlib import Path
from statistics import median
import struct
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path('packages/TelegramHost').resolve()))
import unchanged

# winioctl.h, CTL_CODE(FILE_DEVICE_FILE_SYSTEM, 58, METHOD_NEITHER, FILE_ANY_ACCESS).
READ_FILE_USN_DATA = (9 << 16) | (58 << 2) | 3
query = ctypes.WinDLL("kernel32.dll", use_last_error=True).DeviceIoControl
query.argtypes = (w.HANDLE, w.DWORD, w.LPVOID, w.DWORD, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID)
query.restype = w.BOOL
buffer, received = ctypes.create_string_buffer(4096), w.DWORD()

def file_record(path):
    with open(path, "rb", buffering=0) as stream:
        handle = msvcrt.get_osfhandle(stream.fileno())
        if not query(handle, READ_FILE_USN_DATA, None, 0, buffer, len(buffer), ctypes.byref(received), None):
            raise ctypes.WinError(ctypes.get_last_error())
    n, version = struct.unpack_from("<IH", buffer)
    if version != 2 or n > received.value or n < 60:
        raise ValueError((n, version, received.value))
    # V2 file ID, parent ID and the USN, without the variable name.
    return buffer[8:32]

def rapid(folder, condition):
    file = folder / 'Chat.swift'
    file.write_bytes(b'print("one")\n')
    info = file.stat()
    manager = nullcontext() if condition == 'closed' else file.open("rb" if condition == 'reader' else "r+b",buffering=0)
    with manager as held:
        def keys():
            return [unchanged.footprint([folder]), file_record(file), file.read_bytes()]
        previous = keys()
        hits = [0]*3
        restored = 0
        for i in range(128):
            data = b'print("two")\n' if i%2 == 0 else b'print("one")\n'
            if condition == 'writer':
                held.seek(0)
                assert held.write(data) == len(data)
            else:
                file.write_bytes(data)
            os.utime(file, ns=(info.st_atime_ns, info.st_mtime_ns))
            new = file.stat()
            restored += info.st_size == new.st_size and info.st_mtime_ns == new.st_mtime_ns
            seen = keys()
            assert seen[-1] == data
            hits = [n + (x != y) for n,x,y in zip(hits, previous, seen)]
            previous = seen
        print('writes',condition,'same size and mtime',restored,'of 128, metadata / file id + USN / bytes',hits)
        assert hits[-1] == 128 and restored == 128

def measure(label, files):
    print('dataset',label,len(files),sum(os.stat(path).st_size for path in files))
    view = memoryview(bytearray(256*1024))
    def read():
        digest = hashlib.sha256()
        for path in files:
            with open(path, 'rb', buffering=0) as f:
                while n := f.readinto(view):
                    digest.update(view[:n])
        return digest.digest()
    def records():
        digest = hashlib.sha256()
        for path in files:
            digest.update(file_record(path))
        return digest.digest()
    tests = {'contents':read,'file-record':records}
    expected = {key: func() for key,func in tests.items()}
    times = {key: [] for key in tests}
    for i in range(4):
        for key in list(tests)[::1 if i%2 == 0 else -1]:
            start = perf_counter()
            result = tests[key]()
            times[key].append(perf_counter()-start)
            assert result == expected[key], key
    for key,values in times.items():
        print('timing',label,key,'median %.4f range %.4f..%.4f' % (median(values),min(values),max(values)))

print(sys.version)
with tempfile.TemporaryDirectory(prefix='repeated writes ') as tmp:
    scratch = Path(tmp).resolve()
    path = scratch / 'test.txt'
    path.write_text('hello')
    try:
        value = file_record(path)
    except OSError as error:
        print('file records unavailable in temporary directory', error)
        raise SystemExit(0)
    if not any(value[16:24]):
        print('file records have a zero USN')
    assert value == file_record(path)
    for condition in ('closed','reader','writer'):
        rapid(scratch,condition)
    files = []
    for root,dirs,names in os.walk(Path.cwd()):
        dirs[:] = [d for d in dirs if d not in unchanged.LEFT_OUT]
        for name in names:
            if name not in unchanged.LEFT_OUT:
                p = os.path.join(root,name)
                if os.path.isfile(p):
                    files.append(p)
    measure('checkout',sorted(files))
    blocks = []
    chunk = bytes(range(256))*4096
    for n in range(8):
        path = scratch / ('part%d.bin' % n)
        with path.open('wb') as output:
            for _ in range(64):
                output.write(chunk)
        blocks.append(path)
    measure('eight-64MiB-files',blocks)
