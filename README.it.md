[English](README.md) · **Italiano**

# Voice Operator per Claude Code in VS Code

Parla con Claude Code a voce: tu dici "Claude, …", la frase arriva nella chat, Claude lavora e ti risponde a voce.
Riconoscimento (Whisper) e sintesi (Piper, Kokoro) girano sul tuo PC: **l'audio non esce dal computer**. Il testo trascritto arriva a Claude come un normale messaggio.

È un plugin: si installa una volta e vale in tutti i progetti e repository che apri.

![Demo: si parla a Claude Code e si sente la risposta](docs/demo.gif)

▶ [Guardalo con l'audio](docs/demo.mp4). Demo sceneggiata (in inglese): finestra vera, conversazione simulata, voci sintetiche.

## Lingue

| Codice | Lingua | Voci | | Codice | Lingua | Voci |
|---|---|---|---|---|---|---|
| `it` | italiano | 2 + 2 Kokoro | | `pt` | portoghese | 1 |
| `en` | inglese | 2 + 2 Kokoro | | `ru` | russo | 2 |
| `es` | spagnolo | 2 | | `zh` | cinese | 1 |
| `fr` | francese | 2 | | `ar` | arabo | 1 |
| `de` | tedesco | 2 | | `he` | ebraico | 1 |

La lingua decide riconoscimento, voce, parola di attivazione, narrazione, finestra e lingua in cui Claude ti parla. Il setup sceglie quella di Windows; si cambia dal menu della finestra, chiedendolo a Claude o con `voice.ps1 lang he`. Le voci mancanti si scaricano al primo cambio.

La parola di attivazione è sempre "Claude", pronunciata nella tua lingua. Le traduzioni diverse da italiano e inglese non sono state riviste da madrelingua: correzioni benvenute (`src/locales/`).

## Requisiti

- Windows 10 o 11
- [VS Code](https://code.visualstudio.com) con l'estensione [Claude Code](https://code.claude.com). È la configurazione per cui è fatto e su cui è provato; Claude Code da solo nel terminale non è stato provato
- [Git for Windows](https://git-scm.com/download/win) (gli hook usano Git Bash)
- Python 3.11 oppure [uv](https://docs.astral.sh/uv/)
- Microfono e altoparlanti o cuffie
- Circa 3 GB di spazio su disco (di più con GPU)
- GPU NVIDIA consigliata; senza, si usa la CPU con un modello Whisper più piccolo

## Installazione

### 1. Il plugin

In Claude Code (terminale):

```text
/plugin marketplace add DdosUnoIL/Cloude-voiceOp
/plugin install voice-operator@cloude-voiceop
```

Nell'estensione VS Code: scrivi `/plugins`, scheda **Marketplaces**, aggiungi `DdosUnoIL/Cloude-voiceOp`; poi scheda **Plugins**, installa `voice-operator` con ambito *user*.

Riavvia la sessione (o `/reload-plugins`).

### 2. Ambiente e modelli (una volta sola)

In una chat scrivi **installa la voce**: Claude chiede conferma ed esegue il setup.

In alternativa a mano:

```powershell
git clone https://github.com/DdosUnoIL/Cloude-voiceOp
powershell -ExecutionPolicy Bypass -File Cloude-voiceOp\scripts\setup.ps1
```

Opzioni: `-Lang <codice>` (lingua, predefinita: quella di Windows), `-Cpu` (ignora la GPU), `-NoShortcut` (niente icona sul desktop).

### 3. Prova

Scrivi **attiva la voce**, aspetta "Voce attiva. Ti ascolto." e di': *"Claude, dimmi cosa c'è in questa cartella"*.

## Documentazione

- [Novità per versione](CHANGELOG.md) (in inglese)
- [Istruzioni d'uso](docs/USO.md): comandi, finestra, configurazione, problemi frequenti
- [Specifiche](docs/SPECIFICHE.md): requisiti, architettura, file, sicurezza

## Aggiornare e disinstallare

```text
/plugin marketplace update cloude-voiceop
/plugin update voice-operator@cloude-voiceop
/plugin uninstall voice-operator@cloude-voiceop
```

Dopo un aggiornamento che cambia i pacchetti, rilancia `setup.ps1`. Per rimuovere anche dati e modelli cancella `%LOCALAPPDATA%\VoiceOperator` e l'icona sul desktop.

## Da sapere prima di usarlo

- Con la voce accesa, **ogni chat in cui scrivi si aggancia** alla voce.
- Se la chat in primo piano non ha l'ascolto attivo, il programma **digita** la frase nella chat di VS Code e preme Invio (`type_into_focus` in configurazione per spegnerlo).
- Le trascrizioni possono sbagliare: controlla prima di confermare azioni distruttive.
- La cronologia di ciò che dici resta in chiaro in `%LOCALAPPDATA%\VoiceOperator\run`.

## Componenti di terze parti

Modelli e pacchetti non sono inclusi nel repository: li scarica il setup, ciascuno con la propria licenza ([faster-whisper](https://github.com/SYSTRAN/faster-whisper), [piper-tts](https://github.com/OHF-Voice/piper1-gpl) che è GPL, [voci Piper](https://huggingface.co/rhasspy/piper-voices), [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx), [Silero VAD](https://github.com/snakers4/silero-vad)). Alcune voci limitano l'uso commerciale: controlla le loro schede.

## Licenza

Copyright © 2026 Daniel ([DdosUnoIL](https://github.com/DdosUnoIL)). [GPL-3.0-or-later](LICENSE), perché il motore vocale [Piper](https://github.com/OHF-Voice/piper1-gpl) è GPL. I modelli delle voci si scaricano dai rispettivi autori e mantengono le loro licenze, alcune solo per uso non commerciale.
