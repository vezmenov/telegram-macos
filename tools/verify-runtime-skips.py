import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

runner = "tools/test-linux-parsers"
base = "e6a84c7df4b19cbbfa17283a608d474df01f9a2c"
prefix = shlex.split(sys.argv[1]) if len(sys.argv) > 1 else []
manifest = """// swift-tools-version: 5.9
import PackageDescription

let package = Package(name: "SkipProbe", targets: [.testTarget(name: "SkipProbeTests")])
"""
missing = """import XCTest

final class Missing: XCTestCase {
    func testInput() throws {
        throw XCTSkip("Intentional runtime skip")
    }
}
"""
active = """
final class Active: XCTestCase {
    func testInput() {
        XCTAssertTrue(true)
    }
}
"""
mixed = """
import Testing

@Test func swiftControl() { #expect(1 + 1 == 2) }
"""
fail = """
final class Broken: XCTestCase {
    func testError() {
        XCTFail("EXPECTED_DIAGNOSTIC")
    }
}
"""
entry = {"package":"SkipProbe", "suite":"SkipProbeTests", "optimized":False}
with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    root = Path(temp).resolve()
    tools = root / "tools"
    tools.mkdir()
    original = tools / "original"
    original.write_bytes(subprocess.check_output(["git","show",base+":"+runner]))
    shutil.copyfile(runner,root / runner)
    before = runpy.run_path(str(original))
    after = runpy.run_path(str(root / runner))
    package = root / "packages" / "SkipProbe"
    tests = package / "Tests" / "SkipProbeTests"
    tests.mkdir(parents=True)
    (package / "Package.swift").write_text(manifest,encoding="utf-8")
    scratch = root / "scratch"
    scratch.mkdir()
    for title, tool, source, expected in [
        ("before-all-skipped", before, missing, (1,"passed")),
        ("after-all-skipped", after, missing, (0,"failed: no tests ran")),
        ("after-same-method", after, missing+active, (1,"passed")),
        ("after-mixed", after, missing+active+mixed, (2,"passed")),
        ("after-real-failure", after, "import XCTest\n"+fail, (1,"failed")),
    ]:
        (tests/"RuntimeTests.swift").write_text(source, encoding="utf-8")
        actual=tool["run"](entry,scratch,prefix)[-2:]
        paths=tool["reports"](scratch/"SkipProbeTests.xml")
        names=[(case.get("classname"),case.get("name")) for path in paths if path.is_file() for case in ElementTree.parse(path).iter("testcase")]
        print("CHECK",title,actual,"raw XML",names, flush=True)
        assert actual==expected, (title,actual,expected)
