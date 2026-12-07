import os
import subprocess
import tkinter as tk
from tkinter import filedialog
import imageio_ffmpeg


def convert_mp3_to_wav(mp3_path):
    """Converts an MP3 file to WAV format using bundled imageio-ffmpeg."""
    base_name = os.path.splitext(mp3_path)[0]
    wav_path = f"{base_name}.wav"

    try:
        # Get the automatically bundled ffmpeg executable path
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

        print(f"Converting '{os.path.basename(mp3_path)}' to WAV...")
        subprocess.run([ffmpeg_exe, '-i', mp3_path, wav_path, '-y'], check=True)
        print(f"Success! Saved as: '{wav_path}'")
        return wav_path
    except Exception as e:
        print(f"Conversion error: {e}")
        return None


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()

    selected_file = filedialog.askopenfilename(
        title="Select an MP3 file to convert to WAV",
        filetypes=[("MP3 Audio Files", "*.mp3"), ("All Files", "*.*")]
    )

    if selected_file:
        convert_mp3_to_wav(selected_file)
    else:
        print("No file was selected.")