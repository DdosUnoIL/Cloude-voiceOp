**English** · [Italiano](README.it.md)

# Voice Operator for Claude Code in VS Code

Talk to Claude Code: say "Operator, …", the sentence lands in your chat, Claude works and answers out loud.
Speech recognition (Whisper) and speech synthesis (Piper, Kokoro) run on your PC: **audio never leaves your computer**. The transcribed text reaches Claude as a normal message.

It is a plugin: install it once and it works in every project and repository you open.

Speaks and understands **10 languages**, including Hebrew and Arabic.

![Demo: speaking to Claude Code and hearing the answer](docs/demo.gif)

▶ [Watch with sound](docs/demo.mp4). Scripted demo: a real recording of real windows (VS Code, Claude Code on a throwaway project, Gemini, ChatGPT) with empty profiles. A script gives the sentences to the program as text and speaks them with synthetic voices; in the web scenes it types into the page in place of the browser add-on.

## Web chats: Gemini, ChatGPT, Claude (beta)

Put an AI page in front in **Firefox, Chrome or Edge** and say "Operator, …". The sentence is typed and sent, and the answer is read aloud.

The first time, the program connects by itself (no AI involved): it loads the add-on in `web/extension` and switches it on, using keyboard and mouse for a few seconds (it tells you not to touch them).

Know this before using it:
- In Chrome and Edge it turns **Developer mode** on, which is required to load a local extension. In Firefox the add-on is temporary and is loaded again after each restart.
- Your sentence goes to the AI site you are on, under that site's rules. The add-on talks only to the program on your PC (127.0.0.1), on AI pages (there it is always on and reads the answers) and on tabs you connect with `Alt+Shift+O`.
- Automatic installation works with browsers in **Italian or English**. A page is recognised from its title.
- Tested on Windows with Firefox Developer Edition, Chrome 159 and Edge 159, on Gemini and ChatGPT.

## Computer commands and the local model (new in 1.7)

A small model on your PC (Qwen3-VL-2B, run by llama.cpp; about 1.6 GB, NVIDIA GPU) sorts what you say. Turn it on or off from the ☰ menu (**Computer commands**). Say your wake name first.

If a larger model is already on your PC (Gemma 4 26B with llama.cpp) or [Strata](https://github.com/Niko1221/Strata) with Qwen4-35B, the program uses it: it understands a request in your own words and translates locally. Pick the engine in the ☰ menu → **Models**. The installer does not download them.

| You say | What happens |
|---|---|
| "open notepad", "go to youtube", "switch to firefox", "scroll down", "new page" | done on the PC |
| "open the file invoice" | newest matching document or picture in Desktop, Documents, Downloads (never programs or scripts) |
| "type …" (also "write …" outside AI chats), "press enter", "new line" | dictation into the program in front |
| "click Save" | clicks the button with that name |
| "open Gemini and ask …" | opens the page, connects it and asks |
| "look at the screen", "describe the last photo" | the local model looks; the picture stays on your PC |
| small talk and light advice | answered by the local model |
| factual questions (weather, time, news…) | **sent to the web AI** (Gemini, or the AI tab already connected): the text goes to that service |
| anything about your project or code, and any doubt | Claude Code |

Deleting, paying, uninstalling, granting permissions, Enter in terminals, dialogs and VS Code are never done by voice. The fixed command phrases are Italian and English only. The model is small: its answers are simple.

To choose yourself, start with the recipient: "for Claude", "for Gemini", "for ChatGPT", "for the web", "for the computer". Your choice wins over the model.

If no chat is listening, the sentence goes into VS Code; without VS Code, Claude Code opens in a minimized terminal; without Claude Code, the web AI gets it.

Screenshot to a web AI: "ask Gemini about a screenshot of my screen" opens the page, pastes the picture and your question, and reads the answer. The picture **is sent to that service**.

## Channels and videos in your language (new in 1.9)

Say "follow the channel ynetalerts" and every new post of that public Telegram channel is translated and read to you. Copy a video link and say "translate in real time": the video plays muted and you hear the translation. Translation uses your Claude Code account.

[Watch the demo](https://cdn.jsdelivr.net/gh/DdosUnoIL/Cloude-voiceOp@main/docs/demo_traduzione.mp4) (Italian)

## Languages

| Code | Language | Voices | | Code | Language | Voices |
|---|---|---|---|---|---|---|
| `it` | Italian | 2 + 2 Kokoro | | `pt` | Portuguese | 1 |
| `en` | English | 2 + 2 Kokoro | | `ru` | Russian | 2 |
| `es` | Spanish | 2 | | `zh` | Chinese | 1 |
| `fr` | French | 2 | | `ar` | Arabic | 1 |
| `de` | German | 2 | | `he` | Hebrew | 1 |

The language drives recognition, voice, wake word, narration, window and the language Claude speaks to you in. Setup picks your Windows language; change it from the menu in the window, by asking Claude, or with `voice.ps1 lang he`. Missing voices are downloaded on the first switch.

The wake word is "Operator" in your language (Operatore, Operador, Opérateur…) and changes with it; pick your own single word from the window menu (Wake name). Translations other than Italian and English have not been reviewed by native speakers: corrections are welcome (`src/locales/`).

## Requirements

- Windows 10 or 11
- Microphone and speakers or headphones
- About 5 GB of free disk space
- NVIDIA GPU recommended; without one, the CPU runs a smaller Whisper model
- For Claude Code: [VS Code](https://code.visualstudio.com) with the [Claude Code](https://code.claude.com) extension (the setup it is built for and tested on; a plain terminal has not been tested)
- For web chats: Firefox, Chrome or Edge

Python and Git do not need to be there beforehand: the installer gets them.

## Installation

### 1. One click

**Easiest:** download **[VoiceOperator-Setup.cmd](https://github.com/DdosUnoIL/Cloude-voiceOp/releases/latest/download/VoiceOperator-Setup.cmd)** and double-click it: it downloads the latest version and installs everything, Python included. Or, by hand:

[Download the latest release](https://github.com/DdosUnoIL/Cloude-voiceOp/releases/latest) (Source code, zip), extract it to a folder you will keep, and double-click **`Install.cmd`**. If Windows warns about a downloaded file, choose *More info → Run anyway*.

The installer:
- installs what is missing (uv and Python 3.11, and Git if you have VS Code or Claude Code, through `winget`), the packages, Whisper and the voices, and a desktop icon;
- checks disk space, microphone, audio output and browsers;
- shows a window with anything it could not do, and writes everything to `%LOCALAPPDATA%\VoiceOperator\install.log`.

Running it again only installs what is missing. Options: `-Check` (check only), `-Lang <code>`, `-Cpu`, `-NoShortcut`.

### 2. The Claude Code plugin (only to talk to Claude Code)

In Claude Code (terminal):

```text
/plugin marketplace add DdosUnoIL/Cloude-voiceOp
/plugin install voice-operator@cloude-voiceop
```

In the VS Code extension: type `/plugins`, open the **Marketplaces** tab and add `DdosUnoIL/Cloude-voiceOp`; then in the **Plugins** tab install `voice-operator` with *user* scope. Restart the session (or run `/reload-plugins`).

If you skipped step 1, type **installa la voce** ("install the voice", or ask in your language) in a chat: Claude asks for confirmation and runs the installer.

### 3. Try it

Type **attiva la voce** ("turn voice on"), wait for "Voce attiva. Ti ascolto." and say: *"Operator, tell me what is in this folder"*. For web chats only, open the **Voice Operator** desktop icon, put Gemini or ChatGPT in front and speak.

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

After an update that changes the packages, run `Install.cmd` again. To remove data and models too, delete `%LOCALAPPDATA%\VoiceOperator` and the desktop icon.

## Before you use it

- While voice is on, **every chat you type in gets linked** to it.
- If the foreground chat is not listening, the program **types** the sentence into the VS Code chat and presses Enter (set `type_into_focus` to turn this off).
- Transcriptions can be wrong: check before confirming destructive actions.
- The history of what you say is stored in plain text in `%LOCALAPPDATA%\VoiceOperator\run`.

## Third-party components

Models and packages are not included in the repository: the setup downloads them, each under its own license ([faster-whisper](https://github.com/SYSTRAN/faster-whisper), [piper-tts](https://github.com/OHF-Voice/piper1-gpl) which is GPL, [Piper voices](https://huggingface.co/rhasspy/piper-voices), [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx), [Silero VAD](https://github.com/snakers4/silero-vad)). Some voices restrict commercial use: check their model cards.

## License

Copyright © 2026 Daniel ([DdosUnoIL](https://github.com/DdosUnoIL)). [GPL-3.0-or-later](LICENSE), because the speech engine [Piper](https://github.com/OHF-Voice/piper1-gpl) is GPL. Voice models are downloaded from their authors and keep their own licenses, some of them for non-commercial use only.
