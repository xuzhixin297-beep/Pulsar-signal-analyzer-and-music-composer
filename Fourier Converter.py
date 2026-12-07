"""Run without arguments for GUI; pass --help for headless conversion."""
import argparse
from audio_lab.converter import convert


def main():
    parser = argparse.ArgumentParser(description='STFT harmonic spectral bands (not instrument separation)')
    parser.add_argument('input', nargs='?', help='Input WAV; omit for GUI')
    parser.add_argument('output', nargs='?', help='Output folder')
    parser.add_argument('--f0', type=float, help='Fundamental Hz; omitted = dominant-peak monophonic guess')
    parser.add_argument('--count', type=int, default=8)
    parser.add_argument('--width', type=float, default=10, help='Band half-width Hz')
    parser.add_argument('--fft-size', type=int, default=4096)
    parser.add_argument('--overwrite', action='store_true', help='Allow replacing existing generated outputs (never the input)')
    args = parser.parse_args()
    if args.input is None:
        from audio_lab.gui import converter_gui
        converter_gui()
    elif args.output is None:
        parser.error('output folder is required in CLI mode')
    else:
        try:
            print(convert(args.input,args.output,args.f0,args.count,args.width,args.fft_size,args.overwrite))
        except (ValueError, OSError) as exc:
            parser.exit(2, f'Error: {exc}\n')


if __name__ == '__main__':
    main()
