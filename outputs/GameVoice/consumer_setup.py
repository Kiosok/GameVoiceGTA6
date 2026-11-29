"""First-run setup. No capture, recording, synthesis or API probes on opening.

The voices step reads the account's free slots (free, read-only) only after a
key is saved; creating voices still needs the consent box and the button.
"""
from __future__ import annotations
import hashlib
import math
import os
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog
import webbrowser

import neon_theme as neon
from device_settings import settings, save_setting, output_names, ROI_LABELS
from key_store import load_key, save_key

SERVICES={'Inworld':'inworld','ElevenLabs':'elevenlabs'}
KEY_PAGES={'inworld':'https://platform.inworld.ai/',
           'elevenlabs':'https://elevenlabs.io/app/settings/api-keys'}


def setup_error(message):
    replacements={
        'Not enough custom voice capacity; nothing uploaded':'В аккаунте нет свободных слотов для голосов. Ничего не загружено.',
        'Account has no free voice slots. Nothing was uploaded.':'В аккаунте нет свободных слотов для голосов. Ничего не загружено.',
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


OCR_CAPABILITY='Language.OCR~~~ru-RU~0.0.1.0'


def powershell_path():
    # Absolute path: never run a powershell.exe found in the current folder.
    return str(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe')


def ocr_install_arguments():
    # Plain readable command (no encoded script); exit 3010 = restart needed.
    return ('-NoProfile -NonInteractive -Command "try { $result = Add-WindowsCapability -Online -Name '
            f"'{OCR_CAPABILITY}' -ErrorAction Stop; "
            'if ($result.RestartNeeded) { exit 3010 }; exit 0 } catch { exit 1 }"')


def run_elevated(program, arguments):
    """Start with the Windows administrator prompt and wait. None if the user declines."""
    import ctypes
    from ctypes import wintypes
    class ShellExecuteInfo(ctypes.Structure):
        _fields_=[('cbSize',wintypes.DWORD),('fMask',wintypes.ULONG),('hwnd',wintypes.HWND),
                  ('lpVerb',wintypes.LPCWSTR),('lpFile',wintypes.LPCWSTR),('lpParameters',wintypes.LPCWSTR),
                  ('lpDirectory',wintypes.LPCWSTR),('nShow',ctypes.c_int),('hInstApp',wintypes.HINSTANCE),
                  ('lpIDList',ctypes.c_void_p),('lpClass',wintypes.LPCWSTR),('hkeyClass',wintypes.HKEY),
                  ('dwHotKey',wintypes.DWORD),('hIcon',wintypes.HANDLE),('hProcess',wintypes.HANDLE)]
    shell32=ctypes.WinDLL('shell32',use_last_error=True);kernel32=ctypes.WinDLL('kernel32',use_last_error=True)
    shell32.ShellExecuteExW.argtypes=[ctypes.POINTER(ShellExecuteInfo)];shell32.ShellExecuteExW.restype=wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes=[wintypes.HANDLE]
    initialized=ctypes.windll.ole32.CoInitializeEx(None,0x6)>=0  # apartment thread, no OLE1 DDE
    try:
        # SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC; hidden console window.
        info=ShellExecuteInfo(cbSize=ctypes.sizeof(ShellExecuteInfo),fMask=0x140,lpVerb='runas',
                              lpFile=program,lpParameters=arguments,nShow=0)
        if not shell32.ShellExecuteExW(ctypes.byref(info)):
            error=ctypes.get_last_error()
            if error==1223:return None  # ERROR_CANCELLED: the prompt was declined
            raise ctypes.WinError(error)
        try:
            kernel32.WaitForSingleObject(info.hProcess,0xFFFFFFFF)
            code=wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(info.hProcess,ctypes.byref(code)):raise ctypes.WinError(ctypes.get_last_error())
            return code.value
        finally:kernel32.CloseHandle(info.hProcess)
    finally:
        if initialized:ctypes.windll.ole32.CoUninitialize()


def install_ocr(run=run_elevated, check=None):
    """Explicit button only: admin prompt, Windows downloads the component, re-check."""
    code=run(powershell_path(),ocr_install_arguments())
    if code is None:raise ValueError('Установка отменена: Windows не получила разрешение администратора.')
    if code not in (0,3010):
        raise ValueError(f'Windows не смогла установить русский OCR (код {code}). Проверьте интернет и попробуйте '
                         'ещё раз или добавьте русский язык вручную: «Настройки языка Windows».')
    return {'ready':bool((check or ocr_available)()),'restart':code==3010}


def asset(name):
    """Picture bundled next to GameVoice.exe, or the repository copy when run from source."""
    if getattr(sys,'frozen',False):
        base=Path(sys.executable).parent;paths=(base/'assets'/name,base/'_internal/assets'/name)
    else:paths=(Path(__file__).resolve().parents[2]/'docs/assets'/name,)
    return next((path for path in paths if path.is_file()),None)


def app_folder():
    return Path(os.environ['LOCALAPPDATA'])/'GameVoice'


def service_key_path(provider):
    return app_folder()/(provider+'-key.dpapi')


def bundled_pack():
    base=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).parent
    for path in (base/'voices',base/'_internal/voices'):
        if (path/'manifest.json').is_file():return str(path)
    return ''


def journal_root(provider, key):
    # Different credentials never reuse another account's local import journal.
    # Key rotation still reuses remote pack markers instead of creating copies.
    scope=hashlib.sha256(key.encode()).hexdigest()[:24]
    return app_folder()/'voice-pack-imports'/provider/scope


def saved_key(provider):
    key=load_key(service_key_path(provider))
    if not key:raise ValueError('Сначала сохраните ключ выбранного сервиса.')
    return key


def has_key(provider):
    try:return bool(load_key(service_key_path(provider)))
    except Exception:return False


def saved_keys_text():
    # Only says whether a key exists: no characters of a key reach the screen.
    return 'Ключи: '+' · '.join(f'{label} {"✓ сохранён" if has_key(name) else "— нет"}'
                                 for label,name in (('Inworld','inworld'),('ElevenLabs','elevenlabs')))


def preview_voices(provider, directory):
    """Free read-only check before the button: slots, voices to create, time. No uploads."""
    from voice_pack import read_pack
    pack=read_pack(directory);state_root=journal_root(provider,saved_key(provider))
    if provider=='inworld':
        from inworld_pack import API, preview
        return preview(Path(directory),state_root/(pack['pack_id']+'.json'),API())
    if provider=='elevenlabs':
        from voice_pack import PackAPI, preview_pack
        return preview_pack(directory,state_root,PackAPI())
    raise ValueError('Выберите Inworld или ElevenLabs.')


def import_voices(provider, directory, progress, cancel, plan=None):
    """Explicit UI action only; validate before contacting the selected service.

    Returns how many voices were installed; characters that did not fit into
    the free slots keep temporary voices and can be added by a later run.
    """
    from voice_pack import read_pack, PackAPI, import_pack, install_assignments
    from voice_pipeline import InstanceLock
    pack=read_pack(directory)
    state_root=journal_root(provider,saved_key(provider))
    with InstanceLock(app_folder()/'voice-pack-import.lock'):
        if provider=='inworld':
            from inworld_pack import API, migrate, install
            state=migrate(Path(directory),state_root/(pack['pack_id']+'.json'),API(),
                          progress=progress,cancel=cancel,plan=plan)
            if cancel.is_set():raise InterruptedError('Остановлено до установки назначений. Можно продолжить позже.')
            install(state)
        elif provider=='elevenlabs':
            state=import_pack(directory,state_root,PackAPI(),progress=progress,cancel=cancel,plan=plan)
            if cancel.is_set():raise InterruptedError('Остановлено до установки назначений. Можно продолжить позже.')
            install_assignments(state,app_folder())
        else:raise ValueError('Выберите Inworld или ElevenLabs.')
    return {'installed':len(state['voices']),'total':len(pack['voices']),'skipped':list(state.get('skipped',[]))}


def duration_text(seconds):
    return 'меньше минуты' if seconds<60 else f'около {math.ceil(seconds/60)} мин'


def remaining_seconds(plan, done):
    """Time for the voices still to be created after `done` processed ones."""
    from voice_pack import estimate_seconds
    create=set(plan['create'])
    return estimate_seconds(plan['provider'],sum(name in create for name in plan['order'][done:]))


def names_text(names, limit=6):
    return ', '.join(names[:limit])+(f' и ещё {len(names)-limit}' if len(names)>limit else '')


def plan_text(plan):
    """Shown before «Установить голоса»: voices to create, free slots, time."""
    if plan.get('blocked'):return setup_error(plan['blocked'])+' Можно играть на стандартных голосах.'
    total=len(plan['order'])+len(plan['skipped']);create=len(plan['create'])
    free='без ограничения' if plan['free'] is None else str(plan['free'])
    lines=[f'В пакете голосов: {total}. Будет создано: {create}. Свободных слотов в аккаунте: {free}.']
    if plan['ready']:lines.append(f'Уже есть в аккаунте и будут подключены без повторного создания: {plan["ready"]}.')
    if create:lines.append('Примерное время: '+duration_text(plan['seconds'])+
        ('. Inworld делает паузу около 32 секунд между созданиями.' if plan['provider']=='inworld' else '.'))
    if plan['skipped']:lines.append('Слотов меньше, чем голосов: сначала ставятся главные персонажи. '
        'Временные голоса пока получат: '+names_text(plan['skipped'])+'.')
    return '\n'.join(lines)


class Setup:
    def __init__(self,root,finish):
        self.root,self.finish=root,finish
        self.events=queue.Queue();self.cancel=threading.Event();self.busy=False;self.closed=False
        self.step=0;self.camera_modes={};self.detected=[];self.ocr_ready=None
        config=settings()
        root.title('GameVoice · первая настройка')
        side=min(790,root.winfo_screenwidth()-40,root.winfo_screenheight()-70)
        root.geometry(f'{side}x{side}');root.minsize(640,540)
        neon.apply(root);neon.fade_in(root)
        # Header and pages live in one frame: finishing the wizard destroys both.
        self.frame=ttk.Frame(root);self.frame.pack(fill='both',expand=True)
        self.header=neon.NeonHeader(self.frame,'GameVoice','Первая настройка',height=120,sign=False);self.header.pack(fill='x')
        content=ttk.Frame(self.frame,padding=(24,12,24,16));content.pack(fill='both',expand=True)
        ttk.Label(content,text='Бета · Windows · консоль с картой захвата',style='Muted.TLabel').pack(anchor='w',pady=(0,8))
        self.heading=tk.StringVar();ttk.Label(content,textvariable=self.heading,style='Heading.TLabel').pack(anchor='w')
        body=ttk.Frame(content);body.pack(fill='both',expand=True,pady=8)
        self.body_canvas=tk.Canvas(body,highlightthickness=0,bg=neon.NIGHT)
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
        self.status_label=ttk.Label(content,textvariable=self.status,wraplength=720,foreground=neon.WARN)
        self.status_label.pack(fill='x',pady=12,side='bottom')
        buttons=ttk.Frame(content);buttons.pack(fill='x',side='bottom')
        self.back=ttk.Button(buttons,text='Назад',command=self.previous);self.back.pack(side='left')
        self.next=ttk.Button(buttons,text='Далее',command=self.advance,style='Accent.TButton');self.next.pack(side='right')
        self.show(0);root.protocol('WM_DELETE_WINDOW',self.close)
        self.root.after(100,self.discover);self.root.after(100,self.poll)
        self.work(ocr_available,'ocr_check')

    def label(self,page,text):
        ttk.Label(page,text=text,wraplength=715).pack(anchor='w',pady=(10,4))

    def make_diagram(self,page):
        """Connection picture; scaled to the window, click opens it full size."""
        self.diagram=self.diagram_source=None;self.diagram_width=0
        path=asset('connection.png')
        if not path:return
        try:
            from PIL import Image
            with Image.open(path) as image:self.diagram_source=image.convert('RGBA')
        except Exception:return
        self.diagram_label=ttk.Label(page,cursor='hand2')
        self.diagram_label.pack(anchor='w',pady=(6,0))
        self.diagram_label.bind('<Button-1>',lambda _:os.startfile(path))
        ttk.Label(page,text='Нажмите на схему, чтобы открыть её крупнее.',style='Muted.TLabel').pack(anchor='w')
        self.fit_diagram(700)

    def fit_diagram(self,width):
        if self.diagram_source is None:return
        from PIL import Image, ImageTk
        # Capped so the card and speaker pickers stay close to the first screen.
        source=self.diagram_source;target=max(320,min(source.width,width-8,640))
        if abs(target-self.diagram_width)<8:return
        self.diagram_width=target
        resized=source.resize((target,round(source.height*target/source.width)),Image.Resampling.LANCZOS)
        self.diagram=ImageTk.PhotoImage(resized);self.diagram_label.configure(image=self.diagram)

    def make_hardware(self,config):
        page=self.pages[0]
        self.make_diagram(page)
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
        row=ttk.Frame(page);row.pack(anchor='w',fill='x')
        self.ocr_busy=False
        self.ocr_button=ttk.Button(row,text='Установить русский OCR автоматически',command=self.install_ocr,state='disabled')
        self.ocr_button.pack(side='left')
        ttk.Button(row,text='Настройки языка Windows',command=lambda:os.startfile('ms-settings:regionlanguage')).pack(side='left',padx=8)

    def install_ocr(self):
        """Explicit button: Windows asks for administrator rights, then we re-check."""
        if self.ocr_busy:return
        self.ocr_busy=True;self.ocr_button.configure(state='disabled')
        self.ocr_text.set('Устанавливаю русский OCR. Подтвердите запрос Windows на права администратора. '
                          'Загрузка компонента может занять несколько минут — не закрывайте мастер.')
        self.work(install_ocr,'ocr_installed')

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
        # Filled by a free read-only account check before the install button.
        self.plan=None;self.plan_token=0;self.install_plan=None;self.eta_deadline=None
        self.plan_info=tk.StringVar(value='Выберите папку пакета — мастер покажет, сколько голосов будет создано и сколько это займёт.')
        ttk.Label(page,textvariable=self.plan_info,wraplength=710,foreground=neon.INFO).pack(anchor='w',pady=(4,2))
        self.recheck=ttk.Button(page,text='Проверить аккаунт снова',command=self.check_plan);self.recheck.pack(anchor='w',pady=(2,6))
        self.label(page,'Загрузка создаёт голоса и занимает слоты вашего аккаунта. Если слотов меньше, чем голосов, сначала ставятся Джейсон, Лусия и персонажи с большим объёмом речи, остальным остаются временные голоса. Повторный запуск продолжает установку, сохраняя уже готовые голоса.')
        self.consent=tk.BooleanVar(value=False)
        self.label(page,'Подключайте только образцы, которые имеете право использовать и загружать в сервис.')
        self.consent_button=ttk.Checkbutton(page,text='Разрешаю загрузку образцов и создание голосов в моём аккаунте.',variable=self.consent)
        self.consent_button.pack(anchor='w',pady=8)
        row=ttk.Frame(page);row.pack(fill='x')
        self.install_button=ttk.Button(row,text='Установить голоса',command=self.install,style='Accent.TButton');self.install_button.pack(side='left')
        self.cancel_button=ttk.Button(row,text='Остановить',command=self.cancel.set,state='disabled');self.cancel_button.pack(side='left',padx=8)
        row=ttk.Frame(page);row.pack(fill='x',pady=12)
        self.progress=ttk.Progressbar(row,maximum=1);self.progress.pack(side='left',fill='x',expand=True)
        self.eta_text=tk.StringVar();ttk.Label(row,textvariable=self.eta_text,width=22,anchor='e').pack(side='left',padx=(8,0))
        self.progress_text=tk.StringVar(value='Пока не установлены. Можно начать со стандартных голосов, а пакет подключить позже.')
        ttk.Label(page,textvariable=self.progress_text,wraplength=710).pack(anchor='w')
        self.label(page,'Для персонажей, которых нет в пакете, используются временные голоса. Автоматическая запись и обучение по умолчанию выключены.')
        self.label(page,'Оригинальные образцы на английском. Новый клон может отличаться от наших уже настроенных голосов; русскую подачу проверяем отдельно.')

    def choose_pack(self):
        folder=filedialog.askdirectory(parent=self.root,title='Папка пакета с manifest.json')
        if folder:self.pack.set(folder);self.check_plan()

    def check_plan(self):
        """Free read-only: slots and already created voices. Never uploads samples."""
        if self.busy:return
        self.plan=None;self.plan_token+=1;token=self.plan_token
        provider,directory=self.provider,self.pack.get()
        if not directory:
            self.plan_info.set('Выберите папку пакета — мастер покажет, сколько голосов будет создано и сколько это займёт.');return
        if not load_key(service_key_path(provider)):
            self.plan_info.set('Сохраните ключ на шаге 2 — тогда мастер покажет свободные слоты и время установки.');return
        self.plan_info.set('Проверяю аккаунт: свободные слоты и уже созданные голоса. Это бесплатно, голоса не создаются…')
        def check():
            try:return token,preview_voices(provider,directory),''
            except Exception as exc:return token,None,str(exc)
        self.work(check,'preview')

    def set_status(self,text,error=False,good=False):
        self.status.set(text);self.status_label.configure(foreground=neon.BAD if error else neon.GOOD if good else neon.WARN)

    def show(self,step):
        for page in self.pages:page.pack_forget()
        direction=(step>self.step)-(step<self.step)
        self.step=step;self.pages[step].pack(fill='both',expand=True,pady=8)
        self.body_canvas.yview_moveto(0)
        neon.slide_in(self.body_canvas,self.body_item,direction);self.header.set_step(step,3)
        self.heading.set(('1 из 3 · Изображение и звук','2 из 3 · Сервис озвучки','3 из 3 · Голоса персонажей')[step])
        self.back.configure(state='disabled' if step==0 else 'normal')
        self.next.configure(text='Начать играть' if step==2 else 'Далее')
        if step==2:self.check_plan()

    def resize_body(self,width):
        self.body_canvas.itemconfigure(self.body_item,width=width)
        self.fit_diagram(width)
        for page in self.pages:
            for widget in page.winfo_children():
                if isinstance(widget,ttk.Label):widget.configure(wraplength=max(200,width-8))

    def previous(self):
        if not self.busy:self.show(max(0,self.step-1))

    def advance(self):
        if self.busy:return
        try:
            if self.step==0:
                if self.ocr_ready is not True:raise ValueError('Сначала установите русский OCR: кнопка «Установить русский OCR автоматически» на этой странице или настройки языка Windows.')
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
        self.recheck.configure(state='disabled');self.install_plan=self.plan;self.eta_deadline=None
        provider=self.provider;directory=self.pack.get()
        self.set_status('Проверяю пакет, доступ к аккаунту и свободные слоты…')
        def progress(done,total,name):self.events.put(('progress',(done,total,name)))
        # The import re-checks the account; its plan replaces the earlier preview.
        def plan(value):self.events.put(('plan',value))
        self.work(lambda:import_voices(provider,directory,progress,self.cancel,plan=plan),'installed')

    def unlock(self):
        self.busy=False;self.eta_deadline=None;self.eta_text.set('')
        for widget in (self.next,self.back,self.browse,self.consent_button,self.install_button,self.recheck):widget.configure(state='normal')
        self.cancel_button.configure(state='disabled')

    def update_eta(self):
        if self.eta_deadline is None:return
        text='осталось '+duration_text(max(0,self.eta_deadline-time.monotonic()))
        if self.eta_text.get()!=text:self.eta_text.set(text)

    def poll(self):
        if self.closed:return
        while True:
            try:kind,value=self.events.get_nowait()
            except queue.Empty:break
            if kind=='ocr_check':
                self.ocr_ready=value;self.ocr_button.configure(state='disabled' if value else 'normal')
                self.ocr_text.set('Русское распознавание текста Windows: готово.' if value else
                    'Нет русского распознавания текста (OCR). Нажмите «Установить русский OCR автоматически»: '
                    'Windows попросит права администратора и скачает компонент.')
            elif kind=='ocr_installed':
                self.ocr_busy=False;self.ocr_ready=value['ready']
                if value['ready']:
                    self.ocr_text.set('Русское распознавание текста Windows: готово.')
                    self.set_status('Русский OCR установлен.',good=True)
                else:
                    self.ocr_button.configure(state='normal')
                    self.ocr_text.set('Компонент установлен, но Windows ещё не подключила его. '+
                        ('Перезагрузите компьютер' if value['restart'] else 'Закройте и снова откройте GameVoice')+
                        ', затем продолжите настройку.')
            elif kind=='error:ocr_installed':
                self.ocr_busy=False;self.ocr_button.configure(state='normal')
                self.ocr_text.set('Русский OCR не установлен. Причина — в строке состояния ниже.')
                self.set_status(value[:600],error=True)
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
            elif kind=='preview':
                token,plan,error=value
                if token!=self.plan_token or self.busy:continue
                self.plan=plan
                if error:
                    for provider in SERVICES.values():
                        secret=load_key(service_key_path(provider))
                        if secret:error=error.replace(secret,'[ключ]')
                    self.plan_info.set('Не удалось проверить аккаунт: '+setup_error(error)[:400])
                else:self.plan_info.set(plan_text(plan))
            elif kind=='plan':
                self.install_plan=value;self.plan_info.set(plan_text(value))
                self.eta_deadline=time.monotonic()+remaining_seconds(value,0)
            elif kind=='progress':
                done,total,name=value;self.progress.configure(maximum=total,value=done)
                if self.install_plan:self.eta_deadline=time.monotonic()+remaining_seconds(self.install_plan,done)
                pause=' Между созданиями Inworld делает паузу около 32 секунд — установка не зависла.' if self.provider=='inworld' else ''
                self.progress_text.set(f'Готово {done} из {total} · {name}.{pause}')
            elif kind=='installed':
                self.unlock();self.progress.configure(maximum=max(1,value['installed']),value=value['installed'])
                if value['skipped']:
                    self.progress_text.set(f'Установлено голосов: {value["installed"]} из {value["total"]}. '
                        f'Временные голоса пока у {len(value["skipped"])}: {names_text(value["skipped"])}. '
                        'Освободите слоты в аккаунте и нажмите «Установить голоса» ещё раз, чтобы добавить остальных.')
                else:self.progress_text.set(f'Установлено голосов: {value["installed"]}. Можно начинать игру.')
                self.set_status('Голоса установлены и закреплены за персонажами.',good=True);self.check_plan()
            else:
                if kind=='error:installed':self.unlock()
                if kind in ('error:devices','error:modes'):self.rescan.configure(state='normal')
                # All API adapters redact keys; also redact both locally held secrets.
                for provider in SERVICES.values():
                    secret=load_key(service_key_path(provider))
                    if secret:value=value.replace(secret,'[ключ]')
                self.set_status(setup_error(value)[:600],error=True)
        self.update_eta()
        self.root.after(100,self.poll)

    def close(self):
        if self.busy:
            self.cancel.set();self.set_status('Останавливаю после текущего запроса. Уже созданные голоса останутся в аккаунте.');return
        self.closed=True;self.root.destroy()
