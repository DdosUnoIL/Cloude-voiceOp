[English](README.md) · **Italiano**

# Voice Operator per Claude Code in VS Code

Parla con Claude Code a voce: tu dici "Claude, …", la frase arriva nella chat, Claude lavora e ti risponde a voce.
Riconoscimento (Whisper) e sintesi (Piper, Kokoro) girano sul tuo PC: **l'audio non esce dal computer**. Il testo trascritto arriva a Claude come un normale messaggio.

È un plugin: si installa una volta e vale in tutti i progetti e repository che apri.

![Demo: si parla a Claude Code e si sente la risposta](docs/demo.gif)

▶ [Guardalo con l'audio](docs/demo.mp4). Demo sceneggiata (in inglese): registrazione vera di finestre vere (VS Code, Claude Code su un progetto usa e getta, Gemini, ChatGPT) con profili vuoti. Uno script passa le frasi al programma come testo e le pronuncia con voci sintetiche; nelle scene web scrive nella pagina al posto dell'estensione.

## Canali e video nella tua lingua (dalla 1.9)

Di' «segui il canale ynetalerts» e ogni messaggio nuovo di quel canale Telegram pubblico arriva tradotto e letto. Copia il link di un video e di' «traduci in tempo reale»: il video va senza audio e senti la traduzione. La traduzione usa il tuo account di Claude Code.

[Guarda la demo](https://cdn.jsdelivr.net/gh/DdosUnoIL/Cloude-voiceOp@main/docs/demo_traduzione.mp4)

## Chat sul web: Gemini, ChatGPT, Claude (beta)

Metti davanti la pagina di un'IA in **Firefox, Chrome o Edge** e di' «Operatore, …». La frase viene scritta e inviata, e la risposta letta a voce.

La prima volta il programma si collega da solo (senza IA): carica l'estensione in `web/extension` e la accende, usando tastiera e mouse per pochi secondi (ti avvisa di non toccarli).

Da sapere prima di usarlo:
- In Chrome ed Edge attiva la **Modalità sviluppatore**, necessaria per caricare un'estensione locale. In Firefox l'estensione è temporanea e viene ricaricata dopo ogni riavvio.
- La frase va al sito dell'IA che hai davanti, con le sue regole. L'estensione parla solo col programma sul tuo PC (127.0.0.1) sulle pagine delle IA (lì è sempre accesa e legge le risposte) e sulle schede che colleghi con `Alt+Shift+O`.
- L'installazione automatica funziona con browser in **italiano o inglese**. La pagina si riconosce dal titolo.
- Provata su Windows con Firefox Developer Edition, Chrome 159 ed Edge 159, su Gemini e ChatGPT.

## Comandi al computer e modello locale (dalla 1.7)

Un piccolo modello sul tuo PC (Qwen3-VL-2B, eseguito da llama.cpp; circa 1,6 GB, GPU NVIDIA) smista quello che dici. Si accende e spegne dal menu ☰ (**Comandi al computer**). Di' prima il nome di attivazione.

Se hai già sul PC un modello più grande (Gemma 4 26B con llama.cpp) o [Strata](https://github.com/Niko1221/Strata) con Qwen4-35B, il programma li usa: capisce la frase anche detta a parole tue e traduce in locale. Il motore si sceglie dal menu ☰ → **Modelli**. L'installazione non li scarica.

| Cosa dici | Cosa succede |
|---|---|
| «apri il blocco note», «vai su youtube», «passa a firefox», «scorri in basso», «nuova pagina» | lo fa sul PC |
| «apri il file fattura» | il documento o l'immagine più recente in Desktop, Documenti, Download (mai programmi o script) |
| «detta …» (anche «scrivi …» fuori dalle chat IA), «premi invio», «a capo» | detta nel programma davanti |
| «clicca Salva» | clicca il pulsante con quel nome |
| «apri Gemini e chiedi …» | apre la pagina, la collega e fa la domanda |
| «guarda lo schermo», «descrivi l'ultima foto» | guarda il modello locale; l'immagine resta sul PC |
| chiacchiere e consigli leggeri | risponde il modello locale |
| domande sui fatti (meteo, ore, notizie…) | **vanno all'IA sul web** (Gemini, o la scheda già collegata): il testo arriva a quel servizio |
| tutto ciò che riguarda progetto o codice, e ogni dubbio | Claude Code |

Cancellare, pagare, disinstallare, concedere permessi, Invio in terminali, finestre di dialogo e VS Code non si fanno a voce. Le frasi fisse dei comandi sono solo in italiano e inglese. Il modello è piccolo: le sue risposte sono semplici.

Per decidere tu, inizia dicendo a chi è: «per Claude», «per Gemini», «per ChatGPT», «per il web», «per il computer». La tua scelta vale più del modello.

Se nessuna chat è in ascolto, la frase va in VS Code; senza VS Code si apre Claude Code in un terminale ridotto a icona; senza Claude Code va all'IA sul web.

Schermata a un'IA sul web: «chiedi a Gemini con uno screenshot dello schermo che cos'è» apre la pagina, incolla l'immagine e la domanda e legge la risposta. L'immagine **viene inviata a quel servizio**.

## Lingue

| Codice | Lingua | Voci | | Codice | Lingua | Voci |
|---|---|---|---|---|---|---|
| `it` | italiano | 2 + 2 Kokoro | | `pt` | portoghese | 1 |
| `en` | inglese | 2 + 2 Kokoro | | `ru` | russo | 2 |
| `es` | spagnolo | 2 | | `zh` | cinese | 1 |
| `fr` | francese | 2 | | `ar` | arabo | 1 |
| `de` | tedesco | 2 | | `he` | ebraico | 1 |

La lingua decide riconoscimento, voce, parola di attivazione, narrazione, finestra e lingua in cui Claude ti parla. Il setup sceglie quella di Windows; si cambia dal menu della finestra, chiedendolo a Claude o con `voice.ps1 lang he`. Le voci mancanti si scaricano al primo cambio.

La parola di attivazione è "Operatore" nella lingua scelta (Operator, Operador, Opérateur…) e cambia con lei; dal menu della finestra (Nomi → Nome di attivazione) scegli la parola che vuoi. Le traduzioni diverse da italiano e inglese non sono state riviste da madrelingua: correzioni benvenute (`src/locales/`).

## Requisiti

- Windows 10 o 11
- Microfono e altoparlanti o cuffie
- Circa 5 GB liberi su disco
- GPU NVIDIA consigliata; senza, si usa la CPU con un modello Whisper più piccolo
- Per Claude Code: [VS Code](https://code.visualstudio.com) con l'estensione [Claude Code](https://code.claude.com) (la configurazione su cui è provato; il terminale da solo non è stato provato)
- Per le chat sul web: Firefox, Chrome o Edge

Python e Git non servono già installati: ci pensa l'installatore.

## Installazione

### 1. Un clic

**La via più semplice:** scarica **[VoiceOperator-Setup.cmd](https://github.com/DdosUnoIL/Cloude-voiceOp/releases/latest/download/VoiceOperator-Setup.cmd)** e fai doppio clic: scarica l'ultima versione e installa tutto, Python compreso. Oppure a mano:

[Scarica l'ultima versione](https://github.com/DdosUnoIL/Cloude-voiceOp/releases/latest) (Source code, zip), estraila in una cartella che terrai e fai doppio clic su **`Install.cmd`**. Se Windows avvisa che il file è scaricato, scegli *Ulteriori informazioni → Esegui comunque*.

L'installatore:
- installa ciò che manca (uv e Python 3.11, e Git se hai VS Code o Claude Code, tramite `winget`), i pacchetti, Whisper, le voci e l'icona sul desktop;
- controlla spazio su disco, microfono, uscita audio e browser;
- mostra in una finestra quello che non è riuscito a fare e scrive tutto in `%LOCALAPPDATA%\VoiceOperator\install.log`.

Rilanciarlo installa solo ciò che manca. Opzioni: `-Check` (solo controllo), `-Lang <codice>`, `-Cpu`, `-NoShortcut`.

### 2. Il plugin di Claude Code (solo per parlare con Claude Code)

In Claude Code (terminale):

```text
/plugin marketplace add DdosUnoIL/Cloude-voiceOp
/plugin install voice-operator@cloude-voiceop
```

Nell'estensione VS Code: scrivi `/plugins`, scheda **Marketplaces**, aggiungi `DdosUnoIL/Cloude-voiceOp`; poi scheda **Plugins**, installa `voice-operator` con ambito *user*. Riavvia la sessione (o `/reload-plugins`).

Se hai saltato il passo 1, scrivi in una chat **installa la voce**: Claude chiede conferma ed esegue l'installatore.

### 3. Prova

Scrivi **attiva la voce**, aspetta "Voce attiva. Ti ascolto." e di': *"Operatore, dimmi cosa c'è in questa cartella"*. Per le sole chat sul web apri l'icona **Voice Operator** sul desktop, metti davanti Gemini o ChatGPT e parla.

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

Dopo un aggiornamento che cambia i pacchetti, rilancia `Install.cmd`. Per rimuovere anche dati e modelli cancella `%LOCALAPPDATA%\VoiceOperator` e l'icona sul desktop.

## Da sapere prima di usarlo

- Con la voce accesa, **ogni chat in cui scrivi si aggancia** alla voce.
- Se la chat in primo piano non ha l'ascolto attivo, il programma **digita** la frase nella chat di VS Code e preme Invio (`type_into_focus` in configurazione per spegnerlo).
- Le trascrizioni possono sbagliare: controlla prima di confermare azioni distruttive.
- La cronologia di ciò che dici resta in chiaro in `%LOCALAPPDATA%\VoiceOperator\run`.

## Componenti di terze parti

Modelli e pacchetti non sono inclusi nel repository: li scarica il setup, ciascuno con la propria licenza ([faster-whisper](https://github.com/SYSTRAN/faster-whisper), [piper-tts](https://github.com/OHF-Voice/piper1-gpl) che è GPL, [voci Piper](https://huggingface.co/rhasspy/piper-voices), [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx), [Silero VAD](https://github.com/snakers4/silero-vad)). Alcune voci limitano l'uso commerciale: controlla le loro schede.

## Licenza

Copyright © 2026 Daniel ([DdosUnoIL](https://github.com/DdosUnoIL)). [GPL-3.0-or-later](LICENSE), perché il motore vocale [Piper](https://github.com/OHF-Voice/piper1-gpl) è GPL. I modelli delle voci si scaricano dai rispettivi autori e mantengono le loro licenze, alcune solo per uso non commerciale.
