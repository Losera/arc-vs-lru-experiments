"""Check the S1 dataset and write decompressed working copies under verify/out/scratch/.

Exits non-zero if the SHA-256, request count or distinct-page count is wrong. The
decompressed copies are rebuilt whenever the stamp (the .zst checksum) is missing.
"""
import os
import subprocess
import sys

from vlib import DISTINCT, REQUESTS, S1_IDS, S1_LIS, S1_SHA256, S1_ZST, SCR, rel, sha256


def main():
    if not S1_ZST.is_file():
        sys.exit(f"no dataset at {S1_ZST}; run `make -C experiments fetch-s1` or set S1=PATH")
    digest = sha256(S1_ZST)
    if digest != S1_SHA256:
        sys.exit(f"wrong SHA-256 for {S1_ZST}: {digest}")
    SCR.mkdir(parents=True, exist_ok=True)
    stamp = SCR / "S1.stamp"
    if stamp.exists() and stamp.read_text() == digest and S1_LIS.exists() and S1_IDS.exists():
        print(f"prepare: {rel(S1_ZST)} sha256 ok; scratch copies present")
        return
    tmp = S1_LIS.with_suffix(".tmp")
    with open(tmp, "wb") as out:
        subprocess.run(["zstd", "-dcq", "--", str(S1_ZST)], stdout=out, check=True)
    ids, seen = [], set()
    with open(tmp, "rb") as f:
        for n, line in enumerate(f, 1):
            fields = line.split()
            if len(fields) != 4 or not fields[0].isdigit() or fields[1:] != [b"1", b"0", b"0"]:
                sys.exit(f"bad S1 record {n}")
            ids.append(fields[0])
            seen.add(fields[0])
    if len(ids) != REQUESTS or len(seen) != DISTINCT:
        sys.exit(f"S1 has {len(ids)} requests / {len(seen)} distinct; expected {REQUESTS} / {DISTINCT}")
    tmp_ids = S1_IDS.with_suffix(".tmp")
    tmp_ids.write_bytes(b"\n".join(ids) + b"\n")
    os.replace(tmp, S1_LIS)
    os.replace(tmp_ids, S1_IDS)
    stamp.write_text(digest)
    print(f"prepare: sha256 ok, {REQUESTS:,} requests, {DISTINCT:,} distinct; wrote {rel(S1_LIS)}")


if __name__ == "__main__":
    main()
