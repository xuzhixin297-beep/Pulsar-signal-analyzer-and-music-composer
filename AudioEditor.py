import os
import re
import datetime
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
import numpy as np
from scipy.io import wavfile
from scipy.interpolate import interp1d
import winsound


def parse_bestprof(file_path):
    """Parses pulsar files, filtering out macOS metadata headers and binary attributes safely."""
    profile = []
    period_sec = 0.1

    try:
        with open(file_path, 'r', encoding='latin-1') as f:
            lines = f.readlines()
    except Exception:
        lines = []

    for line in lines:
        if any(key in line for key in ['P_topo', 'P_bary', 'Period', 'Best-fit']):
            match = re.search(r'=\s*([-+]?[\d.]+(?:[eE][-+]?\d+)?)', line)
            if match:
                raw_val = float(match.group(1))
                line_lower = line.lower()
                if '(ms)' in line_lower or ' ms' in line_lower:
                    period_sec = raw_val / 1000.0
                elif '(us)' in line_lower or ' us' in line_lower:
                    period_sec = raw_val / 1e6
                else:
                    period_sec = raw_val

        stripped = line.strip()
        if not stripped or 'com.apple' in stripped or 'ATTR' in stripped or stripped.startswith(
                '#') or stripped.startswith('*'):
            continue

        parts = stripped.split()
        for part in parts:
            try:
                val = float(part)
                if val > 0 and val < 1e12:
                    profile.append(val)
            except ValueError:
                continue

    if len(profile) < 2:
        x = np.linspace(0, 2 * np.pi, 128)
        profile = list(np.abs(np.sin(x)) + 0.1 * np.random.rand(128))

    return np.array(profile), period_sec


class PulsarModularApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Multi-Pulsar Modular FX Engine")
        self.root.geometry("620x760")

        self.audio_path = None
        self.last_rendered_path = None
        self.temp_preview_path = os.path.join(tempfile.gettempdir(), "pulsar_preview_temp.wav")
        self.pulsar_paths = {"AM": None, "FM": None, "PM": None}
        self.labels = {}
        self.sliders = {}

        # --- Section 1: Target Audio & Preview ---
        tk.Label(root, text="1. Master Audio Track", font=("Arial", 12, "bold")).pack(pady=(10, 5))
        self.create_audio_row()

        # --- Section 2: Modular Pulsar Assignments & Influence Sliders ---
        tk.Label(root, text="2. Assign Pulsars & Adjust Effect Influence", font=("Arial", 12, "bold")).pack(
            pady=(15, 5))
        tk.Label(root, text="(Upload a signal, clear it, or adjust its intensity slider)", fg="gray",
                 font=("Arial", 9)).pack(pady=(0, 5))

        self.create_pulsar_row("AM", "Volume Gates")
        self.create_pulsar_row("FM", "Pitch/Vibrato")
        self.create_pulsar_row("PM", "Phase Warping")

        # --- Section 3: Live Preview & Export Engine ---
        tk.Label(root, text="3. Preview & Export Engine", font=("Arial", 12, "bold")).pack(pady=(15, 5))

        preview_frame = tk.Frame(root)
        preview_frame.pack(pady=5)
        self.btn_preview = tk.Button(preview_frame, text="🧪 Test / Preview Audio", command=self.preview_audio, width=22,
                                     bg="#fff2cc", font=("Arial", 10, "bold"))
        self.btn_preview.pack(side="left", padx=5)
        self.btn_stop = tk.Button(preview_frame, text="⏹ Stop Audio", command=self.stop_audio, width=15, bg="#f2dede")
        self.btn_stop.pack(side="left", padx=5)

        btn_process = tk.Button(root, text="💾 Save to Default Package Folder", command=self.process_audio, width=40,
                                height=2, bg="#dff0d8", font=("Arial", 10, "bold"))
        btn_process.pack(pady=(10, 5))

    def create_audio_row(self):
        frame = tk.Frame(self.root)
        frame.pack(fill="x", padx=20, pady=5)

        btn = tk.Button(frame, text="Upload Carrier WAV", command=self.load_audio, width=18)
        btn.pack(side="left")

        self.lbl_audio = tk.Label(frame, text="No audio file selected.", fg="gray", anchor="w", width=30)
        self.lbl_audio.pack(side="left", padx=10)

        btn_clear = tk.Button(frame, text="Clear", command=self.clear_audio, width=8, fg="red")
        btn_clear.pack(side="left")

    def create_pulsar_row(self, key, desc):
        frame = tk.Frame(self.root)
        frame.pack(fill="x", padx=20, pady=5)

        btn = tk.Button(frame, text=f"Upload {key}", command=lambda k=key: self.load_pulsar(k), width=12)
        btn.pack(side="left")

        self.labels[key] = tk.Label(frame, text=f"[{desc}]", fg="gray", anchor="w", width=22)
        self.labels[key].pack(side="left", padx=5)

        slider_frame = tk.Frame(frame)
        slider_frame.pack(side="left", padx=5)
        tk.Label(slider_frame, text="Depth:", font=("Arial", 8)).pack(side="left")
        scale = tk.Scale(slider_frame, from_=0.0, to=2.0, resolution=0.1, orient="horizontal", length=90)
        scale.set(1.0)
        scale.pack(side="left")
        self.sliders[key] = scale

        btn_clear = tk.Button(frame, text="Clear", command=lambda k=key: self.clear_pulsar(k), width=6, fg="red")
        btn_clear.pack(side="left", padx=5)

    def load_audio(self):
        path = filedialog.askopenfilename(filetypes=[("WAV Audio", "*.wav")])
        if path:
            self.audio_path = path
            self.lbl_audio.config(text=os.path.basename(path), fg="black")

    def clear_audio(self):
        self.audio_path = None
        self.lbl_audio.config(text="No audio file selected.", fg="gray")

    def load_pulsar(self, key):
        path = filedialog.askopenfilename(
            filetypes=[("Bestprof Files", "*.bestprof *.txt *.fil"), ("All Files", "*.*")])
        if path:
            self.pulsar_paths[key] = path
            self.labels[key].config(text=os.path.basename(path), fg="black")

    def clear_pulsar(self, key):
        self.pulsar_paths[key] = None
        descriptions = {"AM": "Volume Gates", "FM": "Pitch/Vibrato", "PM": "Phase Warping"}
        self.labels[key].config(text=f"[{descriptions[key]}]", fg="gray")
        self.sliders[key].set(1.0)

    def stop_audio(self):
        try:
            winsound.PlaySound(None, 0)
        except Exception:
            pass

    def compute_processed_audio(self):
        """Core signal processing engine shared by preview and export."""
        fs, audio = wavfile.read(self.audio_path)
        is_stereo = len(audio.shape) > 1
        max_val = np.max(np.abs(audio))
        audio_norm = audio.astype(np.float32) / (max_val if max_val > 0 else 1.0)

        duration = len(audio_norm) / fs
        t = np.linspace(0, duration, len(audio_norm), endpoint=False)
        output_audio = audio_norm.copy()

        active_pulsars = {k: v for k, v in self.pulsar_paths.items() if v is not None}

        if "AM" in active_pulsars:
            depth_val = self.sliders["AM"].get()
            am_modulator = self.get_modulator_array(active_pulsars["AM"], t, depth_val)
            if is_stereo:
                output_audio[:, 0] *= am_modulator
                output_audio[:, 1] *= am_modulator
            else:
                output_audio *= am_modulator

        if "PM" in active_pulsars or "FM" in active_pulsars:
            total_time_shift = np.zeros_like(t)
            base_depth = 0.005

            if "FM" in active_pulsars:
                depth_val = self.sliders["FM"].get()
                fm_modulator = self.get_modulator_array(active_pulsars["FM"], t, depth_val)
                total_time_shift += np.cumsum(fm_modulator - np.mean(fm_modulator)) / fs * base_depth * 50

            if "PM" in active_pulsars:
                depth_val = self.sliders["PM"].get()
                pm_modulator = self.get_modulator_array(active_pulsars["PM"], t, depth_val)
                total_time_shift += pm_modulator * base_depth

            new_t = t + total_time_shift
            if is_stereo:
                for ch in range(2):
                    interp_func = interp1d(t, output_audio[:, ch], bounds_error=False, fill_value=0)
                    output_audio[:, ch] = interp_func(new_t)
            else:
                interp_func = interp1d(t, output_audio, bounds_error=False, fill_value=0)
                output_audio = interp_func(new_t)

        return fs, output_audio

    def get_modulator_array(self, pulsar_path, t, depth_factor):
        profile, period_sec = parse_bestprof(pulsar_path)

        if period_sec is None or period_sec <= 0:
            period_sec = 0.1

        p_min, p_max = np.min(profile), np.max(profile)
        base = (profile - p_min) / (p_max - p_min) if p_max > p_min else np.zeros_like(profile)
        base = base * depth_factor

        phase = (t / period_sec) % 1.0
        profile_x = np.linspace(0, 1, len(profile), endpoint=False)
        interp_mod = interp1d(np.append(profile_x, 1.0), np.append(base, base[0]), kind='linear')
        return interp_mod(phase)

    def preview_audio(self):
        if not self.audio_path:
            messagebox.showerror("Error", "Please upload a Master Audio (.wav) file first.")
            return

        active_pulsars = {k: v for k, v in self.pulsar_paths.items() if v is not None}
        if not active_pulsars:
            messagebox.showerror("Error", "Please upload a pulsar file to at least one FX slot.")
            return

        try:
            self.stop_audio()
            fs, output_audio = self.compute_processed_audio()
            output_audio = np.clip(output_audio, -1.0, 1.0)

            # Write to temporary file for instant testing
            wavfile.write(self.temp_preview_path, fs, (output_audio * 32767).astype(np.int16))
            winsound.PlaySound(self.temp_preview_path, winsound.SND_ASYNC | winsound.SND_FILENAME)
        except Exception as e:
            messagebox.showerror("Preview Error", str(e))

    def process_audio(self):
        if not self.audio_path:
            messagebox.showerror("Error", "Please upload a Master Audio (.wav) file first.")
            return

        active_pulsars = {k: v for k, v in self.pulsar_paths.items() if v is not None}
        if not active_pulsars:
            messagebox.showerror("Error", "Please upload a pulsar file to at least one FX slot.")
            return

        try:
            self.stop_audio()
            fs, output_audio = self.compute_processed_audio()

            package_dir = "Pulsar_Default_Package"
            os.makedirs(package_dir, exist_ok=True)

            base_name = os.path.splitext(os.path.basename(self.audio_path))[0]
            fx_tags = "_".join(active_pulsars.keys())
            out_name = f"{base_name}_Processed_{fx_tags}.wav"
            self.last_rendered_path = os.path.join(package_dir, out_name)

            output_audio = np.clip(output_audio, -1.0, 1.0)
            wavfile.write(self.last_rendered_path, fs, (output_audio * 32767).astype(np.int16))

            messagebox.showinfo("Render Complete",
                                f"Successfully saved file into default package:\n'{package_dir}'\n\nFile:\n{out_name}")

        except Exception as e:
            messagebox.showerror("Processing Error", str(e))


if __name__ == "__main__":
    root = tk.Tk()
    app = PulsarModularApp(root)
    root.mainloop()