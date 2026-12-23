# Exercises: Representation Lab

Practice material for studying `portfolio/representation_lab.py`. Run commands from the repository root with the virtual environment active or via `.venv/bin/python`.

## Walkthrough

1. Read `portfolio/edge_vision.py` (`model`, `fit`, `evaluate`) first; the lab builds on these.
2. Run `.venv/bin/python -m portfolio.representation_lab --quick --out /tmp/rl-quick` and open `REPORT.md`.
3. Trace `label_efficiency`: where is the DAE trained, which data does it see, and where does the per-class label budget enter?
4. Trace `finetune_masked`: when are masks applied, and why is the pruned starting point a checkpoint candidate?
5. Read `tests/test_representation_lab.py` and map each test to the function it protects.

## Questions

1. Why does `train_fixed` avoid validation labels, and what does `fit` (which uses them) change about the label budget?
2. Why is the classifier-head initialization identical across the three arms? What comparison would break without it?
3. Why are runs within a seed not independent, and how does that affect the paired confidence interval?
4. Why do unstructured-pruned models show no latency change here while structured-pruned ones can?
5. What does `sparse_bytes_estimate` assume, and why is it labeled an estimate?
6. The gate tolerance is fixed before the run. What goes wrong if it is chosen after inspecting test accuracy?
7. Why is "label-efficiency" not the same as few-shot learning?

## Change exercises

1. Add a `--sparsities` CLI option and confirm the report table follows it.
2. Add a third corruption type (for example, random pixel shifts) to `corrupt` with a validation test.
3. Replace the hard-label structured fine-tune with distillation from the teacher; compare against the current rows.
4. Add iterative pruning (prune and fine-tune in several rounds) and a test that mask sparsity is monotonic.
5. Add a validation-based gate variant so selection does not use test accuracy; update the limits accordingly.
6. Extend `reconstruction_report` with a per-class breakdown and test it on a tiny hand-made batch.
