**English** · [Italiano](SPECIFICHE.md)

# Specifications — Voice Operator 1.6.0

## Purpose

Hold a voice conversation with Claude Code, in any project, without sending audio off the computer.

## Functional requirements

| ID | Requirement |
|---|---|
| F1 | Recognize speech locally in 10 selectable languages and deliver the text to the active chat |
| F2 | Accept only sentences with the wake word (or inside the conversation window) |
| F3 | Speak only the paragraph of each answer marked with `🔊` |
| F4 | Narrate ongoing actions out loud (can be turned off) |
| F5 | Let the user interrupt the voice by speaking |
| F6 | Ignore its own echo and sentences invented from noise or silence |
| F7 | Handle several chats: only the linked and active one speaks and receives |
| F8 | Status window with history and voice selection |
| F9 | Install as a plugin that works in every project |
| F10 | One-click installation that fetches prerequisites, reports what is missing in a window and logs it |

**Web chats (1.6.0, beta).** With an AI page in front in Firefox, Chrome or Edge, the sentence is typed into the page and the new text is read aloud. A missing add-on is installed by `scripts/connect.ps1` through UI Automation, without any AI. Components: `src/web.py` (local server, one queue per browser), `web/extension` (Manifest V3).

## Non-functional requirements

- Privacy: no audio is sent over the network. The network is used only for installation and model downloads.
- Hooks must never block Claude Code: every error goes to `run\hook.log` and the exit code is 0. Without setup they do nothing.
- No silent fallback: if a model or device is missing, the error shows in the log.
- Platform: Windows 10/11, Python 3.11.

## Architecture

```text
microphone -> bridge.py (Silero VAD -> Whisper) -> run/inbox.txt -> watch_inbox.py (Monitor) -> Claude
Claude -> Stop / PreToolUse hook -> run/speak/*.txt -> bridge.py (Piper or Kokoro) -> speakers
bridge.py -> run/live.json, run/conversation.jsonl -> monitor_gui.py
```

A single process (`bridge.py`) handles audio input and output, so it knows when it is speaking and can discard its own echo. Processes communicate through files in `run`.

## Files

| File | Role |
|---|---|
| `.claude-plugin/plugin.json`, `marketplace.json` | plugin and marketplace manifests |
| `hooks/hooks.json` | registers the three hooks |
| `skills/voce/SKILL.md` | instructions for Claude |
| `scripts/setup.ps1` | per-user installation |
| `Install.cmd`, `scripts/install.ps1` | one-click installer: prerequisites, checks, window, `install.log` |
| `scripts/connect.ps1`, `src/web.py`, `web/extension` | web chats |
| `scripts/voice.ps1` | start, stop, status |
| `src/bridge.py` | audio bridge |
| `src/lang.py`, `src/locales/*.json` | languages: one file each |
| `src/voice_common.py` | paths, configuration, sessions |
| `src/hook_prompt.py` | links the chat and asks to start the Monitor |
| `src/hook_pretool.py` | explicit link (`claim`) and narration |
| `src/hook_stop.py` | speaks the `🔊` paragraph |
| `src/watch_inbox.py` | delivers sentences to the session |
| `src/typer.py` | types the sentence into the foreground chat |
| `src/monitor_gui.py` | window |
| `src/orb.py` | the sphere drawn in the window (numpy) |
| `src/speak_cli.py`, `selftest.py` | voice test, self-test |

## Per-user data

`%LOCALAPPDATA%\VoiceOperator` (override with the `VOICE_OPERATOR_HOME` variable): `.venv`, `models`, `config.json`, `run`. They live outside the plugin, so updates do not delete them.

## Security

- Transcriptions are untrusted input: they can be wrong or come from other people in the room. The skill requires explicit confirmation for destructive or outward-facing actions.
- Anyone the microphone can hear can send a command with the wake word: turn voice off in shared spaces.
- `typer.py` sends keystrokes only if the foreground window is VS Code on a known chat.
- The history in `run` is stored in plain text.

Web bridge: the server listens on 127.0.0.1:8765 only, requires the `X-Voice-Operator` header and the local Host, and sends no CORS headers, so web pages can neither read your sentences nor make the program speak. The add-on acts on the AI sites listed in its manifest (always on) and on tabs connected by hand. Chrome and Edge need Developer mode on.

## Local router (1.7)
- `src/router.py`: fixed rules first (only they can type or click); otherwise the local model picks from a closed list of actions, or routes the sentence to itself, the web AI or Claude Code. In doubt: Claude Code.
- llama.cpp server on 127.0.0.1:8766 with a random key per start; model and engine in the program's own `llm` folder, pinned and checked by SHA-256 (`scripts/router-setup.ps1`).
- Clicking by name: `scripts/click.ps1` (UI Automation), with a refused-words list for destructive, payment and permission controls.

## Verification

`src/selftest.py` synthesizes three sentences, transcribes them back and prints timings and word error rate. It uses synthetic audio: it tests the pipeline, not accuracy on real speech.

`tests/test_lang.py` checks the language files (no audio). `tests/roundtrip.py` runs the self-test in every language.

## Adding a language

Copy `src/locales/en.json` to `<whisper code>.json`, translate it, list its [Piper voices](https://huggingface.co/rhasspy/piper-voices) in `voices`, add the code to `-Lang` in `scripts/setup.ps1` and to the list in `tests/test_lang.py`.
