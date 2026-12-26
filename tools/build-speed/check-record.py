import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path('packages/TelegramHost').resolve()))
import unchanged

real = '--swift' in sys.argv
print(sys.version, sys.platform, 'Swift build' if real else 'record only')
if real:
    subprocess.run(['swiftc', '--version'], check=True)
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    source = root / 'Sources/main.swift'
    source.parent.mkdir()
    out = root / 'bin'
    out.mkdir()
    built = out / ('Chat.exe' if os.name == 'nt' else 'Chat')
    record = root / 'last-build.json'
    def inputs():
        return unchanged.inputs([source.parent], [])
    def info():
        stat = source.stat()
        return stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    def compile_source():
        if real:
            subprocess.run(['swiftc', str(source), '-o', str(built)], check=True)
        else:
            built.write_bytes(source.read_bytes())
    def value():
        return subprocess.check_output([str(built)], text=True).strip() if real else built.read_text().strip()

    source.write_bytes(b'print("one")\n')
    before = inputs()
    original = info()
    compile_source()
    unchanged.finish(record, before, [out], built)
    assert unchanged.program(record, inputs()) == str(built)
    print('Unchanged input reused the build:', value())
    source.write_bytes(b'print("more")\n')
    assert unchanged.program(record, inputs()) is None
    print('Size change invalidated the record')
    source.write_bytes(b'print("two")\n')
    os.utime(source, ns=(original[1], original[1]))
    print('Source stat before and after:', original, info())
    chosen = unchanged.program(record, inputs())
    print('Same-size edit with restored mtime:', 'selected old program: ' + value() if chosen else 'rebuild requested')
    compile_source()
    print('Fresh build:', value())
    if real:
        assert value() == 'two'
        assert chosen is None, 'the record reused an out-of-date build'
