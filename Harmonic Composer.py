"""Run without arguments for GUI, or render a saved project headlessly."""
import argparse
from audio_lab.composer import load_project, export_mix


def main():
    parser = argparse.ArgumentParser(description='Arrange harmonic stem clips; no paid service required')
    parser.add_argument('project', nargs='?', help='Saved project JSON; omit for GUI')
    parser.add_argument('output', nargs='?', help='Output WAV')
    args = parser.parse_args()
    if args.project is None:
        from audio_lab.gui import composer_gui
        composer_gui()
    elif args.output is None:
        parser.error('output WAV is required in CLI mode')
    else:
        try:
            print(export_mix(load_project(args.project), args.output))
        except (ValueError, OSError, KeyError, TypeError) as exc:
            parser.exit(2, f'Error: {exc}\n')


if __name__ == '__main__':
    main()
