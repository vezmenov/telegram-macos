from pathlib import Path
import sys, subprocess as sp, runpy, shutil
step=sys.argv[1]
src=Path("packages/TelegramXPC")
dest=src.with_name(src.name+"."+step)
tool=runpy.run_path("tools/test-linux-parsers")
scratch=Path(".build")/step
scratch.mkdir(parents=True,exist_ok=True)
suite="CodeHighlightCoreTests"
names=tool["closure"](tool["described"](src.resolve(),scratch.resolve(),[]),suite,"windows")
print("Building",step,names)
shutil.copytree(src,dest,ignore=shutil.ignore_patterns(".build"))
ref="HEAD~2" if step=="before" else "HEAD^"
manifest=sp.check_output(["git","show",ref+":packages/TelegramXPC/Package.swift"],text=True,encoding="utf-8")
(dest/"Package.swift").write_text(tool["portable_manifest"](manifest,*names),encoding="utf-8")
