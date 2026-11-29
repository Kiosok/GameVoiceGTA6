"""Command-line entry point for the app's resumable Inworld voice importer."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs/GameVoice'))
from inworld_pack import API, sample_bytes, marker, find_voice, migrate, install, main

if __name__=='__main__':main()
