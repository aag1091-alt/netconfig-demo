# NetConfig Demo — real-world tests of the published checkpoints

Live, end-to-end tests of the published NetConfig checkpoints
([aag1091/netconfig-yang-inkling-2-mini](https://huggingface.co/aag1091/netconfig-yang-inkling-2-mini))
on realistic device-edit scenarios, with the outcome graded — not the
string.

## What a run does

For every scenario (a device state in IOS XE YANG JSON plus a
requested change):

1. **Inference — free.** The checkpoint is sampled on Tinker's free
   tier (`thinkingmachines/Inkling-2-Mini:peft:65536:free` + the
   checkpoint's LoRA sampler weights), greedy decoding, seed 1234 —
   the same pinned protocol as the project's benchmarks. The sampler
   aborts on any payment/billing error; there is no paid fallback and
   a run costs **$0**.
2. **Apply.** The model's typed-edit JSON is applied to the state by
   a small deterministic applier (set operations, list entries
   selected by key — the corpus's typed-edit semantics).
3. **Grade the outcome:**
   - *format* — the reply is a well-formed `{"edits": [...]}` document
   - *applies* — every edit applies cleanly to the state
   - *intent* — the requested leaf now holds the requested value
   - *preservation* — no other leaf in the state changed
   - *yangson* — the post-edit state validates against the IOS XE
     YANG library (independent yangson verdict)
4. **Batfish rung (optional, `--batfish`).** Scenarios that carry a
   CLI snapshot get it parsed by Batfish (the project's container on
   the author's Mac, reached over Tailscale). If Batfish does not
   answer, the rung reports **not run** — it never fakes a result.
   v1 scenarios carry no CLI snapshots yet; post-edit CLI rendering
   is a known gap in the upstream project (no general YANG→CLI
   renderer), so Batfish joins once starting-point snapshots are
   added per scenario.

## Tracks

- **native** — the exact prompt format the checkpoints were trained
  on. Scenarios are built from real corpus typed-edit records
  (`build_scenarios.py`, one per interface type, provenance kept).
- **operator** — the same kind of request in plain operator language.
  The gap between the tracks is part of the result. The operator
  track runs with the verified generic typed-edit example in its
  prompt by default (`--prompt-variant auto`, the wired demo path
  since 2026-12-16): on v71 it scored applies/intent/preservation
  5/6 on fresh dev cases and 3/4 on the frozen blind set, vs 0/6
  and 0/4 for the raw prompt. Its one remaining failure in both
  sets is an extra `l2vpn` path segment on an xconnect case — see
  RESULTS.md Run 4. A cross-checkpoint comparison on the same
  cases (RESULTS.md Run 6) found v270 and v247-blend clean on
  both sets (6/6 dev, 4/4 blind, all grades), v247-control and
  v371 at 5/6 dev / 4/4 blind with individual envelope slips.

**Constrained retry (experimental, separately scored).**
`demo.py --constrained-retry` adds one follow-up attempt for
that diagnosed failure: when a reply parses but inserts a path
segment that occurs nowhere in the supplied state (the
module-prefix misread), the model is re-sampled once with only
that diagnostic as feedback — no gold path or value. It is off
by default, the unconstrained path above remains the demo
default, and both passes are recorded in the results file. On
the v1 dev cases it takes variant b from 5/6 to 6/6 applies
(RESULTS.md Run 5); a fresh eval set (`operator_cases_v2/`) is
frozen, unrun, for an untargeted measurement.

## Run it

```bash
# needs: a Tinker API key in TINKER_API_KEY (free tier), and a
# checkout of github.com/aag1091-alt/netconfig-slm for the yangson rung
pip install tinker tinker-cookbook pybatfish yangson
python build_scenarios.py /path/to/netconfig-slm scenarios.jsonl
NETCONFIG_SLM_HOME=/path/to/netconfig-slm \
  python demo.py --arm v71 [--batfish]
```

Checkpoints: `v71` (the recommended default), `v98`, `v143`, `v270`,
`v247-control`, `v247-blend`, `v371`
— all published as subfolders of the model repo above. The benchmark
the checkpoints are scored on is archived at
[doi:10.5281/zenodo.24982529](https://doi.org/10.5281/zenodo.24982529).

## Honest scope

- v1 grades single `set` edits — the dominant typed-edit shape in
  the corpus. Other ops are reported as unsupported, not silently
  passed.
- The yangson rung validates against the project's scoped IOS XE
  26.2.1 library, unmodified — the same library every corpus verdict
  uses.
- Sampling runs on Tinker's hosted free tier; the adapters are also
  downloadable from the model repo for local serving (the Inkling 2
  Mini base is ~53 GB in bf16, so local serving is a 32 GB+ RAM
  proposition — that's why the demo samples the hosted checkpoints).
