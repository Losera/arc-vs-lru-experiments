"""Offline CLI, precision, and error-handling tests."""
import csv
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

import s1


class TraceTests(unittest.TestCase):
    data = Path("precision.lis").read_bytes()
    args = ["./trace_replay", "--capacity", "6", "--window", "16", "--fixed-zero"]

    def run_input(self, data, args=None):
        return subprocess.run((args or self.args) + ["--input", "-"], input=data, capture_output=True)

    def test_file_pipe_and_precision(self):
        actual = subprocess.check_output(self.args + ["--input", "precision.lis"])
        for stream in (self.data, self.data.rstrip(), self.data.replace(b"\n", b"\r\n")):
            result = self.run_input(stream)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, actual)
        rows = list(csv.DictReader(io.StringIO(actual.decode())))
        ids = [int(line.split()[0]) for line in self.data.splitlines()]
        totals = s1.summarize(rows, ids, 6, 16, ["LRU", "Integer", "Fractional", "Fixed0"])
        self.assertEqual([r["hits"] for r in totals], [5, 4, 3, 4])
        self.assertEqual([r["p_end"] for r in rows if r["policy"] == "Fractional"], ["2", "2.5"])
        rows[-1]["requests"] = "16"
        with self.assertRaises(ValueError):
            s1.summarize(rows, ids, 6, 16, ["LRU", "Integer", "Fractional", "Fixed0"])

    def test_default_policies(self):
        result = self.run_input(self.data, self.args[:-1])
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = list(csv.DictReader(io.StringIO(result.stdout.decode())))
        self.assertEqual([r["policy"] for r in rows if r["start"] == "0"],
                         ["LRU", "Integer", "Fractional"])

    def test_exact_window_and_final_partial(self):
        for count in (1, 16, 17, 32):
            result = self.run_input(b"9 1 0 0\n" * count)
            self.assertEqual(result.returncode, 0)
            rows = list(csv.DictReader(io.StringIO(result.stdout.decode())))
            self.assertEqual(len(rows), 4 * ((count + 15) // 16))
            self.assertEqual(sum(int(r["misses"]) for r in rows), 4)
            self.assertEqual(sum(int(r["requests"]) for r in rows), 4 * count)

    def test_bad_traces(self):
        for data in (b"", b"\n", b"-1 1 0 0", b"1 2 0 0", b"1 1 2 0", b"1 1 0 1",
                     b"2147483648 1 0 0", b"3 1\n0 0", b"2 1 0 0 extra", b"2.3 1 0 0",
                     self.data + b"1 1 0", b"1 1 0 0\0"):
            result = self.run_input(data)
            self.assertNotEqual(result.returncode, 0, data)
            self.assertEqual(result.stdout, b"")

    def test_bad_options(self):
        for args in ([], self.args[1:] + ["--input",""], ["--capacity","0","--window","1"], ["--capacity","3","--window","-1"],
                     ["--capacity","2","--window","0"], ["--capacity","3x","--window","1"],
                     ["--capacity","1","--capacity","2","--window","1"], ["--unknown"]):
            self.assertNotEqual(self.run_input(self.data, ["./trace_replay"]+args).returncode, 0)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "missing"
            result = subprocess.run(self.args+["--input", path], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            path.write_bytes(b"not the dataset")
            with self.assertRaises(ValueError):
                s1.fetch(path)
            self.assertEqual(path.read_bytes(), b"not the dataset")


if __name__ == "__main__":
    unittest.main()
