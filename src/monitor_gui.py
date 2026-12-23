"""Voice Operator — finestra sul desktop: la voce è accesa? sta captando la tua voce? Claude sta parlando?

Legge run/live.json (scritto dal ponte ~5 volte al secondo) e disegna un'ONDA sinusoidale:
  - tua voce: l'ampiezza segue il volume del microfono;
  - Claude parla: l'ampiezza segue il volume REALE dell'audio che sta riproducendo (inviluppo a blocchi da 50 ms).
Solo libreria standard (tkinter). Ridimensionabile; posizione e misura si ricordano.
Con --autostart accende anche il ponte se è spento. Chiudere la finestra NON spegne il ponte.
"""
import json
import math
import os
import subprocess
import sys
import time
import tkinter as tk
from tkinter import ttk

import voice_common as vc
from lang import LANGS

PS1 = vc.CODE.parent / "scripts" / "voice.ps1"
GUI_PID = vc.RUN / "gui.pid"
GEOM = vc.RUN / "gui.geom"
NO_WIN = 0x08000000  # CREATE_NO_WINDOW
WAVE_H = 104          # altezza fissa dell'onda in pixel

BG, CARD, CARD2 = "#07090f", "#0e1220", "#161b2e"
TXT, MUTED, LINE = "#eef1fb", "#8791b0", "#222a44"
FONT = "Segoe UI"


def ctl(*cmd):
    return subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(PS1), *cmd],
        creationflags=NO_WIN,
    )


def read_live():
    try:
        return json.loads(vc.LIVE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def bridge_pid():
    try:
        pid = int(vc.PIDFILE.read_text())
    except (OSError, ValueError):
        return None
    return pid if vc.pid_alive(pid) else None


def mix(c1, c2, t):
    """Colore intermedio fra due #rrggbb (t=0 -> c1, t=1 -> c2): serve all'alone dell'onda."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def default_geometry(sw, sh):
    """Misura standard scelta dall'operatore (1001x807), ridotta se lo schermo è più piccolo; in alto a destra."""
    w, h = min(1001, sw - 40), min(807, sh - 120)     # 120 = barra del titolo, barra di Windows e margine
    return f"{w}x{h}+{max(0, sw - w - 30)}+40"


class Btn(tk.Label):
    """Pulsante piatto con effetto al passaggio del mouse."""

    def __init__(self, master, text, command, bg=CARD2, hover="#272d44", fg=TXT, width=None):
        super().__init__(master, text=text, bg=bg, fg=fg, font=(FONT, 9, "bold"), padx=14, pady=6, cursor="hand2", width=width)
        self._bg, self._hover = bg, hover
        self.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self.config(bg=self._hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))

    def recolor(self, bg, hover):
        self._bg, self._hover = bg, hover
        self.config(bg=bg)


class App:
    COLORS = {"off": "#ff5c6c", "loading": "#ffc247", "idle": "#35e0c2", "hear": "#3dff9a",
              "think": "#5b9bff", "talk": "#c58bff", "stuck": "#ffa24a"}

    def __init__(self, root):
        self.root = root
        root.title("Voice Operator")
        root.attributes("-topmost", True)
        root.minsize(380, 380)
        root.configure(bg=BG)
        sw = root.winfo_screenwidth()
        root.geometry(self.load_geom() or default_geometry(sw, root.winfo_screenheight()))
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)          # lo spazio in più va alla cronologia, MAI all'onda
        root.protocol("WM_DELETE_WINDOW", self.close)

        # --- intestazione: pallino + stato + sottotitolo ---
        head = tk.Frame(root, bg=BG)
        head.grid(row=0, column=0, sticky="we", padx=16, pady=(14, 6))
        head.columnconfigure(1, weight=1)
        self.dot = tk.Canvas(head, width=34, height=34, bg=BG, highlightthickness=0)
        self.dot.grid(row=0, column=0, rowspan=3, padx=(0, 12))
        self.ring = self.dot.create_oval(1, 1, 33, 33, fill="", outline=mix(BG, self.COLORS["off"], 0.35), width=2)
        self.glow = self.dot.create_oval(6, 6, 28, 28, fill=mix(BG, self.COLORS["off"], 0.25), outline="")
        self.oval = self.dot.create_oval(11, 11, 23, 23, fill=self.COLORS["off"], outline="")
        tk.Label(head, text="V O I C E   O P E R A T O R", font=(FONT, 8, "bold"), fg=MUTED, bg=BG, anchor="w").grid(row=0, column=1, sticky="we")
        t = self.t = vc.tr()
        self.state = tk.Label(head, text=t["off"].upper(), font=(FONT, 15, "bold"), fg=TXT, bg=BG, anchor="w")
        self.state.grid(row=1, column=1, sticky="we")
        self.win = tk.Label(head, text="", font=(FONT, 9), fg=MUTED, bg=BG, anchor="w")
        self.win.grid(row=2, column=1, sticky="we")
        # chat attiva (quella che riceve i messaggi vocali) in alto a destra: controllo diretto
        self.chat_lbl = tk.Label(head, text=t["active_chat"], font=(FONT, 8, "bold"), fg=MUTED, bg=BG, anchor="e")
        self.chat_lbl.grid(row=0, column=2, sticky="e", padx=(12, 0))
        self.chat_name = tk.Label(head, text="—", font=(FONT, 12, "bold"), fg=TXT, bg=BG, anchor="e", justify="right", wraplength=240)
        self.chat_name.grid(row=1, column=2, rowspan=2, sticky="ne", padx=(12, 0))
        self._chat_sid, self._chat_title, self._chat_t = None, "", 0.0

        # --- onda in una scheda ---
        card = tk.Frame(root, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.grid(row=1, column=0, sticky="we", padx=16, pady=6)
        card.columnconfigure(0, weight=1)
        self.wave = tk.Canvas(card, height=WAVE_H, bg=CARD, highlightthickness=0)   # altezza FISSA, cresce solo in larghezza
        self.wave.grid(row=0, column=0, sticky="we", padx=2, pady=2)

        # --- cronologia a «fumetti» (la più recente in alto) ---
        hf = tk.Frame(root, bg=BG)
        hf.grid(row=2, column=0, sticky="nswe", padx=16, pady=(6, 6))
        hf.rowconfigure(0, weight=1)
        hf.columnconfigure(0, weight=1)
        self.hist = tk.Text(hf, bg=BG, fg=TXT, font=(FONT, 10), wrap="word", height=4, relief="flat", bd=0,
                            padx=2, pady=2, state="disabled", cursor="arrow", highlightthickness=0,
                            spacing1=0, spacing3=0, selectbackground="#33405f")
        sb = tk.Scrollbar(hf, command=self.hist.yview, troughcolor=BG, bg=CARD2, activebackground="#3a4262",
                          relief="flat", bd=0, width=10)
        self.hist.configure(yscrollcommand=sb.set)
        self.hist.grid(row=0, column=0, sticky="nswe")
        sb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        self.hist.tag_configure("user", background="#12341f", foreground="#baf5d0", lmargin1=36, lmargin2=36, rmargin=4,
                                spacing1=2, spacing3=2)
        self.hist.tag_configure("claude", background="#241a3f", foreground="#dcc8ff", lmargin1=4, lmargin2=4, rmargin=36,
                                spacing1=2, spacing3=2)
        self.hist.tag_configure("discarded", foreground="#5b6378", lmargin1=36, lmargin2=36, font=(FONT, 9, "italic"))
        self.hist.tag_configure("note", foreground="#f2b01e", lmargin1=4, lmargin2=4)
        self.hist.tag_configure("ts_user", foreground=MUTED, font=(FONT, 8), justify="right", lmargin1=36, lmargin2=36, spacing1=8)
        self.hist.tag_configure("ts_claude", foreground=MUTED, font=(FONT, 8), lmargin1=4, lmargin2=4, spacing1=8)
        self.hist.tag_configure("ts_discarded", foreground="#475068", font=(FONT, 8), lmargin1=36, lmargin2=36, spacing1=8)
        self.hist.tag_configure("ts_note", foreground=MUTED, font=(FONT, 8), lmargin1=4, lmargin2=4, spacing1=8)
        self.hist.tag_configure("copy", foreground="#8fa8ff", underline=True)
        self.hist.tag_bind("copy", "<Enter>", lambda e: self.hist.config(cursor="hand2"))
        self.hist.tag_bind("copy", "<Leave>", lambda e: self.hist.config(cursor="arrow"))
        self.copies = 0
        self.conv_pos = 0
        self.load_history()

        # --- barra comandi ---
        bar = tk.Frame(root, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bar.grid(row=3, column=0, sticky="we", padx=16, pady=(4, 14))
        bar.columnconfigure(1, weight=1)
        tk.Label(bar, text=t["voice"], font=(FONT, 8, "bold"), fg=MUTED, bg=CARD).grid(row=0, column=0, padx=(12, 6), pady=10)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("V.TCombobox", fieldbackground=CARD2, background=CARD2, foreground=TXT, arrowcolor=TXT,
                        bordercolor=LINE, lightcolor=CARD2, darkcolor=CARD2, selectbackground=CARD2, selectforeground=TXT)
        style.map("V.TCombobox", fieldbackground=[("readonly", CARD2)], foreground=[("readonly", TXT)])
        root.option_add("*TCombobox*Listbox.background", CARD2)
        root.option_add("*TCombobox*Listbox.foreground", TXT)
        root.option_add("*TCombobox*Listbox.selectBackground", "#33405f")
        self.voices = vc.list_voices()
        cur = vc.get_choice()
        self.vbox = ttk.Combobox(bar, state="readonly", style="V.TCombobox", values=[v["label"] for v in self.voices])
        for i, v in enumerate(self.voices):
            if v["engine"] == cur["engine"] and v["voice"] == cur["voice"]:
                self.vbox.current(i)
        self.vbox.grid(row=0, column=1, sticky="we", pady=10)
        self.vbox.bind("<<ComboboxSelected>>", lambda e: self.pick_voice())       # la prova parte solo col pulsante
        Btn(bar, t["try"], lambda: self.pick_voice(test=True)).grid(row=0, column=2, padx=(8, 0), pady=10)
        Btn(bar, t["clear"], self.clear_history).grid(row=0, column=3, padx=(6, 0), pady=10)
        self.power = Btn(bar, t["on_btn"], self.toggle_power)
        self.power.grid(row=0, column=4, padx=(6, 12), pady=10)
        self.narr = tk.BooleanVar(value=self.read_narr())
        tk.Checkbutton(bar, text=t["narrate"], variable=self.narr, command=self.save_narr, fg=MUTED, bg=CARD,
                       selectcolor=CARD2, activebackground=CARD, activeforeground=TXT, font=(FONT, 9),
                       bd=0, highlightthickness=0).grid(row=2, column=0, columnspan=5, sticky="w", padx=10, pady=(0, 10))
        row = tk.Frame(bar, bg=CARD)                       # velocità e lingua, una accanto all'altra
        row.grid(row=1, column=0, columnspan=5, sticky="we", padx=12, pady=(0, 8))
        row.columnconfigure(1, weight=1)
        tk.Label(row, text=t["speed"], font=(FONT, 8, "bold"), fg=MUTED, bg=CARD).grid(row=0, column=0, padx=(0, 6))
        self.speed_bar = tk.Scale(row, from_=-100, to=100, orient="horizontal", showvalue=False, bg=self.COLORS["talk"],
                                  activebackground="#d9b3ff", troughcolor=CARD2, highlightthickness=0, bd=0, sliderlength=18, width=10)
        self.speed_bar.set(vc.slider_from_speed(vc.cfg()["voice_speed"]))
        self.speed_bar.grid(row=0, column=1, sticky="we")
        one = tk.Label(row, text="▲ 1×", font=(FONT, 8), fg=MUTED, bg=CARD, pady=0, padx=10, cursor="hand2")   # centro: clic = velocità normale
        one.grid(row=1, column=1)
        one.bind("<Button-1>", lambda e: (self.speed_bar.set(0), self.pick_speed()))
        self.speed_bar.bind("<ButtonRelease-1>", lambda e: self.pick_speed())
        self.speed_bar.bind("<KeyRelease>", lambda e: self.pick_speed())
        self.speed_bar.bind("<Double-Button-1>", lambda e: (self.speed_bar.set(0), self.pick_speed()))     # doppio clic: torna normale
        self.lbox = ttk.Combobox(row, state="readonly", style="V.TCombobox", width=10, values=[x["name"] for x in LANGS.values()])
        self.lbox.set(t["name"])
        self.lbox.grid(row=0, column=2, sticky="e", padx=(12, 0))
        self.lbox.bind("<<ComboboxSelected>>", lambda e: self.pick_language())

        root.bind("<Configure>", self.on_resize)
        self.greet = bool(vc.cfg().get("welcome_message"))   # saluto di benvenuto, una volta per apertura della finestra
        self.phase = 0.0
        self.amp = 0.0
        self.live = None
        self.color = self.COLORS["idle"]
        self.speed = 0.25
        self.n = 0
        self.lang_proc = None
        self.tick()

    def pick_speed(self):
        """Salva la velocità: il ponte la applica dal prossimo pezzo di frase, anche a messaggio in corso."""
        pos = int(self.speed_bar.get())
        if vc.speed_from_slider(pos) == round(float(vc.cfg()["voice_speed"]), 3):
            return
        vc.set_speed(pos)

    def pick_language(self):
        """Cambia lingua: voice.ps1 scarica le voci e riavvia il ponte; quando ha finito la finestra si ridisegna (vedi tick)."""
        code = list(LANGS)[self.lbox.current()]
        if code != vc.cfg()["language"] and not self.lang_proc:
            self.lang_proc = ctl("lang", code)
            self.lbox.config(state="disabled")

    def rebuild(self):
        self.lang_proc = None
        for w in self.root.winfo_children():
            w.destroy()
        App(self.root)

    def clear_history(self):
        """Svuota la cronologia a video e il file che la alimenta (conversation.jsonl)."""
        try:
            open(vc.CONV, "wb").close()
        except OSError:
            pass
        self.conv_pos = 0
        self.hist.config(state="normal")
        self.hist.delete("1.0", "end")
        self.hist.config(state="disabled")

    def toggle_power(self):
        ctl("stop" if bridge_pid() else "start")

    def read_narr(self):
        try:
            return bool(json.loads((vc.RUN / "narration.json").read_text(encoding="utf-8-sig")).get("on", True))
        except (OSError, ValueError):
            return True

    def save_narr(self):
        (vc.RUN / "narration.json").write_text(json.dumps({"on": bool(self.narr.get())}), encoding="utf-8")

    def pick_voice(self, test=False):
        i = self.vbox.current()
        if i < 0:
            return
        v = self.voices[i]
        vc.set_choice(v["engine"], v["voice"])          # il ponte la rilegge a ogni frase: vale subito
        if test and bridge_pid():
            nome = v["label"].split(" — ")[0]
            vc.enqueue_speech(self.t["test_voice"].format(nome), dedupe_s=0, preview=True)

    # ---- persistenza geometria ----
    def load_geom(self):
        try:
            return GEOM.read_text(encoding="utf-8").strip() or None
        except OSError:
            return None

    def close(self):
        try:
            GEOM.write_text(self.root.geometry(), encoding="utf-8")
        finally:
            self.root.destroy()

    def on_resize(self, e):
        if e.widget is not self.root:
            return
        w = max(380, e.width)
        self.hist.config(font=(FONT, max(10, min(16, w // 40))))
        self.state.config(font=(FONT, max(13, min(22, w // 26)), "bold"))

    def set_state(self, key, text):
        col = self.COLORS[key]
        self.dot.itemconfig(self.oval, fill=col)
        self.dot.itemconfig(self.glow, fill=mix(BG, col, 0.28))
        self.dot.itemconfig(self.ring, outline=mix(BG, col, 0.45))
        self.state.config(text=text)
        self.color = col

    # ---- cronologia: la più recente IN ALTO, le vecchie sotto (si scorre) ----

    def add_entry(self, e):
        kind = e.get("kind", "note")
        labels = {"user": self.t["you"], "claude": "Claude", "discarded": self.t["discarded"], "note": ""}
        if kind not in labels:
            kind = "note"
        ts = time.strftime("%H:%M", time.localtime(e.get("ts", 0)))
        self.hist.config(state="normal")
        # inserisco in cima: prima il testo, poi l'intestazione sopra di esso
        self.hist.insert("1.0", f" {e.get('text', '')} \n", kind)
        head = f"{labels[kind]}  ·  {ts}\n" if labels[kind] else f"{ts}\n"
        self.hist.insert("1.0", head, "ts_" + kind)
        self.copies += 1
        tag, text = f"copy{self.copies}", e.get("text", "")
        self.hist.insert("1.end", "   ", "ts_" + kind)          # «Copia» in coda alla riga dell'ora
        self.hist.insert("1.end", self.t["copy"], ("ts_" + kind, "copy", tag))
        self.hist.tag_bind(tag, "<Button-1>", lambda ev, x=text, g=tag: self.copy(x, g))
        self.hist.config(state="disabled")

    def copy(self, text, tag):
        """Mette la frase negli appunti; la scritta diventa «Copiato» per un attimo."""
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        self.relabel(tag, self.t["copied"])
        self.root.after(1200, lambda: self.relabel(tag, self.t["copy"]))

    def relabel(self, tag, label):
        span = self.hist.tag_ranges(tag)
        if not span:            # cronologia svuotata nel frattempo
            return
        tags = self.hist.tag_names(span[0])
        self.hist.config(state="normal")
        self.hist.replace(span[0], span[1], label, tags)
        self.hist.config(state="disabled")

    def load_history(self, keep=400):
        try:
            data = vc.CONV.read_bytes()
        except OSError:
            self.conv_pos = 0
            return
        self.conv_pos = len(data)
        lines = data.decode("utf-8", errors="replace").splitlines()[-keep:]
        for ln in lines:                       # dal più vecchio al più nuovo: ogni inserimento in cima
            try:
                self.add_entry(json.loads(ln))
            except ValueError:
                pass

    def poll_history(self):
        try:
            size = vc.CONV.stat().st_size
        except OSError:
            return
        if size <= self.conv_pos:
            return
        with open(vc.CONV, "rb") as f:
            f.seek(self.conv_pos)
            chunk = f.read()
        self.conv_pos += len(chunk)
        for ln in chunk.decode("utf-8", errors="replace").splitlines():
            try:
                self.add_entry(json.loads(ln))
            except ValueError:
                pass

    def update_chat(self):
        """Nome della chat che riceve i messaggi vocali (stessa scelta di watch_inbox: vc.active_session)."""
        sid = vc.active_session()
        reg = vc.sessions_load()
        if not sid or sid not in reg:
            self.chat_name.config(text=self.t["no_chat"], fg="#ffa24a")
            self._chat_sid = None
            return
        if sid != self._chat_sid or time.time() - self._chat_t > 5:      # il titolo si rilegge solo ogni 5 s (legge la trascrizione)
            title = vc.session_title(reg[sid].get("transcript", "")) or "Claude Code"
            folder = os.path.basename(str(reg[sid].get("cwd", "")).rstrip("\\/"))
            self._chat_title = f"{title}\n{folder}" if folder else title
            self._chat_sid, self._chat_t = sid, time.time()
        self.chat_name.config(text=self._chat_title, fg=self.color)

    # ---- lettura stato (ogni ~150 ms) ----
    def refresh(self):
        d, t = read_live(), self.t
        pid = bridge_pid()
        fresh = bool(d) and (time.time() - d.get("ts", 0) < 3.0)
        target = 0.0
        self.win.config(text="")
        self.speed = 0.25
        self.power.config(text=t["off_btn"] if pid else t["on_btn"])
        if pid:
            self.power.recolor("#3a1d22", "#4d252b")
        else:
            self.power.recolor("#16382a", "#1d4a37")
        if pid is None:
            self.set_state("off", t["off"])
            self.win.config(text=t["off_hint"])
        elif not fresh:
            self.set_state("stuck", t["stuck"])
            self.win.config(text=t["stuck_hint"])
        else:
            st = d.get("state", "")
            target = float(d.get("level", 0.0))
            if self.greet and st == "listening":
                self.greet = False
                vc.enqueue_speech(vc.cfg()["welcome_message"], dedupe_s=0)
            if st == "loading":
                self.set_state("loading", t["loading"])
                self.win.config(text=t["loading_hint"])
            elif st == "speaking" and not (d.get("in_speech") and d.get("valid")):     # se mi hai interrotto (in_speech+valido) parli TU: verde, non viola
                out = d.get("output", "")
                self.set_state("talk", t["talk"])
                self.win.config(text=(t["talk_barge"] if d.get("barge_in") else t["talk_nobarge"])
                                + (f"  ·  {out}" if out else ""))
                env = d.get("out_env") or []
                if env:
                    i = int((time.time() - d.get("out_t0", 0)) / max(0.01, d.get("out_dt", 0.05)))
                    target = float(env[min(max(i, 0), len(env) - 1)])
                self.speed = 0.45
            elif st == "transcribing":
                self.set_state("think", t["think"] if d.get("valid") else t["check"])
                self.speed = 0.12
                target = 0.15 if d.get("valid") else 0.0
            elif d.get("in_speech"):
                if d.get("valid"):
                    self.set_state("hear", t["hear"])
                elif d.get("checked"):
                    self.set_state("stuck", t["ignored"])
                    self.win.config(text=t["ignored_hint"])
                    target = 0.0
                else:
                    self.set_state("idle", t["checking"])
                    self.win.config(text=t["checking_hint"])
                    target = float(d.get("level", 0.0)) * 0.6      # onda tenue già durante il controllo (prima restava piatta ~1-2 s)
            else:
                self.set_state("idle", t["listening"])
                target = 0.0                  # nessun messaggio valido in corso: onda piatta
            if st != "loading" and not (st == "speaking") and not (d.get("in_speech") and not d.get("valid")):
                left = d.get("window_until", 0) - time.time()
                self.win.config(text=(t["window_open"].format(int(left)) if left > 0 else t["say_wake"]))
        self.target = target
        self.update_chat()

    # ---- animazione dell'onda (ogni ~50 ms) ----
    def draw(self):
        c = self.wave
        w, h = max(50, c.winfo_width()), WAVE_H
        cyc = max(1.0, w / 300.0)                  # più larga la finestra, più oscillazioni: la forma resta uguale
        self.amp += (getattr(self, "target", 0.0) ** 0.6 - self.amp) * 0.45     # radice: anche i suoni deboli si vedono
        self.phase += self.speed
        c.delete("all")
        mid = h / 2
        for i in range(8):                                   # sfondo sfumato: si accende dal basso nel colore dello stato
            c.create_rectangle(0, h * i / 8, w, h * (i + 1) / 8 + 1, fill=mix(CARD, self.color, 0.015 + 0.075 * (i / 7) ** 2), outline="")
        for gx in range(0, w, 40):                           # griglia sottile
            c.create_line(gx, 0, gx, h, fill=mix(CARD, LINE, 0.55))
        c.create_line(0, mid, w, mid, fill=LINE)
        nb = max(24, w // 9)                                 # equalizzatore specchiato dietro l'onda
        step = w / nb
        for i in range(nb):
            t = i / nb
            env = math.sin(math.pi * t) ** 1.2
            v = abs(math.sin(i * 0.55 + self.phase * 1.3) * math.cos(i * 0.23 - self.phase * 0.7))
            bh = 1.5 + self.amp * env * (mid - 8) * (0.25 + 0.75 * v)
            col = mix(mix(CARD, self.color, 0.55), "#ffffff", 0.25 * t * self.amp)
            x = i * step + step / 2
            c.create_line(x, mid - bh, x, mid + bh, fill=col, width=max(2, int(step * 0.55)), capstyle="round")
        # alone (linee larghe e scure sotto) + onde nitide sopra
        layers = ((2.0, 0.0, 9, mix(CARD, self.color, 0.14)), (2.0, 0.0, 5, mix(CARD, self.color, 0.32)),
                  (2.0, 0.0, 3, self.color), (3.1, 1.7, 2, mix(CARD, self.color, 0.65)), (1.3, 3.1, 1, "#ffffff"))
        for k, (f, ph, wd, col) in enumerate(layers):
            pts = []
            for x in range(0, w + 1, 4):
                t = x / w
                env = math.sin(math.pi * t) ** 1.5                          # onda che si spegne ai bordi
                y = mid - self.amp * env * (mid - 6) * math.sin(2 * math.pi * f * cyc * t + self.phase * (1 + 0.3 * (k % 3)) + ph)
                pts += [x, y]
            c.create_line(*pts, fill=col, width=wd, smooth=True)

    def tick(self):
        if self.lang_proc and self.lang_proc.poll() is not None:
            return self.rebuild()           # la nuova App ha il suo ciclo: questo si ferma qui
        self.n += 1
        if self.n % 3 == 1:
            self.refresh()
            self.poll_history()
        self.draw()
        self.root.after(50, self.tick)


def main():
    if GUI_PID.exists():
        try:
            if vc.pid_alive(int(GUI_PID.read_text())):
                return                      # già aperta
        except ValueError:
            pass
    vc.ensure_dirs()
    GUI_PID.write_text(str(os.getpid()))
    if "--autostart" in sys.argv and bridge_pid() is None:
        ctl("start")
    root = tk.Tk()
    App(root)
    try:
        root.mainloop()
    finally:
        GUI_PID.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
