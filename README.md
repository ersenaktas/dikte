**English** | [Türkçe](README.tr.md)

# Dikte

*Dikte* is Turkish for "dictation".

A lightweight dictation + translation tool that lives in the system tray (Windows 11, Python 3.12). Hold a hotkey, speak, release: the text is pasted into the window where your cursor is.

- Speech recognition runs locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (GPU if available, CPU otherwise).
- Translation goes through any OpenAI-compatible `/v1/chat/completions` endpoint (e.g. Groq), with an optional local fallback (Ollama, LM Studio).
- The interface is available in Turkish and English; more languages can be added with a single JSON file (see [Interface languages](#interface-languages)).

## Installation

### Easy install (Windows)

1. Download the repository as a ZIP (**Code → Download ZIP**) and extract it, or `git clone` it.
2. Double-click **`kur.bat`**.

`kur.bat` is a short, readable script that does the following (safe to run again):

- Installs Python 3.12 with `winget` if no suitable Python is found. If it had to install Python, close the window and run `kur.bat` once more.
- Creates a private virtual environment in `.venv` and installs the packages from `requirements.txt`.
- Installs the GPU packages (`requirements-gpu.txt`, ~800 MB) **only if an NVIDIA GPU is detected**. Without one they are skipped.
- Picks the Whisper model: `medium` with an NVIDIA GPU, `small` on the CPU (medium is too slow on a processor), and downloads it. An existing `settings.json` is never overwritten.
- **Asks** whether to download the offline translation model (~650 MB, translates without internet or an API key). The model is licensed CC-BY-NC-4.0: no commercial use. You can also download it later in Settings.
- Creates a **Dikte** shortcut on the desktop. Start the app from it (or from `dikte_baslat.cmd`).

A `.exe` is deliberately not offered: the tool uses a global keyboard hook, which makes antivirus programs reject a packed executable, and it would be about 1 GB.

### Manual install

```
py -3 -m pip install -r requirements.txt
py -3 -m pip install -r requirements-gpu.txt   # only with an NVIDIA GPU
py -3 -m pip install -r requirements-dev.txt   # development: adds pytest
```

The requirements pin a few things on purpose:

- `av>=11,<16`: `faster-whisper` 1.2.1 fails with a `metadata_errors` error on `av` 19 (audio cannot be decoded).
- `sentencepiece`, `langdetect`: used by offline translation.
- `requirements-gpu.txt` (`nvidia-cublas-cu12`, `nvidia-cudnn-cu12<10`): needed to run Whisper on the GPU (CUDA). Dikte adds these packages' DLL folders to the load path by itself; no system-wide CUDA install is required. Without them Whisper falls back to the CPU and is roughly 15× slower.

### Troubleshooting

- **`winget` not found** (older Windows 10): install Python 3.12 from <https://www.python.org/downloads/> (tick "Add python.exe to PATH"), then run `kur.bat` again.
- **SmartScreen or antivirus warns about `kur.bat`:** it is an unsigned, open-source script; open it in Notepad to read exactly what it runs. Choose "More info → Run anyway" only if you are comfortable with that.
- **`kur.bat` closes with an error:** the message says which step failed; check your internet connection and run it again, it continues where it stopped.

## Running

Double-click `dikte_baslat.cmd` (no console, `pythonw.exe -m dikte`). For debugging, with a console: `py -3 -m dikte` (optionally `--settings path\settings.json`). To quit: tray menu → **Quit**.

Tray icon: **yellow** model loading, **blue** ready, **red** recording.

## Status window

A small, semi-transparent window at the bottom of the screen shows the state (loading, ready, recording, transcribing). While recording it draws a live level bar and the elapsed time. **Notifications and error messages appear only here** (~4 s); Windows toast notifications are not used.

- **Move:** drag with the left mouse button.
- **Resize:** mouse wheel over it, or tray menu → **Enlarge / Shrink window** (60%–250%, 10% steps).
- **Right-click:** opens the Settings window.
- **Show/hide:** tray menu → **Show/hide window**. While hidden you will not see error messages; they are written to `dikte/dikte.log`.
- Position and size are stored in `dikte/pencere.json` (not tracked by git).
- The window must not take focus, so the paste target is not disturbed. If focus moves to it while opening or showing, it is handed back to the previous window.
- If the recording's peak level is very low (silence), the audio is not transcribed and "microphone level too low" is shown (Whisper invents sentences on silence).

## Hotkeys

Hold → speak → release.

Default hotkeys and languages (both can be changed in Settings):

| Key | Action |
|-----|--------|
| F8  | Dictate: the spoken text is pasted as is (language picked automatically from `dictate_languages`) |
| F9  | Speak Turkish → English is pasted (`translate_modes.tr_to_en`) |
| F10 | Speak English → Turkish is pasted (`translate_modes.en_to_tr`) |
| F7  | Opens the text translation window: **if text is selected it is translated in the window automatically (the selected text is not touched)**, otherwise the window opens empty (single press, not held; if the window is already open no new one is opened and the new selection is moved into it); configurable (`hotkeys.translate_window`) |

### Languages

In the Settings window: **Dictation languages** (comma-separated codes, e.g. `tr,en`) and **spoken → target** drop-downs for F9/F10. Or in `settings.json`:

```json
"dictate_languages": ["tr", "en"],
"translate_modes": {"tr_to_en": ["tr", "en"], "en_to_tr": ["en", "tr"]}
```

- `dictate_languages`: candidates Whisper may choose from for F8. With several languages, detection is restricted to them (with all languages as candidates, short utterances were sometimes detected as e.g. Russian). With a single language the language is fixed and no detection happens. If `language_auto` is off, the first language in the list is used.
- `translate_modes`: `[spoken language, target language]`. The mode names (`tr_to_en`, `en_to_tr`) are hotkey identifiers and stay fixed regardless of the languages; F9 does not have to be "Turkish→English". The two sides cannot be the same language.
- **Automatic (`auto`):** `dictate_languages: ["auto"]` (type `auto` in the box), or the first option `auto – Auto` in the F9/F10 "spoken language" list. Whisper detects among all languages (unrestricted). `auto` cannot be mixed with other codes; a translation **target** cannot be automatic (it is not offered). The tray line becomes "Auto→English (F9)".
- **Warning:** fully automatic (unrestricted) detection can pick the wrong language for short or mixed speech (log example: `ru`, probability 0.37). That is why the default stays `tr,en`; a candidate list is more reliable for most use.
- Invalid or unknown codes silently fall back to the defaults. The tray menu lines (e.g. "Turkish→English (F9)") are derived from the configured languages.
- Supported languages (`config.LANGUAGES`): tr Turkish, en English, de German, fr French, es Spanish, it Italian, pt Portuguese, ru Russian, ar Arabic, fa Persian, nl Dutch, ja Japanese, zh Chinese, ko Korean, az Azerbaijani.

Presses shorter than 0.4 s are ignored (`min_record_ms`). A recording ends by itself after `max_record_s` (default 600 s). A hotkey pressed while the model is loading is ignored and a warning is shown.

**Choosing keys:** on some laptops F1–F7 are bound to hardware functions (volume, brightness…) and never send a key event to Windows, so they cannot be used as hotkeys. F11 toggles full screen in most programs. F8–F10 worked quietly and reliably.

**Warning (F7):** if F7 does not work on your keyboard, assign another key (e.g. F12) in Settings → "Hotkey: Translate text".

## Settings

- File: `dikte/settings.json` (created with defaults on first run, **not tracked by git**, contains the API key). Example: `dikte/settings.example.json`.
- Tray menu → **Settings…** or right-click the status window: hotkeys, languages, ASR model (`small`/`medium`/`large-v3`), translation provider (`api`/`local`), API URL/key/model, local fallback, interface language.
- **Hotkey boxes capture the key:** click the box and press the key (do not type). After saving, hotkeys change without a restart; if the same key is assigned to two modes the settings are not applied and a warning is shown.
- The API key can also be given via the `DIKTE_API_KEY` environment variable instead of the file.
- If `settings.json` is corrupt the app does not crash; it starts with defaults and says so.

## Interface languages

The interface (status window, tray menu, Settings and Translate windows, messages) is available in **Turkish** and **English**.

- Settings → **Interface language**: `Auto` (follows the Windows user locale; unsupported locales fall back to English) or a specific language. Saved as `"ui_language": "auto"` / `"tr"` / `"en"` in `settings.json`; an invalid value falls back to `auto`.
- The change takes effect **after restarting** Dikte (the tray menu is built at start-up).
- Language names in drop-downs (e.g. "German" / "Almanca") follow the interface language. Translation system prompts and log messages are not localized.

### Adding a language

Language packs are plain JSON files in `dikte/lang/` (`{"key": "text"}`, UTF-8). To add one:

1. Copy `dikte/lang/en.json` to `dikte/lang/<code>.json` (e.g. `de.json`; the code is matched against the Windows locale prefix, so use the ISO 639-1 code).
2. Translate `_name` (the language's name in its own language, e.g. "Deutsch") and all values. Keep the `{placeholders}` unchanged; key names stay as they are.
3. Run the tests (`py -3 -m pytest -q`) and open a pull request.

No code changes are needed: the new language appears in Settings automatically. Missing keys fall back to Turkish (the reference language), then to the key itself. Note that the tests require `tr.json` and `en.json` to have exactly the same keys and placeholders.

## Offline translation

Translation tries providers in a chain: **API → local server (Ollama / LM Studio) → offline model**. The offline model is a small built-in fallback that needs no internet, API key or extra server.

- The model is **NLLB-200-distilled-600M** (Meta), ~650 MB, licensed **CC-BY-NC-4.0**: no commercial use.
- It is **only downloaded with your consent**: `kur.bat` asks, and you can download it later in Settings.
- Quality is lower than a good API model; it works well on simple sentences and less well on long or idiomatic text.

## Translation and local fallback

Translation uses OpenAI-compatible `/v1/chat/completions`. API timeout is 20 s, local timeout 90 s (a local model can take long on the first request while it loads into memory). If the primary provider `api` fails (empty key, network error, rate limit) and `fallback_to_local` is on, the local provider is tried. Both errors are reported together.

Tested configurations:

- **Groq (API):** `translate_base_url = https://api.groq.com/openai/v1`, `translate_model = qwen/qwen3.8-27b` (picked from the `/models` list on 2026-11-26, 0.3–0.5 s for short sentences). Measured free-tier limit: 1000 requests per day, 8000 tokens per minute. F8 (dictation) does not use the API; F9/F10 make 1 request per press.
- **Ollama (local fallback):** `local_base_url = http://127.0.0.1:11434/v1`, `local_model = qwen3-vl:8b`. The Ollama server must be running.
- **LM Studio:** `http://127.0.0.1:1234/v1` (the port may differ in your setup).

## Translating selected text (F7)

Select text in any application and press F7: the selection is copied (Ctrl+C), the previous clipboard content is restored right away, and the **Translate text** window opens with the selection and translates it automatically. The selected text is not touched: nothing is pasted, nothing is deleted. You read the translation in the window and take it with **Copy**. If nothing is selected (Ctrl+C does not change the clipboard; waits at most ~0.5 s) the window opens empty.

- **Two-language rule:** `selection_languages: ["tr", "en"]` ([A, B], "Selection translation languages" in Settings). The **Auto (Turkish ↔ English)** option in the target list applies this rule: text in language A is translated to B, anything else to A (Turkish text to English, everything else to Turkish). The window's **default target is Turkish** (`cevir.DEFAULT_TARGET`); you pick Auto from the list. The two languages must differ and cannot be `auto`; invalid values fall back to the default. Choosing another target language fixes the translation to that language.
- **Clipboard:** the clipboard **text** is backed up before the operation and restored right after the capture (whether or not a selection was found). Only text is backed up: images/files on the clipboard do not come back.
- The translation provider is the same as for F9/F10 (API, local fallback); it runs in the window's worker thread and does not block the hotkey listener.
- **If the window is already open**, F7 does not open a new one: the new selection replaces the source box of the existing window and is translated again (if a translation is running, it is redone with the latest text when it finishes); the window comes to the front. Without a selection the content is left alone and the window just comes to the front.
- **Bringing to front:** the window really comes to the front both on first open and on a new selection (restored if minimized; to get around the Windows foreground restriction it is made "always on top" briefly and released after ~300 ms, not permanently topmost).
- **Limits:** applications where Ctrl+C is not copy (terminals send an interrupt signal; do not use selection translation there) and fields that do not allow copying; there the window opens empty.

## Translate text window

Tray menu → **Translate text…** (opens empty) or F7 (with the selection): paste text into the left box, choose the **target language**, press **Translate** (or Ctrl+Enter). The default target is **Turkish**; the first option is **Auto (Turkish ↔ English)** (label derived from `selection_languages`, two-language rule above), the other options are fixed target languages (the model detects the source language). The text is on the left, the translation on the right (side by side, read-only box); **Copy** puts it on the clipboard. Only one window is open at a time; it is a normal window and takes focus.

It uses the same provider and settings as F9/F10: first `translate_provider` (API), and if that fails and `fallback_to_local` is on, the local model. Translation runs in the background (20 s API, 90 s local timeout); while it runs the button reads "Translating…". Errors are shown in red inside the window. This window also counts against the free API daily limit (see above).

## GPU and memory

Whisper runs in `int8_float16` mode: it holds about 1.25 GB of GPU memory (about 2.2 GB with `float16`) at the same speed (5 s of audio ≈ 0.2 s). If Whisper fails while something else fills the GPU (e.g. video generation), it runs on the CPU for **5 minutes** (about 3 s slower), then the GPU is tried again. Switches are written to `dikte/dikte.log`.

## Error behaviour

Text is never silently lost:

- Translation fails → the raw transcript is put **only on the clipboard** (not pasted) and a warning is shown.
- You switched to another window after releasing → the text is not pasted and stays on the clipboard.
- Pasting fails → the text stays on the clipboard.
- No speech detected → nothing is pasted and a warning is shown.

## Log

`dikte/dikte.log` (not tracked by git): raw transcript (first 300 characters), translation time, GPU/CPU switches, errors. When running without a console (`pythonw`) this is the only way to debug. Log messages are in Turkish.

## Model download

The `faster-whisper` model is downloaded automatically on first run (~1–3 GB depending on the model); the icon stays yellow meanwhile. If CUDA is unavailable (at load or inference time) it falls back to the CPU.

## Recording files

Recordings are written incrementally under `dikte/kayitlar/` and deleted when processing ends (success or error).

## Limitations

- Pasting does not work into windows running with administrator rights or into some full-screen games.
- The `keyboard` library may require administrator rights in some cases.
- If F8/F9/F10 are used by other applications, change them in Settings.
- Free API limits can be changed by the provider; the values above were measured on 2026-11-26.
- Windows only (tray, clipboard, focus handling and locale detection use Windows APIs).

## Tests

```
py -3 -m pytest -q
```

The tests run without hardware, microphone, network, hotkeys or tray, using fakes (193 tests). They include checks that `tr.json` and `en.json` have the same keys and placeholders, and a scan that no user-facing Turkish text is left hard-coded outside `t()`.

## Manual verification status (2026-11-26)

Tried by hand with a real microphone, global hotkeys and the tray, and working:

- F8 dictation, F9 (Turkish→English), F10 (English→Turkish).
- Switching to another window after releasing shows "window changed" and the text stays on the clipboard.
- Changing a hotkey in Settings (F8 → F11) worked without a restart, then was set back to F8.
- Tray **Quit**: the process exits with exit code 0.
- Status window: right-click → Settings.

These were done with the Turkish interface, before the interface language packs were added.

Not verified yet:

- **`kur.bat` / easy install:** not run on a clean Windows machine (winget Python install, `.venv`, GPU detection, model downloads, desktop shortcut); the logic in `dikte/kurulum.py` is unit-tested with fakes, the batch file was only reviewed by reading.
- **Interface languages:** the English interface and the "Interface language" box in Settings have not been tried in the real GUI (tray menu, status window, Settings and Translate windows); only the string lookup, language resolution and settings logic are tested. Automatic detection from the real Windows locale has not been tried either.
- F7 moving a new selection into an already open translation window and the window really coming to the front (not tried in the GUI; only the queue logic and the bring-to-front call order are tested).
- F7 opening selected text in the translation window (with a real application, real clipboard and Ctrl+C; clipboard restore and automatic translation not tried by hand; only tested with a fake clipboard/keyboard; the "Selection translation languages" boxes in Settings were not tried by hand either).
- The global F7 hotkey opening the translation window (real keyboard hook and the fourth hotkey box in Settings not tried by hand; only the routing logic is tested).
- The Translate text window (not tried in the GUI, including the default target (Turkish) and automatic translation with a selection; only `run_translation` and the routing logic are tested: window opening, Ctrl+Enter, passing results from the thread, the Copy button, closing during a running translation).
- The language boxes in Settings (not tried in the GUI; only the pure logic is tested; the `auto` option and unrestricted detection with real Whisper were not tried).
- Resizing with the mouse wheel (enlarge/shrink from the tray menu was tried through code).
- That the status window **never** steals focus while pasting (an automated measurement saw it steal focus on open and give-back was added; should be re-checked with real F8 use).
- Falling back to the CPU while the GPU is full (video generation) and returning to the GPU after 5 minutes.
- That no black console window appears when starting without a console via `dikte_baslat.cmd`.
- **RAM:** not measured. To be measured in Task Manager for `pythonw.exe` idle with the model loaded (spec target < 150 MB; may be exceeded once the model is loaded because of the CUDA libraries).

## License

[MIT](LICENSE)
