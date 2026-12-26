"""Exercise real release builds in a disposable SwiftPM checkout."""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path("packages/TelegramHost").resolve()))
import build

version = subprocess.check_output(["swift", "--version"], text=True)
print(version)
with tempfile.TemporaryDirectory(prefix="Small helper ") as temp:
    root = Path(temp).resolve()
    package = root / "Example"
    name = "MessageTool"
    src = package / "Sources" / name
    local = src / "tmp" / "Local Value.swift"
    local.parent.mkdir(parents=True)
    (package / ".gitignore").write_text("tmp/\n.build/\n")
    (package / "Package.swift").write_text("""// swift-tools-version:5.9
import PackageDescription
let package = Package(name: "Example", targets: [.executableTarget(name: "MessageTool")])
""")
    (src / "main.swift").write_text("print(localValue())\n")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(package), *args],text=True).strip()
    def edit(word):
        local.write_text('func localValue() -> String { "' + word + '" }\n')

    edit("one")
    git("init","-q")
    git("add","--",".gitignore","Package.swift","Sources")
    print("Ignored by Git:",git("check-ignore","-v",local.relative_to(package).as_posix()))
    print("Tracked:",git("ls-files").splitlines())
    description = build.LinkedSources.ask(package)
    print("SwiftPM:",description["targets"][0]["sources"])
    ready = root / "cache" / "helpers" / name
    def key():
        build.tracked.cache_clear()
        with build.ThreadPoolExecutor(max_workers=1) as pool:
            k = build.fingerprint(pool.submit(build.LinkedSources().of,package,name),version,name)
        assert k
        return k
    def run():
        return subprocess.check_output([ready / build.PROGRAM(name)],text=True).strip()
    def compile_tool(k):
        build.build_helper(package, name, ready, 2)
        build.stamp.finish(ready,k)
        assert build.is_ready(ready,name,k)
        return run()
    first = key()
    assert compile_tool(first) == "one"
    assert build.is_ready(ready,name,key())
    print("unchanged result",run())
    edit("two")
    second = key()
    reuse = build.is_ready(ready,name,second)
    print("after local edit, key changed", first != second, "would reuse", reuse, "previous executable",run())
    answer = compile_tool(second)
    print("after Swift rebuild",answer)
    assert answer == "two"
    (local.parent / "extra.log").write_text("notes")
    print("ignored log stable",key()==second)
    assert key()==second
    git("add","-f","--",local.relative_to(package).as_posix())
    print("staging unchanged source stable",key()==second)
    if "--fixed" in sys.argv:
        assert not reuse and key()==second
    else:
        assert reuse and key()!=second
