import os
import re
import tkinter as tk
from tkinter import filedialog
import numpy as np
from scipy.io import wavfile
from scipy.interpolate import interp1d


def generate_output_filename(file_path):
    """Generates an output WAV filename using the stem of the input file."""
    base_name = os.path.splitext(os.path.basename(file_path))[0]
    return f"{base_name}_4s.wav"


def parse_bestprof(file_path):
    """Parses PRESTO .bestprof files with support for scientific notation and variable units."""
    profile = []
    period_sec = None

    with open(file_path, 'r') as f:
        for line in f:
            # Match period fields using regex that supports scientific notation (e.g. 2.34e-03)
            if period_sec is None and any(key in line for key in ['P_topo', 'P_bary', 'Period', 'Best-fit']):
                match = re.search(r'=\s*([-+]?[\d.]+(?:[eE][-+]?\d+)?)', line)
                if match:
                    raw_val = float(match.group(1))
                    line_lower = line.lower()

                    # Unit conversion logic
                    if '(ms)' in line_lower or ' ms' in line_lower:
                        period_sec = raw_val / 1000.0
                    elif '(us)' in line_lower or ' us' in line_lower:
                        period_sec = raw_val / 1e6
                    else:
                        period_sec = raw_val

            # Skip comments
            if line.startswith('#'):
                continue

            # Parse profile data from column 2
            parts = line.strip().split()
            if len(parts) >= 2:
                try:
                    profile.append(float(parts[1]))
                except ValueError:
                    continue

    return np.array(profile), period_sec


def pulsar_to_wav(bestprof_path, output_wav="pulsar_4s.wav", duration=4.0, sample_rate=48000):
    """Generates 48kHz, 16-bit PCM WAV purely from raw profile data with seamless boundary wrapping."""
    profile, period_sec = parse_bestprof(bestprof_path)

    if len(profile) == 0:
        raise ValueError(f"No valid intensity profile found in '{bestprof_path}'")

    if period_sec is None or period_sec <= 0:
        print("Warning: Could not parse spin period from header. Defaulting to 0.1s.")
        period_sec = 0.1

    spin_freq = 1.0 / period_sec
    print(f"\n--- Diagnostic Info ---")
    print(f"File: {os.path.basename(bestprof_path)}")
    print(f"Parsed Period: {period_sec:.6f} s ({period_sec * 1000.0:.3f} ms)")
    print(f"Spin Frequency: {spin_freq:.2f} Hz")

    if spin_freq >= 20.0:
        print(f"Expected Audio: Continuous tone/buzz (Frequency is within human hearing pitch range).")
    else:
        print(f"Expected Audio: Rhythmic pulses/clicks (Frequency is below human pitch threshold).")

    # Normalize raw profile intensity to [-1.0, 1.0] range
    p_min, p_max = np.min(profile), np.max(profile)
    if p_max > p_min:
        norm_profile = (profile - p_min) / (p_max - p_min)
    else:
        norm_profile = np.ones_like(profile)
    audio_profile = (norm_profile * 2.0) - 1.0

    # Seamless boundary wrapping: append first profile point to end to prevent boundary clicks
    profile_x = np.linspace(0, 1, len(profile), endpoint=False)
    profile_x_ext = np.append(profile_x, 1.0)
    audio_profile_ext = np.append(audio_profile, audio_profile[0])

    # Build 4-second timeline
    total_samples = int(sample_rate * duration)
    t = np.linspace(0, duration, total_samples, endpoint=False)
    phase = (t / period_sec) % 1.0

    # Interpolate seamlessly over phase
    interp_func = interp1d(profile_x_ext, audio_profile_ext, kind='linear')
    audio_signal = interp_func(phase)

    # Export 16-bit PCM WAV
    audio_pcm = (audio_signal * 32767).astype(np.int16)
    wavfile.write(output_wav, sample_rate, audio_pcm)
    print(f"Successfully saved: {output_wav}\n")


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()

    selected_file = filedialog.askopenfilename(
        title="Select a Pulsar .bestprof file",
        filetypes=[("Bestprof Files", "*.bestprof *.txt *.fil"), ("All Files", "*.*")]
    )

    if selected_file:
        output_filename = generate_output_filename(selected_file)
        pulsar_to_wav(selected_file, output_wav=output_filename)
    else:
        print("No file was selected.")