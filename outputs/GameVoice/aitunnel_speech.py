"""Explicit AITunnel reserve; separate public voices, never private clone IDs."""
import http.client
import json
import subprocess
import time

from elevenlabs_speech import ElevenLabsClient, ElevenLabsSpeechWorker, folder, DEFAULT_MODEL, MODEL_LABELS
from key_store import load_key
from openai_speech import OpenAISpeechWorker, SpeechFailure, MAX_AUDIO_BYTES
from speaker_voices import SpeakerVoices, FEMALE_ROLES, speaker_key
from gamevoice import ffmpeg_path, HIDDEN

MODELS = {'eleven_flash_v2_5': 'eleven-flash-v2.5',
          'eleven_v4_turbo': 'eleven-v4-turbo', 'eleven_v4': 'eleven-v4'}
VOICES = ('george', 'roger', 'brian', 'callum', 'daniel', 'charlie',
          'sarah', 'alice', 'bella', 'jessica', 'laura', 'lily', 'matilda')
FEMALE = ('sarah', 'alice', 'bella', 'jessica', 'laura', 'lily', 'matilda')

def key_path():
    return folder() / 'aitunnel-key.dpapi'

def registry():
    result = SpeakerVoices(folder()/'aitunnel-voices.json', voices=VOICES,
        voice_genders={v: 'female' if v in FEMALE else 'male' for v in VOICES},
        seeds={'джейсон': ('Джейсон', 'roger'), 'лусия': ('Лусия', 'sarah'),
               **{speaker_key(n): (n, 'sarah') for n in FEMALE_ROLES}})
    # Preserve known spellings, without importing ElevenLabs voice assignments.
    from elevenlabs_speech import registry as original_registry
    original = original_registry()
    result.aliases.update(original.aliases)
    return result

class AITunnelClient(ElevenLabsClient):
    def __init__(self, key, voice, model=DEFAULT_MODEL, connection_factory=None, decoder=None):
        super().__init__(key, voice, connection_factory)
        if model not in MODELS: raise ValueError('Неизвестная модель AITunnel')
        self.model = model
        self.decoder = decoder or decode_mp3

    def maintain(self):
        if not self.key: raise SpeechFailure('Не найден сохранённый ключ AITunnel.', False)

    def synthesize(self, text, number=0):
        self.maintain()
        if self.voice not in VOICES:
            raise SpeechFailure('AITunnel: выберите готовый голос; приватные клоны не подключены.', False)
        if not self.ws or self.needs_reconnect:
            self.close()
            self.ws = self.factory('api.aitunnel.ru', timeout=15)
            self.needs_reconnect = False
        started = time.monotonic(); self.first_chunk_ms = None
        payload = {'model': MODELS[self.model], 'voice': self.voice,
                   'input': text, 'response_format': 'mp3'}
        try:
            self.ws.request('POST', '/v1/audio/speech',
                body=json.dumps(payload, ensure_ascii=False).encode('utf8'),
                headers={'Authorization': 'Bearer '+self.key, 'Content-Type': 'application/json', 'Accept': 'audio/mpeg'})
            response = self.ws.getresponse()
            content_type = response.getheader('Content-Type', '').lower()
            if response.status != 200:
                raw = response.read(4096).decode('utf8', errors='replace').replace(self.key, '[ключ]')
                labels = {401: 'ключ отклонён', 402: 'недостаточно средств', 403: 'доступ запрещён', 429: 'лимит запросов'}
                try:
                    error = json.loads(raw).get('error', {})
                    detail = error.get('message', '') if isinstance(error, dict) else str(error)
                except ValueError: detail = ''
                raise SpeechFailure(f'AITunnel HTTP {response.status}: '+labels.get(response.status, 'ошибка сервиса')+
                                    (': '+detail[:180] if detail else ''),
                                    response.status in (408, 429) or response.status >= 500)
            if 'audio/' not in content_type and 'application/octet-stream' not in content_type:
                raise SpeechFailure('AITunnel вернул ответ без аудио.', False)
            data = bytearray()
            while True:
                if time.monotonic()-started > 45: raise SpeechFailure('AITunnel: истекло время получения фразы.')
                chunk = response.read1(4096)
                if not chunk: break
                if not data: self.first_chunk_ms = round((time.monotonic()-started)*1000)
                data.extend(chunk)
                if len(data) > MAX_AUDIO_BYTES: raise SpeechFailure('AITunnel: слишком длинная фраза.', False)
            expected = response.getheader('Content-Length')
            if not data or (expected is not None and len(data) != int(expected)):
                raise SpeechFailure('AITunnel: фраза получена не полностью.')
            pcm = self.decoder(bytes(data))
            if not pcm or len(pcm)%2 or len(pcm)>MAX_AUDIO_BYTES:
                raise SpeechFailure('AITunnel: некорректное аудио фразы.', False)
            return pcm, ''
        except Exception:
            self.close()
            raise

def decode_mp3(data):
    result = subprocess.run([ffmpeg_path(), '-hide_banner', '-loglevel', 'error',
        '-f', 'mp3', '-i', 'pipe:0', '-t', '180', '-threads', '1', '-f', 's16le',
        '-ar', '24000', '-ac', '1', 'pipe:1'], input=data, capture_output=True,
        creationflags=HIDDEN, timeout=10)
    if result.returncode or len(result.stdout)>=180*48000:
        raise SpeechFailure('AITunnel: не удалось получить целую аудиофразу.', False)
    return result.stdout

class AITunnelSpeechWorker(ElevenLabsSpeechWorker):
    def __init__(self, emit, voice_name, model=DEFAULT_MODEL):
        if model not in MODEL_LABELS: raise ValueError('Неизвестная модель AITunnel')
        self.model_id = model
        OpenAISpeechWorker.__init__(self, emit, voice_name,
            client_factory=lambda key, voice: AITunnelClient(key, voice, model), key=load_key(key_path()))

    def client_for(self, voice, model=None):
        model = model or self.model_id
        with self.lock:
            cache_key = (model, voice)
            if cache_key not in self.clients:
                self.clients[cache_key] = AITunnelClient(self.client.key, voice, model)
            return self.clients[cache_key]
