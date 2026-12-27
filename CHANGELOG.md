# Changelog

What each version of Voice Operator improves. Newest first.

## 1.11.0 — 2026-12-27
- **Its own Claude**: requests for Claude go to a Claude process owned by the program, always on, with no chat to find.
- **Fixed**: turn it on and click a window or a text box; from then on every request is typed there, followed by Enter.
- **Clear when it cannot hear you**: a large card says if it is off, starting, not responding or muted, and sending is disabled.
- A microphone button in the window turns listening on and off.
- **Video translation**: cuts by whole sentences, stops when a video starts over, names the speakers as "Voice 1", "Voice 2" in the chat, and handles other alphabets better. Setup now downloads the speaker recognition model (28 MB).
- "Translate" asks for the language when none is chosen.

## 1.10.0 — 2026-12-25
- **It understands what you mean**: a model on your PC works out the request, however you phrase it, and removes stray words the speech recognition adds.
- **"Don't pass it to Claude" is absolute**: that sentence never reaches Claude or any other AI, not even for translation.
- **Faster local engine**: Strata (Qwen4-35B) is used when installed, with llama.cpp as fallback; choose it in the Models menu. llama.cpp also runs on CUDA. A sentence said while the engine loads now waits for it.
- **Translate selected text**: "translate" reads a foreign selection in your language, or replaces your own text with the chosen language; "send" presses Enter. It also reads what you copied.
- With hold mode on, a tap on Shift sends.
- Today's tokens, local and Claude, with tokens per second.
- "Names" menu: your wake name and your user name.
- "Open a blank page" in Notepad; misheard program names are corrected.

## 1.9.0 — 2026-12-24
- **Follow a channel**: new posts of public Telegram channels are translated into your language and read. Several channels at once; they wait while you are speaking or a video is being translated.
- **Write in a channel**: say "write in the channel …": the text is translated into the channel's language and typed in Telegram. You press Enter.
- **Video translation**: copy a link or a file path and say "translate in real time": the program plays it muted and reads the translation in step. For a video you play yourself, say "listen to the video": it translates a few seconds behind, without recording its own voice.
- When a translation fails, it says why.
- A text box in the window to type or paste text and links.
- The conversation is remembered across chats.
- "Models" menu with the installed models; version number in the window title.
- Asks your name on first start.

## 1.8.0 — 2026-12-24
- **No chat listening? Your sentence is not lost**: it goes into VS Code if it is open, otherwise Claude Code opens in a **minimized** terminal, otherwise the web AI gets it.
- **Closing the window switches the voice off**.
- New recipients: "for the operator" (done by the program on your PC) and "for Muse" (goes to Claude).
- Two new settings: `claude_decides` (every sentence goes to Claude) and `explicit` (nothing is passed on unless you say who it is for).
- The program no longer stops talking when the microphone picks up its own voice with your wake name added.
- New demo video.

## 1.7.2 — 2026-12-24
- Light questions are answered in your language: with English (or another non-Italian language) the local model could reply in Italian.
- New demo video, recorded from real windows: the program really switches, types and clicks, Claude Code really fixes a bug, Gemini and ChatGPT really answer.

## 1.7.1 — 2026-12-24
- **Say who it is for at the start**: "for Claude", "for Gemini", "for ChatGPT", "for the web", "for the computer". Your choice wins over the local model.
- **Screenshot to Gemini or ChatGPT**: "ask Gemini about a screenshot of my screen"; the answer is read aloud.
- **AI pages are always read**: no button to press, also for questions typed by hand (browser add-on 0.3; reload the browser once).
- Fixed an occasional connection error in the local web server.
- New demo video with real screens.

## 1.7.0 — 2026-12-24
- **One-file setup**: download `VoiceOperator-Setup.cmd`, double-click it. It gets the latest release and installs everything, Python included (even without `winget`).
- **A small model on your PC sorts what you say** (Qwen3-VL-2B with llama.cpp, about 1.6 GB, NVIDIA GPU): computer commands run directly, light questions are answered locally, factual questions go to the web AI, work goes to Claude Code. The menu shows which model is used.
- **Computer commands**: open programs, sites and documents, switch window, scroll, new page, "open Gemini and ask …".
- **Dictation** into any program and **click a button by its name**. Deleting, paying, uninstalling and granting permissions stay on the keyboard.
- **Pictures, locally**: "look at the screen" and "describe the last photo".
- The window shows where dictation would go; first-run help starts from the web AI, not from Claude Code.
- Spoken confirmation of where your sentence went.
- Your wake name stops the voice more reliably, wherever it falls in the sentence.
- Fixed: the program no longer interrupts itself when it says its own name; a slow browser answer is no longer cut after its first word.

## 1.6.0 — 2026-12-24
- **Web chats (beta)**: talk to Gemini, ChatGPT or Claude in **Firefox, Chrome or Edge** and hear the answer. No Claude Code needed for this part.
- **Automatic connection**: speak while an AI page is in front and the program installs and switches on its browser add-on by itself. No AI involved.
- **One-click installation**: double-click `Install.cmd`. It gets Python and Git if missing, installs everything, checks microphone and audio, shows what it could not do in a window and writes `install.log`.
- **Your own wake name**: "Operator" in the selected language by default (Operatore, Operador, Opérateur…), changeable from the ☰ menu. It now replaces "Claude" as the word to say.
- The window shows where your sentence goes ("Web Gemini").
- It no longer talks over you: restarts and replies wait until you have finished.
- Fixed: the sphere could freeze after using Thinking.
- "Try" is now "Hear the voice".
- New demo video: installation, Claude Code, web chats, Thinking and Send.

## 1.5.0 — 2026-12-24
- **Thinking ON/OFF and Send**: with Thinking on there is no time limit. Sentences are collected, pauses do not send them, and they leave together when you press Send. No need to repeat "Claude".
- **Setup help**: if no chat is listening, at startup and each time you send a message, a window explains how to link one. It closes by itself once a chat connects.

## 1.4.1 — 2026-12-24
- With the history closed, the last sentence said (yours or Claude's) is shown on one line.

## 1.4.0 — 2026-12-24
- A sphere of light replaces the wave: green when it hears you, violet when Claude speaks.
- The history opens and closes; the window remembers a size for each case.
- Settings moved to the **☰** menu; dark title bar.
- Smaller header; the active chat always fits on one line.
- New demo video.

## 1.3.3 — 2026-12-24
- Author and copyright line.

## 1.3.2 — 2026-12-24
- Documentation states that the plugin is built and tested for VS Code.

## 1.3.1 — 2026-12-24
- The window shrinks to fit small screens.

## 1.3.0 — 2026-12-24
- GPL-3.0 license and demo video.

## 1.2.2 — 2026-12-24
- With headphones, your words are never discarded as echo.

## 1.2.1 — 2026-12-24
- The voice no longer starts speaking over your sentence.

## 1.2.0 — 2026-12-24
- Copy button on each sentence.
- Speed slider; voice and speed change while a message is being read.

## 1.1.0 — 2026-12-24
- 10 selectable languages, including Hebrew and Arabic.
- Fixes: chat tabs with truncated titles, speaking state during audio restarts, wake word lost in the final transcript, preferences lost when switching language.

## 1.0.0 — 2026-12-24
- First release as a Claude Code plugin, with English and Italian documentation.
