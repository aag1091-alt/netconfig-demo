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
