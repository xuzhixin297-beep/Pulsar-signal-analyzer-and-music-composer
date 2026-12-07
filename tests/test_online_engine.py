"""Synthetic browser-engine workflows; no Tk, Windows audio or external codecs."""
import base64
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location('online_engine', ROOT/'docs/online/engine.py')
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)


def upload(name, data):
    return {'name': name, 'data_base64': base64.b64encode(data).decode()}


def wav_bytes(stereo=False):
    t = np.arange(8000) / 8000
    audio = (np.sin(2*np.pi*220*t)*10000).astype(np.int16)
    if stereo:
        audio = np.column_stack((audio, audio//2))
    stream = io.BytesIO()
    wavfile.write(stream, 8000, audio)
    return stream.getvalue()


PROFILE = b'# P_topo (ms) = 100\n0 1\n1 3\n2 2\n3 1\n'


class OnlineEngineTests(unittest.TestCase):
    def request(self, operation, files=None, **params):
        return json.loads(engine.process(json.dumps({'operation': operation, 'files': files or [upload('pulse.bestprof', PROFILE)], 'params': params})))

    def test_sonification_modes_match_historical_interpolation(self):
        for mode in ('legacy', 'second_round'):
            result = self.request('sonify', mode=mode, duration=.1, sample_rate=8000)
            self.assertTrue(result['ok'], result)
            rate, audio = wavfile.read(io.BytesIO(base64.b64decode(result['files'][0]['data_base64'])))
            self.assertEqual((rate, len(audio)), (8000, 800))
            shape = np.array([-1, 1, 0, -1.])
            x = np.arange(4)/4
            if mode == 'second_round':
                x, shape = np.append(x, 1), np.append(shape, shape[0])
            expected = engine.interp1d(x, shape, fill_value='extrapolate')((np.arange(800)/8000/.1)%1)
            np.testing.assert_allclose(audio.astype(float), (expected*32767).astype(np.int16).astype(float), atol=1)

    def test_editor_dsp_matches_original_methods(self):
        # Compile only processing definitions: importing originals would load Tk/winsound.
        import ast
        import tempfile
        from scipy.interpolate import interp1d
        for filename, class_name in [('AudioEditor.py', 'PulsarModularApp'), ('AudioEditor Pro.py', 'PulsarUnifiedApp'), ('AudioEditor Promax.py', 'PulsarUnifiedApp')]:
            tree = ast.parse((ROOT/filename).read_text(encoding='utf-8'))
            parser = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'parse_bestprof')
            original_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
            methods = [n for n in original_class.body if isinstance(n, ast.FunctionDef) and n.name in ('compute_processed_audio', 'get_modulator_array')]
            namespace = {'np': np, 're': __import__('re'), 'os': __import__('os'), 'wavfile': wavfile, 'interp1d': interp1d}
            module = ast.Module(body=[parser, ast.ClassDef(name=class_name, bases=[], keywords=[], body=methods, decorator_list=[])], type_ignores=[])
            exec(compile(ast.fix_missing_locations(module), filename, 'exec'), namespace)
            with tempfile.TemporaryDirectory() as folder:
                carrier = Path(folder)/'carrier.wav'
                profile = Path(folder)/'pulse.bestprof'
                carrier.write_bytes(wav_bytes(True))
                profile.write_bytes(PROFILE)
                app = namespace[class_name]()
                app.audio_path = str(carrier)
                mapping = {k: str(profile) for k in ('AM', 'FM', 'PM')}
                app.pulsar_paths = mapping
                app.assigned_pulsars = mapping
                class Slider:
                    def get(self):
                        return 1.0
                app.sliders = {k: Slider() for k in mapping}
                rate, expected = app.compute_processed_audio()
                result = self.request('modulate', [upload('carrier.wav', carrier.read_bytes()), upload('pulse.bestprof', PROFILE)], assignments={k: 'pulse.bestprof' for k in mapping})
                self.assertTrue(result['ok'], result)
                _, actual = wavfile.read(io.BytesIO(base64.b64decode(result['files'][0]['data_base64'])))
                np.testing.assert_allclose(actual, (np.clip(expected, -1, 1)*32767).astype(np.int16), atol=1)

    def test_browser_decoded_conversion_passthrough_and_rate(self):
        data = wav_bytes(True)
        result = self.request('convert_audio', [upload('decoded.wav', data)])
        self.assertTrue(result['ok'], result)
        self.assertEqual(base64.b64decode(result['files'][0]['data_base64']), data)
        result = self.request('convert_audio', [upload('decoded.wav', data)], sample_rate=16000)
        self.assertTrue(result['ok'], result)
        rate, audio = wavfile.read(io.BytesIO(base64.b64decode(result['files'][0]['data_base64'])))
        self.assertEqual((rate, audio.shape), (16000, (16000, 2)))

    def test_all_editor_modes(self):
        files = [upload('carrier.wav', wav_bytes(True)), upload('pulse.bestprof', PROFILE)]
        for mode in ('editor', 'pro', 'promax'):
            result = self.request('modulate', files, mode=mode, assignments={'AM': 'pulse.bestprof', 'FM': 'pulse.bestprof', 'PM': 'pulse.bestprof'}, optimize=True)
            self.assertTrue(result['ok'], result)
            self.assertEqual(result['summary']['frames'], 8000)
            self.assertEqual(len(result['summary']['depths']), 3)
            rate, output = wavfile.read(io.BytesIO(base64.b64decode(result['files'][0]['data_base64'])))
            self.assertEqual(output.shape, (8000, 2))

    def test_fourier_to_composer_roundtrip(self):
        result = self.request('fourier', [upload('source.wav', wav_bytes())], f0=220, count=2, width=30, n_fft=512)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['files']), 4)
        stems = [upload(f['name'], base64.b64decode(f['data_base64'])) for f in result['files']]
        result = self.request('compose', stems, sample_rate=8000, clips=[{'component': 0, 'duration': .5, 'pan': -.5, 'loop': True, 'reverse': True, 'semitones': 3, 'fade_in': .01, 'fade_out': .01}])
        self.assertTrue(result['ok'], result)
        self.assertEqual({f['name'] for f in result['files']}, {'composition.wav', 'project.json'})
        self.assertEqual(result['summary']['frames'], 4000)

    def test_composer_uploaded_project_and_nested_manifest(self):
        files = [upload('nested/stem.wav', wav_bytes()), upload('nested/manifest.json', json.dumps({'version': 1, 'sample_rate': 8000, 'frame_count': 8000, 'channels': 1, 'components': [{'label': 'Stem', 'path': 'stem.wav'}]}).encode()), upload('nested/session.json', json.dumps({'version': 1, 'manifest': 'manifest.json', 'sample_rate': 8000, 'clips': [{'component': 0, 'duration': .25}]}).encode())]
        result = self.request('compose', files, project='nested/session.json')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['summary']['frames'], 2000)
        project = next(f for f in result['files'] if f['name'] == 'project.json')
        self.assertEqual(json.loads(base64.b64decode(project['data_base64']))['manifest'], 'nested/manifest.json')

    def test_visualization_is_png(self):
        result = self.request('visualize')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['files'][0]['mime'], 'image/png')
        self.assertTrue(base64.b64decode(result['files'][0]['data_base64']).startswith(b'\x89PNG'))

    def test_rejects_invalid_input(self):
        for request in ('no json', '{}', '[]'):
            self.assertFalse(json.loads(engine.process(request))['ok'])
        for filename in ('../escape', '/absolute', 'C:/drive', 'x\\y', './x'):
            self.assertFalse(self.request('sonify', [upload(filename, PROFILE)])['ok'])
        self.assertFalse(self.request('sonify', duration=121)['ok'])
        self.assertFalse(self.request('sonify', [upload('p.bestprof', b'bad')])['ok'])
        self.assertFalse(self.request('convert_audio', [upload('bad.wav', b'bad')])['ok'])
        self.assertFalse(self.request('modulate', [upload('x.wav', wav_bytes())], assignments={'AM': '../missing'})['ok'])
        self.assertFalse(self.request('compose', [upload('manifest.json', b'{"components":[{"path":"../escape"}]}')], clips=[{}])['ok'])

    def test_temporary_directories_are_cleaned(self):
        import tempfile
        before = set(Path(tempfile.gettempdir()).glob('pulsar-online-*'))
        self.request('sonify')
        self.request('unknown')
        self.assertEqual(before, set(Path(tempfile.gettempdir()).glob('pulsar-online-*')))


if __name__ == '__main__':
    unittest.main()
