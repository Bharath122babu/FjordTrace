"""Acquire public reference artifacts, verify frozen checksums and safely extract."""
from __future__ import annotations
import argparse
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
KIT = "d48da9910ea7de07d2bf51ab265539a35fe07002a6c1ca5787df81316dfabbf6"
ARCHIVE = "1c89710e5b01f8617e86d09fbdff4a52f2f8dbbba297e74f7164b5984f5a0384"
CONTENT = "b82d6a3e7231d1759a958c282bc4366b80ec2fab8095053d8ed7fa9cd01bc838"


def acquire(url: str, path: Path, expected: str | None = None):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "FjordTrace/0.4 local-validation"}), timeout=30) as r:
        body = r.read(40_000_001)
        if len(body) > 40_000_000:
            raise ValueError("Reference download exceeds cap")
        sha = hashlib.sha256(body).hexdigest()
        if expected and sha != expected:
            raise ValueError("Published reference changed; review before updating checksum: " + url)
        path.write_bytes(body)
        return {"url": url, "final_url": r.url, "status": r.status, "bytes": len(body), "sha256": sha, "path": str(path)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--universe", action="store_true")
    args = p.parse_args()
    root = ROOT/"evaluation/reference"
    root.mkdir(parents=True, exist_ok=True)
    rows = []
    kit = root/"signalpost-starter-kit.tar.gz"
    rows.append(acquire("https://builderr.ai/signalpost-starter-kit.tar.gz", kit, KIT))
    with tarfile.open(kit) as archive:
        archive.extractall(root, filter="data")
    for relative in ["starter-briefs/signalpost.md", "docs/signalpost-evaluation-harness.md",
                     "starter-briefs/signalpost-sources.md", "starter-briefs/signalpost-agent-playbook.md"]:
        rows.append(acquire("https://www.builderr.ai/" + relative, root/relative.rsplit("/",1)[-1]))
    if args.universe:
        universe = root/"universe.jsonl.gz"
        rows.append(acquire("https://www.builderr.ai/signalpost-company-universe-2025.jsonl.gz", universe, ARCHIVE))
        if hashlib.sha256(gzip.decompress(universe.read_bytes())).hexdigest() != CONTENT:
            raise ValueError("Uncompressed universe checksum mismatch")
    (root/"acquisition.json").write_text(json.dumps({"retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(), "sources": rows},indent=2)+"\n",encoding="utf-8")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
