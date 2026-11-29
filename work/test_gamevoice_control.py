import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import gamevoice_control as control


def process(script, root, pid=42, parent=1):
    return {'ProcessId': pid, 'ParentProcessId': parent,
        'CommandLine': subprocess.list2cmdline(['python.exe', str(script), 'process', '--root', str(root)])}


class ControlTests(unittest.TestCase):
    def test_only_exact_script_and_bank_are_owned(self):
        root = Path('C:/GameVoice test/bank')
        script = control.BASE / 'work/pipeline_jobs.py'
        self.assertTrue(control.owns_script(process(script, root), 'pipeline_jobs.py', root))
        self.assertFalse(control.owns_script(process(script, root / 'other'), 'pipeline_jobs.py', root))
        self.assertFalse(control.owns_script(process(Path('C:/Other/pipeline_jobs.py'), root), 'pipeline_jobs.py', root))
        data = process(script, root)
        data['CommandLine'] = subprocess.list2cmdline(['python.exe', 'other.py', str(script), '--root', str(root)])
        self.assertFalse(control.owns_script(data, 'pipeline_jobs.py', root))

    def test_start_is_idempotent_for_live_recording(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(control, 'LOCAL', root), patch.object(control, 'config', return_value={'root': str(root)}), \
                patch.object(control, 'active_session', return_value=root), patch.object(control, 'run_launcher') as launch, \
                patch.object(control, 'load', return_value={'state': 'waiting', 'updated_unix': time.time()}), \
                patch.object(control, 'open_app'), patch.object(control, 'status'), contextlib.redirect_stdout(io.StringIO()):
                control.start()
                launch.assert_called_once_with('start_voice_pipeline.py')

    def test_stop_recording_checks_closed_wav_and_leaves_pipeline_running(self):
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory)
            (session / 'status.json').write_text(json.dumps({'state': 'finished', 'error': None}))
            with wave.open(str(session / 'audio-0000.wav'), 'wb') as audio:
                audio.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                audio.writeframes(bytes(19200))
            with patch.object(control, 'active_session', return_value=session), \
                patch.object(control, 'processes') as inventory, contextlib.redirect_stdout(io.StringIO()):
                control.stop_recording()
                self.assertTrue((session / 'STOP').exists())
                inventory.assert_not_called()

    def test_corrupt_wav_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory)
            (session / 'status.json').write_text(json.dumps({'state': 'finished', 'error': None}))
            target = session / 'audio-0000.wav'
            with wave.open(str(target), 'wb') as audio:
                audio.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                audio.writeframes(bytes(19200))
            target.write_bytes(target.read_bytes()[:-100])
            with patch.object(control, 'active_session', return_value=session):
                with self.assertRaisesRegex(RuntimeError, 'WAV'):
                    control.stop_recording()

    def test_full_stop_kills_only_verified_own_processing_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            owned = process(control.BASE / 'work/pipeline_jobs.py', root)
            nested = process(control.BASE / 'work/pipeline_jobs.py', root, pid=43, parent=42)
            unrelated = process(Path('C:/Other/pipeline_jobs.py'), root, pid=99)
            inventories = [[owned, nested, unrelated], [owned, nested, unrelated], [owned, unrelated],
                [unrelated], [unrelated], [unrelated]]
            with patch.object(control, 'LOCAL', root), patch.object(control, 'config', return_value={'root': str(root)}), \
                patch.object(control, 'stop_recording'), patch.object(control, 'processes', side_effect=inventories), \
                patch.object(control.subprocess, 'run') as kill, contextlib.redirect_stdout(io.StringIO()):
                control.stop_all()
                self.assertEqual(kill.call_count, 1)
                self.assertEqual(kill.call_args.args[0], ['taskkill.exe', '/PID', '42', '/T', '/F'])
                self.assertTrue((root / 'STOP').exists())
                self.assertFalse(json.loads((root / 'pipeline-config.json').read_text(encoding='utf8'))['enabled'])


if __name__ == '__main__':
    unittest.main()
