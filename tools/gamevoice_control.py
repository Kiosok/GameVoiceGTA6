"""Local Windows controls for this configured GameVoice checkout."""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import wave

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'outputs/GameVoice'))
from voice_pipeline import InstanceLock, atomic_json, load
from voice_samples import active_session

LOCAL = Path(os.environ['LOCALAPPDATA']) / 'GameVoice'
PYTHON = BASE / 'work/venv/Scripts/python.exe'
APP = BASE / 'outputs/GameVoice/GameVoice-ElevenLabs.exe'
HIDDEN = 0x08000000


def powershell(code):
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', code],
        capture_output=True, encoding='utf-8-sig', errors='replace', creationflags=HIDDEN, check=True)
    return result.stdout.strip()


def processes():
    data = powershell("[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new(); "
        "@(Get-CimInstance Win32_Process | Where-Object { $_.Name -like '*python*' -or "
        "$_.Name -eq 'GameVoice-ElevenLabs.exe' } | "
        "Select-Object ProcessId,ParentProcessId,ExecutablePath,CommandLine) | ConvertTo-Json -Compress")
    result = json.loads(data) if data else []
    return result if isinstance(result, list) else [result]


def same_path(a, b):
    return bool(a) and Path(a).resolve() == Path(b).resolve()


def command_args(command):
    if not command:
        return []
    count = ctypes.c_int()
    split = ctypes.windll.shell32.CommandLineToArgvW
    split.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    split.restype = ctypes.POINTER(wintypes.LPWSTR)
    values = split(command, ctypes.byref(count))
    if not values:
        return []
    try:
        return [values[i] for i in range(count.value)]
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = ctypes.c_void_p
        free(ctypes.cast(values, ctypes.c_void_p))


def owns_script(process, script, root=None):
    args = command_args(process.get('CommandLine'))
    # Only the interpreter's script argument counts, never a path in arbitrary data.
    if len(args) < 2 or not same_path(args[1], BASE / 'work' / script):
        return False
    if root is not None:
        try:
            index = args.index('--root')
            return same_path(args[index + 1], root)
        except (ValueError, IndexError):
            return False
    return True


def run_launcher(name):
    result = subprocess.run([str(PYTHON), str(BASE / 'work' / name)], cwd=BASE,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=HIDDEN)
    if result.returncode:
        raise RuntimeError(result.stdout.decode('utf8', errors='replace').strip())


def config():
    value = load(LOCAL / 'pipeline-config.json', {})
    if not value.get('root'):
        raise RuntimeError('Автообработка ещё не настроена: отсутствует pipeline-config.json.')
    return value


def open_app():
    if any(same_path(p.get('ExecutablePath'), APP) for p in processes()):
        print('Приложение уже открыто.')
        return
    if not APP.is_file():
        raise RuntimeError('Не найдено приложение: ' + str(APP))
    subprocess.Popen([str(APP)], cwd=BASE)
    print('Приложение открыто. Выбери Inworld и включи «Озвучивать субтитры».')


def start():
    value = config()
    value['enabled'] = True
    atomic_json(LOCAL / 'pipeline-config.json', value)
    (Path(value['root']) / 'STOP').unlink(missing_ok=True)
    # Never clear STOP on an old session: a new session has its own directory.
    if active_session() is None:
        run_launcher('start_continuous_collection.py')
    else:
        print('Запись уже идёт; второй захват не запущен.')
    run_launcher('start_voice_pipeline.py')
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        state = load(LOCAL / 'pipeline-status.json', {})
        if state.get('state') not in (None, 'stopped', 'paused') and time.time() - state.get('updated_unix', 0) < 10:
            break
        time.sleep(.3)
    else:
        raise RuntimeError('Запись включена, но запуск обработчика не подтверждён. Выполни status.')
    open_app()
    status()


def stop_recording():
    current = active_session()
    if current is None:
        pointer = BASE / 'work/current-sample-session.txt'
        current = Path(pointer.read_text(encoding='utf-8-sig').strip()) if pointer.exists() else None
    if current is None:
        print('Активной записи нет.')
        return
    current = Path(current)
    (current / 'STOP').write_text('User requested recording stop.\n', encoding='utf8')
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        state = load(current / 'status.json', {})
        if state.get('state') in ('finished', 'error'):
            break
        time.sleep(.2)
    else:
        raise RuntimeError('Остановка захвата пока не подтверждена. Не выключай компьютер; выполни status.')
    # Validate the header only after the recorder has closed the file.
    files = sorted(current.glob('audio-*.wav'))
    if files:
        latest = files[-1]
        with wave.open(str(latest), 'rb') as audio:
            payload = audio.getnframes() * audio.getsampwidth() * audio.getnchannels()
            if payload != latest.stat().st_size - 44:
                raise RuntimeError('Размер последнего WAV не совпадает с заголовком: ' + str(latest))
    if state.get('error'):
        raise RuntimeError('Запись завершена с ошибкой: ' + str(state['error']))
    print('Запись остановлена. Последний WAV сохранён и проверен.')


def stop_all():
    stop_recording()
    value = config()
    value['enabled'] = False
    atomic_json(LOCAL / 'pipeline-config.json', value)
    root = Path(value['root'])
    (root / 'STOP').write_text('User requested full stop.\n', encoding='utf8')
    deadline = time.monotonic() + 35
    while any(owns_script(p, 'pipeline_daemon.py') for p in processes()):
        if time.monotonic() >= deadline:
            raise RuntimeError('Обработчик ещё завершает текущую операцию. Повтори stop перед выключением ПК.')
        time.sleep(1)
    # The older daemon may leave its processing subprocess alive after STOP.
    # Match this checkout AND configured bank; unrelated Python apps are excluded.
    children = [p for p in processes() if owns_script(p, 'pipeline_jobs.py', root)]
    child_ids = {p['ProcessId'] for p in children}
    for child in children:
        if child['ParentProcessId'] in child_ids:
            continue
        # Re-read before killing to avoid acting on a reused PID.
        fresh = next((p for p in processes() if p['ProcessId'] == child['ProcessId']), None)
        if fresh and owns_script(fresh, 'pipeline_jobs.py', root):
            subprocess.run(['taskkill.exe', '/PID', str(fresh['ProcessId']), '/T', '/F'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN)
    if any(owns_script(p, 'pipeline_jobs.py', root) for p in processes()):
        raise RuntimeError('Остановка фоновой обработки не подтверждена. Повтори stop.')
    # An interrupted job stays durable in SQLite and is picked up by the next start.
    for app in [p for p in processes() if same_path(p.get('ExecutablePath'), APP)]:
        powershell(f'$p = Get-Process -Id {int(app["ProcessId"])} -ErrorAction SilentlyContinue; '
            'if ($p) { [void]$p.CloseMainWindow() }')
    deadline = time.monotonic() + 15
    while any(same_path(p.get('ExecutablePath'), APP) for p in processes()):
        if time.monotonic() >= deadline:
            raise RuntimeError('Запись и обработка остановлены; окно приложения ещё закрывается.')
        time.sleep(.5)
    print('Всё остановлено: запись, обработка и приложение. Очередь и образцы сохранены.')


def status():
    active = active_session()
    recording = load(Path(active) / 'status.json', {}) if active else {}
    print('Запись: ' + ('идёт' if active else 'остановлена'))
    if active:
        print(f'Папка: {active}\nЗаписано: {recording.get("seconds", 0):.1f} с; частей: {recording.get("segments", 0)}')
    state = load(LOCAL / 'pipeline-status.json', {})
    fresh = time.time() - state.get('updated_unix', 0) < 25
    print('Обработка: ' + (state.get('state', 'не запущена') if fresh else 'не запущена / статус устарел'))
    jobs = state.get('jobs', {})
    print(f'Частей обработано: {jobs.get("done", 0)}; на повтор: {jobs.get("retry", 0)}')
    for message in state.get('errors', {}).values():
        print('Замечание обработчика: ' + str(message))


def main():
    parser = argparse.ArgumentParser(description='GameVoice: app / start / pause / stop / status')
    parser.add_argument('action', choices=['app', 'start', 'pause', 'stop', 'status'])
    args = parser.parse_args()
    try:
        with InstanceLock(LOCAL / 'control.lock'):
            {'app': open_app, 'start': start, 'pause': stop_recording, 'stop': stop_all, 'status': status}[args.action]()
    except Exception as exc:
        print('Ошибка: ' + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
