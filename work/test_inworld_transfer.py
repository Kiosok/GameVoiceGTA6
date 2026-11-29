import json
from pathlib import Path
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs/GameVoice'))
import inworld_pack as transfer

class FakeAPI:
    def __init__(self,fail=False,maximum=100):self.remote=[];self.posts=0;self.fail=fail;self.maximum=maximum
    def voices(self):return self.remote[:]
    def request(self,method,path,data=None):
        if method=='GET':return {'usedCustomVoices':0,'maxCustomVoices':self.maximum}
        self.posts+=1
        if self.fail:raise TimeoutError('unknown outcome')
        v={'voiceId':'workspace__jason','source':'IVC','tags':data['tags']}
        self.remote.append(v)
        return {'voice':v,'audioSamplesValidated':[{'errors':[]}]}

class TransferTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.state=self.root/'state.json'
        with wave.open(str(self.root/'sample.wav'),'wb') as w:
            w.setparams((1,2,8000,0,'NONE','not compressed'));w.writeframes(b'\0\0'*8000*40)
        self.pack={'pack_id':'test','voices':[{'name':'Джейсон','samples':[{'path':'sample.wav'}],'clean_speech_seconds':60}]}
        self.mock=patch.object(transfer,'read_pack',return_value=self.pack);self.mock.start();self.addCleanup(self.mock.stop)
    def test_reference_bounded_and_valid_wav(self):
        import io
        self.assertLessEqual(len(transfer.marker('Джейсон',b'audio')),30)
        with wave.open(io.BytesIO(transfer.sample_bytes(self.root/'sample.wav')),'rb') as w:
            self.assertEqual(w.getnframes()/w.getframerate(),28)
    def test_repeated_import_reuses_remote_identity(self):
        api=FakeAPI();transfer.migrate(self.root,self.state,api);result=transfer.migrate(self.root,self.state,api)
        self.assertEqual(api.posts,1);self.assertEqual(result['voices']['Джейсон']['voice_id'],'workspace__jason')
    def test_uncertain_post_not_retried(self):
        api=FakeAPI(fail=True)
        with self.assertRaises(TimeoutError):transfer.migrate(self.root,self.state,api)
        with self.assertRaisesRegex(RuntimeError,'Uncertain'):transfer.migrate(self.root,self.state,api)
        self.assertEqual(api.posts,1)
    def test_lost_reply_reconciles_tag(self):
        api=FakeAPI(fail=True)
        with self.assertRaises(TimeoutError):transfer.migrate(self.root,self.state,api)
        tag=json.loads(self.state.read_text(encoding='utf8'))['voices']['Джейсон']['marker']
        api.remote=[{'voiceId':'workspace__recovered','source':'IVC','tags':[tag]}]
        result=transfer.migrate(self.root,self.state,api)
        self.assertEqual(api.posts,1);self.assertEqual(result['voices']['Джейсон']['voice_id'],'workspace__recovered')
    def test_capacity_checked_before_upload(self):
        api=FakeAPI(maximum=0)
        with self.assertRaisesRegex(RuntimeError,'capacity'):transfer.migrate(self.root,self.state,api)
        self.assertEqual(api.posts,0)

    def test_cancelled_import_does_not_create_voices(self):
        import threading
        stop=threading.Event();stop.set();api=FakeAPI()
        with self.assertRaises(InterruptedError):transfer.migrate(self.root,self.state,api,cancel=stop)
        self.assertEqual(api.posts,0)

    def test_progress_is_reported_for_reused_voices(self):
        api=FakeAPI();transfer.migrate(self.root,self.state,api)
        progress=[]
        transfer.migrate(self.root,self.state,api,progress=lambda *args:progress.append(args))
        self.assertEqual(progress[-1],(1,1,'Джейсон'));self.assertEqual(api.posts,1)

    def test_explicitly_rejected_post_can_be_resumed(self):
        api=FakeAPI()
        rejected=RuntimeError('rate limit');rejected.request_rejected=True
        original=api.request
        def request(method,path,data=None):
            if method=='POST':raise rejected
            return original(method,path,data)
        with patch.object(api,'request',side_effect=request):
            with self.assertRaises(RuntimeError):transfer.migrate(self.root,self.state,api)
        self.assertEqual(json.loads(self.state.read_text(encoding='utf8'))['voices']['Джейсон']['state'],'rejected')
        # Avoid the real service's pacing delay in this offline test.
        with patch.object(transfer.time,'sleep'):
            transfer.migrate(self.root,self.state,api)
        self.assertEqual(api.posts,1)

    def cast(self,seconds):
        self.pack['voices']=[{'name':name,'samples':[{'path':'sample.wav'}],'clean_speech_seconds':value}
                             for name,value in seconds.items()]

    def test_few_slots_install_main_characters_first_with_service_pause(self):
        self.cast({'Кайл':60,'Лусия':60,'Брайан':88,'Джейсон':60})
        api=UniqueAPI(maximum=3);created=[]
        with patch.object(transfer.time,'sleep') as sleep:
            result=transfer.migrate(self.root,self.state,api,progress=lambda d,t,n:created.append((d,t,n)))
        self.assertEqual(list(dict.fromkeys(n for _,_,n in created)),['Джейсон','Лусия','Брайан'])
        self.assertEqual(result['skipped'],['Кайл']);self.assertEqual(set(result['voices']),{'Джейсон','Лусия','Брайан'})
        # Two waits between three creations, each close to the service pause.
        self.assertEqual(sleep.call_count,2);self.assertGreater(sleep.call_args[0][0],transfer.INWORLD_PAUSE-5)

    def test_preview_shows_plan_without_uploading(self):
        self.cast({'Кайл':60,'Лусия':60,'Джейсон':60})
        api=UniqueAPI(maximum=2)
        plan=transfer.preview(self.root,self.state,api)
        self.assertEqual(api.posts,0);self.assertFalse(self.state.exists())
        self.assertEqual((plan['create'],plan['skipped'],plan['free']),(['Джейсон','Лусия'],['Кайл'],2))
        self.assertEqual(plan['seconds'],2*transfer.INWORLD_PAUSE)

    def test_no_free_slot_and_nothing_ready_refuses_before_upload(self):
        api=UniqueAPI(maximum=0)
        with self.assertRaisesRegex(RuntimeError,'capacity'):transfer.migrate(self.root,self.state,api)
        self.assertEqual(api.posts,0)

    def test_uncertain_skipped_voice_still_blocks_before_any_upload(self):
        self.cast({'Кайл':60,'Джейсон':60})
        self.state.write_text(json.dumps({'pack_id':'test','voices':{'Кайл':{'state':'submitting'}}}),encoding='utf8')
        api=UniqueAPI(maximum=1)
        with self.assertRaisesRegex(RuntimeError,'Uncertain'):transfer.migrate(self.root,self.state,api)
        self.assertEqual(api.posts,0)

    def test_install_keeps_every_backup_and_pack_genders(self):
        import os
        with tempfile.TemporaryDirectory() as appdata,patch.dict(os.environ,{'LOCALAPPDATA':appdata}):
            folder=Path(appdata)/'GameVoice';folder.mkdir()
            (folder/'inworld-voices.json').write_text('{"speakers":[]}',encoding='utf8')
            state={'voices':{'Джейсон':{'state':'ready','voice_id':'workspace__jason'}},'genders':{'Фрэнки':'female'}}
            transfer.install(state);transfer.install(state)
            self.assertEqual(len(list(folder.glob('inworld-voices.before-pack-*.json'))),2)
            data=json.loads((folder/'inworld-voices.json').read_text(encoding='utf8'))
            self.assertEqual(data['genders'],{'фрэнки':'female'})
            self.assertIn({'name':'Джейсон','voice':'workspace__jason','manual':True},data['speakers'])

class UniqueAPI(FakeAPI):
    def request(self,method,path,data=None):
        if method=='GET':return {'usedCustomVoices':0,'maxCustomVoices':self.maximum}
        self.posts+=1
        v={'voiceId':'workspace__voice'+str(self.posts),'source':'IVC','tags':data['tags']}
        self.remote.append(v)
        return {'voice':v,'audioSamplesValidated':[{'errors':[]}]}

if __name__=='__main__':unittest.main()
