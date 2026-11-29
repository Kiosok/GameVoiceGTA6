"""Draw the README screenshots: the setup wizard and the player window in play.

Runs on a temporary LOCALAPPDATA with the network blocked and the capture card
never opened: no paid requests, no real keys, the author's settings untouched.
The dialogue lines are written for the picture, they are not game quotes.

    work/venv/Scripts/python.exe tools/render_screenshot.py
"""
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'outputs/GameVoice'))
ASSETS=ROOT/'docs/assets'
CARD='USB3.0 Video'
MODE={'width':1280,'height':720,'fps':30,'codec':'mjpeg'}
LINES=(('Лусия','Держись ближе. На этой улице вечно пробки.'),
       ('Джейсон','Знаю. Через два квартала свернём к пляжу.'),
       ('Лусия','Только не гони. Лишнее внимание нам сегодня ни к чему.'),
       ('Джейсон','Расслабься, я еду как пенсионер в воскресенье.'),
       ('Брайан','Опять без звонка? Ладно, заходите, пока никто не видит.'),
       ('Джейсон','Мы ненадолго. Нужна лодка до утра.'),
       ('Брайан','Лодка — не велосипед. Кто вернёт её целой?'),
       ('Лусия','Я верну. Ты же меня знаешь.'),
       ('Брайан','Потому и спрашиваю. Ключи на гвозде у двери.'),
       ('Джейсон','Спасибо, Брайан. С нас ужин.'),
       ('Брайан','С вас бензин. Ужин я сам себе куплю.'))


def offline_connect(sock,address):
    raise RuntimeError('Сеть отключена при подготовке скриншота')


def rounded(image,radius=14):
    from PIL import Image,ImageDraw
    mask=Image.new('L',image.size,0)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,image.width-1,image.height-1),radius,fill=255)
    result=image.convert('RGBA');result.putalpha(mask);return result


def new_root():
    import tkinter as tk
    from tkinter import ttk
    root=tk.Tk()
    style=ttk.Style();style.theme_use('clam');style.configure('.',font=('Segoe UI',11))
    return root


def shoot(root,name,delay,before=None,radius=14):
    """Grab only the window's own pixels, after the fade-in has finished."""
    from PIL import ImageGrab
    root.attributes('-topmost',True);root.lift()
    def grab():
        root.update()
        image=ImageGrab.grab(window=int(root.wm_frame(),16))
        (rounded(image,radius) if radius else image).save(ASSETS/name,optimize=True)
        print(f'docs/assets/{name}',image.size)
        if before:before()
        root.destroy()
    root.after(delay,grab);root.mainloop()


def banner(name,width,height,subtitle,title_size,subtitle_size,note='',left=40):
    """README banner and link preview: the app's own sunset header, frozen."""
    import neon_theme as neon
    root=new_root();root.geometry(f'{width}x{height}');root.configure(bg=neon.SHADE)
    header=neon.NeonHeader(root,'GameVoice',subtitle,height=height,sign=False)
    header.title_font=neon.font('Segoe Script',size=title_size,weight='bold')
    header.subtitle_font=neon.font('Bahnschrift SemiBold','Segoe UI Semibold',size=subtitle_size)
    header.pack(fill='both',expand=True)
    def layout():
        # Wider margin than the app header; the tagline sits right under the title.
        header.set_motion(False)
        texts=[i for i in header.find_all() if header.type(i)=='text' and header.itemcget(i,'state')!='hidden'
               and header.itemcget(i,'text')]
        title=[i for i in texts if header.itemcget(i,'text')=='GameVoice']
        tagline=[i for i in texts if i not in title]
        for item in texts:header.move(item,left-22,0)
        shift=header.bbox(title[-1])[3]+round(height*.02)-header.bbox(tagline[-1])[1]
        for item in tagline:header.move(item,0,shift)
        if note:
            header.create_text(left+2,header.bbox(tagline[-1])[3]+round(height*.04),text=note,anchor='nw',
                               fill=neon.TEXT,font=neon.font('Segoe UI Semibold',size=round(subtitle_size*.85)))
    root.after(600,layout)
    shoot(root,name,1200,radius=0,before=header.stop)


def setup_wizard():
    import consumer_setup
    root=new_root()
    with patch('capture_settings.devices',return_value=[CARD]), \
         patch('capture_settings.modes',return_value=[MODE]), \
         patch('consumer_setup.ocr_available',return_value=True):
        wizard=consumer_setup.Setup(root,lambda provider:None)
        shoot(root,'screenshot-setup.png',2200,before=lambda:setattr(wizard,'closed',True))


def player_window():
    import subtitle_voice
    from consumer_setup import service_key_path
    from device_settings import write_settings
    from inworld_speech import MODEL_LABELS
    from key_store import save_key
    # A placeholder in the temporary folder, so the window shows a saved key.
    save_key('demo-placeholder-not-a-key',service_key_path('inworld'))
    write_settings({'provider':'inworld','setup_complete':True,'capture_device':CARD,'capture_mode':MODE,
                    'preview_visible':False,'speech_volume':85})
    root=new_root()
    with patch.object(subtitle_voice.Observer,'start',lambda self:None):
        app=subtitle_voice.App(root,cloud=True,provider='inworld',public_mode=True)
    app.voice.set(True);app.header.set_live(True)
    app.health.provider='Inworld '+MODEL_LABELS[app.model_id].split(' — ')[0]
    app.health.event('speech_enabled',True);app.health.event('synthesis',None)
    app.status.set('Читаю и озвучиваю русские субтитры')
    app.text.configure(state='normal')
    for number,(speaker,line) in enumerate(LINES,1):
        app.text.insert('end',f'{speaker}: {line}\n',f'fresh{number}')
    app.text.configure(state='disabled')
    # The newest line is caught mid-glow, as it looks right after recognition.
    root.after(1900,lambda:subtitle_voice.neon.flash(app.text,f'fresh{len(LINES)}'))
    def stop():app.closed=True;app.speech.close()
    shoot(root,'screenshot-player.png',2050,before=stop)


def main():
    with tempfile.TemporaryDirectory(prefix='gamevoice-screenshot-') as temporary, \
         patch('socket.socket.connect',new=offline_connect):
        os.environ['LOCALAPPDATA']=temporary
        (Path(temporary)/'GameVoice').mkdir()
        banner('banner.png',1280,300,'Субтитры → голоса персонажей',64,19)
        banner('social-preview.png',1280,640,'Русская озвучка субтитров',64,19,
               'Консоль → карта захвата → Windows\nГолоса Inworld или ElevenLabs',left=64)
        setup_wizard();player_window()
        # Close Windows log handles before the temporary folder is removed.
        import logging;logging.shutdown()


if __name__=='__main__':main()
