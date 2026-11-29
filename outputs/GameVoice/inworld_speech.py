"""Direct Inworld speech: complete 24 kHz PCM turns and separate identities."""
import json
import time
from elevenlabs_speech import ElevenLabsClient, ElevenLabsSpeechWorker, folder
from key_store import load_key
from openai_speech import OpenAISpeechWorker, SpeechFailure, MAX_AUDIO_BYTES
from speaker_voices import SpeakerVoices, FEMALE_ROLES, speaker_key

DEFAULT_MODEL = 'inworld-tts-2-flash'
MODEL_LABELS = {DEFAULT_MODEL:'TTS-2 Flash — быстрый', 'inworld-tts-2':'TTS-2 — качество'}
MODEL_HINTS = {DEFAULT_MODEL:'Прямое подключение Inworld · PCM без MP3-декодирования.',
               'inworld-tts-2':'Прямое подключение Inworld · приоритет выразительности.'}
MALE_VOICES = ('Dmitry','Timofey','Stepan','Nikolai','Arkady','Lev')
FEMALE_VOICES = ('Yulia','Polina','Alyona','Tamara','Elena','Oksana')
DEFAULT_VOICES = {v:v for v in (*MALE_VOICES,*FEMALE_VOICES)}
# Temporary voices never cross a known character gender.
VOICE_GENDERS = {**dict.fromkeys(MALE_VOICES,'male'),**dict.fromkeys(FEMALE_VOICES,'female')}

def key_path():return folder()/'inworld-key.dpapi'

def voice_catalog():
    result = dict(DEFAULT_VOICES)
    try:result.update(json.loads((folder()/'inworld-catalog.json').read_text(encoding='utf8')))
    except (OSError,ValueError):pass
    return result

def registry():
    result=SpeakerVoices(folder()/'inworld-voices.json', voices=tuple(voice_catalog().values()),
        fallback_voices=tuple(DEFAULT_VOICES.values()),voice_genders=VOICE_GENDERS,
        seeds={'джейсон':('Джейсон','Dmitry'),'лусия':('Лусия','Yulia'),
               **{speaker_key(n):(n,'Yulia') for n in FEMALE_ROLES}})
    return result

class InworldClient(ElevenLabsClient):
    def __init__(self,key,voice,model=DEFAULT_MODEL,connection_factory=None):
        super().__init__(key,voice,connection_factory)
        if model not in MODEL_LABELS:raise ValueError('Неизвестная модель Inworld')
        self.model=model

    def maintain(self):
        if not self.key:raise SpeechFailure('Не найден сохранённый ключ Inworld.',False)

    def synthesize(self,text,number=0):
        self.maintain()
        if len(text)>4000:raise SpeechFailure('Inworld: превышен лимит текста 4000 символов.',False)
        if not self.ws or self.needs_reconnect:
            self.close();self.ws=self.factory('api.inworld.ai',timeout=15);self.needs_reconnect=False
        self.first_chunk_ms=None;started=time.monotonic()
        payload={'model':self.model,'voice':self.voice,'input':text,'response_format':'pcm'}
        try:
            self.ws.request('POST','/v1/audio/speech',body=json.dumps(payload,ensure_ascii=False).encode('utf8'),
                headers={'Authorization':'Basic '+self.key,'Content-Type':'application/json','Accept':'audio/pcm'})
            response=self.ws.getresponse()
            if response.status!=200:
                raw=response.read(4096).decode('utf8',errors='replace').replace(self.key,'[ключ]')
                try:
                    error=json.loads(raw).get('error',{})
                    detail=error.get('message','') if isinstance(error,dict) else str(error)
                except ValueError:detail=''
                labels={401:'ключ отклонён',402:'недостаточно средств',403:'доступ запрещён',404:'модель или голос не найден',429:'лимит запросов'}
                raise SpeechFailure(f'Inworld HTTP {response.status}: '+labels.get(response.status,'ошибка сервиса')+
                    (': '+detail[:180] if detail else ''),response.status in (408,429) or response.status>=500)
            kind=response.getheader('Content-Type','').lower()
            if 'audio/' not in kind and 'application/octet-stream' not in kind:
                raise SpeechFailure('Inworld вернул ответ без PCM-аудио.',False)
            pcm=bytearray()
            while True:
                if time.monotonic()-started>45:raise SpeechFailure('Inworld: истекло время получения фразы.')
                chunk=response.read1(4096)
                if not chunk:break
                if not pcm:self.first_chunk_ms=round((time.monotonic()-started)*1000)
                pcm.extend(chunk)
                if len(pcm)>MAX_AUDIO_BYTES:raise SpeechFailure('Inworld: слишком длинная аудиофраза.',False)
            expected=response.getheader('Content-Length')
            if not pcm or len(pcm)%2 or (expected is not None and len(pcm)!=int(expected)):
                raise SpeechFailure('Inworld: фраза получена не полностью.')
            return bytes(pcm),''
        except Exception:
            self.close();raise

class InworldSpeechWorker(ElevenLabsSpeechWorker):
    def __init__(self,emit,voice_name,model=DEFAULT_MODEL):
        if model not in MODEL_LABELS:raise ValueError('Неизвестная модель Inworld')
        self.model_id=model
        OpenAISpeechWorker.__init__(self,emit,voice_name,
            client_factory=lambda key,voice:InworldClient(key,voice,model),key=load_key(key_path()))

    def set_model(self,model):
        if model not in MODEL_LABELS:raise ValueError('Неизвестная модель Inworld')
        with self.lock:self.model_id=model

    def client_for(self,voice,model=None):
        model=model or self.model_id
        with self.lock:
            cache_key=(model,voice)
            if cache_key not in self.clients:self.clients[cache_key]=InworldClient(self.client.key,voice,model)
            return self.clients[cache_key]
