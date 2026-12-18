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
same greedy protocol) against the fine-tuned checkpoints.

**Fairness protocol (corrected).** The first base run used the same
768-token cap as the fine-tuned arms and scored 0/30 — but an audit
of the saved generations showed 29 of 30 were cut off mid-thinking
(the fine-tuned models answer in a few hundred tokens, so the cap
only ever binds the base). That run (`results-base.json`) measured
the cap as much as the model. The base arm was therefore re-run
with a **4096-token budget, grading only its final answer channel**
(`results-base-fair.json`; raw completions saved verbatim). The
numbers below are the fair run.

| | base (plain, fair) | v71 (ours) | v270 (ours, latest) |
|---|---|---|---|
| native format | 0/27 | 27/27 | 27/27 |
| native applies + intent + preservation | 0/27 | 27/27 | 27/27 |
| native yangson valid | 0/27 | 27/27 | 27/27 |
| operator format | 2/3 | 3/3 | 3/3 |
| operator content | 0/3 | 2/3 | 1/3 |
| operator applies | 0/3 | 0/3 | 0/3 |

Even with room to finish, the base model produced **nothing
applicable**. Its failures fall into three kinds:

- *Rumination*: on several scenarios it deliberates about the edit
  format for the full 4096 tokens without converging — second-
  guessing the envelope ("But 'Each edit names its target list and
  key' — so maybe…") until the budget runs out mid-sentence.
- *Invented schema*: when it answers directly, it makes up a
  plausible envelope — `{"target": "interface/ATM", "key":
  "route-bridged", "value": "ip"}` — semantically aimed at the
  right leaf, but not the typed-edit contract, so nothing parses
  into the pipeline.
- *Imported idiom*: on the operator prompts it reaches for JSON
  Patch (RFC 6902) — `{"op": "replace", "path":
  "/Cisco-IOS-XE-native:native/interface/ucse/0/…", "value":
  "full"}` — again the right change in the wrong contract.

The pattern is consistent: the base model often *knows* what should
change; it has no discipline for expressing the change as a
machine-applicable, schema-valid edit. That discipline is what the
fine-tune adds — 27/27 native edits that parse, apply, preserve
everything else, and validate against the YANG schema.

A ChatGPT arm (same prompts, consumer ChatGPT) is set up as a
6-scenario subset; it is pending completion of a signed-in ChatGPT
session.

### Fixes made during this run

- yangson bundle path corrected (the xe-2621 bundle sits beside the
  netconfig-slm checkout, not inside it); `--regrade` mode added so
  saved generations can be re-graded without re-sampling; `content`
  grade added to separate comprehension from envelope fidelity.

## Run 4 — 2026-12-16, #458 operator prompt variants, checkpoint v71, $0

Same pinned protocol (free tier, greedy, seed 1234). Cases:
`operator_cases_v1/` — 6 fresh independent dev cases and a blind
set of 4 frozen before any run (manifest hashes verified after
every run; the blind set was run once, in Run 4b, and its scores
stand as reported). Three prompt arms: **a** raw request+state,
**b** a + one generic typed-edit example (format only, on an
unrelated ATM device), **c** a + candidate schema paths/instance
keys drawn mechanically from the state.

### Run 4a — dev, 6 cases (`results-v71-opdev-{a,b,c}.json`)

| grade | a raw | b generic-example | c candidate-paths |
|---|---|---|---|
| format | 6/6 | 6/6 | 6/6 |
| content | 4/6 | 5/6 | 5/6 |
| applies | 0/6 | 5/6 | 1/6 |
| intent | 0/6 | 5/6 | 1/6 |
| preservation | 0/6 | 5/6 | 1/6 |
| yangson valid | 0/0 applied | 5/5 applied | 1/1 applied |

The generic example fixes the typed-edit envelope; candidate
paths alone do not (arm c still omitted list keys on 5 cases
despite the keys being supplied).

### Run 4b — blind, 4 cases, arms a/b only (`results-v71-opblind-{a,b}.json`)

| grade | a raw | b generic-example |
|---|---|---|
| format | 4/4 | 4/4 |
| content | 3/4 | 3/4 |
| applies | 0/4 | 3/4 |
| intent | 0/4 | 3/4 |
| preservation | 0/4 | 3/4 |
| yangson valid | 0/0 applied | 3/3 applied |

### Wired demo path and the remaining limitation

Variant **b is now the default for the plain-English (operator)
demo path** (`--prompt-variant auto` in `demo.py`: operator
scenarios get b, native scenarios keep a; an explicit a/b/c still
overrides for comparison runs).

The sole b failure in **both** sets is the same signature:
dev-op-01 (GigabitEthernet) and blind-op-01 (TenGigabitEthernet)
insert an extra `l2vpn` segment into the xconnect path —
`/native/interface/<type>/l2vpn/xconnect/vcid` instead of
`/native/interface/<type>/xconnect/vcid` — so the edit cannot
apply. `l2vpn` is not a node in the state: it is the module
prefix of the state key `Cisco-IOS-XE-l2vpn:xconnect`, misread
as a path segment. (The same model omitted it correctly on the
Port-channel, Serial and Vlan xconnect cases.)

Investigation (#474, dev only): `grade()` now also reports a
`path_diagnostic` — every intermediate path segment must be a
local name present in the supplied state (the final leaf may be
new), which flags exactly this failure before apply. A
constrained retry would feed back only that diagnostic and
re-sample. No retry has been run yet, and none will be scored
until a fresh evaluation set is frozen; the blind scores above
are final as reported and will not be retested.
(Update 2026-12-16: the precondition was met and the retry was
run on dev only — see Run 5. The blind scores above still stand
as reported and were not retested.)

## Run 5 — 2026-12-16, #476 constrained retry on dev, checkpoint v71, $0

Same pinned protocol (free tier, greedy, seed 1234), dev cases
only. The Run 4 precondition was met first: a fresh evaluation
set (`operator_cases_v2/`, 6 cases — interfaces and operations
disjoint from the v1 dev and blind sets, no xconnect cases) was
frozen and committed (`3195582`, manifest hashes recorded)
**before** the retry was implemented or run. That set remains
sealed and unrun: nothing in this run sampled, graded, or
regraded it, and the v1 blind set was likewise untouched.

**Mode:** `--constrained-retry` — explicit, separately scored,
off by default; the unconstrained path remains the demo default.
When a first-pass reply parses but `path_diagnostic` flags a
path segment that occurs nowhere in the supplied state (the
module-prefix misread), the model gets exactly one follow-up
turn carrying only that diagnostic — derived from the supplied
state, no gold path, value, or answer. Both passes are recorded
per case in `results-v71-opdev-b-constrained.json`; the headline
grades are the final pass's.

### Dev, 6 cases, variant b (`results-v71-opdev-b-constrained.json`)

| grade | b (Run 4a) | b + constrained retry |
|---|---|---|
| format | 6/6 | 6/6 |
| content | 5/6 | 6/6 |
| applies | 5/6 | 6/6 |
| intent | 5/6 | 6/6 |
| preservation | 5/6 | 6/6 |
| yangson valid | 5/5 applied | 6/6 applied |

The retry triggered on exactly one case — dev-op-01 — whose
first pass reproduced the known failure verbatim
(`.../GigabitEthernet/l2vpn/xconnect/vcid`; applies ✗, content
✗). The corrected reply dropped the spurious segment
(`.../GigabitEthernet/xconnect/vcid`) and now applies,
preserves everything else, and validates. The other five cases
did not trigger the retry and their results are unchanged.

**Honest scope:** n = 6 dev cases, and the retry was designed
against this exact failure signature — 6/6 on dev shows the
mechanism works on the failure it targets, nothing more. An
untargeted claim would have to come from the frozen v2 set when
it is formally opened; it has not been run.

## Run 6 — 2026-12-18, #513 plain-English cross-checkpoint comparison, variant b, $0

Same pinned protocol (free tier, greedy, seed 1234). Cases:
`operator_cases_v1/` only — the same 6 dev and 4 blind cases as
Run 4, manifest hashes re-verified after the run (all 10 match).
Prompt variant **b** for every arm (the wired operator default);
constrained retry **off**. Arms: v270, v247-control, v247-blend
and v371 sampled fresh for this run (`demo.py` gained the three
new sampler paths, recorded in each candidate package's
BENCH_RESULTS.md); the v71 row is Run 4's, not re-run. The
`operator_cases_v2/` set was not opened, sampled, or graded —
it remains sealed. Full generations:
`results-{arm}-opdev-b.json` / `results-{arm}-opblind-b.json`.

### Dev, 6 cases

| grade | v71 (Run 4) | v270 | v247-control | v247-blend | v371 |
|---|---|---|---|---|---|
| format | 6/6 | 6/6 | 5/6 | 6/6 | 6/6 |
| content | 5/6 | 6/6 | 5/6 | 6/6 | 5/6 |
| applies | 5/6 | 6/6 | 5/6 | 6/6 | 5/6 |
| intent | 5/6 | 6/6 | 5/6 | 6/6 | 4/6 |
| preservation | 5/6 | 6/6 | 5/6 | 6/6 | 4/6 |
| yangson valid | 5/5 applied | 6/6 applied | 5/5 applied | 6/6 applied | 4/5 applied |

### Blind, 4 cases

| grade | v71 (Run 4) | v270 | v247-control | v247-blend | v371 |
|---|---|---|---|---|---|
| format | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| content | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| applies | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| intent | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| preservation | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| yangson valid | 3/3 applied | 4/4 applied | 4/4 applied | 4/4 applied | 4/4 applied |

### What the failures were

- **v270 and v247-blend are clean on both sets** — every case
  applies, intends, preserves, and validates. Neither reproduces
  v71's `l2vpn` xconnect misread (v71's sole failure in both
  sets, dev-op-01 and blind-op-01).
- **v247-control, dev 5/6:** one malformed reply — dev-op-05's
  edit JSON has a bracket mismatch and does not parse (format
  failure; the path and value inside were correct). Blind 4/4.
- **v371, dev 5/6 applies but the weakest dev profile:** on
  dev-op-01 it produced the correct xconnect path but omitted
  the `keys` map, so the list entry cannot be selected; on
  dev-op-04 the edit applied to the wrong leaf (the requested
  ucse duplex change was not made) and the post-edit state was
  the run's only yangson-**invalid** applied state. Blind 4/4.

**Honest scope:** n = 6 dev / n = 4 blind — a single case is
17–25 points, so this is a smoke-level comparison, not a
ranking. Read narrowly: with the generic-example prompt, the
plain-English weakness seen in Runs 1–2 is largely gone in the
later checkpoints on these cases, and the residual failures are
individual envelope slips (one unparseable reply, one dropped
keys map, one wrong-leaf edit), not a systematic break. The
sealed v2 set remains the place for an untargeted measurement.

