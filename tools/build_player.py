"""Build a curated Windows player, portable ZIP and optional per-user installer.

Runtime is an explicitly prepared directory: bin/ffmpeg.exe and licenses/.
No files from the author's settings, recordings or installed application are
copied. Voice references are included only with --voice-pack.
"""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'outputs/GameVoice'))


def prepare_assets(target,runtime,voice_pack=None):
    if not (runtime/'bin/ffmpeg.exe').is_file():raise ValueError('Runtime must contain bin/ffmpeg.exe')
    if not (runtime/'licenses').is_dir() or not any((runtime/'licenses').rglob('*')):
        raise ValueError('Runtime must contain its license and source information in licenses/')
    shutil.copytree(runtime/'bin',target/'bin')
    shutil.copytree(runtime/'licenses',target/'licenses/ffmpeg')
    if voice_pack:
        from voice_pack import read_pack
        manifest=read_pack(voice_pack)
        (target/'voices').mkdir()
        shutil.copyfile(voice_pack/'manifest.json',target/'voices/manifest.json')
        for voice in manifest['voices']:
            for sample in voice['samples']:
                path=Path(sample['path']);destination=target/'voices'/path
                destination.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(voice_pack/path,destination)
    (target/'licenses/python-packages').mkdir(parents=True)
    for dist in importlib.metadata.distributions():
        name=dist.metadata.get('Name','package')
        # Copy declared license documents, not site-packages or user data.
        for entry in dist.files or []:
            if '.dist-info' not in str(entry) or not any(x in entry.name.upper() for x in ('LICENSE','COPYING','NOTICE')):continue
            source=Path(dist.locate_file(entry))
            if source.is_file():
                destination=target/'licenses/python-packages'/name/entry.name
                destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,destination)
    shutil.copyfile(ROOT/'docs/assets/connection.svg',target/'Подключение.svg')
    # Shown on the first setup page; regenerate with tools/render_connection_png.py.
    (target/'assets').mkdir(exist_ok=True)
    shutil.copyfile(ROOT/'docs/assets/connection.png',target/'assets/connection.png')
    # Window icon; regenerate with tools/render_icon.py.
    shutil.copyfile(ROOT/'docs/assets/icon.ico',target/'assets/icon.ico')
    (target/'Начните здесь.txt').write_text(
        'GameVoice · бета\n\nЗапустите GameVoice.exe.\n'
        '1. Подключите всё по схеме в мастере, выберите карту захвата, режим и колонки.\n'
        '   Нет русского OCR — нажмите «Установить русский OCR автоматически».\n'
        '2. Вставьте личный ключ Inworld или ElevenLabs.\n'
        '3. Установите готовые голоса или начните со стандартных.\n'
        '   Мастер заранее покажет число голосов, свободные слоты и время.\n'
        '4. В игре включите русские субтитры, имена и фон.\n'
        '5. Включите «Озвучивать субтитры».\n\n'
        'Видео по умолчанию скрыто. «Показать видео» раскрывает изображение.\n'
        'Распознавание и озвучка продолжаются при скрытом видео.\n\n'
        'Синтез расходует баланс выбранного сервиса.\n'
        'Подробности и помощь:\n'
        'https://github.com/Kiosok/GameVoiceGTA6\n'
        'Запись и сбор образцов автоматически не запускаются.\n',encoding='utf8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime',type=Path,required=True)
    parser.add_argument('--voice-pack',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--version',default='0.2.0-beta.1')
    parser.add_argument('--iscc',type=Path)
    args=parser.parse_args()
    import re
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.]+)?',args.version):parser.error('Invalid version')
    if args.output.exists():parser.error('Output must be a new directory')
    args.output=args.output.resolve();args.runtime=args.runtime.resolve()
    args.output.mkdir(parents=True)
    subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--onedir','--windowed',
        '--name','GameVoice','--icon',str(ROOT/'docs/assets/icon.ico'),
        '--collect-submodules','winrt','--paths',str(ROOT/'outputs/GameVoice'),
        '--distpath',str(args.output/'dist'),'--workpath',str(args.output/'build'),
        '--specpath',str(args.output),str(ROOT/'outputs/GameVoice/player.py')],check=True,cwd=ROOT)
    payload=args.output/'dist/GameVoice'
    prepare_assets(payload,args.runtime,args.voice_pack)
    zip_path=Path(shutil.make_archive(str(args.output/('GameVoice-'+args.version+'-Windows-x64')), 'zip',args.output/'dist'))
    artifacts=[zip_path]
    if args.iscc:
        subprocess.run([str(args.iscc.resolve()),'/Qp','/DAppVersion='+args.version,
            '/DPayloadDir='+str(payload),'/O'+str(args.output),
            str(ROOT/'packaging/GameVoice.iss')],check=True)
        artifacts.extend(args.output.glob('GameVoice-Setup-*.exe'))
    (args.output/'SHA256SUMS.txt').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in artifacts),encoding='ascii')
    print(json.dumps({'artifacts':[str(p) for p in artifacts]},ensure_ascii=False))


if __name__=='__main__':main()
