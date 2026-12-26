import os
from pathlib import Path
import platform
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path[:0] = [str(Path('packages/TelegramHost').resolve()), str(Path(__file__).parent)]
import unchanged
import content_record

print(platform.platform(), platform.python_version(), os.cpu_count())
with TemporaryDirectory() as tmp:
    source = Path(tmp) / 'main.swift'
    source.write_bytes(b'print("one")\n')
    source_time = source.stat().st_mtime_ns
    scans = {check: check.footprint([tmp]) for check in (unchanged, content_record)}
    source.write_bytes(b'print("two")\n')
    os.utime(source, ns=(source_time, source_time))
    for check, first in scans.items():
        changed = first != check.footprint([tmp])
        print(check.__name__, 'noticed same-size edit:', changed)
        if check is content_record:
            assert changed
sizes = []
for root, dirs, files in os.walk('.'):
    dirs[:] = [d for d in dirs if d not in unchanged.LEFT_OUT]
    sizes.extend(os.lstat(os.path.join(root, name)).st_size for name in files)
print('Files and bytes', len(sizes), sum(sizes))
base = {check: check.footprint(['.']) for check in scans}
times = {check: [] for check in scans}
for i in range(4):
    for check in list(scans)[::1 if i % 2 == 0 else -1]:
        start = perf_counter()
        assert check.footprint(['.']) == base[check]
        times[check].append(round(perf_counter() - start, 4))
for check, runs in times.items():
    print(check.__name__, 'warm scans', runs, 'median', round(median(runs), 4))
