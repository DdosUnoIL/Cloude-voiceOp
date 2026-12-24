**English** · [Italiano](README.it.md)

# Voice Operator for Claude Code in VS Code

Talk to Claude Code: say "Claude, …", the sentence lands in your chat, Claude works and answers out loud.
Speech recognition (Whisper) and speech synthesis (Piper, Kokoro) run on your PC: **audio never leaves your computer**. The transcribed text reaches Claude as a normal message.

It is a plugin: install it once and it works in every project and repository you open.

Speaks and understands **10 languages**, including Hebrew and Arabic.

![Demo: speaking to Claude Code and hearing the answer](docs/demo.gif)

▶ [Watch with sound](docs/demo.mp4). Scripted demo: real app window, simulated conversation, synthetic voices.

## Languages

| Code | Language | Voices | | Code | Language | Voices |
|---|---|---|---|---|---|---|
| `it` | Italian | 2 + 2 Kokoro | | `pt` | Portuguese | 1 |
| `en` | English | 2 + 2 Kokoro | | `ru` | Russian | 2 |
| `es` | Spanish | 2 | | `zh` | Chinese | 1 |
| `fr` | French | 2 | | `ar` | Arabic | 1 |
| `de` | German | 2 | | `he` | Hebrew | 1 |

The language drives recognition, voice, wake word, narration, window and the language Claude speaks to you in. Setup picks your Windows language; change it from the menu in the window, by asking Claude, or with `voice.ps1 lang he`. Missing voices are downloaded on the first switch.

The wake word is always "Claude", as pronounced in your language. Translations other than Italian and English have not been reviewed by native speakers: corrections are welcome (`src/locales/`).

## Requirements

- Windows 10 or 11
- [VS Code](https://code.visualstudio.com) with the [Claude Code](https://code.claude.com) extension. This is the setup it is built for and tested on; Claude Code in a plain terminal has not been tested
- [Git for Windows](https://git-scm.com/download/win) (the hooks run in Git Bash)
- Python 3.11 or [uv](https://docs.astral.sh/uv/)
- Microphone and speakers or headphones
- About 3 GB of disk space (more with GPU support)
- NVIDIA GPU recommended; without one, the CPU runs a smaller Whisper model

## Installation

### 1. The plugin

In Claude Code (terminal):

```text
/plugin marketplace add DdosUnoIL/Cloude-voiceOp
/plugin install voice-operator@cloude-voiceop
```

In the VS Code extension: type `/plugins`, open the **Marketplaces** tab and add `DdosUnoIL/Cloude-voiceOp`; then in the **Plugins** tab install `voice-operator` with *user* scope.

Restart the session (or run `/reload-plugins`).

### 2. Environment and models (once)

In a chat type **installa la voce** ("install the voice", or ask in your language): Claude asks for confirmation and runs the setup.

Or run it yourself:

```powershell
git clone https://github.com/DdosUnoIL/Cloude-voiceOp
powershell -ExecutionPolicy Bypass -File Cloude-voiceOp\scripts\setup.ps1
```

Options: `-Lang <code>` (language, default: your Windows one), `-Cpu` (ignore the GPU), `-NoShortcut` (no desktop icon).

### 3. Try it

Type **attiva la voce** ("turn voice on"), wait for "Voce attiva. Ti ascolto." and say: *"Claude, dimmi cosa c'è in questa cartella"* ("tell me what is in this folder").

## Documentation

- [Changelog](CHANGELOG.md): what each version improves
- [User guide](docs/USAGE.md): commands, window, configuration, troubleshooting
- [Specifications](docs/SPECIFICATIONS.md): requirements, architecture, files, security

## Update and uninstall

```text
/plugin marketplace update cloude-voiceop
/plugin update voice-operator@cloude-voiceop
/plugin uninstall voice-operator@cloude-voiceop
```

After an update that changes the packages, run `setup.ps1` again. To remove data and models too, delete `%LOCALAPPDATA%\VoiceOperator` and the desktop icon.

## Before you use it

- While voice is on, **every chat you type in gets linked** to it.
- If the foreground chat is not listening, the program **types** the sentence into the VS Code chat and presses Enter (set `type_into_focus` to turn this off).
- Transcriptions can be wrong: check before confirming destructive actions.
- The history of what you say is stored in plain text in `%LOCALAPPDATA%\VoiceOperator\run`.

## Third-party components

Models and packages are not included in the repository: the setup downloads them, each under its own license ([faster-whisper](https://github.com/SYSTRAN/faster-whisper), [piper-tts](https://github.com/OHF-Voice/piper1-gpl) which is GPL, [Piper voices](https://huggingface.co/rhasspy/piper-voices), [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx), [Silero VAD](https://github.com/snakers4/silero-vad)). Some voices restrict commercial use: check their model cards.

## License

Copyright © 2026 Daniel ([DdosUnoIL](https://github.com/DdosUnoIL)). [GPL-3.0-or-later](LICENSE), because the speech engine [Piper](https://github.com/OHF-Voice/piper1-gpl) is GPL. Voice models are downloaded from their authors and keep their own licenses, some of them for non-commercial use only.
