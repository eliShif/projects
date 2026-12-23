# Applied AI Portfolio

Runnable, AI-assisted Python/PyTorch applied-AI experiments: LLM and agent evaluation with statistical uncertainty, a durable retrieval/job service, small-model compression and quantization (digits classifier and a pretrained small language model), synthetic security-telemetry detection, and a representation lab (denoising-autoencoder pre-training, label-efficiency comparison, magnitude and structured pruning). Results are scoped to small authored or toy datasets on a single CPU host.
These are new personal projects, not employment history, a publication, or claims
of prior production deployment. Run records distinguish real models, synthetic
datasets, unit-test fixtures and unexecuted infrastructure integrations.

Role-specific project mappings are kept separately in [EMPLOYER_CONTEXT.md](EMPLOYER_CONTEXT.md).

See `docs/coverage.md` for requirement-by-requirement coverage and limitations.
Project guides, executable entry points and saved results are linked below. The
test suite covers queue/HTTP correctness, statistics, detection invariants,
retrieval safety and adapter gradients. Vision/LM performance uses actual runs.

| Project | Guide | Evidence |
|---|---|---|
| Agent Evaluation & Adaptation | [Typed-agent design](docs/evidence-agent.md) | [Held-out typed-agent evaluation](results/evidence_agent_test/REPORT.md), [original baseline](results/agent_eval/REPORT.md), [fine-tuning](results/adapter_tuning/REPORT.md) |
| Reliable Research Service | [Guide](docs/operations.md) | [Real-model HTTP acceptance](results/service/acceptance.json) |
| Edge Vision Lab | [Guide](docs/edge-vision.md) | [Three-seed results](results/edge_vision/REPORT.md) |
| Small-LM Efficiency Lab | [Guide](docs/small-lm.md) | [Measured tradeoffs](results/small_lm/REPORT.md) |
| Security Telemetry Lab | [Guide](docs/security-telemetry.md) | [Held-out detection results](results/telemetry/REPORT.md) |

**Readiness:** local prototypes and experiments run. The original small-model
agent failed its usefulness bar; a new typed agent separates planning from
evidence execution (see `docs/evidence-agent.md`). Hosted-model integration has contract tests only:
no API credential was available, so no frontier-model score is claimed. KQL and cloud deployment remain unverified. The earlier 43-test suite (before the representation lab was added) passed in [GitHub Actions](https://github.com/eliShif/applied-ai-portfolio/actions/runs/39810558301) on 22 October 2026. The current suite, including the representation-lab tests, ran 65 tests locally on 2026-12-23. See the coverage matrix.

## Current agent iteration

Versioned evidence, dimensional checks, safe abstention and schema-constrained
Qwen3-4B CPU inference. [Design and reproduction](docs/evidence-agent.md).
Original negative results are retained alongside the new experiment.

The completed held-out synthetic suite has 48 questions and two repetitions per
system (96 outputs each). The typed agent scores **88/96 (91.7%)** with expected
evidence, versus **42/96 (43.8%)** for text RAG using the same Qwen3-4B model.
Correct abstention is 36/36 versus 18/36; no malformed outputs occurred.
This passes the predeclared suite gate, not a general-purpose or production gate.
See [full results](results/evidence_agent_test/REPORT.md) and
[failure analysis](docs/evidence-failure-analysis.md).

## Reproduce

Python 3.11+; CPU supported. Install PyTorch's CPU wheel separately if desired.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m portfolio.edge_vision --out results/edge_vision
python -m portfolio.telemetry --out results/telemetry
python -m portfolio.download_model
python -m portfolio.agent_eval --model-path /path/to/SmolLM2-135M-Instruct --out results/agent_eval
python -m portfolio.small_lm --model-path /path/to/SmolLM2-135M-Instruct --out results/small_lm
python -m portfolio.adapter_tuning --model-path models/SmolLM2-135M-Instruct
python -m portfolio.acceptance --model-path models/SmolLM2-135M-Instruct
```

The first two experiments work offline. LLM experiments require actual local
model weights; they **fail** when weights are absent rather than fabricate scores.
Never submit personal CVs, credentials or private company data to this repository.

## Scope

This repository was built with AI assistance at the repository owner's direction.
The code and measured outcomes are portfolio evidence. A source listing does not
prove a person's independent mastery; interview preparation should include running,
modifying and explaining the experiments and their limitations.

No third-party model weights are committed. Dataset and model provenance is in
the project documentation. Synthetic research cases and telemetry are authored
specifically for this repository and are not real customer or attack data.

## Representation lab extension

`portfolio/representation_lab.py` extends the Edge Vision Lab with denoising-autoencoder
pre-training on unlabeled inputs, a label-efficiency comparison, and magnitude/structured
pruning of the distilled student. It reuses the Edge Vision data, fixed splits, MLP and
`fit`/`evaluate` helpers. Design notes, limits and requirement mapping:
[docs/application-6eae8f1b.md](docs/application-6eae8f1b.md); module map: [CODE_MAP.md](CODE_MAP.md);
practice material: [EXERCISES.md](EXERCISES.md).

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v          # includes tests/test_representation_lab.py
.venv/bin/python -m portfolio.representation_lab --quick --out /tmp/representation-lab-smoke   # finite smoke run
.venv/bin/python -m portfolio.representation_lab --out results/representation_lab               # full run
```

The run writes `summary.json` and `REPORT.md` to the output directory. Results are
whatever the run measures; no saved results for this extension are shipped, and the
documented limits (single small dataset, shared test split, CPU-only timings) apply.
The only observed run so far is the quick smoke configuration (8 epochs): at 2 and 5 labels
per class the SSL fine-tune arm scored below scratch (0.221 vs 0.489 and 0.229 vs 0.600), so
no label-efficiency benefit is claimed. No full-run pruning results exist yet. Verification on 2026-12-23: 65 tests passed, the compile check and the quick smoke run both exited 0. This confirms the code runs, not that SSL or pruning helps.
