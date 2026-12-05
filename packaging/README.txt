jazz-scribe — быстрый старт (Windows 10/11, без прав администратора)
======================================================================

1. Распакуйте этот zip в каталог пользователя, например:
     %USERPROFILE%\Apps\jazz-scribe\
   Не используйте Program Files и не запускайте установщик с UAC.

2. Скопируйте .env.example → .env рядом с jazz-scribe.cmd и задайте
   JAZZ_SDK_KEY и JAZZ_ROOM_URL (или ROOM_ID + ROOM_PASSWORD)
   только локально. Секреты не коммитьте и не присылайте в чат.

3. Проверка установки:
     jazz-scribe.cmd --self-check
   В отчёте должно быть: asr-whisper faster_whisper=…

4. Модели ASR (метаданные + кэш при первом live):
     jazz-scribe.cmd --fetch-models --profile balanced

5. Живая запись (одна команда):
     jazz-scribe.cmd live --asr faster_whisper --asr-profile balanced
   Ctrl+C → meetings\<дата-время>_<комната>\protocol.md
   Указатель на последнюю сессию: meetings\LATEST
   Список: jazz-scribe.cmd meetings list
   Лог bridge: logs\bridge-<session-id>.log
   Первая загрузка модели Whisper идёт с HuggingFace в
   models\faster-whisper\large-v3-turbo\ (плоский каталог с model.bin, без symlink).
   (~1.7 ГБ диск / ~5 ГБ RAM). При обрыве: rmdir /s /q models\faster-whisper и снова live.
   Опционально HF_TOKEN или HF_API_KEY в .env. При нехватке RAM:
     jazz-scribe.cmd live --asr faster_whisper --asr-profile balanced --asr-low-memory

6. Мок без комнаты:
     jazz-scribe.cmd simulate --asr mock
     jazz-scribe.cmd live --mock --asr mock

Подробности: docs\runbook\user-guide-ru.md
