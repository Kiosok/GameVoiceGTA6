"""First-run setup. No capture, recording, synthesis or API probes on opening."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog
import webbrowser

from device_settings import settings, save_setting, output_names, ROI_LABELS
from key_store import load_key, save_key

SERVICES={'Inworld':'inworld','ElevenLabs':'elevenlabs'}
KEY_PAGES={'inworld':'https://platform.inworld.ai/',
           'elevenlabs':'https://elevenlabs.io/app/settings/api-keys'}


def setup_error(message):
    replacements={
        'Not enough custom voice capacity; nothing uploaded':'В аккаунте недостаточно свободных слотов для полного пакета. Ничего не загружено.',
        'Uncertain or missing remote clone for ':'Не удалось подтвердить уже созданный голос: ',
        '; no automatic retry':'. Проверьте голоса в аккаунте перед повтором.',
        'Remote verification incomplete':'Не все созданные голоса найдены в аккаунте. Установка назначений остановлена.',
        'Sample validation failed for ':'Сервис отклонил образец персонажа: ',
        'Incomplete clone response for ':'Сервис не подтвердил готовность голоса: ',
        'Close GameVoice and wait 30 seconds before installing assignments.':'Закройте другое рабочее окно GameVoice и подождите 30 секунд перед установкой голосов.',
        'ElevenLabs requires voice verification: ':'ElevenLabs требует подтверждения голоса: ',
        'Previous creation needs account review: ':'Нужно проверить результат прошлого создания в аккаунте: ',
        'Account needs IVC access and ':'Для аккаунта нужны доступ к клонированию IVC и ',
        ' free voice slots. Nothing was uploaded.':' свободных слотов. Ничего не загружено.',
        'Insufficient voice creation quota. Nothing was uploaded.':'Лимит создания голосов исчерпан. Ничего не загружено.',
        'timed out':'превышено время ожидания ответа сервиса',
    }
    for source,target in replacements.items():message=message.replace(source,target)
    return message


def ocr_available():
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine
    return OcrEngine.try_create_from_language(Language('ru')) is not None


def app_folder():
    return Path(os.environ['LOCALAPPDATA'])/'GameVoice'


def service_key_path(provider):
    return app_folder()/(provider+'-key.dpapi')


def bundled_pack():
    base=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).parent
    for path in (base/'voices',base/'_internal/voices'):
        if (path/'manifest.json').is_file():return str(path)
    return ''


def import_voices(provider, directory, progress, cancel):
    """Explicit UI action only; validate before contacting the selected service."""
    from voice_pack import read_pack, PackAPI, import_pack, install_assignments
    from voice_pipeline import InstanceLock
    pack=read_pack(directory)
    key=load_key(service_key_path(provider))
    if not key:raise ValueError('Сначала сохраните ключ выбранного сервиса.')
    # Different credentials never reuse another account's local import journal.
    # Key rotation still reuses remote pack markers instead of creating copies.
    scope=hashlib.sha256(key.encode()).hexdigest()[:24]
    state_root=app_folder()/'voice-pack-imports'/provider/scope
    with InstanceLock(app_folder()/'voice-pack-import.lock'):
        if provider=='inworld':
            from inworld_pack import API, migrate, install
            state=migrate(Path(directory),state_root/(pack['pack_id']+'.json'),API(),
                          progress=progress,cancel=cancel)
            if cancel.is_set():raise InterruptedError('Остановлено до установки назначений. Можно продолжить позже.')
            install(state)
        elif provider=='elevenlabs':
            state=import_pack(directory,state_root,PackAPI(),progress=progress,cancel=cancel)
            if cancel.is_set():raise InterruptedError('Остановлено до установки назначений. Можно продолжить позже.')
            install_assignments(state,app_folder())
        else:raise ValueError('Выберите Inworld или ElevenLabs.')
    return len(pack['voices'])


class Setup:
    def __init__(self,root,finish):
        self.root,self.finish=root,finish
        self.events=queue.Queue();self.cancel=threading.Event();self.busy=False;self.closed=False
        self.step=0;self.camera_modes={};self.detected=[];self.ocr_ready=None
        config=settings()
        root.title('GameVoice · первая настройка')
        root.geometry(f'{min(790,root.winfo_screenwidth()-40)}x{min(760,root.winfo_screenheight()-70)}');root.minsize(680,540)
        root.configure(bg='#f5f7fb')
        style=ttk.Style()
        for kind in ('TFrame','TLabel','TCheckbutton'):
            style.configure(kind,background='#f5f7fb',foreground='#182b40',font=('Segoe UI',11))
        style.configure('TButton',font=('Segoe UI',11),padding=6)
        self.frame=ttk.Frame(root,padding=24);self.frame.pack(fill='both',expand=True)
        ttk.Label(self.frame,text='Настроим GameVoice',font=('Segoe UI',23,'bold')).pack(anchor='w')
        ttk.Label(self.frame,text='Бета · Windows · консоль с картой захвата',font=('Segoe UI',11)).pack(anchor='w',pady=(4,14))
        self.heading=tk.StringVar();ttk.Label(self.frame,textvariable=self.heading,font=('Segoe UI',14,'bold')).pack(anchor='w')
        body=ttk.Frame(self.frame);body.pack(fill='both',expand=True,pady=8)
        self.body_canvas=tk.Canvas(body,highlightthickness=0,bg='#f5f7fb')
        scroll=ttk.Scrollbar(body,orient='vertical',command=self.body_canvas.yview)
        scroll.pack(side='right',fill='y');self.body_canvas.pack(side='left',fill='both',expand=True)
        self.body_canvas.configure(yscrollcommand=scroll.set)
        self.root.bind('<MouseWheel>',lambda event:self.body_canvas.yview_scroll(-int(event.delta/120),'units') if not self.closed else None)
        inner=ttk.Frame(self.body_canvas)
        self.body_item=self.body_canvas.create_window(0,0,window=inner,anchor='nw')
        inner.bind('<Configure>',lambda _:self.body_canvas.configure(scrollregion=self.body_canvas.bbox('all')))
        self.body_canvas.bind('<Configure>',lambda event:self.resize_body(event.width))
        self.pages=[]
        for _ in range(3):self.pages.append(ttk.Frame(inner))
        self.make_hardware(config);self.make_service(config);self.make_voices()
        self.status=tk.StringVar(value='Подключите карту по USB и включите русские субтитры с именами и фоном.')
        self.status_label=ttk.Label(self.frame,textvariable=self.status,wraplength=720,foreground='#a56500')
        self.status_label.pack(fill='x',pady=12,side='bottom')
        buttons=ttk.Frame(self.frame);buttons.pack(fill='x',side='bottom')
        self.back=ttk.Button(buttons,text='Назад',command=self.previous);self.back.pack(side='left')
        self.next=ttk.Button(buttons,text='Далее',command=self.advance);self.next.pack(side='right')
        self.show(0);root.protocol('WM_DELETE_WINDOW',self.close)
        self.root.after(100,self.discover);self.root.after(100,self.poll)
        self.work(ocr_available,'ocr_check')

    def label(self,page,text):
        ttk.Label(page,text=text,wraplength=715).pack(anchor='w',pady=(10,4))

    def make_hardware(self,config):
        page=self.pages[0]
        self.label(page,'1. Консоль → HDMI IN карты. HDMI OUT карты → телевизор. USB карты → компьютер.')
        self.label(page,'Играете на телевизоре. Русская речь звучит из колонок или наушников компьютера.')
        self.label(page,'Карта захвата')
        row=ttk.Frame(page);row.pack(fill='x')
        self.camera=tk.StringVar(value=config.get('capture_device',''))
        self.camera_picker=ttk.Combobox(row,textvariable=self.camera,state='readonly',width=48)
        self.camera_picker.pack(side='left',fill='x',expand=True)
        self.camera_picker.bind('<<ComboboxSelected>>',lambda _:self.discover_modes())
        self.rescan=ttk.Button(row,text='Обновить',command=self.discover);self.rescan.pack(side='left',padx=8)
        self.label(page,'Режим карты (предпочтительно 1280×720, 30 кадров/с)')
        self.mode=tk.StringVar()
        self.mode_picker=ttk.Combobox(page,textvariable=self.mode,state='readonly',width=62);self.mode_picker.pack(fill='x')
        self.label(page,'Колонки или наушники для русской озвучки')
        self.output=tk.StringVar(value=config.get('output','') or 'Как в Windows')
        try:outputs=output_names()
        except Exception:outputs=[]
        ttk.Combobox(page,textvariable=self.output,values=('Как в Windows',*outputs),state='readonly').pack(fill='x')
        self.label(page,'Размер субтитров в игре')
        self.roi=tk.StringVar(value=ROI_LABELS.get(config.get('roi_profile'),'Средние'))
        ttk.Combobox(page,textvariable=self.roi,values=tuple(ROI_LABELS.values()),state='readonly').pack(fill='x')
        self.label(page,'Если изображения нет: закройте OBS/камеры, проверьте HDMI IN и отключите HDCP в настройках PS5 для захвата игры.')
        self.ocr_text=tk.StringVar(value='Проверяю русское распознавание текста Windows…')
        ttk.Label(page,textvariable=self.ocr_text,wraplength=710).pack(anchor='w',pady=8)
        ttk.Button(page,text='Настройки языка Windows',command=lambda:os.startfile('ms-settings:regionlanguage')).pack(anchor='w')

    def make_service(self,config):
        page=self.pages[1]
        self.label(page,'Выберите сервис озвучки. Нужны его собственный API-ключ и баланс; подписка ChatGPT не подходит.')
        self.service=tk.StringVar(value='ElevenLabs' if config.get('provider')=='elevenlabs' else 'Inworld')
        picker=ttk.Combobox(page,textvariable=self.service,values=tuple(SERVICES),state='readonly')
        picker.pack(fill='x');picker.bind('<<ComboboxSelected>>',lambda _:self.key_hint())
        ttk.Button(page,text='Открыть сайт выбранного сервиса',command=lambda:webbrowser.open(KEY_PAGES[self.provider])).pack(anchor='w',pady=10)
        self.label(page,'API-ключ (вставьте целиком)')
        self.key=tk.StringVar()
        ttk.Entry(page,textvariable=self.key,show='●').pack(fill='x')
        self.key_state=tk.StringVar();ttk.Label(page,textvariable=self.key_state,wraplength=710).pack(anchor='w',pady=6)
        self.label(page,'Ключ защищается Windows и сохраняется только на этом компьютере для вашего пользователя.')
        self.label(page,'Inworld: ключ с правами чтения и создания голосов. ElevenLabs: Text to Speech, Voices Read/Write и User Read для установки пакета.')
        self.label(page,'При игре в сервис отправляется текст субтитров. Синтез расходует ваш баланс. Сохранение ключа не запускает синтез или платную проверку связи.')
        self.key_hint()

    @property
    def provider(self):return SERVICES[self.service.get()]

    def key_hint(self):
        self.key.set('')
        self.key_state.set('Ключ уже сохранён. Оставьте поле пустым, чтобы использовать его.' if load_key(service_key_path(self.provider)) else 'Ключ пока не сохранён.')

    def make_voices(self):
        page=self.pages[2]
        self.label(page,'Готовые голоса персонажей')
        self.label(page,'Программа загружает подготовленные образцы в ваш аккаунт один раз и назначает голоса по именам персонажей. Записывать миссии заново не требуется.')
        self.pack=tk.StringVar(value=bundled_pack())
        row=ttk.Frame(page);row.pack(fill='x',pady=8)
        ttk.Entry(row,textvariable=self.pack,state='readonly').pack(side='left',fill='x',expand=True)
        self.browse=ttk.Button(row,text='Выбрать папку пакета…',command=self.choose_pack);self.browse.pack(side='left',padx=6)
        self.label(page,'Загрузка создаёт голоса и занимает слоты вашего аккаунта. Лимит проверяется до создания. Повторный запуск продолжает установку, сохраняя уже готовые голоса.')
        self.consent=tk.BooleanVar(value=False)
        self.label(page,'Подключайте только образцы, которые имеете право использовать и загружать в сервис.')
        self.consent_button=ttk.Checkbutton(page,text='Разрешаю загрузку образцов и создание голосов в моём аккаунте.',variable=self.consent)
        self.consent_button.pack(anchor='w',pady=8)
        row=ttk.Frame(page);row.pack(fill='x')
        self.install_button=ttk.Button(row,text='Установить голоса',command=self.install);self.install_button.pack(side='left')
        self.cancel_button=ttk.Button(row,text='Остановить',command=self.cancel.set,state='disabled');self.cancel_button.pack(side='left',padx=8)
        self.progress=ttk.Progressbar(page,maximum=1);self.progress.pack(fill='x',pady=12)
        self.progress_text=tk.StringVar(value='Пока не установлены. Можно начать со стандартных голосов, а пакет подключить позже.')
        ttk.Label(page,textvariable=self.progress_text,wraplength=710).pack(anchor='w')
        self.label(page,'Для персонажей, которых нет в пакете, используются временные голоса. Автоматическая запись и обучение по умолчанию выключены.')
        self.label(page,'Оригинальные образцы на английском. Новый клон может отличаться от наших уже настроенных голосов; русскую подачу проверяем отдельно.')

    def choose_pack(self):
        folder=filedialog.askdirectory(parent=self.root,title='Папка пакета с manifest.json')
        if folder:self.pack.set(folder)

    def set_status(self,text,error=False,good=False):
        self.status.set(text);self.status_label.configure(foreground='#b42318' if error else '#15805b' if good else '#a56500')

    def show(self,step):
        for page in self.pages:page.pack_forget()
        self.step=step;self.pages[step].pack(fill='both',expand=True,pady=8)
        self.body_canvas.yview_moveto(0)
        self.heading.set(('1 из 3 · Изображение и звук','2 из 3 · Сервис озвучки','3 из 3 · Голоса персонажей')[step])
        self.back.configure(state='disabled' if step==0 else 'normal')
        self.next.configure(text='Начать играть' if step==2 else 'Далее')

    def resize_body(self,width):
        self.body_canvas.itemconfigure(self.body_item,width=width)
        for page in self.pages:
            for widget in page.winfo_children():
                if isinstance(widget,ttk.Label):widget.configure(wraplength=max(200,width-8))

    def previous(self):
        if not self.busy:self.show(max(0,self.step-1))

    def advance(self):
        if self.busy:return
        try:
            if self.step==0:
                if self.ocr_ready is not True:raise ValueError('Сначала установите русский компонент OCR в настройках языка Windows. После установки перезапустите GameVoice.')
                if self.camera.get() not in self.detected or self.mode.get() not in self.camera_modes:
                    raise ValueError('Выберите найденную карту и поддерживаемый режим. Если список пуст, проверьте подключение и нажмите «Обновить».')
                from device_settings import write_settings
                data=settings();data.update(capture_device=self.camera.get(),capture_mode=self.camera_modes[self.mode.get()],
                    output='' if self.output.get()=='Как в Windows' else self.output.get(),
                    roi_profile=next(k for k,v in ROI_LABELS.items() if v==self.roi.get()))
                write_settings(data)
            elif self.step==1:
                new_key=self.key.get().strip();old_key=load_key(service_key_path(self.provider))
                if not new_key and not old_key:raise ValueError('Вставьте API-ключ выбранного сервиса.')
                if new_key:
                    # Preserve old assignments for recovery, but never send their IDs
                    # to a newly connected account.
                    if old_key and new_key!=old_key:
                        from datetime import datetime
                        for suffix in ('voices','catalog'):
                            path=app_folder()/(self.provider+'-'+suffix+'.json')
                            if path.exists():path.replace(path.with_suffix('.before-key-'+datetime.now().strftime('%Y%m%d%H%M%S')+'.json'))
                    save_key(new_key,service_key_path(self.provider));self.key.set('')
                save_setting('provider',self.provider)
            else:
                save_setting('setup_complete',True)
                self.closed=True;self.frame.destroy();self.finish(self.provider);return
            self.show(self.step+1);self.set_status('Настройки сохранены локально.',good=True)
        except Exception as exc:self.set_status(str(exc),error=True)

    def work(self,fn,kind):
        def run():
            try:self.events.put((kind,fn()))
            except Exception as exc:self.events.put(('error:'+kind,str(exc)))
        threading.Thread(target=run,daemon=True).start()

    def discover(self):
        if self.busy:return
        from capture_settings import devices
        self.camera_modes={};self.mode.set('');self.rescan.configure(state='disabled')
        self.set_status('Ищу подключённые видеоустройства…');self.work(devices,'devices')

    def discover_modes(self):
        from capture_settings import modes
        device=self.camera.get();self.camera_modes={};self.mode.set('');self.mode_picker.configure(values=())
        self.set_status('Проверяю режимы карты…')
        self.work(lambda:(device,modes(device)),'modes')

    def install(self):
        if self.busy:return
        if not self.consent.get():self.set_status('Подтвердите загрузку образцов в выбранный сервис.',error=True);return
        if not self.pack.get():self.set_status('Выберите папку готового пакета голосов.',error=True);return
        self.busy=True;self.cancel.clear();self.next.configure(state='disabled');self.back.configure(state='disabled')
        self.browse.configure(state='disabled');self.consent_button.configure(state='disabled')
        self.install_button.configure(state='disabled');self.cancel_button.configure(state='normal')
        provider=self.provider;directory=self.pack.get()
        self.set_status('Проверяю пакет, доступ к аккаунту и свободные слоты…')
        def progress(done,total,name):self.events.put(('progress',(done,total,name)))
        self.work(lambda:import_voices(provider,directory,progress,self.cancel),'installed')

    def unlock(self):
        self.busy=False
        for widget in (self.next,self.back,self.browse,self.consent_button,self.install_button):widget.configure(state='normal')
        self.cancel_button.configure(state='disabled')

    def poll(self):
        if self.closed:return
        while True:
            try:kind,value=self.events.get_nowait()
            except queue.Empty:break
            if kind=='ocr_check':
                self.ocr_ready=value
                self.ocr_text.set('Русское распознавание текста Windows: готово.' if value else 'Нет русского OCR. Добавьте русский язык и компонент распознавания текста в Windows, затем перезапустите программу.')
            elif kind=='devices':
                self.rescan.configure(state='normal');self.detected=value;self.camera_picker.configure(values=value)
                if value:
                    if self.camera.get() not in value:self.camera.set(next((v for v in value if 'usb3.0' in v.lower()),value[0]))
                    self.discover_modes()
                else:self.set_status('Карта не найдена. Подключите её по USB и нажмите «Обновить».',error=True)
            elif kind=='modes':
                device,items=value
                if device!=self.camera.get():continue
                from capture_settings import mode_label
                self.camera_modes={mode_label(m):m for m in items};self.mode_picker.configure(values=tuple(self.camera_modes))
                if items:
                    saved=settings().get('capture_mode');chosen=next((m for m in items if m==saved),items[0])
                    self.mode.set(mode_label(chosen));self.set_status('Карта найдена. Выберите колонки и нажмите «Далее».',good=True)
                else:self.set_status('Нет подходящего MJPEG/YUYV/NV12 режима. Закройте OBS и другие программы захвата и обновите список.',error=True)
            elif kind=='progress':
                done,total,name=value;self.progress.configure(maximum=total,value=done)
                self.progress_text.set(f'Готово {done} из {total} · {name}. Между созданиями возможна пауза по лимиту сервиса.')
            elif kind=='installed':
                self.unlock();self.progress_text.set(f'Установлено голосов: {value}. Можно начинать игру.')
                self.set_status('Голоса установлены и закреплены за персонажами.',good=True)
            else:
                if kind=='error:installed':self.unlock()
                if kind in ('error:devices','error:modes'):self.rescan.configure(state='normal')
                # All API adapters redact keys; also redact both locally held secrets.
                for provider in SERVICES.values():
                    secret=load_key(service_key_path(provider))
                    if secret:value=value.replace(secret,'[ключ]')
                self.set_status(setup_error(value)[:600],error=True)
        self.root.after(100,self.poll)

    def close(self):
        if self.busy:
            self.cancel.set();self.set_status('Останавливаю после текущего запроса. Уже созданные голоса останутся в аккаунте.');return
        self.closed=True;self.root.destroy()
