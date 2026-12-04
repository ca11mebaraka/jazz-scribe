# Portable Windows packaging without administrator rights

- Status: proposed
- Deciders: Windows/packaging engineer (spike), architect, coordinator; customer (Nikolay Melikhov) for runtime-in-profile approval
- Date: 2026-12-04
- Tags: windows, packaging, portable, no-admin, m1
- Consulted research: [docs/research/windows-packaging.md](../research/windows-packaging.md)

## Context and Problem Statement

jazz-scribe must run on Windows 10 and Windows 11 for users **without administrator rights**. Product constraints forbid elevation-based installers, Windows services, drivers, machine-wide `PATH` edits, and `HKLM` writes. Distribution must be a single unpackable folder (portable zip) under a user-writable path.

The runtime stack is dual-natured: SaluteJazz Web SDK needs a browser/Electron context for per-participant WebRTC audio, while ASR and protocol LLM work are expected to run as a local Python pipeline on CPU. Models must not ship in git and should land under a local application directory.

How should we package, launch, and verify jazz-scribe so a clean non-admin account can run it from a zip?

## Decision Drivers

- No UAC / elevation on install or launch
- One-folder portability (copy/delete = install/uninstall)
- Compatible with SaluteJazz Web SDK (browser or Electron renderer)
- Compatible with native Python ASR wheels (e.g. CTranslate2 / faster-whisper) on CPU
- Launch path that works when PowerShell `ExecutionPolicy` is `Restricted` (prefer `.cmd`)
- Models downloadable into local app dir; offline reuse after fetch
- CI on `windows-latest` must produce a smoke-tested zip artifact
- Verifiable on clean Win10/Win11 standard-user accounts
- Customer acceptance of portable runtimes in the user profile

## Considered Options

1. **Dual portable runtimes (recommended):** Python embeddable + portable Node with **bundled Chromium** (or Electron later), `.cmd` launcher, models under `%APPDIR%\models\`
2. **PyInstaller/Nuitka one-folder Python** + Edge channel for SDK UI/automation surface
3. **Single portable Electron app** embedding both UI/SDK and spawning embeddable Python as a sibling runtime
4. **System-oriented install** (MSI/Inno with optional elevation, WinGet machine scope) — rejected by hard constraints

## Decision Outcome

Chosen option: **Option 1 — dual portable runtimes**, with Option 3 as the likely M5 UX evolution and Option 2 as a fallback if antivirus or IT policy rejects an embeddable CPython tree.

Concrete defaults while status is `proposed`:

| Concern | Decision |
|---|---|
| ASR/LLM host | Official **Python embeddable** amd64, vendor wheels baked in CI into `runtime/python/` |
| SDK / WebRTC host | **Portable Node** + **bundled Chromium** under `runtime/`; evaluate **Electron portable** before 1.0 |
| Edge channel | Opt-in only (`--browser edge`), not default |
| Launcher | `jazz-scribe.cmd` primary; optional `.ps1` must not require machine ExecutionPolicy change |
| Models | Manifest + download into `%APPDIR%\models\`; separate optional model-pack zips |
| CI artifact | `jazz-scribe-<version>-win-x64.zip` from `windows-latest` package job; smoke `--self-check` |
| Registry / PATH | No `HKLM`; no machine PATH; session PATH only inside `.cmd` |
| Services / drivers | None |

### Customer confirmation required

**Question:** Is it acceptable that portable Python, Node, and a Chromium/Electron build live under the user profile (or another user-writable folder next to the app), without a system-wide install?

- If **yes** → move this ADR to `accepted` and implement layout in M2/M5 packaging tasks.
- If **no** → escalate: only viable no-admin alternatives are “bring your own” runtimes already present for the user, or a signed single-folder binary strategy (Option 2/3) still placed in a user-writable directory — system install remains out of scope.

### Consequences

Good:

- Matches product acceptance criteria («одна команда из распакованной папки»).
- Keeps native ASR wheels tractable versus a brittle fat executable.
- Reproducible browser version for WebRTC; clean-account checklist is testable.
- Clear CI artifact shape and model download split (slim runtime vs heavy weights).

Bad:

- Larger zip than Edge-only approach; two runtimes to supervise and update.
- SmartScreen / AV friction possible without Authenticode (follow-up).
- Embeddable + pip is a supported-with-care pattern, not the CPython “intended” end-user story — ownership of bootstrap scripts stays with us.

Neutral:

- Electron may later replace Node+Chromium without changing the no-admin contract.
- PyInstaller one-folder remains a contingency packaging job, not the primary tree.

### Confirmation

- Clean-account checklist in the research spike passes on Win10 and Win11 standard users.
- Package job on `windows-latest` uploads the zip; `--self-check` exits 0 without network after models are present.
- Process Monitor / manual before-after checks show no `HKLM`, no service install, no machine PATH mutation.
- Customer answers the portable-runtime-in-profile question.

## Pros and Cons of the Options

### Option 1 — Dual portable runtimes (Python embeddable + Node + bundled Chromium)

- Good, because ASR native dependencies stay ordinary wheels in a private prefix.
- Good, because SDK gets a controlled Chromium/WebRTC stack without relying on corporate Edge policy.
- Good, because `.cmd` + session PATH satisfies ExecutionPolicy constraints.
- Neutral, because model weights stay out of the runtime zip via manifest fetch.
- Bad, because artifact size and process supervision are heavier than a single binary.

### Option 2 — PyInstaller/Nuitka + Edge channel

- Good, because smaller distribution if Edge is trusted and Python is frozen.
- Good, because one visible app folder of binaries can look “simpler” to some IT teams.
- Bad, because packaging hooks for ctranslate2/onnx-class deps are fragile and slow to debug in CI.
- Bad, because Edge channel couples WebRTC success to whatever Edge enterprise images ship.
- Bad, because one-file modes unpack to TEMP and worsen AV/slow-start behavior.

### Option 3 — Electron portable + embeddable Python sibling

- Good, because aligns with `@salutejs/jazz-sdk-electron` and a single windowed host.
- Good, because still no admin if shipped as unpacked/portable zip under the user profile.
- Neutral, because Python remains embeddable beside Electron (SDK does not replace ASR).
- Bad, because Electron build/sign complexity lands earlier; larger baseline download.

### Option 4 — System installer / machine PATH / service

- Bad, because violates hard product constraints; fails clean non-admin acceptance.
- Bad, because blocks the M5 release definition («без прав администратора»).

## More Information

- Full comparison, CI layout, launcher contract, and clean-account checklist: [docs/research/windows-packaging.md](../research/windows-packaging.md).
- Related product constraints: team kickoff §2 (no-admin), §3.4 (packaging spike), §6 M5 (portable release).
- Related integration spike: SaluteJazz Web SDK requires browser/renderer context; packaging must provide one without admin.
- Follow-ups after acceptance: runbook «установка без админ-прав», Authenticode/SmartScreen plan, optional Electron portable job, AppLocker pilot if customer requires it.
