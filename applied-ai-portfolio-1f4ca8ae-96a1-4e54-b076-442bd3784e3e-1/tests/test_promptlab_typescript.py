"""Runs the TypeScript prompt-lab suite (``ts/``) as part of the Python discovery command.

The suite covers the image-prompt contract and compiler, fidelity scoring, feedback cleaning, A/B analysis and
the lab CLI. It needs no Python parity run and no network. Prerequisite: ``npm --prefix ts install``.
Set ``PROMPTLAB_SKIP_TS=1`` (or ``LLMOPS_SKIP_TS=1``) to skip explicitly; the test is then reported as skipped,
not passed.
"""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
TS = ROOT / 'ts'
SKIP = os.environ.get('PROMPTLAB_SKIP_TS') == '1' or os.environ.get('LLMOPS_SKIP_TS') == '1'


class PromptLabComponentTests(unittest.TestCase):
    def test_sources_are_present(self):
        for relative in ('src/rng.ts', 'src/jsonl.ts', 'src/imageprompt.ts', 'src/fidelity.ts', 'src/feedback.ts',
                         'src/abtest.ts', 'src/labsynthetic.ts', 'src/labcli.ts', 'test/imageprompt.test.ts',
                         'test/fidelity.test.ts', 'test/feedback.test.ts', 'test/abtest.test.ts',
                         'test/labcli.test.ts'):
            self.assertTrue((TS / relative).is_file(), f'missing ts/{relative}')

    @unittest.skipIf(SKIP, 'prompt-lab TypeScript suite skipped by environment switch')
    def test_prompt_lab_suite_passes(self):
        npm = shutil.which('npm')
        self.assertIsNotNone(npm, 'npm is required to run the TypeScript suite (or set PROMPTLAB_SKIP_TS=1)')
        self.assertTrue((TS / 'node_modules' / 'typescript').is_dir(),
                        'TypeScript is not installed; run: npm --prefix ts install')
        done = subprocess.run([npm, '--prefix', str(TS), 'run', 'test:lab'], cwd=str(ROOT), capture_output=True,
                              text=True, timeout=1200)
        tail = (done.stdout[-5000:] + '\n' + done.stderr[-2000:]).strip()
        self.assertEqual(done.returncode, 0, f'npm run test:lab failed:\n{tail}')


if __name__ == '__main__':
    unittest.main()
