import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from audio_lab import convert, read_wav, Clip, Project, load_manifest, render, export_mix, save_project, load_project


class AudioLabTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.rate = 8000
        t = np.arange(self.rate) / self.rate
        self.audio = (.4*np.sin(2*np.pi*250*t) + .2*np.sin(2*np.pi*500*t)).astype(np.float32)
        self.input = self.root / 'input.wav'
        wavfile.write(self.input,self.rate,self.audio)

    def tearDown(self):
        self.temp.cleanup()

    def manifest(self):
        return convert(self.input,self.root/'stems',250,2,40,1024)

    def test_harmonic_separation_and_residual(self):
        manifest = self.manifest()
        data = load_manifest(manifest)
        stems = [read_wav(c['resolved_path'])[1] for c in data['components']]
        np.testing.assert_allclose(sum(stems)[:,0],self.audio,atol=2e-7)
        t = np.arange(self.rate)/self.rate
        def amplitude(x,f):
            return abs(np.dot(x[512:-512],np.exp(-2j*np.pi*f*t[512:-512])))*2/(self.rate-1024)
        self.assertGreater(amplitude(stems[0][:,0],250),.36)
        self.assertLess(amplitude(stems[0][:,0],500),.005)
        self.assertGreater(amplitude(stems[1][:,0],500),.18)
        self.assertEqual(data['frame_count'],8000)
        self.assertFalse(Path(data['components'][0]['path']).is_absolute())

    def test_stereo_uint8_and_integer_scaling(self):
        x = np.array([[0,255],[128,64],[255,0],[64,128]],dtype=np.uint8)
        wavfile.write(self.input,self.rate,x)
        _, y = read_wav(self.input)
        np.testing.assert_allclose(y,(x.astype(float)-128)/128)
        path = convert(self.input,self.root/'short',400,1,1800,32)
        parts = [read_wav(c['resolved_path'])[1] for c in load_manifest(path)['components']]
        np.testing.assert_allclose(sum(parts),y,atol=2e-7)
        for dtype in (np.int16,np.int32):
            x = np.array([np.iinfo(dtype).min,0,np.iinfo(dtype).max],dtype=dtype)
            wavfile.write(self.input,self.rate,x)
            self.assertEqual(read_wav(self.input)[1][0,0],-1)

    def test_pitch_time_loop_mix_and_portability(self):
        manifest = self.manifest()
        project = Project(str(manifest),8000,[Clip(0,start=.1,duration=1.5,semitones=12,loop=True,pan=-1)])
        audio = render(project)
        self.assertEqual(audio.shape,(12800,2))
        self.assertEqual(np.max(np.abs(audio[:800])),0)
        self.assertEqual(np.max(np.abs(audio[:,1])),0)
        spectrum = np.abs(np.fft.rfft(audio[1600:4000,0]))
        self.assertAlmostEqual(np.argmax(spectrum)*8000/2400,500,delta=4)
        project.clips.append(Clip(0,start=.1,duration=1.5,semitones=12,loop=True,pan=-1,gain=8))
        out = self.root/'mix.wav'
        result = export_mix(project,out)
        self.assertLess(result['scale'],1)
        self.assertLessEqual(np.max(np.abs(wavfile.read(out)[1].astype(float))),32767)
        path = self.root/'project.json'
        save_project(project,path)
        self.assertFalse(Path(json.loads(path.read_text())['manifest']).is_absolute())
        with self.assertRaises(ValueError):
            export_mix(project,self.root/'stems'/'harmonic_001.wav')
        np.testing.assert_array_equal(render(load_project(path)),render(project))

    def test_offset_reverse_fades_and_rate(self):
        manifest = self.manifest()
        project = Project(str(manifest),16000,[Clip(0,duration=.4,offset=.1,reverse=True,fade_in=.05,fade_out=.05)])
        audio = render(project)
        self.assertEqual(audio.shape,(6400,2))
        np.testing.assert_allclose(audio[[0,-1]],0,atol=1e-7)
        plain = render(Project(str(manifest),8000,[Clip(0,duration=2,semitones=12)]))
        np.testing.assert_allclose(plain[4100:],0)

    def test_invalid(self):
        for kwargs in ({'f0':0},{'f0':float('nan')},{'f0':3900,'count':2},{'f0':250,'width':0},{'f0':250,'count':0},{'f0':250,'n_fft':1}):
            with self.assertRaises(ValueError):
                convert(self.input,self.root/'bad',**kwargs)
        manifest = self.manifest()
        for clip in (Clip(duration=0),Clip(start=-1),Clip(pan=2),Clip(semitones=49),Clip(offset=2),Clip(gain=float('inf')),Clip(fade_in=2)):
            with self.assertRaises(ValueError):
                render(Project(str(manifest),8000,[clip]))
        for x in (np.array([],dtype=np.float32),np.array([0,np.nan],dtype=np.float32)):
            wavfile.write(self.input,self.rate,x)
            with self.assertRaises(ValueError):
                read_wav(self.input)

    def test_collision_odd_window_and_manifest_tamper(self):
        manifest = self.manifest()
        with self.assertRaises(ValueError):
            self.manifest()
        with self.assertRaises(ValueError):
            convert(self.root/'stems'/'harmonic_001.wav',self.root/'stems',250,2,40,1024,True)
        odd = self.audio[:7999]
        wavfile.write(self.input,self.rate,odd)
        path = convert(self.input,self.root/'odd',250,2,40,1023)
        data = load_manifest(path)
        parts = [read_wav(c['resolved_path'])[1] for c in data['components']]
        np.testing.assert_allclose(sum(parts)[:,0],odd,atol=2e-7)
        broken = json.loads(Path(manifest).read_text())
        broken['components'] = [1]
        Path(manifest).write_text(json.dumps(broken))
        with self.assertRaises(ValueError):
            load_manifest(manifest)

    def test_real_source_metadata(self):
        source = Path(__file__).resolve().parents[1]/'docs'/'audio'/'pulsar-music-piece.wav'
        if not source.exists():
            self.skipTest('Repository audio not present')
        rate, x = read_wav(source)
        self.assertGreater(rate,0)
        self.assertGreater(len(x),rate)
        self.assertTrue(np.isfinite(x).all())


if __name__ == '__main__':
    unittest.main()
