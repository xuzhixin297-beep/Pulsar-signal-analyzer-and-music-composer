"""Generate a tiny original synthetic example, split it and arrange a melody.

Run from repository root: python examples/audio_lab_demo.py [output-folder]
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from scipy.io import wavfile
from audio_lab import convert, Clip, Project, save_project, export_mix


def main():
    output = Path(sys.argv[1] if len(sys.argv)>1 else 'audio-lab-demo').resolve()
    output.mkdir(parents=True,exist_ok=True)
    source = output/'synthetic.wav'
    if source.exists():
        raise SystemExit('Choose a new output folder to preserve the previous example.')
    rate = 16000
    t = np.arange(rate*2)/rate
    audio = (.3*np.sin(2*np.pi*220*t)+.15*np.sin(2*np.pi*440*t)+.08*np.sin(2*np.pi*660*t)).astype(np.float32)
    wavfile.write(source,rate,audio)
    manifest = convert(source,output/'stems',220,3,30)
    clips = [Clip(0,start=i*.5,duration=.5,semitones=note,fade_in=.015,fade_out=.04)
             for i,note in enumerate([0,4,7,12,7,4,0])]
    clips.append(Clip(1,start=0,duration=3.5,gain=.3,semitones=-12,loop=True,pan=.3))
    project = Project(str(manifest),rate,clips)
    save_project(project,output/'melody.json')
    print(export_mix(project,output/'melody.wav'))
    print(output)


if __name__ == '__main__':
    main()
