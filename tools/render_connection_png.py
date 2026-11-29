"""Render docs/assets/connection.svg to the PNG shown by the setup wizard.

Run after editing the SVG. Uses headless Chrome or Edge with a throwaway
profile; nothing is downloaded and the user's browser profile is not touched.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'docs/assets/connection.svg'
TARGET = ROOT/'docs/assets/connection.png'


def browsers():
    names = [os.environ.get('ProgramFiles', ''), os.environ.get('ProgramFiles(x86)', ''),
             os.environ.get('LOCALAPPDATA', '')]
    candidates = [Path(base)/'Google/Chrome/Application/chrome.exe' for base in names if base]
    candidates += [Path(base)/'Microsoft/Edge/Application/msedge.exe' for base in names if base]
    return [path for path in dict.fromkeys(candidates) if path.is_file()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=TARGET)
    args = parser.parse_args()
    width, height = map(int, re.search(r'viewBox="0 0 (\d+) (\d+)"', SOURCE.read_text(encoding='utf8')).groups())
    for program in browsers():
        # Some installations exit silently in headless mode; try the next one.
        with tempfile.TemporaryDirectory(prefix='gamevoice-render-') as profile:
            shot = Path(profile)/'connection.png'
            subprocess.run([str(program), '--headless=new', '--disable-gpu', '--hide-scrollbars',
                            '--no-first-run', '--user-data-dir='+profile, '--default-background-color=00000000',
                            f'--window-size={width},{height}', '--screenshot='+str(shot), SOURCE.as_uri()],
                           timeout=60, capture_output=True)
            if shot.is_file() and shot.stat().st_size:
                shutil.copyfile(shot, args.output); break
    else:
        raise SystemExit('Chrome or Edge is required to render the diagram.')
    print(args.output)


if __name__ == '__main__':
    main()
