"""Self-supervised pre-training, label-efficiency and pruning on the digits data.

Extends ``portfolio.edge_vision`` (same data, same fixed splits, same MLP, same
``fit``/``evaluate`` helpers) with two experiments:

1. Denoising-autoencoder pre-training on *unlabeled* inputs, followed by a
   label-efficiency comparison (scratch vs. SSL fine-tune vs. SSL linear probe)
   at several labeled-examples-per-class budgets. This is a supervised
   label-budget study, not few-shot prompting and not a vision-language model.
2. Pruning of the distilled student MLP: global/per-layer unstructured magnitude
   pruning with mask-enforced fine-tuning, and structured hidden-unit pruning that
   physically shrinks the network. A declared accuracy-tolerance gate selects the
   most compressed setting that stays within tolerance (or reports none).

Nothing here downloads data or models; results are whatever the run measures.
"""
from __future__ import annotations
import argparse, copy
from pathlib import Path
import numpy as np
import torch
from torch import nn
from sklearn.datasets import load_digits
from sklearn.model_selection import train_test_split
from .common import provenance, write_json, sha256_json, clustered_difference
from .edge_vision import model as mlp, fit, evaluate, predict

ARMS = ('scratch', 'ssl_finetune', 'ssl_linear_probe')
MASK_PROB, SIGMA = .3, .1

FULL = dict(seeds=(7, 19, 43), epochs=100, sizes=(1, 3, 5, 10, 30), trials=3, clf_epochs=60,
            dae_epochs=60, finetune_epochs=30, sparsities=(.5, .75, .9, .95), keeps=(16, 12, 8, 4))
QUICK = dict(seeds=(7,), epochs=8, sizes=(2, 5), trials=2, clf_epochs=8,
             dae_epochs=8, finetune_epochs=4, sparsities=(.5, .9), keeps=(12,))


# ---------------------------------------------------------------- data
def load_split():
    """Same data and split seeds as ``portfolio.edge_vision.run``."""
    raw = load_digits()
    x = torch.tensor(raw.data / 16., dtype=torch.float32)
    y = torch.tensor(raw.target)
    idx = np.arange(len(y))
    trainval, test = train_test_split(idx, test_size=.2, random_state=2026, stratify=raw.target)
    train, val = train_test_split(trainval, test_size=.2, random_state=2027, stratify=raw.target[trainval])
    return x, y, train, val, test


def stratified_subsample(y, per_class, seed):
    """Sorted positions (into ``y``) with exactly ``per_class`` examples of every class."""
    y = np.asarray(y)
    if per_class < 1:
        raise ValueError('per_class must be >= 1')
    rng = np.random.default_rng(seed)
    picks = []
    for c in np.unique(y):
        members = np.flatnonzero(y == c)
        if len(members) < per_class:
            raise ValueError(f'class {c} has {len(members)} examples, fewer than per_class={per_class}')
        picks.extend(rng.choice(members, per_class, replace=False).tolist())
    return np.array(sorted(picks))


# ---------------------------------------------------------------- self-supervised
def corrupt(x, mask_prob, sigma, generator):
    """Masking (erase pixel) plus Gaussian noise, clamped to the valid pixel range."""
    if x.ndim != 2:
        raise ValueError('Expected a 2-D batch')
    if not 0 <= mask_prob < 1:
        raise ValueError('mask_prob must be in [0, 1)')
    if sigma < 0:
        raise ValueError('sigma must be >= 0')
    keep = (torch.rand(x.shape, generator=generator) >= mask_prob).to(x.dtype)
    return (x * keep + sigma * torch.randn(x.shape, generator=generator)).clamp(0., 1.)


class DenoisingAutoencoder(nn.Module):
    def __init__(self, hidden=24, input_dim=64):
        super().__init__()
        self.encoder = nn.Linear(input_dim, hidden)
        self.decoder = nn.Linear(hidden, input_dim)

    def forward(self, x):
        return torch.sigmoid(self.decoder(torch.relu(self.encoder(x))))


def pretrain_dae(x_train, x_val, hidden=24, epochs=60, seed=7, mask_prob=MASK_PROB, sigma=SIGMA, lr=.01):
    """Train on unlabeled inputs only; the best epoch is chosen on validation reconstruction."""
    if len(x_train) == 0 or len(x_val) == 0:
        raise ValueError('Need non-empty train and validation inputs')
    if epochs < 1:
        raise ValueError('epochs must be >= 1')
    torch.manual_seed(seed)
    net = DenoisingAutoencoder(hidden, x_train.shape[1])
    optim = torch.optim.Adam(net.parameters(), lr=lr)
    gen = torch.Generator().manual_seed(seed)
    val_noisy = corrupt(x_val, mask_prob, sigma, torch.Generator().manual_seed(seed + 1))
    best, best_loss, history = None, float('inf'), []
    for epoch in range(epochs):
        net.train()
        for ids in torch.randperm(len(x_train), generator=gen).split(128):
            noisy = corrupt(x_train[ids], mask_prob, sigma, gen)
            loss = nn.functional.mse_loss(net(noisy), x_train[ids])
            optim.zero_grad(); loss.backward(); optim.step()
        net.eval()
        with torch.no_grad():
            vl = float(nn.functional.mse_loss(net(val_noisy), x_val))
        history.append({'epoch': epoch + 1, 'validation_mse': vl})
        if vl < best_loss:
            best_loss, best = vl, copy.deepcopy(net.state_dict())
    net.load_state_dict(best); net.eval()
    return net, history


def reconstruction_report(dae, x, seed=0, mask_prob=MASK_PROB, sigma=SIGMA):
    """Denoised MSE versus the MSE of simply returning the corrupted input."""
    noisy = corrupt(x, mask_prob, sigma, torch.Generator().manual_seed(seed))
    dae.eval()
    with torch.no_grad():
        return {'denoised_mse': float(nn.functional.mse_loss(dae(noisy), x)),
                'noisy_input_mse': float(nn.functional.mse_loss(noisy, x))}


def classifier_from_encoder(dae, freeze_encoder=False):
    """Edge-vision MLP whose first layer is a copy of the pre-trained encoder."""
    net = mlp(dae.encoder.out_features)
    net[0].load_state_dict(dae.encoder.state_dict())
    if freeze_encoder:
        for p in net[0].parameters():
            p.requires_grad_(False)
    return net


def train_fixed(net, x, y, epochs=60, seed=7, lr=.008, batch=128):
    """Fixed-length training with no validation labels, so the label budget is exact."""
    if len(x) == 0 or len(x) != len(y):
        raise ValueError('x and y must be non-empty and the same length')
    if epochs < 1:
        raise ValueError('epochs must be >= 1')
    params = [p for p in net.parameters() if p.requires_grad]
    if not params:
        raise ValueError('No trainable parameters')
    gen = torch.Generator().manual_seed(seed)
    optim = torch.optim.Adam(params, lr=lr)
    net.train()
    for _ in range(epochs):
        for ids in torch.randperm(len(x), generator=gen).split(batch):
            loss = nn.functional.cross_entropy(net(x[ids]), y[ids])
            optim.zero_grad(); loss.backward(); optim.step()
    net.eval()


def accuracy(net, x, y):
    net.eval()
    return float((predict(net, x) == y.numpy()).mean())


def label_efficiency(x, y, train, val, test, sizes, seeds, trials, hidden=24, epochs=60, dae_epochs=60):
    rows, recon = [], []
    ytr = y[train].numpy()
    for seed in seeds:
        dae, hist = pretrain_dae(x[train], x[val], hidden=hidden, epochs=dae_epochs, seed=seed)
        recon.append({'seed': seed, 'epochs': len(hist), **reconstruction_report(dae, x[test], seed=seed + 2)})
        for size in sizes:
            for trial in range(trials):
                sub = train[stratified_subsample(ytr, size, seed * 10007 + size * 101 + trial)]
                xs, ys = x[sub], y[sub]
                run_seed = seed * 100 + trial
                # Identical RNG state before each build => identical classifier-head init in every arm.
                torch.manual_seed(run_seed); nets = {'scratch': mlp(hidden)}
                torch.manual_seed(run_seed); nets['ssl_finetune'] = classifier_from_encoder(dae)
                torch.manual_seed(run_seed); nets['ssl_linear_probe'] = classifier_from_encoder(dae, freeze_encoder=True)
                for arm in ARMS:
                    train_fixed(nets[arm], xs, ys, epochs=epochs, seed=run_seed)
                    rows.append({'seed': seed, 'trial': trial, 'labels_per_class': size, 'labeled_examples': len(sub),
                                 'arm': arm, 'test_accuracy': accuracy(nets[arm], x[test], y[test])})
    return rows, recon


def summarize_label_efficiency(rows):
    out = []
    for size in sorted({r['labels_per_class'] for r in rows}):
        sel = [r for r in rows if r['labels_per_class'] == size]
        acc = {(r['seed'], r['trial'], r['arm']): r['test_accuracy'] for r in sel}
        units = sorted({(r['seed'], r['trial']) for r in sel})
        entry = {'labels_per_class': size, 'labeled_examples': sel[0]['labeled_examples'], 'paired_runs': len(units),
                 'mean_accuracy': {a: float(np.mean([r['test_accuracy'] for r in sel if r['arm'] == a])) for a in ARMS},
                 'difference_vs_scratch': {}}
        for arm in ('ssl_finetune', 'ssl_linear_probe'):
            if len(units) < 2:
                entry['difference_vs_scratch'][arm] = None
                continue
            a = np.array([[acc[(s, t, 'scratch')]] for s, t in units])
            b = np.array([[acc[(s, t, arm)]] for s, t in units])
            c = clustered_difference(a, b)
            entry['difference_vs_scratch'][arm] = {'mean_difference': c['mean_difference'], 'ci95': c['ci95'],
                                                   'unit': 'seed x subsample run'}
        out.append(entry)
    return out


# ---------------------------------------------------------------- pruning
def weight_layers(net):
    return [m for m in net.modules() if isinstance(m, nn.Linear)]


def _lowest_k_mask(flat_abs, k):
    mask = torch.ones_like(flat_abs)
    if k > 0:
        mask[torch.argsort(flat_abs, stable=True)[:k]] = 0.
    return mask


def magnitude_masks(net, sparsity, scope='global'):
    """0/1 masks that zero the smallest-|w| weights (biases are never pruned)."""
    if not 0 <= sparsity < 1:
        raise ValueError('sparsity must be in [0, 1)')
    if scope not in ('global', 'layer'):
        raise ValueError("scope must be 'global' or 'layer'")
    layers = weight_layers(net)
    if not layers:
        raise ValueError('Network has no Linear layers')
    with torch.no_grad():
        if scope == 'layer':
            return [_lowest_k_mask(l.weight.abs().flatten(), int(round(sparsity * l.weight.numel()))).view_as(l.weight)
                    for l in layers]
        flat = torch.cat([l.weight.abs().flatten() for l in layers])
        mask = _lowest_k_mask(flat, int(round(sparsity * flat.numel())))
        masks, start = [], 0
        for l in layers:
            masks.append(mask[start:start + l.weight.numel()].view_as(l.weight).clone())
            start += l.weight.numel()
        return masks


def apply_masks(net, masks):
    layers = weight_layers(net)
    if len(layers) != len(masks):
        raise ValueError('One mask per Linear layer is required')
    with torch.no_grad():
        for l, m in zip(layers, masks):
            if l.weight.shape != m.shape:
                raise ValueError('Mask shape does not match weight shape')
            l.weight.mul_(m)


def finetune_masked(net, masks, x, y, xv, yv, epochs=30, seed=7, lr=.004):
    """Fine-tune with masks re-applied after every step; keep the best validation checkpoint.

    The pruned starting point is a candidate, so validation loss never ends worse than it.
    """
    if epochs < 1:
        raise ValueError('epochs must be >= 1')
    apply_masks(net, masks)
    gen = torch.Generator().manual_seed(seed)
    optim = torch.optim.Adam(net.parameters(), lr=lr)

    def val_loss():
        net.eval()
        with torch.no_grad():
            return float(nn.functional.cross_entropy(net(xv), yv))
    best, best_loss = copy.deepcopy(net.state_dict()), val_loss()
    for _ in range(epochs):
        net.train()
        for ids in torch.randperm(len(x), generator=gen).split(128):
            loss = nn.functional.cross_entropy(net(x[ids]), y[ids])
            optim.zero_grad(); loss.backward(); optim.step()
            apply_masks(net, masks)
        vl = val_loss()
        if vl < best_loss:
            best_loss, best = vl, copy.deepcopy(net.state_dict())
    net.load_state_dict(best); net.eval()
    return best_loss


def prune_hidden_units(net, keep):
    """Structured pruning of a Linear-ReLU-Linear net: returns a new, physically smaller network."""
    mods = list(net)
    if len(mods) != 3 or not isinstance(mods[0], nn.Linear) or not isinstance(mods[1], nn.ReLU) \
            or not isinstance(mods[2], nn.Linear):
        raise ValueError('Expected Sequential(Linear, ReLU, Linear)')
    first, last = mods[0], mods[2]
    if not 1 <= keep <= first.out_features:
        raise ValueError(f'keep must be in [1, {first.out_features}]')
    with torch.no_grad():
        importance = first.weight.norm(dim=1) * last.weight.norm(dim=0)
        order = torch.argsort(importance, descending=True, stable=True)[:keep].sort().values
        small = nn.Sequential(nn.Linear(first.in_features, keep), nn.ReLU(), nn.Linear(keep, last.out_features))
        small[0].weight.copy_(first.weight[order]); small[0].bias.copy_(first.bias[order])
        small[2].weight.copy_(last.weight[:, order]); small[2].bias.copy_(last.bias)
    return small.eval()


def sparse_bytes_estimate(net):
    """Analytic CSR estimate (fp32 values, int32 indices, dense bias). Not measured on a sparse runtime."""
    total = 0
    for l in weight_layers(net):
        nnz = int((l.weight != 0).sum())
        total += nnz * 4 + nnz * 4 + (l.weight.shape[0] + 1) * 4 + l.bias.numel() * 4
    return total


def describe(net, xt, yt, method, setting, seed):
    m = evaluate(net, xt, yt)
    m.pop('confusion_matrix')
    layers = weight_layers(net)
    total = sum(l.weight.numel() for l in layers)
    nnz = sum(int((l.weight != 0).sum()) for l in layers)
    return {'seed': seed, 'method': method, 'setting': setting, 'weight_elements': total, 'nonzero_weights': nnz,
            'weight_sparsity': 1 - nnz / total, 'estimated_sparse_bytes': sparse_bytes_estimate(net), **m}


def pruning_experiment(x, y, train, val, test, seeds, epochs, finetune_epochs, sparsities, keeps,
                       student_width=24, teacher_width=128):
    if any(k > student_width or k < 1 for k in keeps):
        raise ValueError('every keep must be in [1, student_width]')
    rows = []
    xt, yt = x[test], y[test]
    for seed in seeds:
        torch.manual_seed(seed); teacher = mlp(teacher_width)
        fit(teacher, x[train], y[train], x[val], y[val], epochs=epochs, seed=seed)
        torch.manual_seed(seed); student = mlp(student_width)
        fit(student, x[train], y[train], x[val], y[val], teacher=teacher, epochs=epochs, seed=seed)
        rows.append(describe(student, xt, yt, 'dense', 0.0, seed))
        for s in sparsities:
            pruned = copy.deepcopy(student)
            masks = magnitude_masks(pruned, s)
            apply_masks(pruned, masks)
            rows.append(describe(pruned, xt, yt, 'unstructured_pruned', s, seed))
            finetune_masked(pruned, masks, x[train], y[train], x[val], y[val], epochs=finetune_epochs, seed=seed)
            rows.append(describe(pruned, xt, yt, 'unstructured_finetuned', s, seed))
        for k in keeps:
            small = prune_hidden_units(student, k)
            rows.append(describe(small, xt, yt, 'structured_pruned', k, seed))
            fit(small, x[train], y[train], x[val], y[val], epochs=finetune_epochs, seed=seed)
            rows.append(describe(small, xt, yt, 'structured_finetuned', k, seed))
    return rows


def summarize_pruning(rows):
    base = [r for r in rows if r['method'] == 'dense']
    if not base:
        raise ValueError('Rows need a dense baseline')
    base_acc = float(np.mean([r['test_accuracy'] for r in base]))
    base_nnz = float(np.mean([r['nonzero_weights'] for r in base]))
    if base_nnz <= 0:
        raise ValueError('Dense baseline has no non-zero weights')
    keys = list(dict.fromkeys((r['method'], r['setting']) for r in rows))
    settings = []
    for method, setting in keys:
        g = [r for r in rows if r['method'] == method and r['setting'] == setting]
        nnz = float(np.mean([r['nonzero_weights'] for r in g]))
        settings.append({'method': method, 'setting': setting, 'runs': len(g),
                         'mean_accuracy': float(np.mean([r['test_accuracy'] for r in g])),
                         'min_accuracy': float(np.min([r['test_accuracy'] for r in g])),
                         'mean_nonzero_weights': nnz, 'compression': 1 - nnz / base_nnz,
                         'mean_dense_state_bytes': float(np.mean([r['serialized_state_bytes'] for r in g])),
                         'mean_estimated_sparse_bytes': float(np.mean([r['estimated_sparse_bytes'] for r in g])),
                         'median_batch1_p50_ms': float(np.median([r['latency_batch1']['p50_ms'] for r in g]))})
    return {'baseline_accuracy': base_acc, 'baseline_nonzero_weights': base_nnz, 'settings': settings}


def gate_pruning(summary, tolerance=.01):
    """Most compressed setting per method with mean accuracy >= baseline - tolerance, else None.

    The tolerance is declared before the run and is not tuned on results.
    """
    if tolerance < 0:
        raise ValueError('tolerance must be >= 0')
    floor = summary['baseline_accuracy'] - tolerance
    selected = {}
    for method in dict.fromkeys(s['method'] for s in summary['settings'] if s['method'] != 'dense'):
        ok = [s for s in summary['settings'] if s['method'] == method and s['mean_accuracy'] >= floor - 1e-12]
        selected[method] = max(ok, key=lambda s: s['compression']) if ok else None
    return {'tolerance': tolerance, 'baseline_accuracy': summary['baseline_accuracy'], 'selected': selected,
            'rule': 'max compression with mean test accuracy >= baseline - tolerance'}


# ---------------------------------------------------------------- orchestration
LIMITATIONS = [
    'Small educational dataset (8x8 digits); not a production or modern vision benchmark. No VLM or other multimodal model is involved.',
    'Self-supervised pre-training here is a denoising autoencoder on the same 8x8 inputs; it is not contrastive or large-scale pre-training.',
    'Label-efficiency compares supervised label budgets per class. It is not few-shot prompting or in-context learning.',
    'Runs within one seed share a pre-trained encoder and all runs share one fixed test split, so paired intervals understate real uncertainty.',
    'Classifier arms use fixed-length training without validation labels so the label budget is exact; no tuning per arm.',
    'Unstructured sparsity uses dense kernels: file size and latency are unchanged. The sparse size is an analytic CSR estimate, not a measurement.',
    'Structured pruning changes real tensor shapes; latency is local single-thread CPU only, with no power, phone or accelerator data.',
    'The accuracy tolerance gate uses test accuracy averaged over seeds on a single split; it is a screening rule, not a deployment decision.',
    'Whether SSL helps or pruning stays within tolerance is determined by the run; a negative result is a valid outcome.']


def _pct(v):
    return f'{v:.2%}'


def _cmp(c):
    return 'n/a' if c is None else f"{c['mean_difference']:+.2%} [{c['ci95'][0]:+.2%}, {c['ci95'][1]:+.2%}]"


def render_report(result):
    le, pr, gate = result['label_efficiency'], result['pruning'], result['pruning']['gate']
    lines = ['# Representation Lab: measured results', '',
             'Denoising-autoencoder pre-training, label-efficiency and pruning on scikit-learn digits.',
             'All numbers are generated by this run.', '', '## Denoising autoencoder (unlabeled test inputs, no selection)', '',
             '| Seed | Epochs | Denoised MSE | Corrupted-input MSE |', '|---:|---:|---:|---:|']
    lines += [f"| {r['seed']} | {r['epochs']} | {r['denoised_mse']:.4f} | {r['noisy_input_mse']:.4f} |" for r in le['reconstruction']]
    lines += ['', '## Label efficiency (mean test accuracy)', '',
              '| Labels/class | Labeled | Scratch | SSL fine-tune | SSL linear probe | Fine-tune - scratch | Probe - scratch | Paired runs |',
              '|---:|---:|---:|---:|---:|---|---|---:|']
    for e in le['summary']:
        m, d = e['mean_accuracy'], e['difference_vs_scratch']
        lines.append(f"| {e['labels_per_class']} | {e['labeled_examples']} | {_pct(m['scratch'])} | {_pct(m['ssl_finetune'])} | "
                     f"{_pct(m['ssl_linear_probe'])} | {_cmp(d['ssl_finetune'])} | {_cmp(d['ssl_linear_probe'])} | {e['paired_runs']} |")
    lines += ['', '## Pruning of the distilled student', '',
              f"Dense student: mean accuracy {_pct(pr['summary']['baseline_accuracy'])}, "
              f"{pr['summary']['baseline_nonzero_weights']:.0f} non-zero weights.", '',
              '| Method | Setting | Mean acc | Min acc | Non-zero weights | Compression | Dense state KiB | Est. CSR KiB | Median batch-1 p50 (ms) |',
              '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for s in pr['summary']['settings']:
        lines.append(f"| {s['method']} | {s['setting']} | {_pct(s['mean_accuracy'])} | {_pct(s['min_accuracy'])} | "
                     f"{s['mean_nonzero_weights']:.0f} | {_pct(s['compression'])} | {s['mean_dense_state_bytes']/1024:.1f} | "
                     f"{s['mean_estimated_sparse_bytes']/1024:.1f} | {s['median_batch1_p50_ms']:.4f} |")
    lines += ['', f"## Tolerance gate (accuracy within {gate['tolerance']:.1%} of dense)", '']
    for method, s in gate['selected'].items():
        lines.append(f"- {method}: " + ('no setting met the gate' if s is None else
                     f"setting {s['setting']} ({_pct(s['compression'])} fewer weights, mean accuracy {_pct(s['mean_accuracy'])})"))
    lines += ['', '## Limits'] + ['- ' + s for s in result['limitations']]
    return '\n'.join(lines) + '\n'


def run(out, seeds=None, epochs=None, quick=False):
    cfg = dict(QUICK if quick else FULL)
    if seeds is not None:
        cfg['seeds'] = tuple(seeds)
    if epochs is not None:
        cfg['epochs'] = epochs
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    previous = torch.get_num_threads(); torch.set_num_threads(1)
    try:
        x, y, train, val, test = load_split()
        rows, recon = label_efficiency(x, y, train, val, test, cfg['sizes'], cfg['seeds'], cfg['trials'],
                                       epochs=cfg['clf_epochs'], dae_epochs=cfg['dae_epochs'])
        prows = pruning_experiment(x, y, train, val, test, cfg['seeds'], cfg['epochs'], cfg['finetune_epochs'],
                                   cfg['sparsities'], cfg['keeps'])
    finally:
        torch.set_num_threads(previous)
    psummary = summarize_pruning(prows)
    result = {'experiment': 'representation-lab-v1', 'provenance': provenance(), 'torch': torch.__version__,
              'dataset': 'scikit-learn load_digits / UCI handwritten digits, 1797 8x8 images',
              'dataset_hash': sha256_json({'x': x.tolist(), 'y': y.tolist()}),
              'split_sizes': {'train': len(train), 'validation': len(val), 'test': len(test)},
              'config': cfg, 'quick': quick, 'cpu_threads': 1,
              'label_efficiency': {'rows': rows, 'reconstruction': recon, 'summary': summarize_label_efficiency(rows)},
              'pruning': {'rows': prows, 'summary': psummary, 'gate': gate_pruning(psummary)},
              'limitations': LIMITATIONS}
    write_json(out / 'summary.json', result)
    (out / 'REPORT.md').write_text(render_report(result))
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--out', default='results/representation_lab')
    p.add_argument('--quick', action='store_true', help='tiny finite configuration for smoke runs')
    p.add_argument('--epochs', type=int, default=None, help='teacher/student epochs')
    p.add_argument('--seeds', type=int, nargs='+', default=None)
    a = p.parse_args()
    res = run(a.out, seeds=a.seeds, epochs=a.epochs, quick=a.quick)
    print('representation lab done:', [(e['labels_per_class'], round(e['mean_accuracy']['scratch'], 3),
                                        round(e['mean_accuracy']['ssl_finetune'], 3)) for e in res['label_efficiency']['summary']],
          flush=True)
