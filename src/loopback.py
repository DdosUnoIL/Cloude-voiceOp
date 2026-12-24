"""Ciò che il PC sta suonando, TRANNE un programma e i suoi figli (cioè io): così traduco un video mentre parlo senza
registrare la mia voce. È il «process loopback» di Windows (10 2004 o più recente), chiamato con ctypes."""
import ctypes as C
import os
import threading
import uuid
from ctypes import wintypes as W

RATE = 48000            # mono, 16 bit


class GUID(C.Structure):
    _fields_ = [("b", C.c_ubyte * 16)]


def guid(text):
    return GUID((C.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


AUDIO_CLIENT = guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
CAPTURE_CLIENT = guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317")
ANSWERS = {bytes(guid(x).b) for x in ("00000000-0000-0000-C000-000000000046",       # IUnknown
                                      "41D949AB-9862-444A-80F6-C261334DA5EB",       # il gestore di fine attivazione
                                      "94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90")}      # IAgileObject, richiesto


class Activation(C.Structure):
    _fields_ = [("type", W.DWORD), ("pid", W.DWORD), ("mode", W.DWORD)]


class PropVariant(C.Structure):
    _fields_ = [("vt", W.USHORT), ("reserved", W.USHORT * 3), ("size", W.ULONG), ("data", C.c_void_p)]


class WaveFormat(C.Structure):
    _pack_ = 1
    _fields_ = [("tag", W.WORD), ("channels", W.WORD), ("rate", W.DWORD), ("bytes_s", W.DWORD), ("align", W.WORD),
                ("bits", W.WORD), ("extra", W.WORD)]


def method(obj, index, *types):
    """Il metodo numero `index` di un oggetto COM; l'HRESULT negativo diventa OSError."""
    table = C.cast(C.cast(obj, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p))
    call = C.WINFUNCTYPE(C.HRESULT, C.c_void_p, *types)(table[index])
    return lambda *args: call(obj, *args)


done = threading.Event()


def _query(this, iid, out):
    ok = bytes(iid.contents.b) in ANSWERS
    out[0] = this if ok else None
    return 0 if ok else -2147467262          # E_NOINTERFACE


def _completed(this, operation):
    done.set()
    return 0


# il gestore vive quanto il modulo: Windows lo chiama da un altro thread
_table = (C.WINFUNCTYPE(C.c_long, C.c_void_p, C.POINTER(GUID), C.POINTER(C.c_void_p))(_query),
          C.WINFUNCTYPE(C.c_ulong, C.c_void_p)(lambda this: 1),
          C.WINFUNCTYPE(C.c_ulong, C.c_void_p)(lambda this: 1),
          C.WINFUNCTYPE(C.c_long, C.c_void_p, C.c_void_p)(_completed))
_vtable = (C.c_void_p * 4)(*[C.cast(f, C.c_void_p) for f in _table])
_handler = C.pointer(C.c_void_p(C.addressof(_vtable)))


class Capture:
    def __init__(self, exclude=None):
        C.windll.ole32.CoInitializeEx(None, 0)
        params = Activation(1, exclude or os.getpid(), 1)          # 1 = process loopback, 1 = tutto tranne
        variant = PropVariant(65, (W.USHORT * 3)(), C.sizeof(params), C.addressof(params))      # VT_BLOB
        operation, result, client, service = C.c_void_p(), C.c_long(), C.c_void_p(), C.c_void_p()
        activate = C.windll.mmdevapi.ActivateAudioInterfaceAsync
        activate.restype = C.HRESULT
        done.clear()
        activate("VAD\\Process_Loopback", C.byref(AUDIO_CLIENT), C.byref(variant), _handler, C.byref(operation))
        if not done.wait(5):
            raise OSError("loopback: nessuna risposta")
        method(operation, 3, C.c_void_p, C.c_void_p)(C.byref(result), C.byref(client))
        if result.value < 0:
            raise OSError(f"loopback: {result.value & 0xffffffff:#x}")
        fmt = WaveFormat(1, 1, RATE, RATE * 2, 2, 16, 0)
        # condiviso, LOOPBACK | AUTOCONVERTPCM, mezzo secondo di margine
        method(client, 3, C.c_int, W.DWORD, C.c_longlong, C.c_longlong, C.c_void_p, C.c_void_p)(
            0, 0x00020000 | 0x80000000, 5_000_000, 0, C.byref(fmt), None)
        method(client, 14, C.c_void_p, C.c_void_p)(C.byref(CAPTURE_CLIENT), C.byref(service))
        method(client, 10)()
        self.client, self.service = client, service

    def read(self):
        """I campioni arrivati dall'ultima lettura (b"" se niente)."""
        out, count = [], W.UINT()
        while True:
            method(self.service, 5, C.c_void_p)(C.byref(count))
            if not count.value:
                return b"".join(out)
            data, flags = C.c_void_p(), W.DWORD()
            method(self.service, 3, C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p)(
                C.byref(data), C.byref(count), C.byref(flags), None, None)
            out.append(bytes(count.value * 2) if flags.value & 2 else C.string_at(data, count.value * 2))      # 2 = silenzio
            method(self.service, 4, W.UINT)(count.value)

    def close(self):
        method(self.client, 11)()
        method(self.service, 2)()
        method(self.client, 2)()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
