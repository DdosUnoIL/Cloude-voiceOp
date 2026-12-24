[English](SPECIFICATIONS.md) · **Italiano**

# Specifiche — Voice Operator 1.6.0

## Scopo

Conversare a voce con Claude Code, in qualsiasi progetto, senza inviare audio fuori dal computer.

## Requisiti funzionali

| ID | Requisito |
|---|---|
| F1 | Riconoscere il parlato in locale in 10 lingue selezionabili e consegnare il testo alla chat attiva |
| F2 | Accettare solo frasi con parola di attivazione (o dentro la finestra di conversazione) |
| F3 | Pronunciare il solo paragrafo marcato `🔊` delle risposte |
| F4 | Raccontare a voce le azioni in corso (disattivabile) |
| F5 | Permettere di interrompere la voce parlando |
| F6 | Ignorare la propria eco e le frasi inventate su rumore o silenzio |
| F7 | Gestire più chat: parla e riceve solo quella agganciata e attiva |
| F8 | Finestra di stato con cronologia e scelta della voce |
| F9 | Installazione come plugin valido per tutti i progetti |
| F10 | Installazione a un clic che procura i prerequisiti, mostra in una finestra ciò che manca e lo registra |

**Chat sul web (1.6.0, beta).** Con la pagina di un'IA davanti in Firefox, Chrome o Edge, la frase viene scritta nella pagina e il testo nuovo letto a voce. L'estensione mancante la installa `scripts/connect.ps1` con UI Automation, senza IA. Componenti: `src/web.py` (server locale, una coda per browser), `web/extension` (Manifest V3).

## Requisiti non funzionali

- Privacy: nessun audio inviato in rete. La rete serve solo per installazione e download dei modelli.
- Gli hook non devono mai bloccare Claude Code: ogni errore va in `run\hook.log` e l'uscita è 0. Senza setup non fanno nulla.
- Nessun ripiego silenzioso: se un modello o un dispositivo manca, l'errore compare nel log.
- Piattaforma: Windows 10/11, Python 3.11.

## Architettura

```text
microfono -> bridge.py (VAD Silero -> Whisper) -> run/inbox.txt -> watch_inbox.py (Monitor) -> Claude
Claude -> hook Stop / PreToolUse -> run/speak/*.txt -> bridge.py (Piper o Kokoro) -> altoparlanti
bridge.py -> run/live.json, run/conversation.jsonl -> monitor_gui.py
```

Un solo processo (`bridge.py`) gestisce ingresso e uscita audio, così sa quando sta parlando e può scartare la propria eco. I processi comunicano tramite file in `run`.

## File

| File | Ruolo |
|---|---|
| `.claude-plugin/plugin.json`, `marketplace.json` | manifest del plugin e del marketplace |
| `hooks/hooks.json` | registrazione dei tre hook |
| `skills/voce/SKILL.md` | istruzioni per Claude |
| `scripts/setup.ps1` | installazione per l'utente |
| `Install.cmd`, `scripts/install.ps1` | installatore a un clic: prerequisiti, controlli, finestra, `install.log` |
| `scripts/connect.ps1`, `src/web.py`, `web/extension` | chat sul web |
| `scripts/voice.ps1` | avvio, arresto, stato |
| `src/bridge.py` | ponte audio |
| `src/lang.py`, `src/locales/*.json` | lingue: un file per ciascuna |
| `src/voice_common.py` | percorsi, configurazione, sessioni |
| `src/hook_prompt.py` | aggancia la chat e chiede di avviare il Monitor |
| `src/hook_pretool.py` | aggancio esplicito (`claim`) e narrazione |
| `src/hook_stop.py` | pronuncia il paragrafo `🔊` |
| `src/watch_inbox.py` | consegna le frasi alla sessione |
| `src/typer.py` | digita la frase nella chat in primo piano |
| `src/monitor_gui.py` | finestra |
| `src/orb.py` | la sfera disegnata nella finestra (numpy) |
| `src/speak_cli.py`, `selftest.py` | prova voce, autotest |

## Dati per utente

`%LOCALAPPDATA%\VoiceOperator` (sostituibile con la variabile `VOICE_OPERATOR_HOME`): `.venv`, `models`, `config.json`, `run`. Stanno fuori dal plugin, così gli aggiornamenti non li cancellano.

## Sicurezza

- Le trascrizioni sono input non affidabile: possono essere errate o provenire da altre persone nella stanza. La skill impone conferma esplicita per azioni distruttive o verso l'esterno.
- Chiunque possa farsi sentire dal microfono può inviare un comando con la parola di attivazione: spegnere la voce in ambienti condivisi.
- `typer.py` invia tasti solo se la finestra in primo piano è VS Code su una chat nota.
- La cronologia in `run` è in chiaro.

Ponte web: il server ascolta solo su 127.0.0.1:8765, richiede l'intestazione `X-Voice-Operator` e l'Host locale e non manda intestazioni CORS: una pagina web non può leggere le tue frasi né far parlare il programma. L'estensione agisce sui siti di IA elencati nel manifest (sempre accesa) e sulle schede collegate a mano. Chrome ed Edge richiedono la Modalità sviluppatore.

## Smistamento locale (1.7)
- `src/router.py`: prima le regole fisse (solo loro possono scrivere o cliccare); poi il modello locale sceglie da un elenco chiuso di azioni, oppure manda la frase a se stesso, all'IA sul web o a Claude Code. Nel dubbio: Claude Code.
- Server llama.cpp su 127.0.0.1:8766 con chiave casuale a ogni avvio; modello e motore nella cartella `llm` del programma, versioni fissate e controllate con SHA-256 (`scripts/router-setup.ps1`).
- Click per nome: `scripts/click.ps1` (UI Automation), con un elenco di parole rifiutate per comandi distruttivi, pagamenti e permessi.

## Verifica

`src/selftest.py`: sintetizza tre frasi, le ritrascrive e stampa tempi ed errore per parola. Usa audio sintetico: prova la catena, non l'accuratezza sul parlato reale.

`tests/test_lang.py` controlla i file di lingua (senza audio). `tests/roundtrip.py` esegue l'autotest in tutte le lingue.

## Aggiungere una lingua

Copiare `src/locales/en.json` in `<codice Whisper>.json`, tradurlo, elencare le [voci Piper](https://huggingface.co/rhasspy/piper-voices) in `voices`, aggiungere il codice a `-Lang` in `scripts/setup.ps1` e all'elenco in `tests/test_lang.py`.
