"""Build a source-only distribution plus the accepted evidence, never the raw S1 file."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

files = """
Makefile README.md cache.hpp experiment.cpp study.cpp test.cpp reference.hpp
trace_replay.cpp precision.lis test_trace.py s1.py analyze.py plot.py package.py
results.csv windows.png
measured/baseline.csv measured/events.csv measured/summary.csv
measured/feedback.png measured/scan.png measured/windows.png
measured/s1-summary.csv measured/s1-windows.csv measured/s1-run.json
measured/s1capacity.png measured/s1windows.png
""".split()


def package(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as tmp:
        archive = Path(tmp) / "CS375 - Adaptive Caching - Code.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED) as z:
            for name in sorted(files):
                z.write(name, "Worked/" + name)
        with ZipFile(archive) as z:
            if z.testzip() or any(z.read("Worked/" + f) != Path(f).read_bytes() for f in files):
                raise ValueError("Archive differs from source")
        print(archive.replace(directory / archive.name))


if __name__ == "__main__":
    package(Path(sys.argv[1]))
