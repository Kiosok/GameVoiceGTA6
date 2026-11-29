# Резервная озвучка AITunnel

[← На главную](../README.md) · [Вся документация](README.md)

В списке «Озвучка» выберите **AITunnel**, затем включите «Озвучивать субтитры».
Это ручной резерв: программа не переключается автоматически и не отправляет
проверочные платные синтезы. Выбор провайдера заново выключает озвучку.

Доступны Flash v2.5, v4 Turbo и v4. У AITunnel отдельный баланс и ключ.
Используется `POST https://api.aitunnel.ru/v1/audio/speech`.
MP3 целиком декодируется локально в mono PCM 24 kHz перед воспроизведением;
задержка этого маршрута пока не измерена.

Ключ хранится локально в `%LOCALAPPDATA%/GameVoice/aitunnel-key.dpapi`,
зашифрован Windows DPAPI для текущего пользователя. Для установки ключа из исходников:

```powershell
work/venv/Scripts/python.exe -c "import sys; sys.path.insert(0, 'outputs/GameVoice'); from getpass import getpass; from key_store import save_key; from aitunnel_speech import key_path; save_key(getpass('AITunnel API key: '), key_path())"
```

Назначения готовых голосов сохраняются отдельно в `aitunnel-voices.json`.
Джейсон начинает с `roger`, Лусия — с `sarah`; назначения можно менять
в «Голоса персонажей». Приватные клоны и назначения ElevenLabs сохраняются
в своих файлах и через AITunnel не отправляются. Загрузка клонов в AITunnel
в этой версии не поддерживается.

Красный статус показывает ошибку ключа, баланса, доступа или синтеза;
жёлтый — ожидание/повтор; зелёный — успешное получение звука по реальной реплике.
Неполная фраза не воспроизводится; при ошибке сохраняется текущая реплика.

Документация сервиса: [озвучка текста](https://aitunnel.ru/docs/text-to-speech),
[доступные голоса ElevenLabs](https://aitunnel.ru/providers/elevenlabs).
