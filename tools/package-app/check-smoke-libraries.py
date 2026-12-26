"""Exercise the real Linux packaging command against a small app that loads its own renderer."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

tools = Path(__file__).resolve().parent
sys.path.insert(0, str(tools))
from test_package import png

screen = png(8, 8, 6, b"".join(b"\0" + bytes(range(i * 32, i * 32 + 32)) for i in range(8)))
component = "libArchiveTestRenderer.so"
library = """
#include <stdio.h>
int draw(const char *path) {
    const unsigned char bytes[] = {PNG_DATA};
    FILE *f = fopen(path, "wb");
    if (!f) return 44;
    size_t count = fwrite(bytes, 1, sizeof(bytes), f);
    return fclose(f) == 0 && count == sizeof(bytes) ? 0 : 45;
}
""".replace("PNG_DATA", ",".join(map(str, screen)))
main = r"""
#include <dlfcn.h>
#include <stdio.h>
int main(int argc, char **argv) {
    if (argc < 3) return 41;
    void *library = dlopen("libArchiveTestRenderer.so", RTLD_NOW | RTLD_LOCAL);
    if (!library) {
        fprintf(stderr, "missing renderer: %s\n", dlerror());
        return 42;
    }
    int (*draw)(const char *) = dlsym(library, "draw");
    return draw ? draw(argv[argc - 1]) : 43;
}
"""
builder = """
from pathlib import Path
import subprocess
HELPERS = {}
def build_helpers(output, jobs):
    pass
if __name__ == "__main__":
    tree = Path(__file__).resolve().parent
    out = tree / ".build/release"
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cc", tree / "main.c", "-o", out / "Telegram", "-ldl", "-Wl,-rpath,$ORIGIN:$ORIGIN/lib"], check=True)
"""
mode, = sys.argv[1:]
assert mode in ("before", "after")
with tempfile.TemporaryDirectory(dir=Path.cwd()) as scratch:
    root = Path(scratch)
    tree, outside, home = root / "project", root / "builder", root / "home"
    for folder in (tree, outside, home):
        folder.mkdir()
    env = dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(home / "data"), XDG_CONFIG_HOME=str(home / "config"))
    env.pop("LD_LIBRARY_PATH", None)
    (tree / "stage.py").write_text("")
    (tree / "build.py").write_text(builder)
    (tree / "main.c").write_text(main)
    subprocess.run(["cc", "-fPIC", "-shared", "-x", "c", "-", "-o", outside / component], input=library, text=True, check=True)
    for bundled in (False, True):
        if bundled:
            shutil.copyfile(outside / component, tree / component)
        (tree / "package.json").write_text(json.dumps(dict(script="build.py", engine="stage.py", programs=["Telegram"],
                                                         licenses={}, smoke=[], data=[component] if bundled else [])))
        for builder_path in (False, True):
            name = ("complete" if bundled else "incomplete") + ("-builder" if builder_path else "-clean")
            output, archive = root / name, root / (name + ".tar.gz")
            package_env = env | {"LD_LIBRARY_PATH": str(outside)} if builder_path else env
            result = subprocess.run([sys.executable, "-IB", tools / "package.py", "--tree", tree, "--smoke", output],
                                    env=package_env, text=True, capture_output=True)
            print(mode, name, "package.py --smoke", result.returncode, "archive", archive.exists())
            print(result.stdout.strip(), result.stderr.strip())
            passed = bundled or (builder_path and mode == "before")
            assert passed == (result.returncode == 0) == archive.is_file() == output.is_dir()
            if not passed:
                assert "missing renderer" in result.stderr and "code 42" in result.stderr
                continue
            assert "64 colours in 8x8" in result.stdout
            fresh = root / ("extract-" + name)
            shutil.unpack_archive(archive, fresh)
            assert (fresh / name / component).is_file() == bundled
            shot = fresh / "clean.png"
            launch = subprocess.run([fresh / name / "Telegram", "--shot", shot], cwd=fresh, env=env, capture_output=True, text=True)
            print(mode, name, "clean unpacked launch", launch.returncode, launch.stderr.strip())
            assert launch.returncode == (0 if bundled else 42)
            assert shot.is_file() == bundled
            if bundled:
                assert shot.read_bytes() == screen
