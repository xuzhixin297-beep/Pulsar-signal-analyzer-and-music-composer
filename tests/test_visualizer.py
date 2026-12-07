import importlib.util
from pathlib import Path
import tempfile
import unittest
import numpy as np

spec = importlib.util.spec_from_file_location('visualizer', Path(__file__).resolve().parents[1] / 'visualize_pulsar.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


class VisualizerTests(unittest.TestCase):
    def test_signed_intensity_and_period(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'sample.bestprof'
            p.write_text('# P_topo (ms) = 2.5e+0\n0 -3\n1 0\n2 9\n', encoding='utf-8')
            profile, period = v.read_profile(p)
            np.testing.assert_array_equal(profile, [-3, 0, 9])
            self.assertAlmostEqual(period, .0025)
            output = v.plot_profile(p, Path(tmp) / 'figure.png')
            self.assertGreater(output.stat().st_size, 1000)

    def test_real_profiles_parse(self):
        root = Path(__file__).resolve().parents[1] / 'docs' / 'resources'
        profiles = [p for p in root.rglob('*') if p.is_file() and (p.name.endswith('.bestprof') or p.name.endswith('.bestprof.txt'))]
        self.assertTrue(profiles)
        for p in profiles:
            with self.subTest(profile=p.name):
                values, period = v.read_profile(p)
                self.assertGreater(len(values), 1)
                self.assertTrue(np.all(np.isfinite(values)))

    def test_invalid_profile_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'empty.bestprof'
            p.write_text('# no profile\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                v.read_profile(p)


if __name__ == '__main__':
    unittest.main()
