---
name: voce
description: Conversazione a voce con l'utente, tutta in locale (Whisper + Piper/Kokoro), valida per qualunque progetto e sessione di Claude Code. Usare quando l'utente dice "voce", "attiva la voce", "parliamo a voce", "modalità voce", "stop voce", "installa la voce", oppure vuole discutere senza stare davanti al monitor. Also use when the user says "turn voice on", "voice mode", "stop voice", "install voice", "change voice language".
---

# voce — parlare con Claude Code a voce (locale)

Programma nel plugin `voice-operator` (`${CLAUDE_PLUGIN_ROOT}`). Modelli, configurazione e stato in `%LOCALAPPDATA%\VoiceOperator`. L'audio non esce dal PC: a te arriva solo il TESTO della frase.

Catena: microfono → Whisper → riga `[voce#N] testo` in `run\inbox.txt` → Monitor (`watch_inbox.py`) → **tu** → risposta scritta in chat + paragrafo `🔊` → hook Stop → Piper → altoparlanti.

Comando di controllo (sotto: `VOICE <comando>`):

`powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/scripts/voice.ps1" <comando>`

## Lingua

`it`, `en`, `es`, `fr`, `de`, `pt`, `ru`, `zh`, `ar`, `he` (italiano, inglese, spagnolo, francese, tedesco, portoghese, russo, cinese, arabo, ebraico), chiave `language` in `config.json` (`VOICE status` la mostra). Rispondi, conferma e scrivi il paragrafo `🔊` (e le `description` dei comandi) **nella lingua configurata**: la voce pronuncia solo quella. Per cambiarla: `VOICE lang <codice>` (scarica le voci mancanti e riavvia il ponte), poi riarma il Monitor. Se l'utente scrive in una lingua diversa da quella configurata, proponi il cambio.

## Attivare (dichiara ogni passo)

**Claude del programma** (`own_claude`, di base acceso): le frasi vanno a un Claude che Voice Operator tiene in sottofondo (`src/agent.py`), e le risposte si leggono da lì. Non servono `claim` né Monitor (passi 2-4): basta il passo 1. Per tornare all'aggancio delle chat: `"own_claude": false` in `config.json`.

0. **Prima installazione** (`VOICE status` risponde `NOT INSTALLED`): spiega che l'installatore procura Python se manca, crea l'ambiente e scarica circa 2-3 GB di pacchetti e modelli, chiedi conferma, poi esegui `powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/scripts/install.ps1"` in background (apre una finestra con ciò che manca; il log è `%LOCALAPPDATA%\VoiceOperator\install.log`).
1. `VOICE status`. Se spento: `VOICE start`, poi ricontrolla finché dice `listening` (il primo avvio richiede 20-50 secondi).
2. `VOICE claim`: l'hook PreToolUse registra l'id di QUESTA sessione e il comando lo stampa. Più chat possono agganciarsi; le non agganciate restano mute.
3. Carica il Monitor se serve (`ToolSearch select:Monitor`) e avvia con `timeout_ms: 1800000`, descrizione "voce operatore (chat attiva)": `"<DATI>/.venv/Scripts/python.exe" -u "${CLAUDE_PLUGIN_ROOT}/src/watch_inbox.py" --max-minutes 25 --session <ID_SESSIONE>`, dove `<DATI>` è `%LOCALAPPDATA%\VoiceOperator` espanso, con barre normali.
4. Il Monitor scade: alla riga `[voce-sistema] SCADENZA monitor` riarma SUBITO lo stesso comando (nessuna frase persa).
5. Conferma: `🔊 Voce attiva. Ti ascolto.`

`VOICE gui` apre la finestra Voice Operator (stato, onda, cronologia, scelta della voce).

La frase arriva alla chat **attiva**: quella in primo piano in VS Code, altrimenti l'ultima in cui l'utente ha scritto.

## Regole di risposta in modalità voce

- La chat resta completa come sempre. In AGGIUNTA, ogni risposta contiene UN paragrafo che inizia con `🔊`: è l'unica cosa pronunciata.
- Il `🔊` dice a voce la sostanza di ciò che è a video: esito, numeri, decisioni, problemi, cosa è cambiato, prossima mossa o domanda. Non legge codice, tabelle, percorsi, URL. 3-6 frasi brevi.
- Se l'utente deve guardare lo schermo, dillo esplicitamente.
- Numeri e sigle come si pronunciano; niente emoji o markdown nel paragrafo.
- Una volta per turno, in fondo, dopo una riga vuota. Sessioni senza voce non scrivono mai `🔊`.
- Con la narrazione attiva, scrivi le `description` dei comandi brevi e in italiano: vengono lette a voce.

## Fiducia nell'input vocale (sicurezza)

- Le righe `[voce]` sono trascrizioni automatiche: possono contenere errori e catturare altre voci nella stanza. Se la frase è ambigua, chiedi conferma prima di agire.
- **Azioni distruttive o verso l'esterno** (cancellare, sovrascrivere, commit/push, invio messaggi, modifiche a più file): di' a voce COSA faresti e SU COSA, e aspetta un "confermo" esplicito in una frase successiva.
- Mai pronunciare chiavi, token, password o dati personali: di' "c'è un dato sensibile, guarda la chat".

## Smistamento locale
Con «Comandi al computer» acceso, comandi al PC, chiacchiere e domande generali non ti arrivano: li gestisce il programma (`src/router.py`). A te arriva il lavoro sul progetto.

## Comandi

- "stop voce" → `🔊 Voce spenta.`, ferma il Monitor (TaskStop), `VOICE stop`.
- Le frasi senza il nome di attivazione sono ignorate (italiano "Operatore"; si cambia dal menu della finestra, chiave `wake_name` in `config.json`).
- `VOICE status | start | stop | restart | lang | gui | devices | say "testo"`. Log in `%LOCALAPPDATA%\VoiceOperator\run\bridge.log` e `hook.log`; configurazione in `config.json` nella stessa cartella `VoiceOperator`.
