from pathlib import Path
import os
import subprocess
import sys
import tempfile
from types import SimpleNamespace

host = Path("packages/TelegramHost")
if not sys.argv[1:]:
    subprocess.run(["swiftc", "--version"], check=True)
    for version in ["696c3c81b", "HEAD"]:
        subprocess.run([sys.executable, "-IBu", __file__, version], check=True)
    sys.exit(0)

version = sys.argv[1]
with tempfile.TemporaryDirectory(prefix="No changes ") as tmp:
    parent = Path(tmp).resolve()
    root, stage, scratch = parent / "tree", parent / "stage", parent / "scratch"
    stage.mkdir()
    for file in [host / f for f in ("build.py","mac.py","linked.py","requirements.py","unchanged.py")] + [Path("core-xprojects/stamp.py"),Path("tools/package-app/package.py")]:
        target = root / file
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(subprocess.check_output(["git","show",version + ":" + file.as_posix()]))
    grammar = root / "submodules/libprisma/libprisma/grammars.dat"
    grammar.parent.mkdir(exist_ok=True,parents=True)
    grammar.touch()
    sys.path.insert(0,str(root / host))
    import build
    output = scratch / "debug"
    output.mkdir(parents=True)
    app, source, resource = output / build.PROGRAM("Telegram"), root / "main.swift", output / "menu.txt"
    options = SimpleNamespace(configuration="debug",services=None,sample_account=False)
    def edit(file, data):
        old = file.stat()
        assert old.st_size == len(data)
        file.write_bytes(data)
        os.utime(file,ns=(old.st_atime_ns,old.st_mtime_ns))
    def make():
        key = build.inputs(options,stage,scratch)
        assert key
        subprocess.run(["swiftc",str(source),"-o",str(app)],cwd=parent,check=True)
        build.unchanged.finish(scratch / "last-build.json",key,[output],app)
    def check(label, expected):
        result = subprocess.run([sys.executable,"-B",str(host/"build.py"),"--unchecked","--only-app","--engine",str(stage),"--scratch",str(scratch)],cwd=root,capture_output=True,text=True)
        if result.returncode:
            assert "--only-app needs the helpers" in result.stderr, result.stderr[-600:]
            answer = "rebuild"
        else:
            assert "Nothing changed since the last build" in result.stdout
            selected = Path(result.stdout.splitlines()[-1])
            assert selected == app
            answer = subprocess.check_output([str(selected)], text=True).strip()
        print("check", version, label, answer)
        assert answer == expected
    source.write_bytes(b'print("one")\n')
    resource.write_bytes(b"one")
    make()
    check("unchanged", "one")
    edit(source,b'print("two")\n')
    check("restored source mtime", "one" if version != "HEAD" else "rebuild")
    make()
    check("rebuilt", "two")
    edit(resource,b"two")
    check("restored resource mtime", "two" if version != "HEAD" else "rebuild")
