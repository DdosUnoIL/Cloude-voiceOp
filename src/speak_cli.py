"""Fa pronunciare un testo (stessa coda e stesso dedupe dell'aggancio Stop). Uso: python speak_cli.py "testo" """
import sys

import voice_common as vc

vc.ensure_dirs()
print("accodato" if vc.enqueue_speech(" ".join(sys.argv[1:])) else "ignorato (vuoto o già detto da poco)")
