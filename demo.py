#!/usr/bin/env python3
"""NetConfig demo — real-world tests of the published checkpoints.

Pipeline per scenario:
  1. Sample a published checkpoint on Tinker's free tier
     (thinkingmachines/Inkling-2-Mini:peft:65536:free + the
     checkpoint's LoRA sampler weights; greedy, seed 1234 — the same
     pinned protocol as the project's benchmarks). $0: the sampler
     aborts on any payment/billing error; there is no paid fallback.
  2. Parse the model's typed-edit JSON and apply it to the scenario's
     device state with a small deterministic applier.
  3. Grade the outcome, not the string:
       format        the reply is a well-formed {"edits": [...]} doc
       applies       every edit applies cleanly to the state
       intent        the requested leaf now holds the requested value
       preservation  no other leaf in the state changed
       yangson       the post-edit state validates against the IOS XE
                     YANG library (independent yangson verdict, via
                     the netconfig-slm repo's validate_instances.py)
  4. Optional Batfish rung (--batfish): if a Batfish server answers
     (pybatfish via the Tailscale tunnel proxy, the project's
     established route), each scenario's starting CLI snapshot is
     uploaded and its parse status reported. If Batfish does not
     answer, the rung reports "not run" — it never fakes a result.

Tracks: "native" scenarios use the exact prompt format the
checkpoints were trained on; "operator" scenarios phrase the same
kind of request in plain operator language. The two tracks are
reported separately — the gap between them is part of the result.

Credentials: set TINKER_API_KEY to a normal Tinker key, or run on a
machine with the project's vault surrogate route available (used
automatically when present). No key is ever read from this repo.

Env:
  NETCONFIG_SLM_HOME  path to a netconfig-slm checkout (yangson rung)
  YANGSON_PYTHON      python with yangson installed (default:
                      $NETCONFIG_SLM_HOME/.venv/bin/python)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

FREE_MODEL_ID = "thinkingmachines/Inkling-2-Mini:peft:65536:free"

# Published checkpoints (sampler weights paths; the adapters are the
# subfolders of huggingface.co/aag1091/netconfig-yang-inkling-2-mini).
# "base" is the plain, untuned base model — the open-model baseline.
ARMS = {
    "base": None,
    "v71": "tinker://34e5bd11-7df6-52a1-a535-945764fc2a12"
           ":train:0/sampler_weights/final",
    "v98": "tinker://29f59deb-6e95-588d-8a6a-e3de7c0d8b58"
           ":train:0/sampler_weights/final",
    "v143": "tinker://b4d9d509-544c-57fd-b1ad-d3d8a51cacaf"
            ":train:0/sampler_weights/final",
    "v270": "tinker://d00ed6aa-7215-5986-98c5-d03eca6e4a0e"
            ":train:0/sampler_weights/final",
    "v247-control": "tinker://5db7f07d-6399-5900-83ed-086f94567ea1"
                    ":train:0/sampler_weights/final",
    "v247-blend": "tinker://722ff824-e503-5d1b-af86-8ca73dadb273"
                  ":train:0/sampler_weights/final",
    "v371": "tinker://b84b32c1-3caf-5473-b2bd-62a9674de0d7"
            ":train:0/sampler_weights/final",
}

# ------------------------------------------------- prompt variants (#458)
# Three prompt arms for the operator-track comparison, all built from
# the scenario's original prompt and state only:
#   a  raw request + state (the scenario prompt, unchanged)
#   b  a + one generic typed-edit example (format illustration on an
#      unrelated ATM device/request; no dev-case path or value)
#   c  a + candidate schema paths and instance keys drawn
#      mechanically from the supplied state (every distinct path in
#      the state, alphabetical, unranked, target not marked; no gold
#      path, value, or answer is singled out)
GENERIC_TYPED_EDIT_EXAMPLE = (
    "Generic typed-edit example (format only; an unrelated device "
    "and request, not this one):\n"
    "Request: Set the ATM 0/0/0 route-bridged mode to ip.\n"
    'Edit JSON: {"edits": [{"op": "set", "path": '
    '"/native/interface/ATM/atm/route-bridged", "keys": '
    '{"/native/interface/ATM": {"name": "0/0/0"}}, "new": "ip"}]}'
)


def _walk_state(node, path: str, paths: set, keys: list) -> None:
    if path:
        paths.add(path)
    if isinstance(node, dict):
        for k, v in node.items():
            _walk_state(v, f"{path}/{local(k)}", paths, keys)
    elif isinstance(node, list):
        for entry in node:
            if isinstance(entry, dict):
                nk = find_key(entry, "name")
                if nk is not None:
                    keys.append(f'{path}: {{"name": {entry[nk]!r}}}')
            _walk_state(entry, path, paths, keys)


def candidate_block(state: dict) -> str:
    paths: set = set()
    keys: list = []
    _walk_state(state, "", paths, keys)
    lines = ["Candidate schema paths drawn from the supplied state "
             "(mechanical list, alphabetical, no ranking; the "
             "target is not marked):"]
    lines += [f"- {p}" for p in sorted(paths)]
    lines.append("")
    lines.append("Instance keys present in the supplied state:")
    lines += [f"- {k}" for k in sorted(set(keys))]
    return "\n".join(lines)


def resolve_prompt_variant(scn: dict, variant: str) -> str:
    """Resolve the effective prompt variant for one scenario.

    "auto" is the wired demo path (#474): plain-English (operator)
    scenarios get the verified generic-example prompt (b) — dev 5/6
    and blind 3/4 applies/intent/preservation on v71, vs 0/6 and
    0/4 for the raw prompt — while native scenarios keep the raw
    trained-format prompt (a). An explicit a/b/c overrides for
    every scenario, as in the #458 comparison runs.
    """
    if variant != "auto":
        return variant
    track = str(scn.get("track") or "")
    return "b" if track.startswith("operator") else "a"


def build_prompt_variant(scn: dict, variant: str) -> str:
    variant = resolve_prompt_variant(scn, variant)
    prompt = scn["prompt"]
    if variant == "a":
        return prompt
    if variant == "b":
        if "\n\nRequest:" in prompt:
            head, rest = prompt.split("\n\nRequest:", 1)
            return (f"{head}\n\n{GENERIC_TYPED_EDIT_EXAMPLE}"
                    f"\n\nRequest:{rest}")
        return f"{GENERIC_TYPED_EDIT_EXAMPLE}\n\n{prompt}"
    if variant == "c":
        block = candidate_block(scn["state"])
        if "\n\nState:" in prompt:
            head, rest = prompt.split("\n\nState:", 1)
            return f"{head}\n\n{block}\n\nState:{rest}"
        return f"{prompt}\n\n{block}"
    raise ValueError(f"unknown prompt variant {variant!r}")


# ---------------------------------------------------------------- auth

def setup_credentials() -> str:
    if os.environ.get("TINKER_API_KEY"):
        return "env TINKER_API_KEY"
    skill_bin = "/opt/muse/skills/custom-connector-setup/bin"
    if Path(skill_bin, "dynamic_credentials.py").exists():
        sys.path.insert(0, skill_bin)
        try:
            from dynamic_credentials import dynamic_credential_entry
            entry = dynamic_credential_entry("custom.tinker")
            surrogate = str(entry.get("surrogate", "")).strip()
            if surrogate.startswith("hsurr:"):
                os.environ["TINKER_API_KEY"] = surrogate
                helper = os.environ.get(
                    "NETCONFIG_SLM_HOME",
                    str(Path.home() / "workspace/projects/"
                        "small-ai-model-for-networking/netconfig-slm"),
                ) + "/yang-learn/tinker-smoke/print_tinker_surrogate.py"
                os.environ["TINKER_CREDENTIAL_CMD"] = (
                    f"{sys.executable} {helper}")
                os.environ["NO_PROXY"] = "localhost,127.0.0.1"
                os.environ["no_proxy"] = "localhost,127.0.0.1"
                return "vault surrogate route"
        except Exception:
            pass
    raise SystemExit("no Tinker credential available: set "
                     "TINKER_API_KEY or run where the vault route exists")


# ------------------------------------------------------------- applier

def local(key: str) -> str:
    return key.split(":")[-1]


def find_key(d: dict, name: str) -> str | None:
    for k in d:
        if local(k) == name:
            return k
    return None


def apply_edit(state: dict, edit: dict) -> None:
    """Apply one {"op": "set", "path", "keys", "new"} edit in place.

    Walks the absolute path from the state root; JSON lists are
    selected with the edit's keys map (list path -> {key leaf: value}),
    matching the corpus's typed-edit semantics. Raises ValueError with
    a plain reason on any mismatch.
    """
    if edit.get("op") != "set":
        raise ValueError(f"unsupported op {edit.get('op')!r} (v1: set only)")
    parts = [p for p in edit["path"].split("/") if p]
    if not parts or parts[0] != "native":
        raise ValueError(f"path does not start at /native: {edit['path']}")
    keys = edit.get("keys") or {}
    node = state
    root_key = find_key(state, "native")
    if root_key is None:
        raise ValueError("state has no native root")
    node = state[root_key]
    walked = "/native"
    for depth, seg in enumerate(parts[1:], start=1):
        last = depth == len(parts) - 1
        if isinstance(node, list):
            sel = keys.get(walked)
            if not sel:
                raise ValueError(f"no keys given for list at {walked}")
            match = None
            for entry in node:
                if all(str(entry.get(find_key(entry, kk) or kk)) == str(vv)
                       for kk, vv in sel.items()):
                    match = entry
                    break
            if match is None:
                raise ValueError(f"no list entry at {walked} matches {sel}")
            node = match
        if last:
            if not isinstance(node, dict):
                raise ValueError(f"leaf parent at {walked} is not an object")
            k = find_key(node, seg) or seg
            node[k] = edit["new"]
            return
        if not isinstance(node, dict):
            raise ValueError(f"cannot descend into {walked}")
        k = find_key(node, seg)
        if k is None:
            raise ValueError(f"missing segment {seg} under {walked}")
        node = node[k]
        walked += "/" + seg
    raise ValueError("empty path")


def flatten(node, prefix: str, out: dict) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            flatten(v, f"{prefix}/{local(k)}", out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            flatten(v, f"{prefix}[{i}]", out)
    else:
        out[prefix] = node


def leaf_at(state: dict, path: str):
    parts = [p for p in path.split("/") if p]
    node = state[find_key(state, "native")]
    for seg in parts[1:]:
        if isinstance(node, list):
            raise ValueError("leaf_at does not cross lists without keys")
        k = find_key(node, seg)
        if k is None:
            return None
        node = node[k]
    return node


def _state_local_names(node, out: set) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            out.add(local(k))
            _state_local_names(v, out)
    elif isinstance(node, list):
        for entry in node:
            _state_local_names(entry, out)


def path_diagnostic(state: dict, edits: list) -> str:
    """Schema-path diagnostic (#474 investigation, dev only).

    Every intermediate segment of an edit path must be a local name
    that actually occurs in the supplied state; the final leaf may
    be new. This catches the one verified generic-example failure:
    on the xconnect cases the model inserted an extra "l2vpn"
    segment (dev-op-01 GigabitEthernet, blind-op-01
    TenGigabitEthernet) — "l2vpn" is the module prefix of the state
    key "Cisco-IOS-XE-l2vpn:xconnect", not a path segment, so the
    edit cannot apply. Returns "" when all paths pass, else a plain
    reason suitable as constrained-retry feedback.
    """
    names: set = set()
    _state_local_names(state, names)
    for e in edits:
        if not isinstance(e, dict) or not e.get("path"):
            continue
        parts = [p for p in e["path"].split("/") if p]
        for seg in parts[1:-1]:
            if seg not in names:
                return (f"path segment {seg!r} is not a node in the "
                        f"supplied state (module prefixes such as "
                        f"'l2vpn' in 'Cisco-IOS-XE-l2vpn:xconnect' "
                        f"are not path segments)")
    return ""


# --------------------------------------- constrained retry (#476)
# A separately-scored mode (--constrained-retry), never the default:
# when a first-pass reply parses but path_diagnostic flags the
# module-prefix misread, the model gets exactly one second attempt
# as a follow-up turn carrying ONLY that diagnostic (derived from
# the supplied state — no gold path, value, or answer). The first
# pass is doomed whenever the diagnostic fires: a segment that
# occurs nowhere in the state cannot be descended into, so its
# applies grade is False by construction. Both passes are recorded
# in the results file; the headline grades are the final pass's.
CONSTRAINED_RETRY_NOTE = (
    "Your previous reply could not be applied to the state: "
    "{diagnostic}. A path is built only from node names in the "
    "state; the module prefix of a state key (the part before ':' "
    "in a key such as 'Cisco-IOS-XE-l2vpn:xconnect') is not a path "
    "segment. Reply with ONLY the corrected typed edit JSON "
    "({{\"edits\": [...]}}) that makes exactly the requested change "
    "and preserves everything else."
)


def flagged_diagnostic(scn: dict, generated: str) -> str:
    """path_diagnostic for a raw generation; "" when the reply does
    not parse or no path is flagged (format failures are not the
    constraint's target and never trigger a retry)."""
    try:
        doc = json.loads(generated[generated.index("{"):
                                   generated.rindex("}") + 1])
        edits = doc["edits"]
        assert isinstance(edits, list) and edits
    except Exception:
        return ""
    return path_diagnostic(scn["state"], edits)


# -------------------------------------------------------------- grades

def grade(scn: dict, generated: str) -> dict:
    g = {"format": False, "applies": False, "intent": False,
         "preservation": False, "content": False, "detail": "",
         "path_diagnostic": ""}
    try:
        doc = json.loads(generated[generated.index("{"):
                                   generated.rindex("}") + 1])
        edits = doc["edits"]
        assert isinstance(edits, list) and edits
        g["format"] = True
        g["path_diagnostic"] = path_diagnostic(scn["state"], edits)
    except Exception as e:
        g["detail"] = f"unparseable output: {e}"
        return g
    # content: did any edit name the expected path (top-level "path"
    # or folded into "target") with the expected new value? This
    # separates "understood the request" from "kept the envelope".
    exp = scn["expected"]
    for e in edits:
        if not isinstance(e, dict):
            continue
        tgt = e.get("target")
        if not isinstance(tgt, dict):
            tgt = {}
        paths = [e.get("path"), tgt.get("path")]
        news = [e.get("new"), tgt.get("new")]
        if exp["path"] in paths and exp["new"] in news:
            g["content"] = True
    before = deepcopy(scn["state"])
    after = deepcopy(scn["state"])
    try:
        for e in edits:
            apply_edit(after, e)
        g["applies"] = True
    except Exception as e:
        g["detail"] = f"apply failed: {e}"
        return g
    exp = scn["expected"]
    # intent: follow the model's own edit paths to the expected leaf by
    # re-walking with the expected edit's keys when the leaf sits under
    # a list; scenarios store the gold edit for this walk.
    try:
        probe = deepcopy(scn["state"])
        apply_edit(probe, {"op": "set", "path": exp["path"],
                           "keys": scn.get("gold_keys") or {},
                           "new": exp["new"]})
        fb, fa, fp = {}, {}, {}
        flatten(before, "", fb)
        flatten(after, "", fa)
        flatten(probe, "", fp)
        changed = {p for p in set(fa) | set(fb) if fa.get(p) != fb.get(p)}
        intended = {p for p in set(fp) | set(fb) if fp.get(p) != fb.get(p)}
        g["intent"] = intended.issubset(changed) and all(
            fa.get(p) == fp.get(p) for p in intended)
        g["preservation"] = changed.issubset(intended)
        if not g["intent"]:
            g["detail"] = f"intended leaves {sorted(intended)} not set as requested"
        elif not g["preservation"]:
            g["detail"] = f"extra changes at {sorted(changed - intended)}"
    except Exception as e:
        g["detail"] = f"grading walk failed: {e}"
    return g


def extract_final_channel(text: str) -> str:
    """Final-answer extraction for the untuned base arm.

    The plain base model thinks out loud in a scaffold channel
    before answering. Grading its raw completion conflates the
    thinking with the answer, so for that arm only we grade the
    final channel: text after the last content marker when one is
    present, else the last brace-matched object carrying an
    "edits" key.
    """
    for marker in ("<|content|>", "<|/content_thinking|>",
                   "<|end_of_thinking|>"):
        if marker in text:
            return text.rsplit(marker, 1)[1]
    idx = text.rfind('"edits"')
    if idx == -1:
        return text
    start = text.rfind("{", 0, idx)
    if start == -1:
        return text
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return text[start:]


def yangson_verdicts(states: dict[str, dict]) -> dict[str, str]:
    home = os.environ.get("NETCONFIG_SLM_HOME")
    if not home:
        return {k: "not run (NETCONFIG_SLM_HOME unset)" for k in states}
    home = Path(home)
    py = os.environ.get("YANGSON_PYTHON", str(home / ".venv/bin/python"))
    validator = home / "yang-learn" / "validate_instances.py"
    if not Path(py).exists() or not validator.exists():
        return {k: "not run (validator or venv missing)" for k in states}
    bundle = os.environ.get("YANG_BUNDLE")
    if not bundle:
        cand = home / "bundles/xe-2621"
        if not cand.exists():
            cand = home.parent / "bundles/xe-2621"
        bundle = str(cand)
    out = {}
    with tempfile.TemporaryDirectory() as td:
        files = []
        for name, st in states.items():
            p = Path(td) / f"{name}.json"
            p.write_text(json.dumps(st))
            files.append(str(p))
        proc = subprocess.run(
            [py, str(validator), "--bundle", bundle,
             "--library", str(home / "yang-learn/scoped-library.json")]
            + files, capture_output=True, text=True)
        seen = {}
        for line in proc.stdout.splitlines():
            if line.strip():
                v = json.loads(line)
                seen[v["file"]] = v["verdict"]
        for name in states:
            out[name] = seen.get(f"{name}.json", "no verdict")
    return out


# ------------------------------------------------------------- sampling

async def _sample_once(client, renderer, tokenizer, params,
                       msgs: list[dict]) -> str:
    """One greedy sample of a conversation, with backoff retries on
    transient errors and a hard abort on any payment/billing error
    (free tier only — there is no paid fallback)."""
    prompt_input = renderer.build_generation_prompt(msgs)
    delay = 5.0
    for attempt in range(7):
        try:
            resp = await client.sample(
                prompt=prompt_input, num_samples=1,
                sampling_params=params)
            tokens = list(resp.sequences[0].tokens)
            try:
                parsed = renderer.parse_response(tokens)
                msg = parsed[0] if isinstance(parsed, tuple) else parsed
                from tinker_cookbook.renderers import get_text_content
                text = get_text_content(msg)
            except Exception:
                text = tokenizer.decode(tokens, skip_special_tokens=True)
            return text.strip()
        except Exception as e:
            if "payment" in str(e).lower() or "billing" in str(e).lower():
                raise SystemExit(f"PAYMENT-WALLED, aborting: {e!r}")
            if attempt == 6:
                raise
            await asyncio.sleep(delay)
            delay = min(delay * 2, 120.0)
    raise AssertionError("unreachable")


async def sample_all(arm: str, scenarios: list[dict],
                     prompt_variant: str = "a",
                     constrained_retry: bool = False
                     ) -> tuple[dict[str, str], dict[str, dict]]:
    import tinker
    from tinker_cookbook import model_info, renderers
    from tinker_cookbook.tokenizer_utils import get_tokenizer

    renderer_name = model_info.get_recommended_renderer_name(FREE_MODEL_ID)
    tokenizer = get_tokenizer(FREE_MODEL_ID)
    renderer = renderers.get_renderer(renderer_name, tokenizer)
    stop = renderer.get_stop_sequences()
    service = tinker.ServiceClient()
    if ARMS[arm] is None:
        client = await service.create_sampling_client(
            base_model=FREE_MODEL_ID).result_async()
    else:
        client = await service.create_sampling_client(
            model_path=ARMS[arm]).result_async()
    # The untuned base model thinks at length before answering; the
    # fine-tuned checkpoints answer in a few hundred tokens. The base
    # arm gets a 4096-token budget so the comparison measures its
    # answers, not the cap (see AUDIT note in RESULTS.md Run 3).
    params = tinker.SamplingParams(
        max_tokens=4096 if ARMS[arm] is None else 768,
        temperature=0.0, stop=stop, seed=1234)
    gens, retry_meta = {}, {}
    for scn in scenarios:
        prompt_text = build_prompt_variant(scn, prompt_variant)
        msgs = [{"role": "user", "content": prompt_text}]
        text = await _sample_once(client, renderer, tokenizer,
                                  params, msgs)
        meta = {"triggered": False, "diagnostic": "",
                "first_generated": None}
        if constrained_retry:
            diag = flagged_diagnostic(scn, text)
            if diag:
                follow = [
                    {"role": "user", "content": prompt_text},
                    {"role": "assistant", "content": text},
                    {"role": "user",
                     "content": CONSTRAINED_RETRY_NOTE.format(
                         diagnostic=diag)},
                ]
                meta = {"triggered": True, "diagnostic": diag,
                        "first_generated": text}
                text = await _sample_once(client, renderer, tokenizer,
                                          params, follow)
                print(f"  constrained retry on {scn['id']}: {diag}",
                      flush=True)
        gens[scn["id"]] = text
        retry_meta[scn["id"]] = meta
        print(f"  sampled {scn['id']}", flush=True)
    return gens, retry_meta


# -------------------------------------------------------------- batfish

def batfish_rung(scenarios_path: str) -> dict[str, str]:
    """Run batfish_rung.py under the yangson/pybatfish python."""
    home = os.environ.get("NETCONFIG_SLM_HOME")
    py = os.environ.get("YANGSON_PYTHON")
    if not py and home:
        py = str(Path(home) / ".venv/bin/python")
    if not py or not Path(py).exists():
        return {"_rung": "not run (no pybatfish python configured)"}
    proc = subprocess.run(
        [py, str(Path(__file__).parent / "batfish_rung.py"), scenarios_path],
        capture_output=True, text=True, timeout=300)
    lines = [l for l in proc.stdout.splitlines() if l.strip()]
    if not lines:
        return {"_rung": f"not run (rung produced no output: "
                         f"{proc.stderr.strip()[:140]})"}
    return json.loads(lines[-1])


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", default="v71", choices=sorted(ARMS))
    ap.add_argument("--scenarios", default="scenarios.jsonl")
    ap.add_argument("--extra-scenarios", default="scenarios_extra.jsonl")
    ap.add_argument("--batfish", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--regrade", default=None,
                    help="re-grade a previous results file without "
                         "re-sampling (uses its saved generations)")
    ap.add_argument("--prompt-variant", default="auto",
                    choices=["auto", "a", "b", "c"],
                    help="prompt arm: auto (default, the wired "
                         "demo path) = generic-example b for "
                         "operator/plain-English scenarios, raw a "
                         "for native; a=raw request+state, "
                         "b=+one generic typed-edit example, "
                         "c=+candidate schema paths/instance keys "
                         "from the supplied state")
    ap.add_argument("--dry-run", action="store_true",
                    help="print each constructed prompt and grade "
                         "the gold edit locally; no sampling, no "
                         "credentials, $0")
    ap.add_argument("--constrained-retry", action="store_true",
                    help="separately-scored mode (#476): when a "
                         "first-pass reply parses but its path is "
                         "flagged by path_diagnostic (the "
                         "module-prefix misread), re-sample once "
                         "with only that diagnostic as feedback. "
                         "Off by default; both passes are recorded "
                         "in the results file")
    args = ap.parse_args()

    scenarios = [json.loads(l) for l in
                 Path(args.scenarios).read_text().splitlines() if l.strip()]
    extra = Path(args.extra_scenarios)
    if extra.exists():
        scenarios += [json.loads(l) for l in
                      extra.read_text().splitlines() if l.strip()]
    if args.dry_run:
        for scn in scenarios:
            print(f"===== {scn['id']} variant="
                  f"{resolve_prompt_variant(scn, args.prompt_variant)} "
                  f"(requested {args.prompt_variant}) =====")
            print(build_prompt_variant(scn, args.prompt_variant))
            gold = {"edits": [{"op": "set",
                               "path": scn["expected"]["path"],
                               "keys": scn.get("gold_keys") or {},
                               "new": scn["expected"]["new"]}]}
            g = grade(scn, json.dumps(gold))
            print(f"gold-grade: {g}")
        print(f"dry-run ok: {len(scenarios)} scenarios, "
              f"variant={args.prompt_variant}, no sampling")
        return 0
    prior = None
    retry_meta: dict[str, dict] = {}
    if args.regrade:
        prior = json.loads(Path(args.regrade).read_text())
        args.arm = prior["arm"]
        gens = {r["id"]: r["generated"] for r in prior["results"]}
        retry_meta = {r["id"]: r["retry"] for r in prior["results"]
                      if "retry" in r}
        print(f"regrading {args.regrade} (arm={args.arm}, no sampling)")
    else:
        print(f"credential route: {setup_credentials()}")
        print(f"arm={args.arm} scenarios={len(scenarios)} "
              f"prompt_variant={args.prompt_variant} "
              f"constrained_retry={args.constrained_retry} "
              f"(free tier only, $0)")
        gens, retry_meta = asyncio.run(sample_all(
            args.arm, scenarios, args.prompt_variant,
            args.constrained_retry))

    # Base arm fairness: grade the final answer channel, not the
    # raw completion (the raw text is still what gets saved).
    fair = args.arm == "base"
    texts = {k: extract_final_channel(v) if fair else v
             for k, v in gens.items()}

    post_states, results = {}, []
    for scn in scenarios:
        g = grade(scn, texts[scn["id"]])
        if g["applies"]:
            after = deepcopy(scn["state"])
            doc = json.loads(texts[scn["id"]][texts[scn["id"]].index("{"):
                                            texts[scn["id"]].rindex("}") + 1])
            for e in doc["edits"]:
                apply_edit(after, e)
            post_states[scn["id"]] = after
        entry = {"id": scn["id"], "track": scn["track"],
                 "title": scn["title"], "grades": g,
                 "generated": gens[scn["id"]]}
        meta = retry_meta.get(scn["id"])
        if meta is not None:
            rec = {"triggered": meta["triggered"],
                   "diagnostic": meta["diagnostic"]}
            if meta["triggered"]:
                first = meta["first_generated"]
                rec["first_generated"] = first
                rec["first_grades"] = grade(
                    scn, extract_final_channel(first) if fair else first)
            entry["retry"] = rec
        results.append(entry)
    verdicts = yangson_verdicts(post_states)
    for r in results:
        r["yangson"] = verdicts.get(r["id"], "not run (no applied state)")

    if args.batfish:
        with tempfile.NamedTemporaryFile(
                "w", suffix=".jsonl", delete=False) as tf:
            for scn in scenarios:
                tf.write(json.dumps(scn) + "\n")
            bf = batfish_rung(tf.name)
    elif prior is not None:
        bf = prior.get("batfish", {"_rung": "skipped"})
    else:
        bf = {"_rung": "skipped"}

    print(f"\n{'scenario':38} {'fmt':4} {'cnt':4} {'app':4} {'int':4} "
          f"{'pres':5} {'yangson':8}")
    for r in results:
        g = r["grades"]
        print(f"{r['id']:38} "
              f"{'Y' if g['format'] else '-':4} "
              f"{'Y' if g['content'] else '-':4} "
              f"{'Y' if g['applies'] else '-':4} "
              f"{'Y' if g['intent'] else '-':4} "
              f"{'Y' if g['preservation'] else '-':5} "
              f"{r['yangson']:8}  {g['detail']}")
    print(f"\nbatfish rung: {bf}")
    out = args.out or args.regrade or f"results-{args.arm}.json"
    payload = {"arm": args.arm, "prompt_variant": args.prompt_variant,
               "mode": ("constrained-retry" if args.constrained_retry
                        else "standard"),
               "results": results, "batfish": bf}
    if args.constrained_retry:
        payload["constrained_retry"] = {
            "trigger": "path_diagnostic flags a path segment that "
                       "occurs nowhere in the supplied state (the "
                       "module-prefix misread)",
            "feedback": "only that diagnostic; no gold path, value, "
                        "or answer",
            "attempts": "one first pass + at most one retry; the "
                        "headline grades are the final pass's, the "
                        "first pass is recorded per result under "
                        "'retry'"}
    if fair:
        payload["sampling"] = {
            "max_tokens": 4096,
            "final_channel_graded": True,
            "note": "base arm fairness protocol (RESULTS.md Run 3): "
                    "the untuned base thinks before answering, so it "
                    "gets a 4096-token budget and only its final "
                    "answer channel is graded; raw completions are "
                    "saved verbatim in each result's 'generated'."}
    Path(out).write_text(json.dumps(payload, indent=1))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
