"""Lingue: un file per lingua in locales/. Per aggiungerne una basta un nuovo <codice>.json con le stesse chiavi di en.json."""
import json
import pathlib
import re
import unicodedata

LANGS = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((pathlib.Path(__file__).parent / "locales").glob("*.json"))}
for _t in LANGS.values():
    _t.setdefault("monitor_msg", LANGS["en"]["monitor_msg"])      # istruzione per Claude: l'inglese va bene, cambia solo la lingua richiesta

_CJK = "\\u3040-\\u30ff\\u4e00-\\u9fff"


def _number(n, code):
    """0-99 in lettere, come li dice la voce (Whisper scrive «1, 2, 3»).
    ponytail: solo it/en; nelle altre lingue il confronto con l'eco è un po' meno preciso sui numeri."""
    if code == "it":
        un = "zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici diciassette diciotto diciannove".split()
        if n < 20:
            return un[n]
        t, u = divmod(n, 10)
        base = "venti trenta quaranta cinquanta sessanta settanta ottanta novanta".split()[t - 2]
        if u == 0:
            return base
        return (base[:-1] if u in (1, 8) else base) + ("tre" if u == 3 else un[u])
    if code == "en":
        un = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
        if n < 20:
            return un[n]
        t, u = divmod(n, 10)
        base = "twenty thirty forty fifty sixty seventy eighty ninety".split()[t - 2]
        return base if u == 0 else base + " " + un[u]
    return str(n)


def says(text, words):
    """True se una parola del testo comincia come una di queste, a meno dell'ultima lettera («operator» vale «operatore»)."""
    low = " " + " ".join(re.findall(r"\w+", text.lower()))
    return any(f" {w.lower()[:max(4, len(w) - 1)]}" in low for w in words)


def own_echo(heard, mine, wake_words):
    """True se, tolto il nome, ciò che ho sentito sta tutto in ciò che sto dicendo o nel suggerimento dato a Whisper:
    è la mia voce rientrata, con il nome inventato («Operatore, plugin»). Il nome da solo, o parole nuove, fermano."""
    rest = {w for w in norm(heard) if not says(w, wake_words)}
    return bool(rest) and rest <= set(norm(mine))


def renamed(v, name):
    """Il nome scelto al posto di «Claude», anche scritto in arabo, ebraico, russo o cinese; «Claude Code» resta, è il programma."""
    if isinstance(v, list):
        return [renamed(x, name) for x in v]
    if not isinstance(v, str) or name.lower() == "claude":
        return v
    return re.sub("(?:Claude|كلود|קלוד|Клод|克劳德)(?! Code)", lambda m: name, v)


def segments(text, least=25):
    """Pezzi brevi (frasi e incisi) da leggere uno alla volta: tra l'uno e l'altro si possono cambiare voce e velocità.
    I pezzi più corti di `least` caratteri si uniscono al successivo, per non spezzare la cadenza."""
    out, buf = [], ""
    for part in re.split(r"(?<=[.!?;:,،؟])\s+|(?<=[。！？；：，、])", text):
        if part.strip():
            buf = f"{buf} {part.strip()}".strip()
            if len(buf) >= least:
                out.append(buf)
                buf = ""
    return out + [buf] if buf else out


def norm(s, code="it"):
    """Parole confrontabili: minuscole, senza punteggiatura né segni vocalici (arabo, ebraico); il cinese un carattere per parola."""
    s = "".join(c for c in s.lower() if unicodedata.category(c) != "Mn")
    s = re.sub(f"([{_CJK}])", r" \1 ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return [_number(int(w), code) if w.isdecimal() and int(w) < 100 else w for w in s.split()]


def strip_wake(text, code, wake_words):
    """(testo senza parola di attivazione, trovata). Nelle prime 3 parole vale ogni variante; dopo solo quelle non ambigue (wake_mid)."""
    t = LANGS.get(code, LANGS["en"])
    for alias in t["aliases"]:          # «Claude» scritto con i caratteri della lingua (cinese)
        text = text.replace(alias, " Claude ")
    for w in wake_words:                # un nome cinese si cerca intero e si confronta come una parola sola
        if any("\u4e00" <= ch <= "\u9fff" for ch in w):
            text = text.replace(w, " voxwake ")
            wake_words = [*wake_words, "voxwake"]
    text = text.strip()
    words = norm(text, code)
    mid = t["wake_mid"]
    for i, w in enumerate(words):
        if w in wake_words and (i < 3 or w in mid):
            edge = f"[^\\W{_CJK}]"                 # lettera che non sia cinese: lì le parole non hanno spazi
            m = re.search(f"(?<!{edge}){re.escape(w)}(?!{edge})", text, re.IGNORECASE)
            if not m:
                continue
            rest = text[m.end():].lstrip(" ,.:;!-、，。：！？،")
            return (rest if i < 3 else (text[:m.start()].rstrip(" ,،，") + " " + rest).strip()), True
    return text, False
