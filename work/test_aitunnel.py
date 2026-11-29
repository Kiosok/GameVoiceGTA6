import json
import unittest
from unittest.mock import Mock
from aitunnel_speech import AITunnelClient, SpeechFailure, MODELS

class AITunnelTests(unittest.TestCase):
    def client(self, status=200, data=b'mp3', content_type='audio/mpeg', length=None):
        response=Mock(status=status)
        response.getheader.side_effect=lambda k,d=None: {'Content-Type':content_type,'Content-Length':length}.get(k,d)
        response.read.return_value=data
        response.read1.side_effect=[data,b'']
        connection=Mock();connection.getresponse.return_value=response
        factory=Mock(return_value=connection)
        decoder=Mock(return_value=b'\0\0'*20)
        client=AITunnelClient('test-key','roger',connection_factory=factory,decoder=decoder)
        return client,connection,factory,decoder

    def test_request_and_complete_pcm(self):
        c,connection,factory,decoder=self.client(length='3')
        self.assertEqual(c.synthesize('Привет')[0],b'\0\0'*20)
        factory.assert_called_once_with('api.aitunnel.ru',timeout=15)
        args,kwargs=connection.request.call_args
        self.assertEqual(args,('POST','/v1/audio/speech'))
        payload=json.loads(kwargs['body'])
        self.assertEqual(payload,{'model':MODELS[c.model],'voice':'roger','input':'Привет','response_format':'mp3'})
        self.assertEqual(kwargs['headers']['Authorization'],'Bearer test-key')

    def test_private_voice_never_sent(self):
        c,connection,factory,_=self.client();c.voice='PRIVATECLONE1234567890'
        with self.assertRaises(SpeechFailure):c.synthesize('Привет')
        factory.assert_not_called();connection.request.assert_not_called()

    def test_balance_auth_and_region_are_fatal_and_key_redacted(self):
        for status in (401,402,403):
            c,connection,_,_=self.client(status,b'{"error":{"message":"test-key rejected"}}')
            with self.assertRaises(SpeechFailure) as e:c.synthesize('Привет')
            self.assertFalse(e.exception.retryable)
            self.assertNotIn('test-key',str(e.exception))
            self.assertIn(str(status),str(e.exception))
            connection.close.assert_called_once()

    def test_server_failure_is_retryable(self):
        c,*_=self.client(503)
        with self.assertRaises(SpeechFailure) as e:c.synthesize('Привет')
        self.assertTrue(e.exception.retryable)

    def test_truncated_audio_not_played(self):
        c,_,_,decoder=self.client(length='8')
        with self.assertRaises(SpeechFailure):c.synthesize('Привет')
        decoder.assert_not_called()

    def test_html_not_decoded(self):
        c,_,_,decoder=self.client(content_type='text/html')
        with self.assertRaises(SpeechFailure):c.synthesize('Привет')
        decoder.assert_not_called()

    def test_constructor_never_connects(self):
        c,_,factory,_=self.client();c.maintain()
        factory.assert_not_called()

if __name__=='__main__':unittest.main()
