**English** · [Italiano](USO.md)

# User guide

## In the chat

Claude understands these requests in any language; the Italian forms are shown.

| Type or say | Effect |
|---|---|
| `attiva la voce` | starts the voice bridge and links the chat |
| `Claude, …` | sends the sentence to the active chat |
| `stop voce` | turns voice off |
| `installa la voce` | runs the setup |
| `change voice language to Hebrew` | switches language |

The skill can also be called with `/voice-operator:voce`.

Every sentence must **start with the wake name** ("Operator" by default, changeable from the window menu); after that you can keep talking for 25 seconds without repeating it. While Claude is speaking you can interrupt by saying the wake name.

The **active** chat is the one in the foreground in VS Code; if you are looking at something else, the last one you typed in.

## Voice Operator window

Open it from the desktop icon or ask "apri la finestra della voce". It shows the state, the active chat and a sphere of light that moves with the volume: green when it hears you, violet when Claude speaks. With the history closed, the last sentence said (yours or Claude's) is shown on one line. **▸ History** opens the sentences (newest on top) and the window grows; closing it makes the window small again, and each of the two sizes is remembered. **☰ Settings** holds voice, test, speed, language, narration (spoken account of what Claude is doing), clear history and turn on/off. Closing the window does not turn voice off.

- **Copy**: next to the time of each sentence, puts it on the clipboard.
- **Speed**: ☰ Settings → Speed opens a slider; centre is normal, left slower, right faster. Click **▲ 1×** to return to the centre.
- **Thinking ON/OFF**: with ON, pauses do not send anything; sentences are collected and leave together when you press **Send**. With OFF, the usual timing.
- **No chat linked**: at startup and at each message a window explains how to link one.
- Voice and speed can change while a message is being read, from the next phrase on. Use **☰ Settings → Test** to hear a voice.

## Web chats (beta)

With an AI page (Gemini, ChatGPT, Claude) in front in Firefox, Chrome or Edge, say the wake name and your sentence. If the add-on is missing or off, the program installs and switches it on, then sends the sentence. On AI pages (Gemini, ChatGPT, Claude, Copilot, Perplexity) reading is always on, also for questions you type by hand; on any other page `Alt+Shift+O` turns it on. By hand: `scripts\connect.ps1 -Browser chrome -Url https://gemini.google.com`.

## Computer commands and the local model (new in 1.7)

A small model on your PC (Qwen3-VL-2B, run by llama.cpp; about 1.6 GB, NVIDIA GPU) sorts what you say. Turn it on or off from the ☰ menu (**Computer commands**). Say your wake name first.

You can name the recipient first, and it overrides the sorting: "for Claude …", "for Gemini …", "for ChatGPT …", "for web …", "for computer …", "for the operator …" (the program does it on the PC), "for Muse …" (goes to Claude). If no chat is listening, the sentence goes into VS Code, or Claude Code opens in a minimized terminal, or the web AI gets it. "For Gemini, a screenshot, and ask …" sends it the picture of your screen.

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

## Channels and videos (new in 1.9)

| Say or type | What happens |
|---|---|
| follow the channel NAME | new posts of the public Telegram channel are translated and read |
| stop following NAME | stops |
| write in the channel NAME, message | translated and typed in Telegram; you press Enter |
| translate the video | reads the translation of the video whose link you copied |
| translate in real time | plays the copied link or file muted and reads the translation in step |
| listen to the video | you play it, the translation follows a few seconds behind (Windows 10 2004 or newer) |
| stop the video | stops |

Sites other than Telegram need yt-dlp: the program asks before installing it.

## Direct commands

`scripts\voice.ps1 status | start | stop | restart | lang <code> | gui | devices | say "text"`

Self-test without a microphone:

```powershell
& "$env:LOCALAPPDATA\VoiceOperator\.venv\Scripts\python.exe" src\selftest.py
```

## Configuration

File `%LOCALAPPDATA%\VoiceOperator\config.json`. Write only the keys you want to change, then `stop` and `start`.

| Key | Default | Meaning |
|---|---|---|
| `mic`, `speaker` | `""` | part of the device name; empty = Windows default |
| `whisper_model` | `large-v3-turbo` (CPU: `small`) | recognition model |
| `whisper_device`, `whisper_compute` | `cuda`, `float16` (CPU: `cpu`, `int8`) | where Whisper runs |
| `language` | Windows language | `it en es fr de pt ru zh ar he`; change it with `voice.ps1 lang <code>`, which also downloads the voices |
| `wake_words` | `claude` and variants | wake words |
| `conversation_window_s` | `25` | seconds you can talk without the wake word |
| `voice_speed` | `1.0` | higher = slower; the window slider writes it |
| `barge_in` | `auto` | interrupt by voice |
| `silence_end_s` | `0.9` | pause that ends a sentence |
| `ack_phrases` | 4 phrases | spoken acknowledgement; `[]` = none |
| `welcome_message` | greeting | spoken when the window opens; `""` = none |
| `type_into_focus` | `true` | type into the foreground chat if it is not listening |
| `claude_decides` | `false` | every sentence goes to Claude, which decides what to do |
| `explicit` | `false` | pass nothing on unless you name the recipient |
| `prompt_hint` | technical context | words from your domain, helps recognition |

The full list is `DEFAULT_CFG` in [voice_common.py](../src/voice_common.py).

## Troubleshooting

| Symptom | What to do |
|---|---|
| `NON INSTALLATO` (not installed) | run `Install.cmd` |
| Installation problems | read `%LOCALAPPDATA%\VoiceOperator\install.log`; `Install.cmd -Check` lists what is missing |
| The bridge does not start | `voice.ps1 status` shows the last log lines and errors |
| CUDA error | run setup with `-Cpu` and set `whisper_device: cpu`, `whisper_compute: int8` |
| It does not hear you | `voice.ps1 devices`, then set `mic` |
| Sentences ignored | start with the wake name; check `run\bridge.log` |
| Claude does not answer out loud | the chat must be linked (`attiva la voce`) and the plugin enabled |
| You hear everything twice | an older installation has hooks in `~/.claude/settings.json`: remove them |

## Limits

- Windows only.
- Recognition and pronunciation are weaker in Hebrew than in other languages. On CPU (`small` model) Hebrew, Arabic and Chinese are noticeably less accurate.
- A distant microphone makes recognition much worse.
- Background noise (TV) can produce spurious sentences; the wake word filters some of them.
- Bluetooth headsets: using their microphone lowers audio quality; prefer another microphone.
