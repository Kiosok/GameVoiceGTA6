# Прямой Inworld TTS

[← На главную](../README.md) · [Вся документация](README.md)

Выберите **Inworld** в списке «Озвучка» и включите чтение субтитров.
Доступны **TTS-2 Flash** (по умолчанию) и **TTS-2**. Используется прямой
`POST https://api.inworld.ai/v1/audio/speech` с `response_format: pcm`:
mono signed PCM16 little-endian, 24 kHz. Декодирование MP3 не требуется.
Первая версия сохраняет целую фразу до воспроизведения, чтобы сетевой обрыв
не приводил к переключению на следующую недоговорённую реплику.

Ключ хранится в `%LOCALAPPDATA%/GameVoice/inworld-key.dpapi` с защитой Windows DPAPI.
Сохранение ключа из исходников:

```powershell
work/venv/Scripts/python.exe -c "import sys; sys.path.insert(0, 'outputs/GameVoice'); from getpass import getpass; from key_store import save_key; from inworld_speech import key_path; save_key(getpass('Inworld API key: '), key_path())"
```

Привязки персонажей находятся отдельно в `inworld-voices.json`.
Начальные голоса: Джейсон — Dmitry, Лусия — Yulia, ТВ — Stepan.
Можно выбирать готовые русские голоса и голоса своего аккаунта из локального
`inworld-catalog.json`. Клоны ElevenLabs не являются голосами Inworld:
для них нужны отдельное клонирование исходных образцов и новые voiceId.
Автоматическая загрузка записей и клонирование этим модулем не выполняются.
Баланс Inworld оплачивается отдельно. Скрытого переключения провайдеров нет.

Для переноса подготовленного пакета есть `tools/inworld_voice_pack.py`.
Без `--upload` он только проверяет локальные записи. С `--upload` создаёт
приватные клоны из первых 28 секунд очищенных английских оригиналов.
Файл `--state` хранит прогресс и ID: повторный запуск сверяет служебные метки
с аккаунтом, а неопределённый ответ POST не повторяет автоматически.
Перед установкой назначений закройте окно GameVoice, оставив запись работающей:

```powershell
work/venv/Scripts/python.exe tools/inworld_voice_pack.py PACK --state JOURNAL.json --upload
work/venv/Scripts/python.exe tools/inworld_voice_pack.py PACK --state JOURNAL.json --install
```

Вторая команда устанавливает только полностью готовый пакет. Существующие
настройки ElevenLabs и голоса Inworld для остальных персонажей сохраняются.

Список голосов считывается через `GET /tts/v1/voices` с `Authorization: Basic`.
При ручном обновлении каталога сохраните отображаемые имена и voiceId;
ключи и файлы каталога не публикуются в репозитории.

[Формат и потоковая выдача](https://docs.inworld.ai/tts/openai-compatibility),
[клонирование исходных образцов](https://docs.inworld.ai/tts/instant-voice-cloning).
