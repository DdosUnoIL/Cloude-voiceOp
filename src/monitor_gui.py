"""Voice Operator — finestra sul desktop: la voce è accesa? sta captando la tua voce? Claude sta parlando?

Legge run/live.json (scritto dal ponte ~5 volte al secondo) e disegna una SFERA di luce (orb.py):
  - tua voce: l'ampiezza segue il volume del microfono;
  - Claude parla: l'ampiezza segue il volume REALE dell'audio che sta riproducendo (inviluppo a blocchi da 50 ms).
Solo libreria standard (tkinter). Ridimensionabile; posizione e misura si ricordano.
Con --autostart accende anche il ponte se è spento. Chiudere la finestra NON spegne il ponte.
"""
import ctypes
import json
import math
import os
import pathlib
import subprocess
import sys
import time
import tkinter as tk
from tkinter import filedialog
from tkinter import font as tkfont

import follow
import orb
import router
import typer
import voice_common as vc
import web
from lang import LANGS, renamed

PS1 = vc.CODE.parent / "scripts" / "voice.ps1"
GUI_PID = vc.RUN / "gui.pid"
GEOM = vc.RUN / "gui.geom"
SECTIONS = vc.RUN / "gui.sections.json"
SIZES = vc.RUN / "gui.sizes.json"
NO_WIN = 0x08000000  # CREATE_NO_WINDOW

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


# Misure scelte dall'operatore: piccola con la cronologia chiusa, grande quando è aperta.
SIZES_DEFAULT = {"compact": (429, 314), "full": (1001, 811)}


def fit_size(w, h, sw, sh):
    """La misura, ridotta se lo schermo è più piccolo."""
    return min(w, sw - 40), min(h, sh - 120)            # 120 = barra del titolo, barra di Windows e margine


def default_geometry(sw, sh, size=SIZES_DEFAULT["compact"]):
    """Prima apertura: in alto a destra."""
    w, h = fit_size(*size, sw, sh)
    return f"{w}x{h}+{max(0, sw - w - 30)}+40"


def installed_whisper(used):
    """I modelli di riconoscimento già scaricati (cache di Hugging Face), più quello in uso."""
    hub = pathlib.Path(os.environ.get("HF_HOME") or pathlib.Path.home() / ".cache" / "huggingface") / "hub"
    return sorted({used, *(d.name.split("faster-whisper-", 1)[1] for d in hub.glob("models--*faster-whisper-*") if any(d.glob("snapshots/*/model.bin")))})


def read_sections():
    try:
        saved = json.loads(SECTIONS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {k: bool(saved.get(k)) for k in ("history",)}


def dark_title(window):
    """Barra del titolo e menu scuri, come il resto della finestra (Windows 10/11; dove non si può restano chiari)."""
    try:
        from ctypes import byref, c_int, c_void_p, windll
        window.update_idletasks()
        windll.user32.GetAncestor.restype = c_void_p
        hwnd = c_void_p(windll.user32.GetAncestor(c_void_p(window.winfo_id()), 2))
        for attr, value in ((20, 1), (35, int(BG[5:7] + BG[3:5] + BG[1:3], 16))):    # modo scuro; colore della barra (BGR)
            windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, byref(c_int(value)), 4)
        windll.uxtheme[135](2)                                                     # menu scuri
    except (OSError, AttributeError):
        pass


def fit_line(text, width, measure, sizes=(10, 9, 8, 7)):
    """Testo e corpo perché `text` stia su una riga larga `width` pixel: prima rimpicciolisce, poi abbrevia nel mezzo.
    `measure(testo, corpo)` dà la larghezza in pixel."""
    for size in sizes:
        if measure(text, size) <= width:
            return text, size
    size, keep = sizes[-1], len(text)
    while keep > 1:
        keep -= 1
        short = text[:(keep + 1) // 2].rstrip() + "…" + text[len(text) - keep // 2:].lstrip()
        if measure(short, size) <= width:
            return short, size
    return "…", size


def one_line(text, width, measure):
    """La frase su una riga sola: se non sta in `width` pixel si taglia in coda con «…»."""
    text = " ".join(text.split())
    if measure(text) <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:                      # il prefisso più lungo che ci sta
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if measure(text[:mid] + "…") <= width else (lo, mid - 1)
    return text[:lo].rstrip() + "…"


class App:
    COLORS = {"off": "#ff5c6c", "loading": "#ffc247", "idle": "#35e0c2", "hear": "#3dff9a",
              "think": "#5b9bff", "talk": "#c58bff", "stuck": "#ffa24a"}

    def __init__(self, root):
        self.root = root
        root.title(f"Voice Operator {vc.version()} — by Daniel M.")
        root.attributes("-topmost", True)
        root.minsize(300, 300)
        root.configure(bg=BG)
        sw = root.winfo_screenwidth()
        self.place_window(sw)
        root.columnconfigure(0, weight=1)
        root.protocol("WM_DELETE_WINDOW", self.close)

        # --- intestazione: pallino + stato + sottotitolo ---
        head = tk.Frame(root, bg=BG)
        head.grid(row=0, column=0, sticky="we", padx=16, pady=(6, 2))
        head.columnconfigure(1, weight=1)
        self.dot = tk.Canvas(head, width=24, height=24, bg=BG, highlightthickness=0)
        self.dot.grid(row=0, column=0, rowspan=3, padx=(0, 8))
        self.ring = self.dot.create_oval(1, 1, 23, 23, fill="", outline=mix(BG, self.COLORS["off"], 0.35), width=1)
        self.glow = self.dot.create_oval(4, 4, 20, 20, fill=mix(BG, self.COLORS["off"], 0.25), outline="")
        self.oval = self.dot.create_oval(8, 8, 16, 16, fill=self.COLORS["off"], outline="")
        small = dict(bg=BG, anchor="w", bd=0, pady=0)
        tk.Label(head, text="V O I C E   O P E R A T O R", font=(FONT, 7, "bold"), fg=MUTED, **small).grid(row=0, column=1, sticky="we")
        name = vc.cfg()["wake_name"]        # nei suggerimenti compare il nome scelto al posto di «Claude»
        self.name = name
        t = self.t = {k: renamed(v, name) for k, v in vc.tr().items()}
        self.state = tk.Label(head, text=t["off"].upper(), font=(FONT, 13, "bold"), fg=TXT, **small)
        self.state.grid(row=1, column=1, sticky="we")
        self.win = tk.Label(head, text="", font=(FONT, 8), fg=MUTED, **small)
        self.win.grid(row=2, column=1, sticky="we")
        self.mic_btn = tk.Label(head, font=("Segoe MDL2 Assets", 15), bg=CARD2, padx=8, pady=4, cursor="hand2")      # microfono acceso/spento
        self.mic_btn.grid(row=0, column=2, rowspan=3, sticky="e")
        self.mic_btn.bind("<Button-1>", lambda e: self.toggle_mic())
        self.show_mic()
        # chat attiva (quella che riceve i messaggi vocali), sotto, su una riga sola
        chat = tk.Frame(head, bg=BG)
        chat.grid(row=3, column=0, columnspan=2, sticky="we", pady=(3, 0))
        tk.Label(chat, text=t["active_chat"], font=(FONT, 8, "bold"), fg=MUTED, **small).pack(side="left", padx=(0, 6))
        self.chat_name = tk.Label(chat, text="—", font=(FONT, 10, "bold"), fg=TXT, width=1, **small)   # width=1: un titolo lungo si taglia, non allarga
        self.chat_name.pack(side="left", fill="x", expand=True)
        self.chat_text = "—"
        self.chat_font = tkfont.Font(family=FONT, weight="bold")
        self.chat_name.bind("<Configure>", lambda e: self.show_chat())
        self._chat_sid, self._chat_title, self._chat_t = None, "", 0.0

        # --- sfera di luce in una scheda ---
        card = tk.Frame(root, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.grid(row=1, column=0, sticky="we", padx=16, pady=6)
        card.columnconfigure(0, weight=1)
        card.rowconfigure(0, weight=1)
        self.wave = tk.Canvas(card, height=260, bg=CARD, highlightthickness=0)       # l'altezza segue la finestra (on_resize)
        self.wave.grid(row=0, column=0, sticky="nswe", padx=2, pady=2)
        self.card = card
        # l'ultima frase detta (tua o di Claude), su una riga: si vede con la cronologia chiusa
        self.last_font = tkfont.Font(family=FONT, size=9)
        self.last = tk.Label(card, font=self.last_font, bg=CARD, fg=MUTED, anchor="w", width=1, padx=8)
        self.last.grid(row=1, column=0, sticky="we", pady=(0, 4))
        self.last.bind("<Configure>", lambda e: self.show_last())
        self.last_text = ""
        # casella per link e testi che a voce non si dettano: Invio o «Invia»
        row = tk.Frame(card, bg=CARD)
        row.grid(row=2, column=0, sticky="we", padx=8, pady=(0, 6))
        self.entry = tk.Entry(row, font=(FONT, 10), width=1, fg=TXT, bg=CARD2, insertbackground=TXT, bd=0)
        self.entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.entry.bind("<Return>", lambda e: self.send_text())
        go = tk.Label(row, text=t["send"], font=(FONT, 9, "bold"), fg="#3dff9a", bg="#16382a", padx=8, cursor="hand2")
        go.pack(side="left", fill="y", padx=(4, 0))
        go.bind("<Button-1>", lambda e: self.send_text())
        self.go = go
        self.blocked = False                 # non pronto o microfono spento: un cartello copre la scheda e non si invia
        self.banner = tk.Label(card, font=(FONT, 15, "bold"), justify="center", bd=0, highlightthickness=3)
        self.banner.bind("<Configure>", lambda e: self.banner.config(wraplength=max(100, e.width - 30)))

        # --- cronologia a «fumetti» (la più recente in alto) ---
        hf = tk.Frame(root, bg=BG)
        hf.grid(row=3, column=0, sticky="nswe", padx=16, pady=(0, 6))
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

        self.build_menu()

        # --- la cronologia si apre con la freccetta (all'inizio chiusa) ---
        self.sections = {}
        head_lbl = tk.Label(root, font=(FONT, 9, "bold"), fg=MUTED, bg=BG, anchor="w", cursor="hand2")
        head_lbl.grid(row=2, column=0, sticky="w", padx=16, pady=(2, 8))
        head_lbl.bind("<Button-1>", lambda e: self.toggle("history"))
        self.sections["history"] = (head_lbl, hf)
        self.layout()
        # «Rifletto» ON/OFF e «Invia», accanto alla cronologia
        hold_row = tk.Frame(root, bg=BG)
        hold_row.grid(row=2, column=0, pady=(2, 8))
        self.hold_btn = tk.Label(hold_row, font=(FONT, 9, "bold"), bg=CARD2, padx=8, cursor="hand2")
        self.hold_btn.pack(side="left")
        self.hold_btn.bind("<Button-1>", lambda e: self.toggle_hold())
        self.send_btn = tk.Label(hold_row, text=t["send"], font=(FONT, 9, "bold"), padx=8)
        self.send_btn.pack(side="left", padx=(4, 0))
        self.send_btn.bind("<Button-1>", lambda e: self.send_held())
        self.to_tag = tk.Label(hold_row, font=(FONT, 9, "bold"), bg=CARD2, fg=TXT, padx=8)      # da che lingua a quale va «traduci»
        self.to_tag.pack(side="left", padx=(4, 0))
        self.show_target()
        self.fixed_btn = tk.Label(hold_row, font=(FONT, 9, "bold"), bg=CARD2, padx=8, cursor="hand2")      # «Fisso»: interruttore
        self.fixed_btn.pack(side="left", padx=(4, 0))
        self.fixed_btn.bind("<Button-1>", lambda e: self.toggle_fixed())
        self.show_fixed()
        self.token_tag = tk.Label(self.foot, font=(FONT, 8), bg=BG, fg=MUTED)
        self.token_tag.pack(side="left")
        self.show_tokens()
        self.show_hold()
        root.bind("<Configure>", self.on_resize)
        self.greet = bool(vc.cfg().get("welcome_message"))   # saluto di benvenuto, una volta per apertura della finestra
        user = vc._user_cfg()
        if "user_name" not in user and "welcome_message" not in user:     # prima volta: come vuoi essere chiamato?
            self.greet = False
            self.root.after(500, self.name_window)
        self.phase = 0.0
        self.amp = 0.0
        self.live = None
        self.color = self.COLORS["idle"]
        self.speed = 0.25
        self.n = 0
        self.lang_proc = None
        self.help, self.helped = None, False
        self.busy_since = self.done_until = 0.0
        self.root.after(8000, self.check_chats)   # il tempo perché le chat già aperte si facciano sentire
        self.tick()

    def build_menu(self):
        """Le impostazioni stanno nel menu «☰», in basso a destra."""
        t = self.t
        dark = dict(tearoff=False, bg=CARD, fg=TXT, activebackground=CARD2, activeforeground=TXT, selectcolor=TXT,
                    disabledforeground=MUTED, activeborderwidth=0, bd=0, font=(FONT, 10))
        self.menu = m = tk.Menu(self.root, **dark)
        self.foot = tk.Frame(self.root, bg=BG)          # in fondo, centrati insieme: i token di oggi e le impostazioni
        self.foot.grid(row=4, column=0, pady=(0, 6))
        opener = tk.Label(self.foot, text="☰  " + t["settings"], font=(FONT, 8, "bold"), fg=TXT, bg=CARD2, padx=8, cursor="hand2")
        opener.pack(side="right", padx=(10, 0))
        opener.bind("<Button-1>", lambda e: m.tk_popup(e.x_root, e.y_root))
        self.voices = vc.list_voices()
        cur = vc.get_choice()
        self.voice_var = tk.IntVar(value=next((i for i, v in enumerate(self.voices)
                                               if v["engine"] == cur["engine"] and v["voice"] == cur["voice"]), -1))
        voices = tk.Menu(m, **dark)
        for i, v in enumerate(self.voices):
            voices.add_radiobutton(label=v["label"], value=i, variable=self.voice_var, command=self.pick_voice)   # la prova parte solo da «Prova»
        m.add_cascade(label=t["voice"].capitalize(), menu=voices)
        m.add_command(label=t["try"], command=lambda: self.pick_voice(test=True))
        m.add_command(label=t["speed"].capitalize() + "…", command=self.speed_window)
        self.lang_var = tk.StringVar(value=vc.cfg()["language"])
        langs = tk.Menu(m, **dark)
        for code, x in LANGS.items():
            langs.add_radiobutton(label=x["name"], value=code, variable=self.lang_var, command=self.pick_language)
        m.add_cascade(label=t["name"], menu=langs)
        self.lang_index = m.index("end")
        def show_names():                         # riletti a ogni apertura: tra parentesi il nome attuale
            c = vc.cfg()
            for i, (key, value) in enumerate((("wake_label", c["wake_name"]), ("your_name", c.get("user_name") or "—"))):
                names.entryconfigure(i, label=f"{t[key]} ({value})…")

        names = tk.Menu(m, postcommand=show_names, **dark)
        names.add_command(command=self.wake_window)          # come chiami tu l'assistente
        names.add_command(command=self.name_window)          # come chiama te
        show_names()
        m.add_cascade(label=t["names"], menu=names)
        m.add_command(label=t["follow_menu"] + "…", command=self.follow_window)
        self.to_var = tk.StringVar(value=vc.cfg()["translate_to"])
        targets = tk.Menu(m, **dark)      # la lingua in cui «traduci» porta ciò che scrivi tu
        targets.add_radiobutton(label=t["ask_lang"], value="", variable=self.to_var, command=self.pick_target)
        for code, x in LANGS.items():
            if code != vc.cfg()["language"]:
                targets.add_radiobutton(label=x["name"], value=code, variable=self.to_var,
                                        command=self.pick_target)
        m.add_cascade(label=t["translate"], menu=targets)
        m.add_command(label=t["fixed_folder"] + "…", command=self.pick_folder)
        self.router_var = tk.BooleanVar(value=vc.cfg()["router"])
        m.add_checkbutton(label=t["r_menu"], variable=self.router_var, command=self.pick_router)
        models = tk.Menu(m, **dark)      # tutti i modelli, con la spunta su quelli in uso
        self.stt_var = tk.StringVar(value=vc.cfg()["whisper_model"])
        self.tm_var = tk.StringVar(value=vc.cfg()["translate_model"])
        def head(text):
            models.add_command(label=text.format("").rstrip(" :："), state="disabled")
        head(t["r_stt"])
        for x in installed_whisper(vc.cfg()["whisper_model"]):
            models.add_radiobutton(label=f"Whisper {x}", value=x, variable=self.stt_var, command=self.pick_stt)
        models.add_separator()
        head(t["engine"])                 # quale motore fa girare il modello sul PC
        self.engine_var = tk.StringVar(value="strata" if router.strata() else "llama")
        for key, label in router.engines():
            models.add_radiobutton(label=label, value=key, variable=self.engine_var, command=self.pick_engine)
        models.add_separator()
        head(t["r_model"])
        used = router.model_name()
        self.llm_var = tk.StringVar(value=used)
        for x in sorted({used, *(f.stem for f in router.LLM.glob("*.gguf") if not f.stem.startswith("mmproj") and f.stem != "router")}):
            models.add_radiobutton(label=x, value=x, variable=self.llm_var, state="normal" if x == used else "disabled")
        models.add_separator()
        head(t["translate"])
        for x in ("haiku", "sonnet", "opus"):
            models.add_radiobutton(label=f"Claude {x.title()}", value=x, variable=self.tm_var,
                                   command=lambda: vc.set_option("translate_model", self.tm_var.get()))
        self.local_var = tk.BooleanVar(value=vc.cfg()["local_translate"])     # ciò che arriva nella tua lingua: sul PC
        models.add_checkbutton(label=f"{router.model_name()} → {vc.cfg()['language'].upper()}", variable=self.local_var,
                               command=lambda: vc.set_option("local_translate", self.local_var.get()))
        self.ref_var = tk.StringVar(value=vc.cfg()["reference"])     # chi riceve ciò che il PC non fa da sé
        models.add_separator()
        models.add_command(label=t["ref_model"], state="disabled")
        for key, label in (("claude", "Claude Code"), ("gemini", "Gemini (web)"), ("chatgpt", "ChatGPT (web)")):
            models.add_radiobutton(label=label, value=key, variable=self.ref_var,
                                   command=lambda: vc.set_option("reference", self.ref_var.get()))
        m.add_cascade(label=t["models"], menu=models)
        m.add_command(label=f"Voice Operator {vc.version()}", state="disabled")
        self.narr = tk.BooleanVar(value=self.read_narr())
        m.add_checkbutton(label=t["narrate"], variable=self.narr, command=self.save_narr)
        m.add_separator()
        m.add_command(label=t["clear"], command=self.clear_history)
        m.add_command(label=t["on_btn"], command=self.toggle_power)
        self.power_index = m.index("end")
        self.speed_win = None
        dark_title(self.root)

    def show_tokens(self):
        def short(n):
            return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.1f}k" if n >= 1000 else str(n)
        if not self.token_tag.winfo_exists():
            return
        def shown(n, kind):
            tps = vc.speed(kind)
            return short(n) + (f" ({tps:.0f} t/s)" if tps else "")
        local, claude = vc.tokens()["local"], vc.claude_tokens()          # prima si legge: aggiorna anche la velocità
        self.token_tag.config(text=self.t["tokens"].format(shown(local, "local"), shown(claude, "claude")))
        self.root.after(5000, self.show_tokens)

    picking = False

    def toggle_fixed(self):
        """Acceso: aspetto il tuo clic su una finestra o casella. Un altro tocco sul pulsante annulla o spegne."""
        if self.picking or vc.fixed_target():
            self.picking = False
            vc.set_option("fixed_point", None)
        else:
            self.picking = True
            vc.enqueue_speech(self.t["fixed_pick"], dedupe_s=0)
            self.wait_click(False)
        self.show_fixed()

    def wait_click(self, ready, down=False):
        """ready: il tasto del mouse è stato rilasciato dopo il clic sul pulsante. Il bersaglio si prende al rilascio."""
        if not self.picking:
            return
        pressed = bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
        if ready and down and not pressed:
            point = router.pick_point()
            if point:
                self.picking = False
                vc.set_option("fixed_point", point)
                return self.show_fixed()
        self.root.after(30, self.wait_click, ready or not pressed, ready and pressed)

    def show_fixed(self):
        point = vc.fixed_target()
        name = point["title"].split(" - ")[-1] if point else ""
        name = name if len(name) <= 9 else name[:8].rstrip() + "…"
        text = self.t["fixed_click"] if self.picking else f"{self.t['fixed']} → {name}" if point else f"{self.t['fixed']} OFF"
        self.fixed_btn.config(text=text, fg="#3dff9a" if point or self.picking else MUTED)

    def pick_folder(self):
        folder = filedialog.askdirectory(initialdir=vc.cfg().get("agent_cwd") or None, title=self.t["fixed_folder"])
        if folder:
            vc.set_option("agent_cwd", folder)

    def pick_target(self):
        vc.set_option("translate_to", self.to_var.get())
        self.show_target()

    def show_target(self):
        to = vc.cfg()["translate_to"]
        self.to_tag.config(text=f"{vc.cfg()['language']}>{to if to in LANGS else '?'}".upper())

    def pick_stt(self):
        """Il ponte carica il modello all'avvio: lo riavvio. Se manca lo scarica da sé (la prima volta ci mette)."""
        x = self.stt_var.get()
        if x != vc.cfg()["whisper_model"]:
            vc.set_option("whisper_model", x)
            if bridge_pid():
                ctl("restart")

    def pick_router(self):
        """Comandi al computer: al primo uso scarica modello e motore (circa 1,6 GB), in una finestra che mostra l'avanzamento."""
        on = self.router_var.get()
        vc.set_option("router", on)
        if on and not router.available():
            script = vc.CODE.parent / "scripts" / "router-setup.ps1"
            subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], creationflags=0x10)

    def wake_window(self):
        """La parola con cui inizi le frasi: una sola, si salva con Invio e vale subito."""
        w = tk.Toplevel(self.root, bg=CARD)
        w.title(self.t["wake_label"])
        w.resizable(False, False)
        dark_title(w)
        w.attributes("-topmost", True)
        w.geometry(f"+{self.root.winfo_rootx() + 40}+{self.root.winfo_rooty() + 80}")
        e = tk.Entry(w, font=(FONT, 13), width=18, justify="center", fg=TXT, bg=CARD2, insertbackground=TXT, bd=0)
        e.insert(0, vc.cfg()["wake_name"])
        e.select_range(0, "end")
        e.pack(padx=16, pady=16, ipady=6)
        e.focus_force()

        def save(_):
            if e.get().split():
                vc.set_wake_name(e.get().split()[0])
                self.rebuild()

        e.bind("<Return>", save)
        e.bind("<Escape>", lambda _: w.destroy())

    def name_window(self):
        """Chiesto alla prima apertura e dal menu: Invio salva, Esc o chiudere lascia com'era."""
        w = tk.Toplevel(self.root, bg=CARD)
        w.title("Voice Operator")
        w.resizable(False, False)
        dark_title(w)
        w.attributes("-topmost", True)
        w.geometry(f"+{self.root.winfo_rootx() + 30}+{self.root.winfo_rooty() + 80}")
        tk.Label(w, text=self.t["name_ask"], font=(FONT, 10, "bold"), fg=TXT, bg=CARD).pack(padx=20, pady=(16, 4))
        e = tk.Entry(w, font=(FONT, 13), width=20, justify="center", fg=TXT, bg=CARD2, insertbackground=TXT, bd=0)
        e.pack(padx=20, pady=(4, 16), ipady=6)
        old = vc._user_cfg().get("user_name")
        e.insert(0, old or "")
        e.select_range(0, "end")
        e.focus_force()

        def save(_=None):
            vc.set_user_name(e.get().strip()[:40])
            self.greet = old is None              # il saluto subito solo la prima volta
            w.destroy()

        def keep(_=None):
            if old is None:
                vc.set_option("user_name", "")     # chiesto una volta sola
            w.destroy()

        e.bind("<Return>", save)
        e.bind("<Escape>", keep)
        w.protocol("WM_DELETE_WINDOW", keep)

    def follow_window(self):
        """I canali seguiti, con la spunta: toglierla smette di seguire. Resta aperta finché non clicchi fuori (un menu si chiuderebbe)."""
        w = tk.Toplevel(self.root, bg=CARD)
        w.title(self.t["follow_menu"])
        w.resizable(False, False)
        dark_title(w)
        w.attributes("-topmost", True)
        w.geometry(f"+{self.root.winfo_rootx() + 40}+{self.root.winfo_rooty() + 80}")

        def remove(name):
            vc.set_option("follow", [x for x in follow.following() if x != name])
            fill()

        def fill():
            for child in w.winfo_children():
                child.destroy()
            names = follow.following()
            for name in names:
                tk.Checkbutton(w, text=name, variable=tk.IntVar(w, 1), font=(FONT, 11), anchor="w", fg=TXT, bg=CARD, selectcolor=CARD2,
                               activebackground=CARD2, activeforeground=TXT, command=lambda n=name: remove(n)).pack(fill="x", padx=16, pady=2)
                w.winfo_children()[-1].select()
            if not names:
                tk.Label(w, text=self.t["follow_none"], font=(FONT, 11), fg=MUTED, bg=CARD, width=22).pack(padx=16, pady=12)
            w.focus_force()

        def left(_):             # il fuoco è uscito dalla finestrella: chiudo
            w.after(100, lambda: w.winfo_exists() and not str(w.focus_displayof() or "").startswith(str(w)) and w.destroy())

        w.bind("<FocusOut>", left)
        w.bind("<Escape>", lambda _: w.destroy())
        fill()

    def speed_window(self):
        """Il cursore della velocità, in una finestrella (in un menu non ci sta)."""
        if self.speed_win and self.speed_win.winfo_exists():
            return self.speed_win.lift()
        self.speed_win = w = tk.Toplevel(self.root, bg=CARD)
        w.title(self.t["speed"].capitalize())
        w.resizable(False, False)
        dark_title(w)
        w.attributes("-topmost", True)
        w.geometry(f"+{self.root.winfo_rootx() + 40}+{self.root.winfo_rooty() + 80}")
        self.speed_bar = tk.Scale(w, from_=-100, to=100, orient="horizontal", showvalue=False, length=320, bg=self.COLORS["talk"],
                                  activebackground="#d9b3ff", troughcolor=CARD2, highlightthickness=0, bd=0, sliderlength=18, width=10)
        self.speed_bar.set(vc.slider_from_speed(vc.cfg()["voice_speed"]))
        self.speed_bar.pack(padx=16, pady=(16, 2))
        one = tk.Label(w, text="▲ 1×", font=(FONT, 8), fg=MUTED, bg=CARD, padx=10, cursor="hand2")   # centro: clic = velocità normale
        one.pack(pady=(0, 10))
        one.bind("<Button-1>", lambda e: (self.speed_bar.set(0), self.pick_speed()))
        self.speed_bar.bind("<ButtonRelease-1>", lambda e: self.pick_speed())
        self.speed_bar.bind("<KeyRelease>", lambda e: self.pick_speed())
        self.speed_bar.bind("<Double-Button-1>", lambda e: (self.speed_bar.set(0), self.pick_speed()))     # doppio clic: torna normale

    def toggle_mic(self):
        vc.RUN.mkdir(parents=True, exist_ok=True)
        vc.MUTE.unlink() if vc.MUTE.exists() else vc.MUTE.touch()
        self.show_mic()

    def show_mic(self):
        off = vc.MUTE.exists()           # E720 microfono, F781 microfono barrato
        self.mic_btn.config(text="\uf781" if off else "\ue720", fg="#ffffff" if off else "#3dff9a", bg="#d7263d" if off else CARD2)

    def show_ready(self, pid, fresh, state):
        """Cartello grande e invii spenti finché non posso ascoltarti."""
        t = self.t
        if pid is None:
            why = ("⛔", t["off"], t["off_hint"], "#ff5c6c", "#3a1218")
        elif not fresh:
            why = ("⚠", t["stuck"], t["stuck_hint"], "#ffc247", "#3a2a0c")
        elif state in ("", "loading", "stopped"):
            why = ("⏳", t["loading"], t["loading_hint"], "#ffc247", "#3a2a0c")
        elif vc.MUTE.exists():
            why = ("🔇", t["muted"], t["muted_hint"], "#ff5c6c", "#3a1218")
        else:
            why = None
        self.blocked = why is not None
        self.entry.config(state="disabled" if why else "normal", disabledbackground=CARD2)
        self.go.config(fg="#3a4262" if why else "#3dff9a", bg=BG if why else "#16382a", cursor="arrow" if why else "hand2")
        if why:
            icon, title, hint, color, back = why
            self.banner.config(text=f"{icon}  {title.upper()}\n{hint}\n{t['sends_off']}", fg=color, bg=back,
                               highlightbackground=color, highlightcolor=color)
            self.banner.place(x=0, y=0, relwidth=1, relheight=1)
            self.banner.lift()
        else:
            self.banner.place_forget()

    def toggle_hold(self):
        vc.RUN.mkdir(parents=True, exist_ok=True)
        vc.HOLD.unlink() if vc.HOLD.exists() else vc.HOLD.touch()
        self.show_hold()

    def send_text(self):
        """A ponte spento il testo resta nella casella: niente va perso."""
        text = self.entry.get().strip()
        if not text or self.blocked or not bridge_pid():
            return
        vc.RUN.mkdir(parents=True, exist_ok=True)
        tmp = vc.TYPED.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, vc.TYPED)
        self.entry.delete(0, "end")

    def send_held(self):
        if vc.HOLD.exists() and not self.blocked:      # con OFF il tasto è spento
            vc.SEND.touch()

    def show_hold(self):
        on = vc.HOLD.exists()
        self.hold_btn.config(text=self.t["hold"] + (" ON" if on else " OFF"), fg="#ffc247" if on else MUTED)
        on = on and not self.blocked
        self.send_btn.config(bg="#16382a" if on else BG, fg="#3dff9a" if on else "#3a4262", cursor="hand2" if on else "arrow")

    def linked_chat(self):
        """C'è almeno una chat che sta ascoltando?"""
        return vc.own_claude() or web.connected() or any(vc.watcher_alive(s) for s in vc.sessions_load())      # col mio Claude non c'è niente da collegare

    def check_chats(self):
        """All'avvio e a ogni tuo messaggio: se nessuna chat ascolta, spiego come collegarne una."""
        if self.linked_chat() or (self.help and self.help.winfo_exists()):
            return
        if self.helped and not typer.PROJECTS.is_dir():          # senza Claude Code basta una volta: i comandi al computer non hanno chat
            return
        self.helped = True
        t = self.t
        self.help = w = tk.Toplevel(self.root, bg=CARD)
        w.title("Voice Operator")
        w.resizable(False, False)
        w.attributes("-topmost", True)
        dark_title(w)
        def line(text, size=10, weight="normal", colour=TXT, gap=2):
            tk.Label(w, text=text, font=(FONT, size, weight), fg=colour, bg=CARD, wraplength=360, justify="left").pack(padx=20, pady=(gap, 2), anchor="w")
        line(t["help_title"], 12, "bold", gap=18)
        def section(head, body):
            line(head, 9, "bold", "#c58bff", gap=12)
            line(body)

        section(t["help_web_title"], t["help_web"])              # il primo passo non richiede Claude Code
        section(t["help_pc_title"], t["help_pc"])
        if typer.PROJECTS.is_dir():                              # Claude Code solo a chi ce l'ha
            section(t["help_first"], "\n".join(f"{n}.  {step}" for n, step in enumerate(t["help_steps"], 1)))
            section(t["help_before"], t["help_again"])
        ok = tk.Label(w, text="OK", font=(FONT, 10, "bold"), fg="#3dff9a", bg="#16382a", padx=22, pady=4, cursor="hand2")
        ok.pack(pady=(14, 16))
        ok.bind("<Button-1>", lambda e: w.destroy())
        w.update_idletasks()                    # in sovrimpressione, al centro del programma, senza uscire dallo schermo
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - w.winfo_reqheight()) // 2
        w.geometry(f"+{x}+{max(0, y)}")

    def mode(self):
        return "full" if any(self.open.values()) else "compact"

    def place_window(self, sw):
        """Misura secondo le sezioni aperte, posizione dall'ultima volta."""
        self.open = read_sections()
        try:
            saved = json.loads(SIZES.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        self.sizes = {**SIZES_DEFAULT, **saved}
        sh = self.root.winfo_screenheight()
        where = (self.load_geom() or "").partition("+")[2]
        w, h = fit_size(*self.sizes[self.mode()], sw, sh)
        self.root.geometry(f"{w}x{h}+{where}" if where else default_geometry(sw, sh, (w, h)))

    def save_size(self):
        """Ricorda la misura attuale per lo stato attuale (piccola o grande) e la posizione."""
        if self.root.state() == "normal":              # ingrandita o ridotta a icona: non è una misura scelta
            self.sizes[self.mode()] = (self.root.winfo_width(), self.root.winfo_height())
            SIZES.write_text(json.dumps(self.sizes), encoding="utf-8")
            GEOM.write_text(self.root.geometry(), encoding="utf-8")

    def toggle(self, key):
        self.save_size()
        old = self.mode()
        self.open[key] = not self.open[key]
        SECTIONS.write_text(json.dumps(self.open), encoding="utf-8")
        self.layout()
        if self.mode() != old and self.root.state() == "normal":
            w, h = fit_size(*self.sizes[self.mode()], self.root.winfo_screenwidth(), self.root.winfo_screenheight())
            self.root.geometry(f"{w}x{h}")

    def layout(self):
        """Mostra o nasconde le sezioni; lo spazio in più va alla cronologia se è aperta, altrimenti alla sfera."""
        for key, (head_lbl, body) in self.sections.items():
            head_lbl.config(text=("▾  " if self.open[key] else "▸  ") + self.t[key])
            body.grid() if self.open[key] else body.grid_remove()
        hist = self.open["history"]
        self.last.grid_remove() if hist else self.last.grid()
        self.root.rowconfigure(1, weight=0 if hist else 1)
        self.root.rowconfigure(3, weight=1 if hist else 0)
        self.card.grid_configure(sticky="we" if hist else "nswe")
        self.fit_wave(self.root.winfo_height())

    def fit_wave(self, height):
        """Con la cronologia aperta la sfera ha un'altezza fissa (40% della finestra); chiusa, riempie lo spazio libero."""
        self.wave.config(height=max(120, min(380, int(height * 0.40))) if self.open["history"] else 120)

    def pick_speed(self):
        """Salva la velocità: il ponte la applica dal prossimo pezzo di frase, anche a messaggio in corso."""
        pos = int(self.speed_bar.get())
        if vc.speed_from_slider(pos) == round(float(vc.cfg()["voice_speed"]), 3):
            return
        vc.set_speed(pos)

    def pick_language(self):
        """Cambia lingua: voice.ps1 scarica le voci e riavvia il ponte; quando ha finito la finestra si ridisegna (vedi tick)."""
        code = self.lang_var.get()
        if code != vc.cfg()["language"] and not self.lang_proc:
            self.lang_proc = ctl("lang", code)
            self.menu.entryconfig(self.lang_index, state="disabled")

    def pick_engine(self):
        """Cambia motore: il ponte riparte (così l'altro si spegne e libera la memoria); finito, la finestra si ridisegna."""
        key = self.engine_var.get()
        if key == ("strata" if router.strata() else "llama") or self.lang_proc:
            return
        vc.set_option("local_engine", key)
        if bridge_pid():
            self.lang_proc = ctl("restart")
        else:
            self.rebuild()

    def rebuild(self):
        self.lang_proc = None
        self.save_size()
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
        self.last_text = ""
        self.show_last()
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
        i = self.voice_var.get()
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
            self.save_size()
            if bridge_pid():        # chiudere il programma spegne anche la voce
                ctl("stop")
        finally:
            self.root.destroy()

    def on_resize(self, e):
        if e.widget is not self.root:
            return
        w = max(300, e.width)
        self.fit_wave(e.height)
        self.hist.config(font=(FONT, max(10, min(16, w // 40))))
        self.state.config(font=(FONT, max(13, min(15, w // 36)), "bold"))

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
        labels = {"user": self.t["you"], "claude": self.name, "discarded": self.t["discarded"], "note": ""}
        if kind not in labels:
            kind = "note"
        ts = time.strftime("%H:%M", time.localtime(e.get("ts", 0)))
        if kind in ("user", "claude", "note"):            # le note sono traduzioni e sottotitoli
            self.last_text = f"{labels[kind]}: {e.get('text', '')}" if labels[kind] else e.get("text", "")
            self.last.config(fg="#baf5d0" if kind == "user" else "#dcc8ff")
            self.show_last()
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

    def show_last(self):
        width = self.last.winfo_width() - 20
        self.last.config(text=one_line(self.last_text, width if width > 20 else 10_000, self.last_font.measure))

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
        sent = False
        for ln in chunk.decode("utf-8", errors="replace").splitlines():
            try:
                e = json.loads(ln)
                self.add_entry(e)
                sent = sent or e.get("kind") == "user"
            except ValueError:
                pass
        if sent:                        # hai mandato un messaggio: controllo subito che una chat lo stia ascoltando
            self.check_chats()

    def update_chat(self):
        """Nome della chat che riceve i messaggi vocali (stessa scelta di watch_inbox: vc.active_session)."""
        if web.wants():                 # guardi il browser: la frase va alla pagina accesa
            self.show_chat(f"Web {web.site()}".strip(), self.color)
            self._chat_sid = None
            return
        app = router.dictation_target() if vc.cfg()["router"] else None
        if app:                         # davanti c'è un programma: «detta» e «scrivi» finiscono lì
            self.show_chat(self.t["r_target"].format(app), self.color)
            self._chat_sid = None
            return
        if vc.own_claude():
            self.show_chat("Claude", self.color)
            self._chat_sid = None
            return
        sid = vc.active_session()
        reg = vc.sessions_load()
        if not sid or sid not in reg:
            self.show_chat(self.t["no_chat"], "#ffa24a")
            self._chat_sid = None
            return
        if sid != self._chat_sid or time.time() - self._chat_t > 5:      # il titolo si rilegge solo ogni 5 s (legge la trascrizione)
            title = vc.session_title(reg[sid].get("transcript", "")) or "Claude Code"
            folder = os.path.basename(str(reg[sid].get("cwd", "")).rstrip("\\/"))
            self._chat_title = f"{title}  ·  {folder}" if folder else title
            self._chat_sid, self._chat_t = sid, time.time()
        self.show_chat(self._chat_title, self.color)

    def show_chat(self, text=None, colour=None):
        if text is not None:
            self.chat_text = text
        if colour:
            self.chat_name.config(fg=colour)
        def measure(value, size):
            self.chat_font.config(size=size)
            return self.chat_font.measure(value)
        width = self.chat_name.winfo_width() - 4
        short, size = fit_line(self.chat_text, width if width > 20 else 10_000, measure)
        self.chat_name.config(text=short, font=(FONT, size, "bold"))

    # ---- lettura stato (ogni ~150 ms) ----
    def refresh(self):
        d, t = read_live(), self.t
        pid = bridge_pid()
        fresh = bool(d) and (time.time() - d.get("ts", 0) < 3.0)
        target = 0.0
        self.win.config(text="")
        self.speed = 0.25
        label = t["off_btn"] if pid else t["on_btn"]
        if self.menu.entrycget(self.power_index, "label") != label:      # ritoccare un menu aperto lo fa lampeggiare
            self.menu.entryconfig(self.power_index, label=label)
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
            if vc.MUTE.exists() and st not in ("loading", "speaking"):
                self.set_state("off", t["muted"])
                target = 0.0
            elif st == "loading":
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
                busy = d.get("busy")
                if busy:                      # sto lavorando: si deve vedere, e quando finisco pure
                    self.busy_since = self.busy_since or time.time()
                    self.set_state("think", t[f"busy_{busy}"].format(int(time.time() - self.busy_since)))
                    self.speed = 0.3
                else:
                    if self.busy_since:
                        self.busy_since, self.done_until = 0.0, time.time() + 5
                    done = time.time() < self.done_until
                    self.set_state("hear" if done else "idle", t["busy_done"] if done else t["listening"])
                target = 0.0                  # nessun messaggio valido in corso: onda piatta
            if st != "loading" and not vc.MUTE.exists() and not (st == "speaking") and not (d.get("in_speech") and not d.get("valid")):
                left = d.get("window_until", 0) - time.time()
                self.win.config(text=(t["window_open"].format(int(left)) if left > 0 else t["say_wake"]))
        self.target = target
        self.show_ready(pid, fresh, (d or {}).get("state", ""))
        self.show_mic()
        self.update_chat()
        self.show_hold()
        if self.help and self.help.winfo_exists() and self.linked_chat():   # collegata: le istruzioni non servono più
            self.help.destroy()
        d = d or {}                             # il file può essere illeggibile mentre il ponte lo riscrive
        if pid and not self.blocked and vc.HOLD.exists() and d.get("state") != "speaking":
            self.win.config(text=t["hold_hint"])
            if d.get("held"):                   # ciò che ho raccolto finora, sotto la sfera
                self.last_text = f"{t['you']}: {d.get('heard', '')}"
                self.last.config(fg="#ffc247")
                self.show_last()

    # ---- animazione della sfera (ogni ~50 ms) ----
    def draw(self):
        c = self.wave
        w, h = max(50, c.winfo_width()), max(50, c.winfo_height())
        self.amp += (getattr(self, "target", 0.0) ** 0.6 - self.amp) * 0.35     # radice: anche i suoni deboli si vedono
        self.phase += self.speed
        self.tint = mix(getattr(self, "tint", self.color), self.color, 0.25)    # il colore dello stato sfuma, non scatta
        size = min(w, h, 300)                  # oltre 300 il calcolo pesa troppo
        self.image = tk.PhotoImage(data=orb.frame(size, self.amp, self.phase, self.tint, CARD), format="PPM")
        c.delete("all")
        c.create_image(w // 2, h // 2, image=self.image)

    def tick(self):
        if self.lang_proc and self.lang_proc.poll() is not None:
            return self.rebuild()           # la nuova App ha il suo ciclo: questo si ferma qui
        self.root.after(50, self.tick)      # prenotato subito: un errore qui sotto non ferma l'animazione
        self.n += 1
        if self.n % 3 == 1:
            self.refresh()
            self.poll_history()
        self.draw()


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
