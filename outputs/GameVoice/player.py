"""Consumer entry point: setup, then playback; never starts the voice collector."""
import sys
import tkinter as tk
from tkinter import messagebox, ttk


def main():
    root=tk.Tk();root.withdraw()
    try:
        from consumer_setup import Setup, app_folder, service_key_path
        from device_settings import settings
        from key_store import load_key
        from voice_pipeline import InstanceLock
        with InstanceLock(app_folder()/'player.lock'):
            style=ttk.Style();style.theme_use('clam')
            style.configure('.',font=('Segoe UI',11))
            from subtitle_voice import App
            def play(provider):
                App(root,cloud=True,provider=provider,public_mode=True)
            config=settings();provider=config.get('provider','inworld')
            ready=(config.get('setup_complete') and provider in ('inworld','elevenlabs') and
                   load_key(service_key_path(provider)) and config.get('capture_device'))
            if ready and '--setup' not in sys.argv:play(provider)
            else:Setup(root,play)
            root.deiconify();root.mainloop()
    except Exception as exc:
        # Never dump a traceback or credentials into a public screenshot.
        message=str(exc)[:600]
        if message=='Обработчик голосов уже работает.':message='GameVoice уже открыт. Переключитесь на его окно.'
        messagebox.showerror('GameVoice',message,parent=root)
        root.destroy();return 1
    return 0


if __name__=='__main__':raise SystemExit(main())
