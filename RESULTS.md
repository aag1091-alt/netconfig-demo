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

## Run 2 — 2026-12-14, checkpoint v270 (the latest), $0

Same protocol and scenarios as Run 1. Full generations:
`results-v270.json`.

### Native track — 27/27 on every grade (identical to v71)

In-distribution, the demo cannot tell the checkpoints apart: both
saturate the native scenarios, yangson valid 27/27.

### Operator track — worse than v71

| grade | v71 | v270 |
|---|---|---|
| format | 3/3 | 3/3 |
| content | 2/3 | 1/3 |
| applies | 0/3 | 0/3 |

- *ucse duplex*: path/op/old/new all correct, but `target` is a
  hallucinated `{"type": "string pattern", "pattern": "1/0/1"}` and
  the `keys` map is missing — the list entry cannot be selected.
- *ATM route-bridged*: the path drops the `ATM` list segment
  (`/ATM-subinterface/atm/route-bridged`); no keys map.
- *Port-channel-sub OSPFv3 hello-interval*: the path skips the
  `Port-channel` list segment, the keys map is keyed one level too
  high, and `target` invents a type (`"ospfv3-interface"`).

v270's operator failures are more inventive than v71's: where v71
folded correct fields into the wrong envelope slots, v270 also
confabulates schema-flavored filler (`string pattern`,
`ospfv3-interface`) that appears nowhere in the trained format.
Consistent with the benchmark arc — more natural-mixture scale,
looser envelope discipline — reproduced live on the latest
checkpoint.

## Run 3 — 2026-12-14, plain base model vs the fine-tuned model

The efficacy comparison: the **untuned Inkling 2 Mini base** (same
weights lineage, zero task training, same free tier, same prompts,
same greedy protocol) against the fine-tuned checkpoints. Full
generations: `results-base.json`.

| | base (plain) | v71 (ours) | v270 (ours, latest) |
|---|---|---|---|
| native format | 0/27 | 27/27 | 27/27 |
| native applies + intent + preservation | 0/27 | 27/27 | 27/27 |
| native yangson valid | 0/27 | 27/27 | 27/27 |
| operator content | 0/3 | 2/3 | 1/3 |

The base model produced **no parseable output at all**: it leaks its
thinking scaffold into the completion and reasons in prose about
what the edit should look like instead of emitting it. Its reasoning
often identifies the right target and value — the knowledge is
partially there — but nothing it returns can be parsed, applied, or
validated. The fine-tune is what turns that into a machine-usable
config edit: 27/27 native edits that apply cleanly and validate
against the YANG schema.

A ChatGPT arm (same prompts, consumer ChatGPT) is set up as a
6-scenario subset; it is pending a signed-in ChatGPT session in a
browser this harness can drive.

### Fixes made during this run

- yangson bundle path corrected (the xe-2621 bundle sits beside the
  netconfig-slm checkout, not inside it); `--regrade` mode added so
  saved generations can be re-graded without re-sampling; `content`
  grade added to separate comprehension from envelope fidelity.
