jazz-scribe — быстрый старт (Windows 10/11, без прав администратора)
======================================================================

1. Распакуйте этот zip в каталог пользователя, например:
     %USERPROFILE%\Apps\jazz-scribe\
   Не используйте Program Files и не запускайте установщик с UAC.

2. Скопируйте .env.example → .env рядом с jazz-scribe.cmd и задайте
   JAZZ_SDK_KEY (и при необходимости JAZZ_ROOM_ID / JAZZ_ROOM_PASSWORD)
   только локально. Секреты не коммитьте и не присылайте в чат.

3. Проверка установки:
     jazz-scribe.cmd --self-check

4. (Опционально) модели ASR в models\:
     jazz-scribe.cmd --fetch-models --profile balanced
   Или положите offline model-pack zip вручную в models\.

5. Запуск (мок без живой комнаты):
     jazz-scribe.cmd simulate --asr mock
   Нагрузка: jazz-scribe.cmd load-sim --speakers 4
   Очистка: jazz-scribe.cmd meetings purge --older-than-days 30 --yes
   Живой join: Python serve-ingest + bridge (см. docs\runbook\).
   После встречи смотрите meetings\<id>\transcript.md и protocol.md.

Подробности: docs\runbook\README.md  ·  docs\runbook\user-guide-ru.md  ·  ADR-0004  ·  jazz-scribe 0.1.0
