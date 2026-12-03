# ModelSwitch Router

A dependency-free Python CLI and library that chooses an eligible local or hosted model from a catalog you control. It applies hard constraints first, then ranks the remaining candidates using explicit cost, latency, and quality values supplied by you.

## Problem

Model-routing examples often mix provider access, model claims, and selection policy. ModelSwitch isolates the policy decision: it makes no network calls, does not classify prompts, and does not claim that a supplied quality score is objective.

## Features

- Capability and context-window filtering.
- Optional cost, latency, and minimum-quality constraints.
- Weighted relative ranking and an explainable fallback order.
- Optional preference for local candidates.
- JSON catalog and request files; no runtime dependencies.
- Rejects unknown cost when a maximum cost is enforced.

## Install

Requires Python 3.11 or newer.

```bash
python -m venv .venv
# Linux/macOS
. .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
python -m pip install .
```

## Quick start

The example catalog is synthetic and is only for demonstrating the schema.

```bash
modelswitch route \
  --catalog examples/catalog.synthetic.json \
  --request examples/request.json
```

Use it as a library:

```python
from modelswitch.router import load_catalog, route

catalog = load_catalog("examples/catalog.synthetic.json")
result = route(catalog, {
    "capabilities": ["chat", "code"],
    "expected_input_tokens": 1200,
    "expected_output_tokens": 500,
    "max_estimated_cost_usd": 0.01,
    "weights": {"cost": 0.5, "latency": 0.2, "quality": 0.3},
})
print(result["selected"])
```

Each model can define `id`, `capabilities`, `context_tokens`, `input_usd_per_million`, `output_usd_per_million`, `latency_ms`, `quality_score` (0–100), `local`, and `status`. Missing measurements remain unknown; they are not inferred. The response explains exclusions and gives a candidate-relative fallback list.

## Comparison and scope

ModelSwitch is a local, deterministic routing policy component. It does not currently provide an HTTP gateway, provider adapters, live pricing, automatic task classification, health probes, or model benchmarks. This is a narrower scope than gateway/router projects such as LiteLLM, Portkey, and RouteLLM. Its distinction is that the candidate catalog and measurements are explicit inputs and the decision can be reproduced offline. This repository has not been benchmarked head-to-head against those systems, so no performance or quality superiority is claimed.

## Compatibility

| Environment | Status |
|---|---|
| Python 3.11+ | Implemented; local tests and wheel build verified |
| Linux / macOS / Windows | Python package; OS-specific matrix not run yet |
| Provider APIs | Not integrated |
| Agent Skills platforms | Not applicable; this is a CLI/library, not a SKILL.md package |

## Tests

```bash
python -m unittest discover -s tests -v
```

Tests cover hard constraints, fallback explanations, unknown cost under a budget, invalid numeric inputs, duplicate IDs, and local preference. The supplied example catalog is synthetic. No provider was called and no real model-quality measurements were collected.

## Limitations

- Scores are relative only to the current eligible candidate set.
- Quality, latency, and price values are user-supplied snapshots; update and validate them yourself.
- No actual inference, provider quota, or live price is checked.
- A route decision is not a guarantee that a provider is available.

## Security

The CLI reads local JSON and makes no network calls or shell invocations. Do not put API keys in the model catalog. See [SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).

## Contributing

Issues and focused pull requests are welcome. Include a reproducible catalog/request pair and tests for behavior changes.
