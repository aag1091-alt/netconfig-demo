# Results

## Run 1 — 2026-12-14, checkpoint v71 (the published default), $0

Free-tier Tinker sampling, greedy, seed 1234, max_tokens 768 — the
project's pinned protocol. 30 scenarios: 27 native-format (one per
interface type, built from real corpus typed-edit records) + 3
operator-phrased variants. Grades: format / content (right path +
right new value anywhere in the edit) / applies / intent /
preservation / yangson verdict on the post-edit state.
Full generations: `results-v71.json`.

### Native track — 27/27 on every grade

| grade | score |
|---|---|
| format | 27/27 |
| content | 27/27 |
| applies | 27/27 |
| intent | 27/27 |
| preservation | 27/27 |
| yangson valid | 27/27 |

The full loop — hosted free inference → typed edit → deterministic
apply → independent YANG validation of the resulting state — works
end-to-end across all 27 interface types in the corpus's map.

### Operator track — understands, but breaks the envelope

| scenario | format | content | applies |
|---|---|---|---|
| ucse duplex auto→full | Y | Y | — |
| ATM route-bridged ip→ipv6 | Y | — | — |
| Port-channel-sub OSPFv3 hello-interval 1 | Y | Y | — |

In all three, the model kept the `{"edits": [...]}` shape and the
right values, but restructured the edit envelope — folding
`path`/`op`/`old`/`new` into the `target` object and dropping the
`keys` map / top-level fields the applier requires — so none of the
three edits could be applied strictly. The ATM case also dropped a
path segment (`.../ATM/route-bridged` for
`.../ATM/atm/route-bridged`). Same signature as the checkpoints'
external-benchmark weakness: content right, envelope discipline gone
once the phrasing leaves the trained format.

### Batfish rung — not run

v1 scenarios carry no CLI snapshots yet (post-edit CLI rendering is
a known gap upstream), and the Batfish container itself has been
stopped since 2026-12-09 — the rung reports "not run" rather than a
result. Fix on the author's Mac: `docker start batfish`.

### Fixes made during this run

- yangson bundle path corrected (the xe-2621 bundle sits beside the
  netconfig-slm checkout, not inside it); `--regrade` mode added so
  saved generations can be re-graded without re-sampling; `content`
  grade added to separate comprehension from envelope fidelity.
