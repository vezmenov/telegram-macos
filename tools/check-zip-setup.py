from pathlib import Path
import os
import subprocess as sp
import sys
import tempfile

shell = sys.argv[1]
with tempfile.TemporaryDirectory() as root:
    folder=Path(root)/"album"/"closed"
    folder.mkdir(parents=True)
    (folder/"item.txt").write_text("item")
    assert os.listdir(folder)==["item.txt"]
    try:
        sp.run(["icacls",folder,"/deny","*S-1-1-0:(RD)","/L"],check=True)
        result=sp.check_output(["icacls",folder])
        print(shell, "temporary folder has deny listing rule", b"(DENY)" in result)
        try:
            print(shell,"Python directory contents",os.listdir(folder))
        except PermissionError:
            print(shell, "Python listing denied")
    finally:
        sp.run(["icacls",folder,"/remove:d","*S-1-1-0","/L"],check=True)
    assert os.listdir(folder)==["item.txt"]

package = Path(".build/zip-fixture")
tests = package / "Tests/FixtureTests"
tests.mkdir(parents=True, exist_ok=True)
original=Path("packages/BoundedInflate/Tests/ZipArchiveTests/ZipArchiveTests.swift").read_text(encoding="utf-8")
helpers=original[original.index("    private func run(_ program:"):original.index("    func testADriveWithAClosed")]
(package/"Package.swift").write_text("""// swift-tools-version: 5.9
import PackageDescription
let package = Package(name: "Fixture", targets: [.testTarget(name: "FixtureTests")])
""",encoding="utf-8")
(tests/"FixtureTests.swift").write_text('''import Foundation
import XCTest

final class FixtureTests: XCTestCase {
    func testListing() throws {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.appendingPathComponent("zip-archive-\\(UUID().uuidString)")
        let folder = root.appendingPathComponent("album/closed")
        try fm.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: root) }
        try Data([1]).write(to: folder.appendingPathComponent("item.txt"))
        XCTAssertEqual(try fm.contentsOfDirectory(atPath: folder.path), ["item.txt"])
        do {
            let open = try denyListing(folder)
            defer { open() }
            do {
                let names = try fm.contentsOfDirectory(atPath: folder.path)
                print("PROBE Foundation counted", names.count)
            } catch {
                print("PROBE Foundation listing denied", (error as NSError).code)
            }
        }
        XCTAssertEqual(try fm.contentsOfDirectory(atPath: folder.path), ["item.txt"])
    }

''' + helpers + "}\n", encoding="utf-8")
for config in ("debug","release"):
    for parallel in (False,True):
        command=["swift","test","--package-path",str(package),"-c",config,"--enable-swift-testing"]
        if parallel:
            command+=["--parallel","--num-workers","1","--verbose"]
        if shell=="bash":
            command+=["--skip-build"]
        log=sp.run(command,stdout=sp.PIPE,stderr=sp.STDOUT)
        output=log.stdout.decode("utf-8","replace").splitlines()
        outcome=[line for line in output if line.startswith("PROBE ")]
        print(shell,config,"parallel",parallel,"status",log.returncode,outcome)
        if log.returncode or len(outcome)!=1:
            print("\n".join(line[:300] for line in output[-15:]))
            raise SystemExit(1)
