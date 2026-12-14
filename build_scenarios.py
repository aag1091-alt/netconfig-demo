#!/usr/bin/env python3
"""Build scenarios.jsonl from real yang-learn corpus typed_edit records.

Each scenario keeps the record's verbatim prompt (the format the
checkpoints were trained on), the parsed device state, and the
expected edit (path / old / new) taken from the record's gold
completion. Provenance (source file + record id) is kept on every
scenario. Selection: at most one scenario per interface type, small
states preferred so the demo stays readable.

Usage: build_scenarios.py <netconfig-slm repo root> [out.jsonl]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def interface_type_of(path: str) -> str | None:
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 3 and parts[0] == "native" and parts[1] == "interface":
        return parts[2]
    return None


def main() -> int:
    repo = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("scenarios.jsonl")
    corpus = repo / "yang-learn" / "corpus"

    by_type: dict[str, dict] = {}
    for fn in sorted(corpus.glob("train_v*_additions.jsonl")):
        for line in fn.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("family") != "typed_edit":
                continue
            try:
                comp = json.loads(r["completion"])
                edits = comp["edits"]
                if len(edits) != 1 or edits[0].get("op") != "set":
                    continue
                e = edits[0]
                itype = interface_type_of(e["path"])
                if itype is None:
                    continue
                state = json.loads(r["prompt"].split("State:\n", 1)[1])
            except Exception:
                continue
            cand = {
                "prompt_len": len(r["prompt"]),
                "record": r,
                "edit": e,
                "state": state,
                "source": f"{fn.name}#{r.get('id')}",
            }
            cur = by_type.get(itype)
            if cur is None or cand["prompt_len"] < cur["prompt_len"]:
                by_type[itype] = cand

    scenarios = []
    for itype in sorted(by_type):
        c = by_type[itype]
        e = c["edit"]
        scenarios.append({
            "id": f"native-{itype.lower()}",
            "track": "native",
            "title": f"{itype}: set {e['path'].rsplit('/', 1)[-1]} "
                     f"{e.get('old')} -> {e['new']}",
            "prompt": c["record"]["prompt"],
            "state": c["state"],
            "expected": {"path": e["path"], "old": e.get("old"),
                         "new": e["new"]},
            "gold_keys": e.get("keys") or {},
            "source": c["source"],
        })

    out.write_text("".join(json.dumps(s) + "\n" for s in scenarios))
    print(f"wrote {len(scenarios)} scenarios to {out}")
    for s in scenarios:
        print(" ", s["id"], "|", s["title"], "|", s["source"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
