from pathlib import Path
import shutil
import subprocess as sp
import sys
for command in ("bash",shutil.which("bash")):
    assert command
    for project in ("tlottie","loom-media"):
        path=Path("core-xprojects",project,"build.sh").resolve()
        result=sp.run([command,"-n",str(path)],stdout=sp.PIPE,stderr=sp.STDOUT)
        output=result.stdout.replace(b"\0",b"").decode("utf-8","replace").splitlines()
        print(sys.argv[1],command,project,"shell syntax exit",result.returncode,output[:1],flush=True)
        if result.returncode:
            assert command=="bash"
            continue
        uname=sp.check_output([command,"-c",'set -e; test -f "$1"; uname -s; command -v cargo; command -v rustup',"check",str(path)])
        print(sys.argv[1],project,uname,flush=True)
        assert uname.startswith((b"MINGW",b"MSYS"))
