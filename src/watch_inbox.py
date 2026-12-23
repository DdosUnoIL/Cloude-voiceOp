"""Osservatore di inbox.txt per il Monitor di Claude Code.

Stampa ogni frase NUOVA ("[voce#N] testo") una sola volta e termina dopo --max-minutes con una riga di
scadenza (il Monitor ha un limite di 30 min: l'uscita sveglia Claude, che lo riarma). Il nuovo osservatore
riprende dall'ultimo numero stampato (run/watch.seq): nessuna frase persa nel passaggio, nessun doppione.
Con --session <id>: stampa la frase SOLO se questa è la chat attiva (quella in primo piano o l'ultima in cui hai scritto);
ogni sessione ha il suo file di avanzamento (run/watch.<id>.seq).
"""
import argparse
import pathlib
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import voice_common as vc

sys.stdout.reconfigure(encoding="utf-8")      # accenti corretti nel Monitor (console Windows = cp1252)

RUN = vc.RUN
INBOX = RUN / "inbox.txt"
SEQ = RUN / "watch.seq"
PAT = re.compile(r"^\[voce#(\d+)\]")


def seqs():
    if not INBOX.exists():
        return []
    out = []
    for line in INBOX.read_text(encoding="utf-8", errors="replace").splitlines():
        m = PAT.match(line)
        if m:
            out.append((int(m.group(1)), line))
    return out


ap = argparse.ArgumentParser()
ap.add_argument("--max-minutes", type=float, default=25.0)
ap.add_argument("--session", default="")
a = ap.parse_args()
if a.session:
    SEQ = RUN / f"watch.{a.session}.seq"
cur = seqs()
if SEQ.exists() and SEQ.read_text().strip().isdigit():
    last = int(SEQ.read_text().strip())
else:
    last = cur[-1][0] if cur else 0          # prima volta: niente storico vecchio
    SEQ.write_text(str(last))
end = time.time() + a.max_minutes * 60
ALIVE = RUN / f"watch.{a.session}.alive"      # battito: dice a hook_prompt.py che questa chat ha il Monitor attivo
beat = 0.0
while time.time() < end:
    if a.session and time.time() - beat > 2:
        beat = time.time()
        ALIVE.write_text(str(beat))
    for n, line in seqs():
        if n > last:
            last = n
            SEQ.write_text(str(last))
            if not a.session or vc.active_session() == a.session:      # le altre chat non vedono la frase
                print(line, flush=True)
    time.sleep(0.3)
print(f"[voce-sistema] SCADENZA monitor: riarma subito watch_inbox.py (riprende dopo #{last})", flush=True)
