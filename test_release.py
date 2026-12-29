"""Run Builder's self-test without touching personal maps or props."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ReleaseTest(unittest.TestCase):
    def test_standalone_builder(self):
        source = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as folder:
            for path in [source / 'blank.wul', *source.glob('*.py')]:
                shutil.copy2(path, folder)
            subprocess.run([sys.executable, 'wormsmap_builder.py', '--selftest'],
                           cwd=folder, check=True)
            report = (Path(folder) / 'selftest_result.txt').read_text(encoding='utf-8')
            self.assertNotIn('FAIL', report, report)
            self.assertIn('PASS  bake', report, report)
