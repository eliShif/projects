import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
import torch
from torch import nn
from portfolio import representation_lab as rl

ROOT = Path(__file__).resolve().parents[1]


def tiny_net():
    net = nn.Sequential(nn.Linear(2, 3), nn.ReLU(), nn.Linear(3, 1))
    with torch.no_grad():
        net[0].weight.copy_(torch.tensor([[.1, -.9], [.5, .2], [-.3, .05]]))
        net[0].bias.zero_()
        net[2].weight.copy_(torch.tensor([[.7, -.01, .4]]))
        net[2].bias.zero_()
    return net


def prow(seed, method, setting, acc, nnz):
    return {'seed': seed, 'method': method, 'setting': setting, 'test_accuracy': acc, 'nonzero_weights': nnz,
            'serialized_state_bytes': 1000, 'estimated_sparse_bytes': 800, 'latency_batch1': {'p50_ms': .01}}


class DataTests(unittest.TestCase):
    def test_split_matches_saved_edge_vision_split(self):
        saved = ROOT / 'results' / 'edge_vision' / 'splits.json'
        if not saved.exists():
            self.skipTest('saved edge-vision split not available')
        _, _, train, val, test = rl.load_split()
        data = json.loads(saved.read_text())
        self.assertEqual(train.tolist(), data['train'])
        self.assertEqual(val.tolist(), data['validation'])
        self.assertEqual(test.tolist(), data['test'])

    def test_stratified_subsample_is_balanced_and_validates(self):
        y = np.repeat(np.arange(4), 10)
        sub = rl.stratified_subsample(y, 3, seed=1)
        self.assertEqual(np.bincount(y[sub]).tolist(), [3, 3, 3, 3])
        np.testing.assert_array_equal(sub, rl.stratified_subsample(y, 3, seed=1))
        with self.assertRaises(ValueError):
            rl.stratified_subsample(y, 11, seed=1)
        with self.assertRaises(ValueError):
            rl.stratified_subsample(y, 0, seed=1)


class SelfSupervisedTests(unittest.TestCase):
    def test_corrupt_is_deterministic_bounded_and_validates(self):
        x = torch.rand(8, 64)
        a = rl.corrupt(x, .3, .1, torch.Generator().manual_seed(3))
        b = rl.corrupt(x, .3, .1, torch.Generator().manual_seed(3))
        torch.testing.assert_close(a, b)
        self.assertTrue(bool((a >= 0).all() and (a <= 1).all()))
        g = torch.Generator().manual_seed(0)
        for bad in ({'mask_prob': 1.0, 'sigma': .1}, {'mask_prob': -.1, 'sigma': .1}, {'mask_prob': .3, 'sigma': -1}):
            with self.assertRaises(ValueError):
                rl.corrupt(x, generator=g, **bad)
        with self.assertRaises(ValueError):
            rl.corrupt(torch.rand(64), .3, .1, g)

    def test_dae_learns_to_denoise_better_than_returning_corrupted_input(self):
        x, y, train, val, test = rl.load_split()
        dae, hist = rl.pretrain_dae(x[train], x[val], epochs=40, seed=7)
        self.assertLess(min(h['validation_mse'] for h in hist), hist[0]['validation_mse'])
        report = rl.reconstruction_report(dae, x[test], seed=1)
        self.assertLess(report['denoised_mse'], report['noisy_input_mse'])

    def test_pretrain_rejects_empty_input_and_bad_epochs(self):
        x = torch.rand(10, 64)
        with self.assertRaises(ValueError):
            rl.pretrain_dae(x[:0], x)
        with self.assertRaises(ValueError):
            rl.pretrain_dae(x, x, epochs=0)

    def test_encoder_transfer_and_frozen_probe_keeps_encoder_fixed(self):
        torch.manual_seed(0)
        dae = rl.DenoisingAutoencoder(hidden=8)
        net = rl.classifier_from_encoder(dae, freeze_encoder=True)
        torch.testing.assert_close(net[0].weight, dae.encoder.weight)
        self.assertFalse(net[0].weight.requires_grad)
        before_enc, before_head = net[0].weight.clone(), net[2].weight.clone()
        x, y = torch.rand(40, 64), torch.arange(40) % 10
        rl.train_fixed(net, x, y, epochs=3, seed=1)
        torch.testing.assert_close(net[0].weight, before_enc)
        self.assertFalse(torch.equal(net[2].weight, before_head))
        # The pre-trained module itself must not be modified by classifier training.
        torch.testing.assert_close(dae.encoder.weight, before_enc)

    def test_train_fixed_failure_cases(self):
        dae = rl.DenoisingAutoencoder(hidden=4)
        net = rl.classifier_from_encoder(dae)
        for p in net.parameters():
            p.requires_grad_(False)
        with self.assertRaises(ValueError):
            rl.train_fixed(net, torch.rand(4, 64), torch.zeros(4, dtype=torch.long))
        net = rl.classifier_from_encoder(dae)
        with self.assertRaises(ValueError):
            rl.train_fixed(net, torch.rand(4, 64), torch.zeros(3, dtype=torch.long))
        with self.assertRaises(ValueError):
            rl.train_fixed(net, torch.rand(4, 64), torch.zeros(4, dtype=torch.long), epochs=0)

    def test_label_efficiency_small_run_and_budget_error(self):
        x, y, train, val, test = rl.load_split()
        rows, recon = rl.label_efficiency(x, y, train, val, test, sizes=(2,), seeds=(7,), trials=2, epochs=5, dae_epochs=5)
        self.assertEqual(len(rows), 2 * len(rl.ARMS))
        self.assertEqual({r['arm'] for r in rows}, set(rl.ARMS))
        self.assertTrue(all(0 <= r['test_accuracy'] <= 1 and r['labeled_examples'] == 20 for r in rows))
        self.assertEqual(len(recon), 1)
        summary = rl.summarize_label_efficiency(rows)
        self.assertEqual(summary[0]['paired_runs'], 2)
        self.assertIsNotNone(summary[0]['difference_vs_scratch']['ssl_finetune'])
        with self.assertRaises(ValueError):
            rl.label_efficiency(x, y, train, val, test, sizes=(10000,), seeds=(7,), trials=1, epochs=1, dae_epochs=1)

    def test_summary_differences_are_paired_and_single_run_has_no_interval(self):
        def rows(units):
            out = []
            for s, t in units:
                for arm, acc in (('scratch', .5), ('ssl_finetune', .6), ('ssl_linear_probe', .4)):
                    out.append({'seed': s, 'trial': t, 'labels_per_class': 1, 'labeled_examples': 10,
                                'arm': arm, 'test_accuracy': acc})
            return out
        two = rl.summarize_label_efficiency(rows([(1, 0), (1, 1)]))[0]
        self.assertAlmostEqual(two['difference_vs_scratch']['ssl_finetune']['mean_difference'], .1)
        self.assertAlmostEqual(two['difference_vs_scratch']['ssl_linear_probe']['mean_difference'], -.1)
        one = rl.summarize_label_efficiency(rows([(1, 0)]))[0]
        self.assertIsNone(one['difference_vs_scratch']['ssl_finetune'])


class PruningTests(unittest.TestCase):
    def test_global_masks_remove_smallest_magnitudes(self):
        masks = rl.magnitude_masks(tiny_net(), 4 / 9)
        # Smallest four |w| are .01, .05, .1, .2 -> pruned; .3, .4, .5, .7, .9 kept.
        # first layer: .1 pruned, -.9 kept, .5 kept, .2 pruned, -.3 kept, .05 pruned
        self.assertEqual(masks[0].tolist(), [[0., 1.], [1., 0.], [1., 0.]])
        # second layer: .7 kept, -.01 pruned, .4 kept
        self.assertEqual(masks[1].tolist(), [[1., 0., 1.]])
        self.assertEqual(int(sum((1 - m).sum() for m in masks)), 4)

    def test_layer_scope_prunes_each_layer_separately(self):
        masks = rl.magnitude_masks(tiny_net(), .5, scope='layer')
        self.assertEqual(int((1 - masks[0]).sum()), 3)
        self.assertEqual(int((1 - masks[1]).sum()), 2)

    def test_invalid_pruning_arguments(self):
        for bad in (-.1, 1.0, 1.5):
            with self.assertRaises(ValueError):
                rl.magnitude_masks(tiny_net(), bad)
        with self.assertRaises(ValueError):
            rl.magnitude_masks(tiny_net(), .5, scope='row')
        with self.assertRaises(ValueError):
            rl.magnitude_masks(nn.Sequential(nn.ReLU()), .5)
        net = tiny_net()
        with self.assertRaises(ValueError):
            rl.apply_masks(net, [torch.ones(3, 2)])
        with self.assertRaises(ValueError):
            rl.apply_masks(net, [torch.ones(3, 2), torch.ones(2, 2)])

    def test_zero_sparsity_is_identity(self):
        net = tiny_net()
        x = torch.rand(5, 2)
        expected = net(x).detach()
        rl.apply_masks(net, rl.magnitude_masks(net, 0.))
        torch.testing.assert_close(net(x), expected)

    def test_masked_finetune_keeps_pruned_weights_zero_and_never_worsens_validation(self):
        x, y, train, val, _ = rl.load_split()
        torch.manual_seed(1)
        net = rl.mlp(24)
        rl.fit(net, x[train], y[train], x[val], y[val], epochs=5, seed=1)
        masks = rl.magnitude_masks(net, .8)
        rl.apply_masks(net, masks)
        with torch.no_grad():
            before = float(nn.functional.cross_entropy(net(x[val]), y[val]))
        after = rl.finetune_masked(net, masks, x[train], y[train], x[val], y[val], epochs=4, seed=1)
        self.assertLessEqual(after, before + 1e-9)
        for layer, mask in zip(rl.weight_layers(net), masks):
            self.assertTrue(bool((layer.weight[mask == 0] == 0).all()))
        zeros = sum(int((l.weight == 0).sum()) for l in rl.weight_layers(net))
        total = sum(l.weight.numel() for l in rl.weight_layers(net))
        self.assertGreaterEqual(zeros / total, .8 - 1e-3)

    def test_finetune_rejects_zero_epochs(self):
        net = tiny_net()
        with self.assertRaises(ValueError):
            rl.finetune_masked(net, rl.magnitude_masks(net, .5), torch.rand(4, 2), torch.zeros(4, dtype=torch.long),
                               torch.rand(4, 2), torch.zeros(4, dtype=torch.long), epochs=0)

    def test_structured_pruning_preserves_function_when_dropping_dead_units(self):
        torch.manual_seed(2)
        net = nn.Sequential(nn.Linear(5, 6), nn.ReLU(), nn.Linear(6, 3))
        with torch.no_grad():
            net[2].weight[:, [1, 4]] = 0.
        small = rl.prune_hidden_units(net, 4)
        self.assertEqual(small[0].out_features, 4)
        self.assertEqual(small[2].in_features, 4)
        x = torch.randn(7, 5)
        torch.testing.assert_close(small(x), net(x))

    def test_structured_pruning_keeps_all_units_unchanged_and_validates(self):
        torch.manual_seed(3)
        net = nn.Sequential(nn.Linear(5, 6), nn.ReLU(), nn.Linear(6, 3))
        x = torch.randn(4, 5)
        torch.testing.assert_close(rl.prune_hidden_units(net, 6)(x), net(x))
        for bad in (0, 7):
            with self.assertRaises(ValueError):
                rl.prune_hidden_units(net, bad)
        with self.assertRaises(ValueError):
            rl.prune_hidden_units(nn.Sequential(nn.Linear(2, 2)), 1)

    def test_sparse_bytes_estimate_formula(self):
        net = nn.Sequential(nn.Linear(2, 2), nn.ReLU(), nn.Linear(2, 1))
        with torch.no_grad():
            net[0].weight.copy_(torch.tensor([[1., 0.], [0., 0.]]))
            net[2].weight.copy_(torch.tensor([[0., 2.]]))
        # layer 1: 1*4 + 1*4 + (2+1)*4 + 2*4 = 28; layer 2: 1*4 + 1*4 + (1+1)*4 + 1*4 = 20
        self.assertEqual(rl.sparse_bytes_estimate(net), 48)

    def test_gate_selects_most_compressed_setting_within_tolerance(self):
        rows = []
        for seed in (1, 2):
            rows += [prow(seed, 'dense', 0., .95, 100),
                     prow(seed, 'unstructured_finetuned', .5, .945, 50),
                     prow(seed, 'unstructured_finetuned', .9, .90, 10),
                     prow(seed, 'structured_pruned', 4, .5, 20)]
        summary = rl.summarize_pruning(rows)
        gate = rl.gate_pruning(summary, tolerance=.01)
        self.assertEqual(gate['selected']['unstructured_finetuned']['setting'], .5)
        self.assertAlmostEqual(gate['selected']['unstructured_finetuned']['compression'], .5)
        self.assertIsNone(gate['selected']['structured_pruned'])
        loose = rl.gate_pruning(summary, tolerance=.06)
        self.assertEqual(loose['selected']['unstructured_finetuned']['setting'], .9)

    def test_summary_and_gate_failure_cases(self):
        with self.assertRaises(ValueError):
            rl.summarize_pruning([prow(1, 'structured_pruned', 4, .5, 20)])
        with self.assertRaises(ValueError):
            rl.summarize_pruning([prow(1, 'dense', 0., .9, 0)])
        summary = rl.summarize_pruning([prow(1, 'dense', 0., .9, 10)])
        with self.assertRaises(ValueError):
            rl.gate_pruning(summary, tolerance=-.1)

    def test_pruning_experiment_small_run(self):
        x, y, train, val, test = rl.load_split()
        rows = rl.pruning_experiment(x, y, train, val, test, seeds=(7,), epochs=3, finetune_epochs=2,
                                     sparsities=(.5,), keeps=(8,))
        methods = {r['method'] for r in rows}
        self.assertEqual(methods, {'dense', 'unstructured_pruned', 'unstructured_finetuned',
                                   'structured_pruned', 'structured_finetuned'})
        dense = next(r for r in rows if r['method'] == 'dense')
        for r in rows:
            self.assertTrue(0 <= r['test_accuracy'] <= 1)
            if r['method'].startswith('unstructured'):
                self.assertGreaterEqual(r['weight_sparsity'], .5 - 1e-3)
                self.assertEqual(r['weight_elements'], dense['weight_elements'])
            if r['method'].startswith('structured'):
                self.assertLess(r['weight_elements'], dense['weight_elements'])
        with self.assertRaises(ValueError):
            rl.pruning_experiment(x, y, train, val, test, seeds=(7,), epochs=1, finetune_epochs=1,
                                  sparsities=(.5,), keeps=(25,))


class RunTests(unittest.TestCase):
    def test_quick_run_writes_summary_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            result = rl.run(d, quick=True)
            summary = json.loads((Path(d) / 'summary.json').read_text())
            report = (Path(d) / 'REPORT.md').read_text()
        self.assertEqual(summary['experiment'], 'representation-lab-v1')
        self.assertEqual(summary['split_sizes'], {'train': 1149, 'validation': 288, 'test': 360})
        self.assertTrue(summary['label_efficiency']['rows'])
        self.assertTrue(summary['pruning']['rows'])
        self.assertIn('## Limits', report)
        self.assertIn('Label efficiency', report)
        self.assertEqual(len(result['limitations']), len(summary['limitations']))


if __name__ == '__main__':
    unittest.main()
