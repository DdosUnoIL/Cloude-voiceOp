[English](USAGE.md) · **Italiano**

# Istruzioni d'uso

## In chat

| Scrivi o di' | Effetto |
|---|---|
| `attiva la voce` | accende il ponte vocale e aggancia la chat |
| `Claude, …` | manda la frase alla chat attiva |
| `stop voce` | spegne |
| `installa la voce` | esegue il setup |
| `cambia la lingua della voce in inglese` | cambia lingua |

La skill si può richiamare anche con `/voice-operator:voce`.

Ogni frase deve **iniziare con il nome di attivazione** ("Operatore" se non lo cambi dal menu della finestra); dopo un'attivazione si può continuare per 25 secondi senza ripeterlo. Mentre Claude parla puoi interromperlo dicendo il nome di attivazione.

La chat **attiva** è quella in primo piano in VS Code; se stai guardando altro, l'ultima in cui hai scritto.

## Finestra Voice Operator

Si apre dall'icona sul desktop o chiedendo "apri la finestra della voce". Mostra lo stato, la chat attiva e una sfera di luce che si muove con il volume: verde quando ascolta te, viola quando parla Claude. Con la cronologia chiusa si vede su una riga l'ultima frase detta (tua o di Claude). **▸ Cronologia** apre le frasi (più recente in alto) e la finestra si allarga; richiudendola torna piccola, e ciascuna delle due misure viene ricordata. In **☰ Impostazioni** ci sono voce, prova, velocità, lingua, «Racconta cosa faccio», pulisci e accendi/spegni. Chiudere la finestra non spegne la voce.

- **Copia**: accanto all'ora di ogni frase, la mette negli appunti.
- **Velocità**: ☰ Impostazioni → Velocità apre un cursore; al centro è normale, a sinistra più lenta, a destra più veloce. Un clic su **▲ 1×** torna al centro.
- **Rifletto ON/OFF**: su ON le pause non inviano nulla; le frasi si raccolgono e partono insieme quando premi **Invia**. Su OFF valgono i tempi normali.
- **Nessuna chat collegata**: all'avvio e a ogni messaggio una finestrella spiega come collegarne una.
- Voce e velocità cambiano anche a messaggio in corso, dal pezzo di frase successivo. La voce si prova con **☰ Impostazioni → Prova**.

## Chat sul web (beta)

Con la pagina di un'IA (Gemini, ChatGPT, Claude) davanti in Firefox, Chrome o Edge, di' il nome di attivazione e la frase. Se l'estensione manca o è spenta, il programma la installa, la accende e poi invia la frase. Sulle pagine delle IA (Gemini, ChatGPT, Claude, Copilot, Perplexity) la lettura è sempre accesa, anche per le domande scritte a mano; su ogni altra pagina la accende `Alt+Shift+O`. A mano: `scripts\connect.ps1 -Browser chrome -Url https://gemini.google.com`.

## Comandi al computer e modello locale (dalla 1.7)

Un piccolo modello sul tuo PC (Qwen3-VL-2B, eseguito da llama.cpp; circa 1,6 GB, GPU NVIDIA) smista quello che dici. Si accende e spegne dal menu ☰ (**Comandi al computer**). Di' prima il nome di attivazione.

Puoi dire tu il destinatario all'inizio, e vince sullo smistamento: «per Claude …», «per Gemini …», «per ChatGPT …», «per web …», «per il computer …», «per l'operatore …» o «per operatore …» (la fa il programma sul PC), «per Muse …» (va a Claude). Se nessuna chat è in ascolto, la frase va in VS Code, oppure si apre Claude Code in un terminale ridotto a icona, oppure va all'IA sul web. «Per Gemini, uno screenshot e chiedigli …» gli manda l'immagine dello schermo.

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

## Canali e video (dalla 1.9)

| Di' o scrivi | Cosa succede |
|---|---|
| segui il canale NOME | i messaggi nuovi del canale Telegram pubblico arrivano tradotti e letti |
| smetti di seguire NOME | si ferma |
| scrivi nel canale NOME, messaggio | tradotto e scritto in Telegram; Invio lo premi tu |
| traduci il video | legge la traduzione del video di cui hai copiato il link |
| traduci in tempo reale | riproduce senza audio il link o il file copiato e legge la traduzione al passo |
| ascolta il video | lo avvii tu, la traduzione segue con qualche secondo di ritardo (Windows 10 2004 o più recente) |
| ferma il video | si ferma |

Per i siti diversi da Telegram serve yt-dlp: il programma chiede prima di installarlo.

## Comandi diretti

`scripts\voice.ps1 status | start | stop | restart | lang <codice> | gui | devices | say "testo"`

Autotest senza microfono:

```powershell
& "$env:LOCALAPPDATA\VoiceOperator\.venv\Scripts\python.exe" src\selftest.py
```

## Configurazione

File `%LOCALAPPDATA%\VoiceOperator\config.json`. Basta scrivere le voci da cambiare, poi `stop` e `start`.

| Chiave | Predefinito | Significato |
|---|---|---|
| `mic`, `speaker` | `""` | parte del nome del dispositivo; vuoto = predefinito di Windows |
| `whisper_model` | `large-v3-turbo` (CPU: `small`) | modello di riconoscimento |
| `whisper_device`, `whisper_compute` | `cuda`, `float16` (CPU: `cpu`, `int8`) | dove gira Whisper |
| `language` | lingua di Windows | `it en es fr de pt ru zh ar he`; si cambia con `voice.ps1 lang <codice>`, che scarica anche le voci |
| `wake_words` | `claude` e varianti | parole di attivazione |
| `conversation_window_s` | `25` | secondi in cui parlare senza parola di attivazione |
| `voice_speed` | `1.0` | maggiore = più lenta; la scrive il cursore della finestra |
| `barge_in` | `auto` | interruzione a voce |
| `silence_end_s` | `0.9` | pausa che chiude la frase |
| `ack_phrases` | 4 frasi | conferma alla ricezione; `[]` = nessuna |
| `welcome_message` | saluto | detto all'apertura della finestra; `""` = nessuno |
| `type_into_focus` | `true` | digita nella chat in primo piano se non ha l'ascolto attivo |
| `claude_decides` | `false` | ogni frase va a Claude, che decide cosa fare |
| `explicit` | `false` | non passa niente se non dici a chi è |
| `prompt_hint` | contesto tecnico | parole del tuo dominio, aiuta il riconoscimento |

L'elenco completo è in `DEFAULT_CFG`, in [voice_common.py](../src/voice_common.py).

## Problemi frequenti

| Sintomo | Cosa fare |
|---|---|
| `NON INSTALLATO` | eseguire `Install.cmd` |
| Problemi di installazione | leggere `%LOCALAPPDATA%\VoiceOperator\install.log`; `Install.cmd -Check` elenca cosa manca |
| Il ponte non parte | `voice.ps1 status` mostra le ultime righe di log e gli errori |
| Errore CUDA | rilanciare con `-Cpu` e impostare `whisper_device: cpu`, `whisper_compute: int8` |
| Non mi sente | `voice.ps1 devices`, poi impostare `mic` |
| Frasi ignorate | iniziare con il nome di attivazione; guardare `run\bridge.log` |
| Claude non risponde a voce | la chat deve essere agganciata (`attiva la voce`) e il plugin abilitato |
| Si sente due volte | c'è una vecchia installazione con hook in `~/.claude/settings.json`: rimuoverli |

## Limiti

- Solo Windows.
- In ebraico riconoscimento e pronuncia sono più deboli che nelle altre lingue. Su CPU (modello `small`) ebraico, arabo e cinese sono sensibilmente meno precisi.
- Un microfono lontano peggiora molto il riconoscimento.
- Rumore di fondo (TV) può produrre frasi spurie: le filtra in parte la parola di attivazione.
- Cuffie Bluetooth: usare il loro microfono abbassa la qualità audio; meglio un altro microfono.
