# NetConfig edit demo

[NetConfig research](https://www.avinashgosavi.com/netconfig/) by [Avinash Gosavi](https://www.avinashgosavi.com/about/) ([aag1091](https://huggingface.co/aag1091))

Can a model change one setting and leave everything else alone? This demo applies a proposed edit to a simulated Cisco IOS XE configuration and checks what changed.

## Try a saved run

Run this command from the repository with Python 3.10 or newer. It scores saved v71 answers and writes a new file. No API key is needed.

```sh
python demo.py --regrade results-v71.json --out my-review.json
```

[See the results](RESULTS.md) for structured requests and everyday operator language. Each row shows whether the answer has the expected format, applies cleanly, achieves the requested change and preserves other settings.

## Get fresh answers

Set TINKER_API_KEY in your environment. Keep it out of source files. The hosted sampler requires access to Tinker's free tier and the selected checkpoint.

```sh
python -m pip install -r requirements.txt
python demo.py --arm v71 --out my-v71.json
```

Choose base, v71, v98, v143 or v270. See the [model card](https://huggingface.co/aag1091/netconfig-yang-inkling-2-mini) for adapter details and [Stateful Bench](https://github.com/aag1091-alt/netconfig-stateful-bench) for the 648-case comparison.

## Limits

This demo supports single `set` edits. For the optional yangson check, set NETCONFIG_SLM_HOME to a prepared [NetConfig SLM](https://github.com/aag1091-alt/netconfig-slm) checkout. Batfish requires a reachable service and CLI snapshots. A skipped check gives no evidence of validity. No changes are sent to devices.

## Related results for NetConfig YANG · Inkling 2 Mini

Each NetConfig YANG adapter answered the same 648 public cases in Stateful Bench v0.2.0. Each column shows the percentage of cases passed. **Bold** marks the best score in that column.

| Checkpoint | YANG (300) | Conflicts (148) | Reconciliation (96) | Composition (104) |
|---|---:|---:|---:|---:|
| v71 | **94.3%** | 11.5% | 33.3% | 46.2% |
| v98 | 86.0% | **41.9%** | **53.1%** | 83.7% |
| v143 | 89.3% | 3.4% | 49.0% | **89.4%** |
| v247-control† | 92.7% | 18.9% | 16.7% | 20.2% |
| v247-blend† | 91.0% | 13.5% | 0.0% | 23.1% |
| v270 | 83.3% | 7.4% | 7.3% | 72.1% |
| v371† | 83.7% | 6.8% | 40.6% | 70.2% |

† We matched these three names using Tinker timestamps, training order and upload dates. Their weight hashes were not verified.

v71 led on YANG. v98 led on exact conflict detection and reconciliation. v143 led on composition. All seven missed every one of the 32 reconciliation cases that required edits.

[Results and method](https://github.com/aag1091-alt/netconfig-stateful-bench/blob/main/results/inkling-648/REPORT.md) · [Score table CSV](https://github.com/aag1091-alt/netconfig-stateful-bench/blob/main/results/inkling-648/comparison.csv)
