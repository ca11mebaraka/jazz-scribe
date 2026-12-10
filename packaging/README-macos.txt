jazz-scribe — быстрый старт (macOS Apple Silicon, zip + shell)
================================================================

1. Распакуйте zip в каталог пользователя, например:
     ~/Apps/jazz-scribe-macos/
   Сделайте лаунчер исполняемым:
     chmod +x ./jazz-scribe.sh

2. Первый запуск (Gatekeeper):
     Finder: ПКМ → Открыть  на jazz-scribe.sh
   или в Терминале:
     xattr -dr com.apple.quarantine ~/Apps/jazz-scribe

3. Секреты: скопируйте .env.example → .env и задайте JAZZ_SDK_KEY
   (и URL комнаты). Не коммитьте и не присылайте ключ в чат.

4. Проверка:
     ./jazz-scribe.sh --self-check

5. Модели (веса не в zip):
     ./jazz-scribe.sh --fetch-models --profile balanced

6. Offline selftest / live:
     ./jazz-scribe.sh selftest --mode offline --perfect-hyp --corpus smoke_ru --asr mock
     ./jazz-scribe.sh live --asr auto --asr-profile balanced

7. Обновление = только новый zip поверх. Каталог данных (JAZZ_SCRIBE_HOME,
   models/, meetings/, logs/, .env) не удаляйте. Автообновления нет.
   Не делайте pip install в установленную копию. Не используйте brew Python:
   продукт запускает только runtime/python/bin/python3 (PBS 3.11.x).

Подробности: README-macos.md
Приёмка на M3: docs/runbook/macos-acceptance-ru.md
