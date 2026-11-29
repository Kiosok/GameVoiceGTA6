"""First-run and capture contracts, without paid APIs or installed credentials."""
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from capture_settings import parse_devices,parse_modes,capture_command
from consumer_setup import import_voices,service_key_path
from device_settings import write_settings


class PlayerSetupTests(unittest.TestCase):
    def test_devices_ignore_audio_and_alternative_monikers(self):
        text='''[dshow] "USB Capture" (video)
        [dshow] Alternative name "@device_pnp_fake"
        [dshow] "Микрофон" (audio)
        [dshow] "Вторая карта" (video)'''
        self.assertEqual(parse_devices(text),['USB Capture','Вторая карта'])

    def test_modes_prefer_native_720p_and_limit_capture_rate(self):
        text='''[dshow] vcodec=mjpeg min s=1920x1080 fps=60 max s=1920x1080 fps=60
        [dshow] vcodec=mjpeg min s=1280x720 fps=30 max s=1280x720 fps=30
        [dshow] pixel_format=yuyv422 min s=640x480 fps=15 max s=640x480 fps=30'''
        modes=parse_modes(text)
        self.assertEqual((modes[0]['width'],modes[0]['height'],modes[0]['fps']),(1280,720,30))
        self.assertTrue(all(m['fps']<=30 for m in modes))

    def test_selected_device_and_raw_mode_do_not_assume_authors_card(self):
        write_settings({'capture_device':'Other USB Capture',
                        'capture_mode':{'width':640,'height':480,'fps':30,'codec':'yuyv422'}})
        with patch('capture_settings.ffmpeg_path',return_value='ffmpeg'):
            command=capture_command()
        self.assertIn('video=Other USB Capture',command)
        self.assertIn('yuyv422',command);self.assertIn('-vf',command)
        self.assertNotIn('copy',command)

    def test_native_mjpeg_keeps_efficient_passthrough(self):
        write_settings({'capture_device':'My Card'})
        with patch('capture_settings.ffmpeg_path',return_value='ffmpeg'):
            command=capture_command()
        self.assertIn('copy',command);self.assertNotIn('-vf',command)

    def test_invalid_capture_setting_fails_before_process_launch(self):
        write_settings({'capture_mode':{'width':1280,'height':720,'fps':999,'codec':'mjpeg'}})
        with self.assertRaises(ValueError):capture_command()

    def test_no_key_does_not_start_import(self):
        with patch('voice_pack.read_pack',return_value={'pack_id':'abc','voices':[]}),patch('consumer_setup.load_key',return_value=''):
            with self.assertRaisesRegex(ValueError,'ключ'):import_voices('inworld','unused',lambda *a:None,threading.Event())

    def test_new_keys_have_separate_journals(self):
        from contextlib import nullcontext
        paths=[];stop=threading.Event()
        def migrate(directory,path,api,**kwargs):paths.append(path);return {'voices':{}}
        with patch('voice_pack.read_pack',return_value={'pack_id':'abc','voices':[{}]}), \
             patch('consumer_setup.load_key',side_effect=['account-A-key','account-B-key']), \
             patch('voice_pipeline.InstanceLock',return_value=nullcontext()), \
             patch('inworld_pack.API'),patch('inworld_pack.migrate',side_effect=migrate),patch('inworld_pack.install'):
            import_voices('inworld','unused',lambda *a:None,stop)
            import_voices('inworld','unused',lambda *a:None,stop)
        self.assertNotEqual(paths[0],paths[1]);self.assertNotIn('account-A-key',str(paths[0]))

    def test_player_observer_does_not_attach_sample_collector(self):
        from subtitle_voice import Observer
        observer=Observer(lambda *args:None,collect=False)
        observer.stop_event.set()
        with patch('subtitle_voice.SubtitleSampleSink') as sink, \
             patch('subtitle_voice.RussianOCR'),patch.object(observer.capture,'start'):
            observer.run()
        sink.assert_not_called()


if __name__=='__main__':unittest.main()
