"""Transfer validated original references to Inworld; no synthesis or publication."""
import argparse
import base64
import hashlib
import http.client
import io
import json
from pathlib import Path
import sys
import time
import wave
from urllib.parse import urlencode

from voice_pack import read_pack
from voice_pipeline import atomic_json,InstanceLock
from inworld_speech import key_path,folder
from key_store import load_key

def sample_bytes(path):
    with wave.open(str(path),'rb') as source:
        if source.getsampwidth()!=2 or source.getnchannels()!=1:
            raise ValueError('Reference must be mono PCM16')
        rate=source.getframerate()
        if source.getnframes()/rate<10:raise ValueError('Reference shorter than 10 seconds')
        pcm=source.readframes(int(28*rate))
    output=io.BytesIO()
    with wave.open(output,'wb') as target:
        target.setparams((1,2,rate,0,'NONE','not compressed'));target.writeframes(pcm)
    return output.getvalue()

class API:
    def __init__(self):
        self.key=load_key(key_path())
        if not self.key:raise RuntimeError('No saved Inworld key')
    def request(self,method,path,data=None):
        connection=http.client.HTTPSConnection('api.inworld.ai',timeout=90)
        try:
            connection.request(method,path,body=json.dumps(data).encode('utf8') if data else None,
                headers={'Authorization':'Basic '+self.key,'Content-Type':'application/json'})
            response=connection.getresponse();raw=response.read(16*1024*1024)
            if response.status!=200:
                error=RuntimeError(f'Inworld HTTP {response.status}: '+raw.decode('utf8',errors='replace').replace(self.key,'[key]')[:300])
                error.request_rejected=400<=response.status<500 and response.status!=408
                raise error
            return json.loads(raw)
        finally:connection.close()
    def voices(self):
        result=[];token='';seen=set()
        while True:
            data=self.request('GET','/voices/v1/voices?'+urlencode({'pageSize':2000,'filter':'owned="true"','pageToken':token}))
            result.extend(data.get('voices',[]));token=data.get('nextPageToken','')
            if not token:return result
            if token in seen:raise RuntimeError('Repeated catalog cursor')
            seen.add(token)

def marker(name,sample):
    return 'gamevoice-'+hashlib.sha256(name.encode('utf8')+b'\0'+sample).hexdigest()[:20]

def find_voice(voices,tag):
    matches=[v for v in voices if tag in v.get('tags',[])]
    if len(matches)>1:raise RuntimeError('Multiple matching clones; manual review required')
    return matches[0] if matches else None

def migrate(pack_dir,state_path,api,*,progress=None,cancel=None):
    pack=read_pack(pack_dir)
    # An intent is durable before POST; uncertain requests are reconciled by tag,
    # never blindly repeated. A refreshed key cannot cause duplicate creation.
    try:state=json.loads(state_path.read_text(encoding='utf8'))
    except FileNotFoundError:state={'pack_id':pack['pack_id'],'voices':{}}
    if state['pack_id']!=pack['pack_id']:raise ValueError('Pack changed; use a new journal')
    remote=api.voices();capacity=api.request('GET','/voices/v1/voices:customVoiceCapacity')
    prepared=[]
    for item in pack['voices']:
        path=Path(pack_dir)/item['samples'][0]['path']
        sample=sample_bytes(path);tag=marker(item['name'],sample)
        prepared.append((item,sample,tag))
    missing=sum(find_voice(remote,tag) is None for _,_,tag in prepared)
    maximum=capacity.get('maxCustomVoices')
    if maximum is not None and capacity['usedCustomVoices']+missing>maximum:
        raise RuntimeError('Not enough custom voice capacity; nothing uploaded')
    for index,(item,sample,tag) in enumerate(prepared):
        if cancel and cancel.is_set():raise InterruptedError('Установка остановлена. Уже созданные голоса сохранены.')
        if progress:progress(index,len(prepared),item['name'])
        name=item['name'];previous=state['voices'].get(name,{})
        voice=find_voice(remote,tag)
        if not voice:
            if previous.get('state') in ('submitting','ready'):
                raise RuntimeError('Uncertain or missing remote clone for '+name+'; no automatic retry')
            state['voices'][name]={'state':'submitting','marker':tag}
            delay=32-(time.time()-state.get('last_submit_unix',0))
            if delay>0:
                if cancel:
                    if cancel.wait(delay):raise InterruptedError('Установка остановлена. Можно продолжить позже.')
                else:time.sleep(delay)
            state['last_submit_unix']=time.time()
            atomic_json(state_path,state)
            try:
                response=api.request('POST','/voices/v1/voices:clone',{
                    'displayName':'GameVoice — '+name,'languageCode':'en-US',
                    'voiceSamples':[{'audioData':base64.b64encode(sample).decode('ascii')}],
                    'description':'Original cleaned game character reference: '+name,
                    'tags':['gamevoice',tag], 'audioProcessingConfig':{'removeBackgroundNoise':False}})
            except Exception as exc:
                if getattr(exc,'request_rejected',False):
                    state['voices'][name]['state']='rejected';atomic_json(state_path,state)
                raise
            voice=response.get('voice',{})
            # Keep the remote ID even when sample validation fails.
            if voice.get('voiceId'):state['voices'][name]['voice_id']=voice['voiceId']
            atomic_json(state_path,state)
            if any(v.get('errors') for v in response.get('audioSamplesValidated',[])):
                raise RuntimeError('Sample validation failed for '+name)
            remote.append(voice)
        if not voice.get('voiceId') or voice.get('source')!='IVC':
            raise RuntimeError('Incomplete clone response for '+name)
        state['voices'][name]={'state':'ready','voice_id':voice['voiceId'],'marker':tag,
            'clean_speech_seconds':item['clean_speech_seconds'],'sample_seconds':28}
        atomic_json(state_path,state)
        if progress:progress(index+1,len(prepared),name)
    # Verify all returned identities exist in the current workspace before install.
    available={v['voiceId'] for v in api.voices()}
    if any(v['voice_id'] not in available for v in state['voices'].values()):
        raise RuntimeError('Remote verification incomplete')
    return state

def install(state):
    if any(v.get('state')!='ready' for v in state['voices'].values()):raise ValueError('Incomplete import')
    from inworld_speech import voice_catalog,registry
    catalog=voice_catalog()
    for name,v in state['voices'].items():catalog['GameVoice — '+name]=v['voice_id']
    atomic_json(folder()/'inworld-catalog.json',catalog)
    registry_path=folder()/'inworld-voices.json'
    if registry_path.exists():(folder()/'inworld-voices.before-clones.json').write_bytes(registry_path.read_bytes())
    r=registry()
    from speaker_voices import speaker_key
    for name,v in state['voices'].items():
        r.entries[speaker_key(name)]={'name':name,'voice':v['voice_id'],'manual':True}
    r.save()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pack',type=Path);parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--upload',action='store_true');parser.add_argument('--install',action='store_true')
    args=parser.parse_args()
    if not args.upload:
        pack=read_pack(args.pack)
        if args.install:
            install(json.loads(args.state.read_text(encoding='utf8')))
            print('Installed saved Inworld assignments.');return
        for v in pack['voices']:sample_bytes(args.pack/v['samples'][0]['path'])
        print(json.dumps({'voices':len(pack['voices']),'sample_seconds':28,'network_calls':0}));return
    api=API()
    try:
        with InstanceLock(args.state.with_suffix('.lock')):
            state=migrate(args.pack,args.state,api,progress=lambda done,total,name:print(json.dumps({'done':done,'total':total,'character':name},ensure_ascii=False),flush=True))
        if args.install:install(state)
        print(json.dumps({'ready':len(state['voices']),'installed':args.install}))
    except Exception as e:print(str(e).replace(api.key,'[key]'));raise SystemExit(1)

if __name__=='__main__':main()
