import json
import unittest
from unittest.mock import Mock,patch
from inworld_speech import InworldClient,InworldSpeechWorker,SpeechFailure,DEFAULT_MODEL,registry

class InworldTests(unittest.TestCase):
    def client(self,status=200,data=b'\0\0'*32,kind='audio/pcm',length=None):
        response=Mock(status=status)
        response.getheader.side_effect=lambda k,d=None:{'Content-Type':kind,'Content-Length':length}.get(k,d)
        response.read.return_value=data
        response.read1.side_effect=[data,b'']
        connection=Mock();connection.getresponse.return_value=response
        factory=Mock(return_value=connection)
        c=InworldClient('test-key','Dmitry',connection_factory=factory)
        return c,connection,factory

    def test_native_pcm_request_and_auth(self):
        c,connection,factory=self.client(length='64')
        self.assertEqual(c.synthesize('Привет'),(b'\0\0'*32,''))
        factory.assert_called_once_with('api.inworld.ai',timeout=15)
        args,kwargs=connection.request.call_args
        self.assertEqual(args,('POST','/v1/audio/speech'))
        self.assertEqual(kwargs['headers']['Authorization'],'Basic test-key')
        self.assertEqual(json.loads(kwargs['body']),{'model':DEFAULT_MODEL,'voice':'Dmitry','input':'Привет','response_format':'pcm'})

    def test_no_paid_probe_on_construct_or_maintain(self):
        c,connection,factory=self.client();c.maintain()
        factory.assert_not_called();connection.request.assert_not_called()

    def test_missing_key_does_not_send(self):
        c,_,factory=self.client();c.key=''
        with self.assertRaises(SpeechFailure):c.synthesize('Привет')
        factory.assert_not_called()

    def test_partial_pcm_rejected(self):
        for data,length in [(b'123',None),(b'12','4'),(b'',None)]:
            c,connection,_=self.client(data=data,length=length)
            with self.assertRaises(SpeechFailure):c.synthesize('Привет')
            connection.close.assert_called_once()

    def test_http_errors_redacted_and_classified(self):
        for status,retry in [(401,False),(402,False),(403,False),(404,False),(429,True),(503,True)]:
            c,_,_=self.client(status,b'{"error":{"message":"test-key"}}')
            with self.assertRaises(SpeechFailure) as e:c.synthesize('Привет')
            self.assertEqual(e.exception.retryable,retry)
            self.assertNotIn('test-key',str(e.exception))

    def test_html_rejected(self):
        c,_,_=self.client(kind='text/html')
        with self.assertRaises(SpeechFailure):c.synthesize('Привет')

    def test_long_text_does_not_send(self):
        c,_,factory=self.client()
        with self.assertRaises(SpeechFailure):c.synthesize('я'*4001)
        factory.assert_not_called()

    def test_registry_is_separate(self):
        r=registry()
        self.assertEqual(r.path.name,'inworld-voices.json')
        self.assertEqual(r.voice_for('Джейсон'),'Dmitry')
        self.assertEqual(r.voice_for('Лусия'),'Yulia')
        self.assertFalse(r.automatic)

if __name__=='__main__':unittest.main()
