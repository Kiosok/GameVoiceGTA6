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

    def test_partial_install_reports_characters_left_on_temporary_voices(self):
        from contextlib import nullcontext
        stop=threading.Event();plans=[]
        def migrate(directory,path,api,**kwargs):
            kwargs['plan']({'order':['Джейсон'],'create':['Джейсон']})
            return {'voices':{'Джейсон':{}},'skipped':['Кайл']}
        with patch('voice_pack.read_pack',return_value={'pack_id':'abc','voices':[{},{}]}), \
             patch('consumer_setup.load_key',return_value='key'), \
             patch('voice_pipeline.InstanceLock',return_value=nullcontext()), \
             patch('inworld_pack.API'),patch('inworld_pack.migrate',side_effect=migrate),patch('inworld_pack.install') as install:
            result=import_voices('inworld','unused',lambda *a:None,stop,plan=plans.append)
        self.assertEqual(result,{'installed':1,'total':2,'skipped':['Кайл']})
        self.assertEqual(len(plans),1);install.assert_called_once()

    def test_preview_is_read_only_and_needs_saved_key(self):
        from consumer_setup import preview_voices
        with patch('voice_pack.read_pack',return_value={'pack_id':'abc','voices':[{}]}),patch('consumer_setup.load_key',return_value=''):
            with self.assertRaisesRegex(ValueError,'ключ'):preview_voices('inworld','unused')
        with patch('voice_pack.read_pack',return_value={'pack_id':'abc','voices':[{}]}), \
             patch('consumer_setup.load_key',return_value='key'),patch('inworld_pack.API'), \
             patch('inworld_pack.preview',return_value={'create':[]}) as preview, \
             patch('inworld_pack.migrate') as migrate:
            self.assertEqual(preview_voices('inworld','unused'),{'create':[]})
        preview.assert_called_once();migrate.assert_not_called()

    def test_saved_keys_text_shows_presence_but_no_key_characters(self):
        from consumer_setup import saved_keys_text
        keys={'inworld':'secret-inworld-key-1234','elevenlabs':''}
        with patch('consumer_setup.load_key',side_effect=lambda path:keys[path.name.split('-')[0]]):
            text=saved_keys_text()
        self.assertIn('Inworld ✓ сохранён',text);self.assertIn('ElevenLabs — нет',text)
        self.assertNotIn('1234',text)
        with patch('consumer_setup.load_key',side_effect=OSError('broken')):
            self.assertIn('Inworld — нет',saved_keys_text())

    def test_plan_text_names_created_voices_free_slots_time_and_skipped(self):
        from consumer_setup import plan_text,remaining_seconds,duration_text
        plan={'provider':'inworld','order':['Джейсон','Лусия','Брайан'],'create':['Лусия','Брайан'],'ready':1,
              'skipped':['Кайл','Кэл'],'free':2,'seconds':64,'blocked':None}
        text=plan_text(plan)
        for part in ('В пакете голосов: 5','Будет создано: 2','Свободных слотов в аккаунте: 2',
                     'около 2 мин','32 секунд','Кайл, Кэл','Уже есть в аккаунте'):
            self.assertIn(part,text)
        self.assertEqual(remaining_seconds(plan,0),64);self.assertEqual(remaining_seconds(plan,2),32)
        self.assertEqual(remaining_seconds(plan,3),0)
        self.assertEqual(duration_text(59),'меньше минуты');self.assertEqual(duration_text(61),'около 2 мин')
        blocked=dict(plan,blocked='Not enough custom voice capacity; nothing uploaded')
        self.assertIn('нет свободных слотов',plan_text(blocked))

    def test_ocr_button_installs_capability_elevated_then_rechecks(self):
        from consumer_setup import install_ocr,OCR_CAPABILITY
        calls=[]
        def run(program,arguments):calls.append((program,arguments));return 0
        self.assertEqual(install_ocr(run=run,check=lambda:True),{'ready':True,'restart':False})
        program,arguments=calls[0]
        self.assertTrue(Path(program).is_absolute());self.assertTrue(program.lower().endswith('powershell.exe'))
        self.assertIn("Add-WindowsCapability -Online -Name '"+OCR_CAPABILITY+"'",arguments)
        self.assertEqual(OCR_CAPABILITY,'Language.OCR~~~ru-RU~0.0.1.0')
        self.assertEqual(install_ocr(run=lambda *a:3010,check=lambda:False),{'ready':False,'restart':True})
        with self.assertRaisesRegex(ValueError,'отменена'):install_ocr(run=lambda *a:None,check=lambda:True)
        with self.assertRaisesRegex(ValueError,'код 1'):install_ocr(run=lambda *a:1,check=lambda:True)

    def test_connection_picture_is_found_and_bundled(self):
        import sys
        from consumer_setup import asset
        from PIL import Image
        path=asset('connection.png')
        with Image.open(path) as image:self.assertEqual(image.size,(1120,650))
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        import build_player
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);runtime=root/'runtime';target=root/'payload'
            (runtime/'bin').mkdir(parents=True);(runtime/'licenses').mkdir();target.mkdir()
            (runtime/'bin/ffmpeg.exe').write_bytes(b'fake');(runtime/'licenses/LICENSE.txt').write_text('LGPL',encoding='utf8')
            build_player.prepare_assets(target,runtime)
            self.assertEqual((target/'assets/connection.png').read_bytes(),path.read_bytes())
            self.assertEqual((target/'assets/icon.ico').read_bytes(),asset('icon.ico').read_bytes())
            self.assertFalse((target/'voices').exists())

    def test_player_observer_does_not_attach_sample_collector(self):
        from subtitle_voice import Observer
        observer=Observer(lambda *args:None,collect=False)
        observer.stop_event.set()
        with patch('subtitle_voice.SubtitleSampleSink') as sink, \
             patch('subtitle_voice.RussianOCR'),patch.object(observer.capture,'start'):
            observer.run()
        sink.assert_not_called()


if __name__=='__main__':unittest.main()
