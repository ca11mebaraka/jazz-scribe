# QA: апгрейд-путь + unicode CLI + негативы (2026-12-06)

Сверх дежурства Round 10. Scope: core/CLI (без bridge / SOVA / Package).

## Что покрыто автотестами

| Сценарий | Тесты | Вердикт |
|----------|-------|---------|
| Апгрейд сессии 0.1.19 → main (meta/transcript/events/protocol) | `tests/test_upgrade_path_0_1_x.py` + `fixtures/upgrade_0_1_19/` | OK |
| Апгрейд сессии 0.1.21 → main | то же + `fixtures/upgrade_0_1_21/` | OK |
| Settings precedence: старый `jazz-scribe.toml` < env < CLI | `test_upgrade_settings_toml_precedence` | OK |
| Glossary 0.1.19/0.1.21 + `--glossary-file` / `--asr-glossary-file` | `test_upgrade_glossary_file_and_legacy_aliases` | OK |
| Legacy flags в `simulate --help` (additive) | `test_simulate_help_keeps_legacy_flags` | OK |
| doctor / preflight / selftest offline / glossary на путях с пробелами+кириллицей | `tests/test_cli_e2e_unicode_paths.py` | OK |
| Битый TOML → fallback default + warning | `test_broken_toml_falls_back_to_default` | OK |
| Нет папки встречи → RU hint | `test_missing_meeting_dir_protocol_russian` | OK |
| Нет прав записи → `path_not_writable` RU | `test_no_write_permission_russian_message` | OK |
| Диск почти полон (mock free-space + ENOSPC) → `disk_low` / `disk_full` RU | `test_disk_low_*`, `test_enospc_*`, `test_doctor_fails_when_disk_probe_low` | OK |

Локальный прогон: `19 passed` (`pytest` по трём новым файлам).

## Фикстуры

- `tests/fixtures/upgrade_0_1_19/` — снимок рабочей директории/глоссария/settings эпохи 0.1.19
- `tests/fixtures/upgrade_0_1_21/` — то же для 0.1.21 (`[alerts].auto_defer_asr`)

Миграций схем нет: форматы additive; `app_version` сохраняется при merge `run_meta`.

## Ручное (Windows portable)

Опционально на реальном Windows после dry-run zip — путь с кириллицей/пробелами:

```powershell
$home = "$env:USERPROFILE\Документы Jazz\portable"
.\jazz-scribe.cmd doctor --app-home $home --no-network
.\jazz-scribe.cmd preflight --app-home $home --asr mock --no-network
.\jazz-scribe.cmd selftest --mode offline --perfect-hyp --asr mock --out-dir "$home\Результаты"
```

См. также [`docs/morning-checklist-ru.md`](../morning-checklist-ru.md) §4a.
