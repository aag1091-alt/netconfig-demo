#!/usr/bin/env python3
"""Batfish rung for the demo — run with a python that has pybatfish.

Reads scenarios.jsonl, uploads each scenario's `cli` snapshot to a
Batfish network, and prints one JSON object: per-file parse status,
or {"_rung": "not run (<reason>)"} when Batfish does not answer.
Never fakes a result: any failure is reported as not run.

Route (the project's established one): pybatfish Session to the
Batfish container on the user's Mac over the Tailscale tunnel proxy
(port 3130 derived from HTTPS_PROXY), timeout 60s.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path


def main() -> int:
    scenarios = [json.loads(l) for l in
                 Path(sys.argv[1]).read_text().splitlines() if l.strip()]
    with_cli = [s for s in scenarios if s.get("cli")]
    if not with_cli:
        print(json.dumps({"_rung": "no scenarios carry CLI snapshots"}))
        return 0
    try:
        from pybatfish.client.session import Session
        proxy = os.environ["HTTPS_PROXY"].rsplit(":", 1)[0] + ":3130"
        bf = Session(host="macbooks-macbook-pro", timeout=60,
                     proxies={"http": proxy, "https": proxy})
        bf.set_network("netconfig-demo")
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "configs"
            cfg.mkdir()
            for s in with_cli:
                (cfg / f"{s['id']}.cfg").write_text(s["cli"])
            bf.init_snapshot(td, name="demo-v1", overwrite=True)
            frame = bf.q.fileParseStatus().answer().frame()
            print(json.dumps({str(r["File_Name"]): str(r["Parse_Status"])
                              for _, r in frame.iterrows()}))
    except Exception as e:  # noqa: BLE001
        print(json.dumps(
            {"_rung": f"not run ({type(e).__name__}: {str(e)[:140]})"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
