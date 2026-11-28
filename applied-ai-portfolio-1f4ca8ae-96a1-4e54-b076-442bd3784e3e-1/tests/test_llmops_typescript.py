"""Runs the TypeScript LLM-ops monitor suite (``ts/``) as part of the Python discovery command.

The TypeScript tests include parity checks that replay the same trace files through the TypeScript monitor and
through ``python -m portfolio.llm_quality_ops --replay``. Prerequisite: ``npm --prefix ts install``.
Set ``LLMOPS_SKIP_TS=1`` to skip explicitly (the test is then reported as skipped, not passed).
"""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
TS = ROOT / 'ts'


class TypeScriptComponentTests(unittest.TestCase):
    def test_sources_and_manifest_are_present(self):
        for relative in ('package.json', 'tsconfig.json', 'src/stats.ts', 'src/traces.ts', 'src/monitor.ts',
                         'src/synthetic.ts', 'src/replay.ts', 'src/cli.ts', 'test/parity.test.ts'):
            self.assertTrue((TS / relative).is_file(), f'missing ts/{relative}')

    @unittest.skipIf(os.environ.get('LLMOPS_SKIP_TS') == '1', 'LLMOPS_SKIP_TS=1')
    def test_typescript_suite_passes(self):
        npm = shutil.which('npm')
        self.assertIsNotNone(npm, 'npm is required to run the TypeScript suite (or set LLMOPS_SKIP_TS=1)')
        self.assertTrue((TS / 'node_modules' / 'typescript').is_dir(),
                        'TypeScript is not installed; run: npm --prefix ts install')
        done = subprocess.run([npm, '--prefix', str(TS), 'test'], cwd=str(ROOT), capture_output=True,
                              text=True, timeout=1200)
        tail = (done.stdout[-5000:] + '\n' + done.stderr[-2000:]).strip()
        self.assertEqual(done.returncode, 0, f'npm test failed:\n{tail}')


if __name__ == '__main__':
    unittest.main()
