"""
TAREAS WIDGET  -  lista de tareas flotante por colores
-------------------------------------------------------
- Hasta 4 categorías de color, separadas por línea divisoria
- Fechas de vencimiento con avisos (campanita + mensajito + sonido)
- Mail opcional al vencer
- Sincronización opcional con Google Calendar
- Se oculta / muestra desde la barra de tareas, arranca con Windows minimizada

Atajos:
  Arrastrar la barra de título .... mover
  Rueda sobre la barra ............. ancho
  Doble clic en el título ......... modo compacto
  Clic derecho en una tarea ....... menú (editar, mover, posponer, borrar)
  Doble clic en una tarea ......... editar
  Clic en el cuadrito ............. marcar hecha
  Escribir abajo + Enter .......... nueva tarea rápida
       (admite fecha:  "Llamar a Juan @mañana 10:00"  /  "@hoy"  /  "@15/12 18:00"  /  "@+3")
  Esc ............................. ocultar
"""
import tkinter as tk
from tkinter import messagebox, colorchooser
import tkinter.font as tkfont
import os
import sys
import json
import socket
import threading
import smtplib
import ssl
import traceback
import math
import time as _reloj
import glob
import re
import random
import queue
from email.message import EmailMessage
from datetime import datetime, date, time, timedelta, timezone

try:
    import winsound
except ImportError:
    winsound = None
try:
    import winreg
except ImportError:
    winreg = None
try:  # ícono junto al reloj (opcional): py -m pip install pystray pillow
    import pystray
    from PIL import Image, ImageDraw
except Exception:
    pystray = None

BASE = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(BASE, "tareas.json")
CONFIG = os.path.join(BASE, "tareas_config.json")
LOG = os.path.join(BASE, "tareas_error.log")
GCAL_CRED = os.path.join(BASE, "credentials.json")
GCAL_TOKEN = os.path.join(BASE, "token.json")
APP = "TareasWidget"
VERSION = "2026-12-25 v99"
SYNC_LOG = os.path.join(BASE, "tareas_sync.log")
# varias computadoras con la misma carpeta (OneDrive)
PC = (os.environ.get("COMPUTERNAME") or socket.gethostname() or "pc").strip()
CONFIG_LOCAL = os.path.join(BASE, f"tareas_local_{PC}.json")   # posición, etc. de esta PC
TURNO_GOOGLE = os.path.join(BASE, "tareas_google_turno.json")  # qué PC sincroniza con Google
DRIVE_BASE = os.path.join(BASE, "tareas_drive_base.json")  # cómo quedó la última vez en Drive
DRIVE_ARCHIVO = "tareas_widget.json"   # en la carpeta privada de la app en Google Drive
# ajustes que viajan a Drive (para la app del celular); nunca los del mail
CLAVES_DRIVE_CFG = ("categorias", "plan", "plan_guardados", "diario_color", "avisos_def",
                    "aviso_def")
# ajustes que son de cada computadora (no se comparten)
CLAVES_LOCALES = ("x", "y", "w", "timer_estado", "timer_ultimo", "diario_colapsado",
                  "cats_colapsadas", "ajustes_alto", "plan_geo", "plan_vista",
                  "alarma_pos")
PUERTO_INSTANCIA = 47631
# de dónde se baja la versión nueva (solo se lee; el repositorio es público)
URL_ACTUALIZAR = "https://raw.githubusercontent.com/tinkatul/Tareas_app/main/"


def numero_version(v):
    """'2026-12-25 v98' -> 98 (0 si no se entiende)."""
    m = re.search(r"v(\d+)", str(v or ""))
    return int(m.group(1)) if m else 0
INICIO_MIN = "--min" in sys.argv

BG = "#111111"
BG2 = "#1c1c1c"
BG3 = "#262626"
VERDE_ACT = "#7fe08a"
CAT_HABITUALES = 99          # lista aparte (no es una categoría: cada tarea conserva la suya)
COLOR_HABITUALES = "#8fb3ff"
GRIS = "#777777"
DIV = "#555555"
ROJO = "#ff5c5c"
NARANJA = "#ff9900"
AMARILLO = "#ffd166"
COLOR_TIMER = "#E1B4FF"
COLOR_DIA = "#4FD1C5"
FUENTE = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]

AVISOS = [("Al vencer", 0), ("15 min antes", 15), ("1 hora antes", 60),
          ("3 horas antes", 180), ("1 día antes", 1440)]

CONFIG_DEF = {
    "x": 1200, "y": 60, "w": 360,
    "topmost": True,
    "sonido": True,
    "mostrar_al_avisar": True,
    "ocultar_completadas": False,
    "limpiar_completadas": True,
    "lista_habituales": True,      # las que se repiten van a su propia lista "HABITUALES"
    "dias_vista": 14,              # lo que vence más adelante queda plegado (0 = mostrar todo)   # al empezar el día, sacar las tildadas de días anteriores
    "aviso_def": 60,
    "avisos_def": None,
    "icono": "bandeja",      # bandeja | barra | ninguno
    "atajo": True,           # Ctrl+Alt+T muestra / oculta
    "timer_ultimo": 1500,
    "timer_estado": None,
    "diario_color": "#4FD1C5",
    "diario_colapsado": False,
    "cats_colapsadas": [],
    "diario_gcal": True,     # subir el resumen del día a Google Calendar
    "diario_tasks": True,    # lista del día en Google Tasks (tildar desde el celular)
    "gtasks_lista": None,
    "gtasks_destino": "principal",  # principal (la lista por defecto) | propia ("HOY · Tareas Widget")
    "categorias": [
        {"nombre": "Urgente", "color": "#FF5C5C"},
        {"nombre": "Trabajo", "color": "#FFD166"},
        {"nombre": "Personal", "color": "#65CFFF"},
        {"nombre": "Ideas", "color": "#7CF29A"},
    ],
    "email": {"activo": False, "smtp": "smtp.gmail.com", "puerto": 587,
              "usuario": "", "clave": "", "para": ""},
    "gcal": {"activo": False, "calendario": "primary", "importar": True,
             "cat_importadas": 1, "dias_importar": 14, "minutos": 5},
}


# ==========================================================
# UTILIDADES
# ==========================================================
def es_error_de_red(txt):
    """Cortes de conexión momentáneos (wifi, VPN, la PC que se despierta): se reintenta
    solo, sin carteles."""
    t = str(txt or "").lower()
    return any(p in t for p in (
        "sslerror", "ssleof", "eof occurred", "connectionerror", "connection aborted",
        "connection reset", "max retries", "timed out", "timeout", "nameresolution",
        "getaddrinfo", "temporary failure", "remotedisconnected", "servernotfound",
        "unable to find the server", "network is unreachable", "proxyerror",
        "winerror 10050", "winerror 10051", "winerror 10052", "winerror 10053",
        "winerror 10054", "winerror 10057", "winerror 10058", "winerror 10060",
        "winerror 10061", "winerror 10064", "winerror 10065", "winerror 11001",
        "winerror 11002", "winerror 11004", "broken pipe", "brokenpipe", "incompleteread",
        "connection refused", "se ha anulado una conexión", "se ha forzado la interrupción",
        "[errno 104]", "[errno 110]", "[errno 111]", "[errno 113]"))


_LOG_ULTIMOS = {}


def log_error(texto):
    """Anota en tareas_error.log. El mismo error repetido se anota una vez por hora (antes un
    error de Drive se anotaba cada minuto) y si el archivo pasa de 2 MB se empieza otro."""
    lineas = [l for l in str(texto).strip().splitlines() if l.strip()]
    clave = (lineas[0][:60] if lineas else "") + "|" + (lineas[-1][:200] if lineas else "")
    ahora = _reloj.time()
    if ahora - _LOG_ULTIMOS.get(clave, 0) < 3600:
        return
    _LOG_ULTIMOS[clave] = ahora
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 2_000_000:
            os.replace(LOG, LOG + ".viejo")
    except OSError:
        pass
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {texto}\n")
    except OSError:
        pass


def explicar_error_google(txt):
    """Explicación (en criollo) de los errores de Google que hay que arreglar a mano, o None."""
    t = str(txt or "")
    if "invalid_grant" in t or "expired or revoked" in t:
        return ("Se venció la autorización de Google.\n\n"
                "Arreglo: ⚙ → Conectar / autorizar (tildá todas las casillas).\n\n"
                "Si se vence cada 7 días es porque la app de Google Cloud está en modo "
                "«Prueba» (Testing). Para que no se venza más: en console.cloud.google.com → "
                "APIs y servicios → Pantalla de consentimiento de OAuth (o «Google Auth "
                "Platform» → Público) → «Publicar app» (pasar a producción), y después "
                "Conectar / autorizar de nuevo. Al autorizar va a decir que la app no está "
                "verificada: «Configuración avanzada» → «Ir a …».")
    m = re.search(r"(Google \w+(?: \w+)? API) has not been used in project (\d+)", t)
    if m or "accessNotConfigured" in t or "SERVICE_DISABLED" in t:
        api = m.group(1) if m else "API de Google"
        enlace = re.search(r"https://console\.developers\.google\.com/apis/api/\S+?project=\d+", t)
        return (f"Falta habilitar la {api} en tu proyecto de Google Cloud.\n\n"
                + (f"Entrá a:\n{enlace.group(0)}\ny tocá «Habilitar».\n\n" if enlace else
                   "Entrá a console.cloud.google.com → APIs y servicios → Biblioteca, buscala "
                   "y tocá «Habilitar».\n\n")
                + "Después de unos minutos se sincroniza sola.")
    return None


def leer_json(path, defecto):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def guardar_json(path, data):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError as e:
        log_error(f"No se pudo guardar {path}: {e}")


def fusionar(defecto, cargado):
    out = dict(defecto)
    for k, v in (cargado or {}).items():
        if isinstance(v, dict) and isinstance(defecto.get(k), dict):
            out[k] = fusionar(defecto[k], v)
        else:
            out[k] = v
    return out


# ----------------------------------------------------------
# COMBINAR CAMBIOS DE VARIAS COMPUTADORAS
# Fusión de 3 vías: "base" es lo último que esta PC leyó o escribió en el archivo,
# "local" lo que hay en memoria y "disco" lo que escribió la otra PC.
# ----------------------------------------------------------
def _js(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


def _sin_mod(x):
    return _js({k: v for k, v in x.items() if k != "mod"}) if isinstance(x, dict) else _js(x)


def fusionar_lista(base, local, disco):
    """Listas de dicts con 'id'. Reutiliza los objetos de 'local' (las ventanas abiertas
    siguen apuntando a la misma tarea). Si las dos PCs cambiaron lo mismo gana el más nuevo."""
    b = {x.get("id"): x for x in base or []}
    d = {x.get("id"): x for x in disco or []}
    lids = {x.get("id") for x in local}
    out = []
    for x in local:
        i = x.get("id")
        if i in d:
            cambio_l = i not in b or _sin_mod(x) != _sin_mod(b[i])
            cambio_d = i not in b or _sin_mod(d[i]) != _sin_mod(b[i])
            usar_d = cambio_d and (not cambio_l or d[i].get("mod", 0) > x.get("mod", 0))
            if usar_d:
                x.clear()
                x.update(json.loads(json.dumps(d[i])))
            out.append(x)
        elif i in b and _sin_mod(x) == _sin_mod(b[i]):
            continue  # la borraron en la otra PC
        else:
            out.append(x)
    for x in disco or []:
        if x.get("id") not in lids and x.get("id") not in b:
            out.append(json.loads(json.dumps(x)))  # nueva de la otra PC
    return out


def fusionar_conjunto(base, local, disco):
    b, l, d = set(base or []), set(local or []), set(disco or [])
    quitados = (b - l) | (b - d)
    out = [x for x in local if x not in quitados]
    out += [x for x in disco or [] if x not in quitados and x not in l]
    return out


def fusionar_claves(base, local, disco, claves_lista=()):
    """Dicts: por clave, gana el lado que la cambió."""
    out = {}
    for k in set(local) | set(disco or {}):
        if k in claves_lista:
            continue
        en_b, en_l, en_d = k in base, k in local, k in (disco or {})
        if en_l and en_d:
            out[k] = disco[k] if (_js(local[k]) == _js(base.get(k)) and en_b) else local[k]
        elif en_l:
            if not (en_b and _js(local[k]) == _js(base[k])):  # si no, la borraron allá
                out[k] = local[k]
        elif not en_b:
            out[k] = disco[k]
    return out


# ----------------------------------------------------------
# TAREAS QUE SE REPITEN
# ----------------------------------------------------------
REPETIR_OPC = [("", "No se repite"), ("dia", "Cada día"), ("habiles", "Días hábiles (lun a vie)"),
               ("semana", "Cada semana"), ("mes", "Cada mes"), ("n", "Cada N días…")]


def texto_repetir(rep):
    if not rep:
        return ""
    tipo = rep.get("tipo")
    if tipo == "n":
        return f"cada {rep.get('n', 2)} días"
    return {"dia": "cada día", "habiles": "días hábiles", "semana": "cada semana",
            "mes": "cada mes"}.get(tipo, "")


def proxima_fecha(dt, rep, ahora=None):
    """Siguiente vencimiento después de 'dt' que ya sea futuro."""
    ahora = ahora or datetime.now()
    tipo = rep.get("tipo")
    dia_mes = rep.get("dia_mes") or dt.day

    def paso(x):
        if tipo == "dia":
            return x + timedelta(days=1)
        if tipo == "habiles":
            x += timedelta(days=1)
            while x.weekday() >= 5:
                x += timedelta(days=1)
            return x
        if tipo == "semana":
            return x + timedelta(days=7)
        if tipo == "mes":
            m, a = x.month + 1, x.year
            if m > 12:
                m, a = 1, a + 1
            ult = (date(a + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
            return x.replace(year=a, month=m, day=min(dia_mes, ult))
        return x + timedelta(days=max(1, int(rep.get("n", 2))))
    sig = paso(dt)
    for _ in range(4000):
        if sig > ahora:
            break
        sig = paso(sig)
    return sig


def parse_fecha(ftxt, htxt="09:00"):
    """Devuelve datetime o None. Lanza ValueError si no se entiende."""
    f = (ftxt or "").strip().lower()
    if not f:
        return None
    hoy = date.today()
    if f == "hoy":
        d = hoy
    elif f in ("mañana", "manana"):
        d = hoy + timedelta(days=1)
    elif f.startswith("+") and f[1:].isdigit():
        d = hoy + timedelta(days=int(f[1:]))
    else:
        d = None
        for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                d = datetime.strptime(f, fmt).date()
                break
            except ValueError:
                pass
        if d is None:
            d = datetime.strptime(f, "%d/%m").date().replace(year=hoy.year)
            if d < hoy:
                d = d.replace(year=hoy.year + 1)
    h = (htxt or "").strip() or "09:00"
    if ":" not in h:
        h += ":00"
    t = datetime.strptime(h, "%H:%M").time()
    return datetime.combine(d, t)


def a_dt(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M") if s else None
    except ValueError:
        return None


def de_dt(d):
    return d.strftime("%Y-%m-%d %H:%M") if d else None


def humanizar(seg):
    seg = abs(int(seg))
    if seg < 3600:
        return f"{max(1, seg // 60)} min"
    if seg < 48 * 3600:
        return f"{seg // 3600} h"
    return f"{seg // 86400} d"


def fmt_reloj(seg):
    seg = max(0, int(seg))
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fmt_dur(seg):
    m = int(seg) // 60
    return f"{m // 60}h{m % 60:02d}" if m >= 60 else f"{m}m"


def parse_duracion(txt):
    """'25' -> 25 min  ·  '1h30' / '1h' / '90m' / '45s' / '10:30' (mm:ss). Devuelve segundos."""
    t = (txt or "").strip().lower().replace(" ", "").replace(",", ".")
    if not t:
        raise ValueError
    if t.endswith("d") or t.endswith("días") or t.endswith("dias"):
        seg = float(t.rstrip("adíis")) * 86400
    elif "h" in t:
        h, _, m = t.partition("h")
        seg = float(h or 0) * 3600 + float(m.rstrip("m") or 0) * 60
    elif ":" in t:
        m, _, sx = t.partition(":")
        seg = int(m or 0) * 60 + int(sx or 0)
    elif t.endswith("s"):
        seg = float(t[:-1])
    else:
        seg = float(t.rstrip("m")) * 60
    if seg <= 0:
        raise ValueError
    return int(seg)


def parse_anticipo(txt):
    """'30' / '30m' -> 30  ·  '2h' -> 120  ·  '1d' -> 1440  ·  '1h30' -> 90   (minutos)"""
    return max(1, parse_duracion(txt) // 60)


def fmt_anticipo(m):
    m = int(m)
    if m < 0:   # aviso después del vencimiento
        return fmt_anticipo(-m).replace(" antes", " después")
    if m % 1440 == 0:
        d = m // 1440
        return f"{d} día{'s' if d > 1 else ''} antes"
    if m >= 60 and m % 60 == 0:
        return f"{m // 60} h antes"
    if m > 60:
        return f"{m // 60} h {m % 60} min antes"
    return f"{m} min antes"


def avisos_de(t):
    """Lista de anticipos (min) de una tarea, de mayor a menor. Compatible con el formato viejo."""
    if "avisos" in t:
        lista = t["avisos"]
    else:
        lista = [t["aviso_min"]] if t.get("aviso_min") else []
    return sorted({int(x) for x in lista if int(x) != 0}, reverse=True)   # negativos = después


def reset_avisos(t):
    t["avisados"] = []
    t["avisado_vencida"] = False
    t["avisado_previo"] = False


def leer_evento(ev):
    """(titulo, datetime local sin zona, hecho) de un evento de Google."""
    titulo = ev.get("summary") or "(sin título)"
    hecho = titulo.startswith("✔ ")
    if hecho:
        titulo = titulo[2:]
    ini = ev.get("start", {})
    dt = None
    try:
        if "dateTime" in ini:
            dt = datetime.fromisoformat(ini["dateTime"].replace("Z", "+00:00"))
            dt = dt.astimezone().replace(tzinfo=None, second=0, microsecond=0)
        elif "date" in ini:
            dt = datetime.combine(date.fromisoformat(ini["date"]), time(9, 0))
    except ValueError:
        pass
    return titulo, dt, hecho


# colores de evento de Google Calendar (colorId → nombre, color)
GCOLORES = {"1": ("Lavanda", "#7986CB"), "2": ("Salvia", "#33B679"), "3": ("Uva", "#8E24AA"),
            "4": ("Flamenco", "#E67C73"), "5": ("Banana", "#F6BF26"), "6": ("Mandarina", "#F4511E"),
            "7": ("Pavo real", "#039BE5"), "9": ("Arándano", "#3F51B5"),
            "10": ("Albahaca", "#0B8043"), "11": ("Tomate", "#D50000")}  # 8 Grafito: sin categoría


def cat_por_color(color_id, categorias):
    """Índice de la categoría con el color más parecido al del evento, o None."""
    if color_id not in GCOLORES:
        return None
    rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    g = rgb(GCOLORES[color_id][1])
    dist = [sum((a - b) ** 2 for a, b in zip(g, rgb(c["color"]))) for c in categorias]
    return dist.index(min(dist))


def solo_lectura(ev):
    """Eventos que Google no deja modificar (cumpleaños, los que crea Gmail, etc.)."""
    return ev.get("eventType", "default") not in ("default", None)


def firma_remota(ev):
    titulo, dt, hecho = leer_evento(ev)
    return json.dumps([titulo, de_dt(dt), hecho], ensure_ascii=False)


def firma_local(t):
    propia = t.get("origen") != "gcal"
    f = [("✔ " if t.get("hecha") else "") + t["texto"], t.get("vence"),
         avisos_de(t) if propia else None]
    if propia and t.get("repetir"):
        f.append(t["repetir"])
    return json.dumps(f, ensure_ascii=False)


def regla_google(rep, dt):
    """RRULE de Google Calendar para una tarea que se repite."""
    tipo = rep.get("tipo")
    if tipo == "dia":
        return "RRULE:FREQ=DAILY"
    if tipo == "habiles":
        return "RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"
    if tipo == "semana":
        return "RRULE:FREQ=WEEKLY"
    if tipo == "mes":
        d = rep.get("dia_mes") or dt.day
        if d > 28:  # 29, 30, 31: en los meses más cortos, el último día
            return ("RRULE:FREQ=MONTHLY;BYMONTHDAY=" + ",".join(str(x) for x in range(28, d + 1))
                    + ";BYSETPOS=-1")
        return f"RRULE:FREQ=MONTHLY;BYMONTHDAY={d}"
    return f"RRULE:FREQ=DAILY;INTERVAL={max(1, int(rep.get('n', 2)))}"


def separar_rapida(texto):
    """'Llamar @mañana 10:00' -> ('Llamar', datetime)"""
    if " @" not in texto and not texto.startswith("@"):
        return texto.strip(), None
    cuerpo, _, resto = texto.rpartition("@")
    partes = resto.split()
    try:
        dt = parse_fecha(partes[0], partes[1] if len(partes) > 1 else "09:00")
        return cuerpo.strip() or texto.strip(), dt
    except (ValueError, IndexError):
        return texto.strip(), None


# ==========================================================
# INICIO CON WINDOWS
# ==========================================================
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def startup_activo():
    if not winreg:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP)
            return True
    except OSError:
        return False


def set_startup(activar):
    if not winreg:
        return
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pyw):
        exe = pyw
    cmd = f'"{exe}" "{os.path.abspath(__file__)}" --min'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if activar:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, APP)
            except OSError:
                pass


# ==========================================================
# EMAIL
# ==========================================================
def _smtp_enviar(servidor, puerto, usuario, clave, msg):
    ctx = ssl.create_default_context()
    if puerto == 465:
        with smtplib.SMTP_SSL(servidor, puerto, context=ctx, timeout=20) as s:
            s.login(usuario, clave)
            s.send_message(msg)
    else:
        with smtplib.SMTP(servidor, puerto, timeout=20) as s:
            s.ehlo()
            s.starttls(context=ctx)
            s.ehlo()
            s.login(usuario, clave)
            s.send_message(msg)


def enviar_mail(cfg_mail, asunto, cuerpo):
    usuario = cfg_mail["usuario"].strip()
    clave = cfg_mail["clave"].replace(" ", "")  # las claves de app de Google vienen con espacios
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = usuario
    msg["To"] = cfg_mail.get("para") or usuario
    msg.set_content(cuerpo)
    servidor = cfg_mail["smtp"].strip()
    puerto = int(cfg_mail.get("puerto", 587))
    try:
        _smtp_enviar(servidor, puerto, usuario, clave, msg)
    except smtplib.SMTPAuthenticationError:
        raise RuntimeError("Usuario o contraseña rechazados.\n"
                           "En Gmail hay que usar una CONTRASEÑA DE APLICACIÓN (16 letras), "
                           "no la contraseña normal: myaccount.google.com/apppasswords")
    except (smtplib.SMTPServerDisconnected, ConnectionError, OSError) as e1:
        # el antivirus o la red suelen cortar el 587: probar el otro puerto
        otro = 465 if puerto != 465 else 587
        try:
            _smtp_enviar(servidor, otro, usuario, clave, msg)
            cfg_mail["puerto"] = otro  # quedó andando con este
        except smtplib.SMTPAuthenticationError:
            raise RuntimeError("Usuario o contraseña rechazados.\n"
                               "En Gmail hay que usar una CONTRASEÑA DE APLICACIÓN (16 letras), "
                               "no la contraseña normal: myaccount.google.com/apppasswords")
        except Exception as e2:
            raise RuntimeError(f"No se pudo conectar ni por {puerto} ni por {otro}.\n"
                               f"{puerto}: {e1}\n{otro}: {e2}\n\n"
                               "Probá desactivar el escudo de correo del antivirus.")


# ==========================================================
# GOOGLE CALENDAR (opcional)
# pip install google-api-python-client google-auth-oauthlib
# + credentials.json (OAuth "App de escritorio") junto a este archivo
# ==========================================================
NOMBRE_LISTA_TASKS = "HOY · Tareas Widget"
SCOPE_TASKS = "https://www.googleapis.com/auth/tasks"
SCOPE_DRIVE = "https://www.googleapis.com/auth/drive.appdata"


class GoogleCal:
    SCOPES = ["https://www.googleapis.com/auth/calendar", SCOPE_TASKS, SCOPE_DRIVE]

    def __init__(self):
        self.servicio = None
        self.serv_tasks = None
        self.creds = None
        self.tiene_tasks = False
        self.cuenta = None

    def zona_horaria(self, svc, cal):
        if not getattr(self, "_tz", None):
            try:
                self._tz = svc.calendars().get(calendarId=cal).execute().get("timeZone")
            except Exception:
                self._tz = None
            self._tz = self._tz or "America/Argentina/Buenos_Aires"
        return self._tz

    @staticmethod
    def disponible():
        try:
            import googleapiclient  # noqa: F401
            import google_auth_oauthlib  # noqa: F401
            return True
        except ImportError:
            return False

    def conectar(self, interactivo=False):
        if self.servicio:
            return self.servicio
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        creds = None
        if os.path.exists(GCAL_TOKEN) and not interactivo:
            # sin pasar scopes: usa los que el usuario autorizó de verdad
            creds = Credentials.from_authorized_user_file(GCAL_TOKEN)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        if not creds or not creds.valid:
            if not interactivo:
                raise RuntimeError("Google Calendar no autorizado (Ajustes → Conectar)")
            if not os.path.exists(GCAL_CRED):
                raise RuntimeError("Falta credentials.json junto al programa")
            flow = InstalledAppFlow.from_client_secrets_file(GCAL_CRED, self.SCOPES)
            creds = flow.run_local_server(port=0)
        with open(GCAL_TOKEN, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
        self.creds = creds
        self.tiene_tasks = SCOPE_TASKS in (creds.scopes or [])
        self.tiene_drive = SCOPE_DRIVE in (creds.scopes or [])
        self.serv_tasks = None
        self.serv_drive = None
        self.servicio = build("calendar", "v3", credentials=creds, cache_discovery=False)
        try:  # el id del calendario principal es el mail de la cuenta
            self.cuenta = self.servicio.calendarList().get(calendarId="primary").execute().get("id")
        except Exception:
            self.cuenta = None
        return self.servicio

    # ---------------- Google Drive (para la app del celular) ----------------
    def servicio_drive(self):
        self.conectar()
        if not getattr(self, "tiene_drive", False):
            raise RuntimeError("Falta el permiso de Google Drive.\n"
                               "Andá a ⚙ → Google Calendar → Conectar / autorizar y aceptá de nuevo.")
        if not getattr(self, "serv_drive", None):
            from googleapiclient.discovery import build
            self.serv_drive = build("drive", "v3", credentials=self.creds, cache_discovery=False)
        return self.serv_drive

    def drive_meta(self):
        """(id, modifiedTime) del archivo en Drive, o (None, None) si todavía no existe."""
        svc = self.servicio_drive()
        r = svc.files().list(spaces="appDataFolder", q=f"name = '{DRIVE_ARCHIVO}'",
                             fields="files(id, modifiedTime)", pageSize=10).execute()
        fs = sorted(r.get("files", []), key=lambda f: f.get("modifiedTime", ""), reverse=True)
        return (fs[0]["id"], fs[0]["modifiedTime"]) if fs else (None, None)

    def drive_bajar(self):
        """(contenido, id, modifiedTime) del archivo de Drive."""
        fid, mt = self.drive_meta()
        if not fid:
            return None, None, None
        datos = self.servicio_drive().files().get_media(fileId=fid).execute()
        if isinstance(datos, bytes):
            datos = datos.decode("utf-8")
        return json.loads(datos), fid, mt

    def drive_subir(self, contenido, fid):
        import io
        from googleapiclient.http import MediaIoBaseUpload
        svc = self.servicio_drive()
        media = MediaIoBaseUpload(io.BytesIO(json.dumps(contenido, ensure_ascii=False)
                                             .encode("utf-8")), mimetype="application/json")
        if fid:
            r = svc.files().update(fileId=fid, media_body=media,
                                   fields="id, modifiedTime").execute()
        else:
            r = svc.files().create(body={"name": DRIVE_ARCHIVO, "parents": ["appDataFolder"]},
                                   media_body=media, fields="id, modifiedTime").execute()
        return r["id"], r["modifiedTime"]

    # ---------------- Google Tasks (lista del día) ----------------
    def servicio_tasks(self):
        self.conectar()
        if not self.tiene_tasks:
            raise RuntimeError("Falta el permiso de Google Tasks.\n"
                               "Andá a ⚙ → Google Calendar → Conectar / autorizar y aceptá de nuevo.")
        if not self.serv_tasks:
            from googleapiclient.discovery import build
            self.serv_tasks = build("tasks", "v1", credentials=self.creds, cache_discovery=False)
        return self.serv_tasks

    def lista_tasks(self, svc, lista_id, destino="propia"):
        """Devuelve el id de la lista a usar: la principal de la cuenta,
        o 'HOY · Tareas Widget' (la crea si no existe)."""
        if destino == "principal":
            return svc.tasklists().get(tasklist="@default").execute()["id"]
        if lista_id:
            try:
                svc.tasklists().get(tasklist=lista_id).execute()
                return lista_id
            except Exception:
                pass
        token = None
        while True:
            res = svc.tasklists().list(maxResults=100, pageToken=token).execute()
            for tl in res.get("items", []):
                if tl.get("title") == NOMBRE_LISTA_TASKS:
                    return tl["id"]
            token = res.get("nextPageToken")
            if not token:
                break
        return svc.tasklists().insert(body={"title": NOMBRE_LISTA_TASKS}).execute()["id"]

    def sincronizar_tasks(self, clave_hoy, items, borrar, vinculados, lista_id, destino="propia"):
        """Sincroniza en las dos direcciones los ítems de HOY con Google Tasks.
        'items' es una copia; se marca '_borrar' en los que se borraron en Google.
        Devuelve (lista_id, ítems nuevos creados desde el celular)."""
        svc = self.servicio_tasks()
        anterior = lista_id
        lista_id = self.lista_tasks(svc, None if destino == "principal" else lista_id, destino)
        reg = getattr(self, "registro", None)
        reg = reg.append if reg is not None else (lambda x: None)
        vence = f"{clave_hoy}T00:00:00.000Z"

        for gid in borrar:
            for lid in {lista_id, anterior} - {None}:
                try:
                    svc.tasks().delete(tasklist=lid, task=gid).execute()
                except Exception:
                    pass

        if anterior and anterior != lista_id:
            # se cambió de lista: las tareas de hoy se mudan (se crean en la nueva y se
            # borran de la vieja)
            nombre = "la lista principal" if destino == "principal" else f"'{NOMBRE_LISTA_TASKS}'"
            reg(f"Google Tasks: cambio a {nombre} de la cuenta {self.cuenta}")
            for it in items:
                if it.get("gtask_id"):
                    try:
                        svc.tasks().delete(tasklist=anterior, task=it["gtask_id"]).execute()
                    except Exception:
                        pass
                    for k in ("gtask_id", "gt_firma", "gt_rfirma"):
                        it.pop(k, None)
            vinculados = set()

        # tareas de la lista tocadas en la última semana (+ las pendientes)
        desde = (datetime.now().astimezone() - timedelta(days=7)).isoformat()
        remotas, token = {}, None
        while True:
            res = svc.tasks().list(tasklist=lista_id, showCompleted=True, showHidden=True,
                                   showDeleted=False, updatedMin=desde, maxResults=100,
                                   pageToken=token).execute()
            for g in res.get("items", []):
                remotas[g["id"]] = g
            token = res.get("nextPageToken")
            if not token:
                break

        def rfirma(g):
            return json.dumps([g.get("title", ""), g.get("status") == "completed",
                               (g.get("due") or "")[:10]], ensure_ascii=False)

        def lfirma(it):
            return json.dumps([it["texto"], bool(it.get("hecha")), clave_hoy], ensure_ascii=False)

        def cuerpo(it):
            b = {"title": it["texto"], "due": vence,
                 "status": "completed" if it.get("hecha") else "needsAction"}
            if not it.get("hecha"):
                b["completed"] = None
            return b

        for it in items:
            if it.get("paso"):
                continue
            gid = it.get("gtask_id")
            g = remotas.get(gid) if gid else None
            if gid and not g:
                try:
                    g = svc.tasks().get(tasklist=lista_id, task=gid).execute()
                except Exception as e:
                    if "404" in str(e) or "410" in str(e):
                        g = {"deleted": True}
                    else:
                        raise
            if gid and g.get("deleted"):
                if it.get("gt_rfirma"):  # ya estaba sincronizada: la borraron en Google
                    it["_borrar"] = True
                    reg(f"Google Tasks → borrada en el celular: '{it['texto']}'")
                    continue
                gid = it["gtask_id"] = None
            # cambios hechos en Google
            if gid:
                rf = rfirma(g)
                if it.get("gt_rfirma") and rf != it["gt_rfirma"]:
                    titulo = g.get("title") or it["texto"]
                    hecha = g.get("status") == "completed"
                    if (titulo, hecha) != (it["texto"], bool(it.get("hecha"))):
                        reg(f"Google Tasks → widget: '{titulo}'" + (" ✔" if hecha else ""))
                        it.update(texto=titulo, hecha=hecha, _remoto=True)
                    # si en Google le cambiaron el día, se vuelve a subir con la fecha de hoy
                    it["gt_firma"] = lfirma(it) if (g.get("due") or "")[:10] == clave_hoy else None
                it["gt_rfirma"] = rf
            # cambios hechos en el widget
            lf = lfirma(it)
            if gid and it.get("gt_firma") == lf:
                continue
            if gid:
                g = svc.tasks().patch(tasklist=lista_id, task=gid, body=cuerpo(it)).execute()
                reg(f"widget → Google Tasks: '{it['texto']}'" + (" ✔" if it.get("hecha") else ""))
            else:
                g = svc.tasks().insert(tasklist=lista_id, body=cuerpo(it)).execute()
                it["gtask_id"] = g["id"]
                reg(f"widget → Google Tasks (nueva): '{it['texto']}'")
            it["gt_firma"] = lf
            it["gt_rfirma"] = rfirma(g)

        # tareas nuevas cargadas desde el celular
        nuevos = []
        ya = set(vinculados) | {it.get("gtask_id") for it in items if it.get("gtask_id")}
        for g in remotas.values():
            if g["id"] in ya or g.get("deleted") or g.get("status") == "completed":
                continue
            if not g.get("title", "").strip():
                continue  # tarea vacía (recién creada en el celular)
            due = (g.get("due") or "")[:10]
            if due and due > clave_hoy:
                continue  # es para otro día
            if due != clave_hoy:
                g = svc.tasks().patch(tasklist=lista_id, task=g["id"],
                                      body={"due": vence}).execute()
            it = {"texto": g["title"].strip(), "hecha": False, "gtask_id": g["id"],
                  "gt_rfirma": rfirma(g)}
            it["gt_firma"] = lfirma(it)
            nuevos.append(it)
            reg(f"Google Tasks → widget (nueva): '{it['texto']}'")
        return lista_id, nuevos

    def sincronizar(self, tareas, cfg_gcal, categorias, ignorados=()):
        """Sincroniza en las dos direcciones. Modifica 'tareas' in situ:
        - marca con '_remoto' las tareas que cambiaron en Google (texto, fecha, hecha)
        - marca con '_borrar' las tareas cuyo evento se borró en Google
        Devuelve la lista de eventos nuevos a importar."""
        svc = self.conectar()
        cal = cfg_gcal.get("calendario") or "primary"
        self.registro = []
        reg = self.registro.append
        ahora = datetime.now().astimezone()
        ahora_n = datetime.now()
        desde = ahora - timedelta(days=1)
        hasta = ahora + timedelta(days=int(cfg_gcal.get("dias_importar", 14)))

        # --- leer eventos de la ventana [ayer, +N días] ---
        items, token = [], None
        while True:
            res = svc.events().list(calendarId=cal, timeMin=desde.isoformat(),
                                    timeMax=hasta.isoformat(), singleEvents=True,
                                    orderBy="startTime", maxResults=250,
                                    pageToken=token).execute()
            items += res.get("items", [])
            token = res.get("nextPageToken")
            if not token:
                break
        por_ev = {ev["id"]: ev for ev in items}

        def aplicar_remoto(t, ev):
            rf = firma_remota(ev)
            if t.get("gcal_rfirma") and rf != t["gcal_rfirma"]:
                titulo, dt, hecho = leer_evento(ev)
                if dt:
                    reg(f"Google → widget: '{t['texto']}' {t.get('vence')}  ahora  '{titulo}' {de_dt(dt)}"
                        + (" (hecha)" if hecho else ""))
                    t.update(texto=titulo, vence=de_dt(dt), hecha=hecho, _remoto=True)
                    reset_avisos(t)
                    t["gcal_firma"] = firma_local(t)  # no volver a subirlo
            t["gcal_rfirma"] = rf
            if t.get("origen") == "gcal":
                color = ev.get("colorId")
                if "gcal_color" in t and color != t["gcal_color"]:
                    ci = cat_por_color(color, categorias)
                    if ci is not None and ci != t.get("cat"):
                        t["cat"] = ci
                        t["_cat"] = True
                        reg(f"Google → widget: '{t['texto']}' cambió de color → {categorias[ci]['nombre']}")
                t["gcal_color"] = color
            if t.get("origen") == "gcal" and not t.get("gcal_firma"):
                t["gcal_firma"] = firma_local(t)

        # --- 1. traer cambios / borrados hechos en Google ---
        for t in tareas:
            ev_id = t.get("gcal_id")
            if not ev_id:
                continue
            ev = por_ev.get(ev_id)
            if ev:
                aplicar_remoto(t, ev)
                continue
            dt = a_dt(t.get("vence"))
            en_ventana = dt and desde.replace(tzinfo=None) <= dt <= hasta.replace(tzinfo=None)
            if not en_ventana or not t.get("gcal_rfirma"):
                continue
            # estaba en la ventana y ya no aparece: ¿lo borraron o lo movieron?
            try:
                ev = svc.events().get(calendarId=cal, eventId=ev_id).execute()
            except Exception as e:
                if "404" in str(e) or "410" in str(e):
                    t["_borrar"] = True
                    reg(f"Borrado en Google → se saca del widget: '{t['texto']}'")
                    continue
                raise
            if ev.get("status") == "cancelled":
                t["_borrar"] = True
                reg(f"Borrado en Google → se saca del widget: '{t['texto']}'")
            else:
                aplicar_remoto(t, ev)

        # --- 2. subir cambios hechos en el widget ---
        for t in tareas:
            if t.get("_borrar"):
                continue
            dt = a_dt(t.get("vence"))
            ev_id = t.get("gcal_id")
            propia = t.get("origen") != "gcal"
            sin_google = propia and not categorias[t.get("cat", 0)].get("google", True)
            if not dt or sin_google:
                if ev_id and propia:  # sin fecha o categoría sin Google: borrar el evento
                    reg(f"widget → Google: se borra '{t['texto']}'"
                        + (" (su categoría no sincroniza)" if sin_google else " (sin fecha)"))
                    try:
                        svc.events().delete(calendarId=cal, eventId=ev_id).execute()
                    except Exception:
                        pass
                    t["gcal_id"] = t["gcal_rfirma"] = None
                continue
            firma = firma_local(t)
            if ev_id and t.get("gcal_firma") == firma:
                continue
            resumen = ("✔ " if t.get("hecha") else "") + t["texto"]
            try:
                if propia:
                    cat = categorias[t.get("cat", 0)]
                    cuerpo = {
                        "summary": resumen,
                        "description": f"Categoría: {cat['nombre']}\n(creado por Tareas Widget)",
                        "start": {"dateTime": dt.astimezone().isoformat()},
                        "end": {"dateTime": (dt + timedelta(minutes=30)).astimezone().isoformat()},
                        "reminders": {"useDefault": False, "overrides": [
                            {"method": "popup", "minutes": m} for m in ([m for m in avisos_de(t) if m > 0] or [0])[:5]]},
                        "extendedProperties": {"private": {"tareas_widget": str(t["id"])}},
                    }
                    if t.get("repetir") and not t.get("hecha"):
                        # evento repetido de verdad en Google (necesita la zona horaria)
                        tz = self.zona_horaria(svc, cal)
                        cuerpo["start"]["timeZone"] = tz
                        cuerpo["end"]["timeZone"] = tz
                        cuerpo["recurrence"] = [regla_google(t["repetir"], dt)]
                    if ev_id:
                        ev = svc.events().update(calendarId=cal, eventId=ev_id, body=cuerpo).execute()
                    else:
                        ev = svc.events().insert(calendarId=cal, body=cuerpo).execute()
                        t["gcal_id"] = ev["id"]
                else:
                    # evento de Google: cambiar solo título y fecha, respetando la duración
                    actual = por_ev.get(ev_id) or svc.events().get(calendarId=cal,
                                                                     eventId=ev_id).execute()
                    if solo_lectura(actual):
                        # cumpleaños, eventos de Gmail, etc.: Google no deja tocarlos
                        t["gcal_firma"] = firma
                        reg(f"'{t['texto']}': es un evento de tipo '{actual.get('eventType')}', "
                            "Google no deja cambiarlo; el cambio queda solo en el widget")
                        continue
                    cuerpo = {"summary": resumen}
                    _, dt_g, _ = leer_evento(actual)
                    if dt_g != dt:
                        ini, fin = actual.get("start", {}), actual.get("end", {})
                        if "date" in ini:  # evento de día completo
                            d0 = date.fromisoformat(ini["date"])
                            dias = (date.fromisoformat(fin["date"]) - d0).days if "date" in fin else 1
                            cuerpo["start"] = {"date": dt.date().isoformat()}
                            cuerpo["end"] = {"date": (dt.date() + timedelta(days=dias)).isoformat()}
                        else:
                            dur = timedelta(minutes=30)
                            try:
                                dur = (datetime.fromisoformat(fin["dateTime"].replace("Z", "+00:00")) -
                                       datetime.fromisoformat(ini["dateTime"].replace("Z", "+00:00")))
                            except (KeyError, ValueError):
                                pass
                            cuerpo["start"] = {"dateTime": dt.astimezone().isoformat()}
                            cuerpo["end"] = {"dateTime": (dt.astimezone() + dur).isoformat()}
                    ev = svc.events().patch(calendarId=cal, eventId=ev_id, body=cuerpo).execute()
                t["gcal_firma"] = firma
                t["gcal_rfirma"] = firma_remota(ev)
                reg(f"widget → Google: '{resumen}' {t.get('vence')}"
                    + ("" if ev_id else " (evento nuevo)"))
            except Exception as e:
                if ev_id and ("404" in str(e) or "410" in str(e)):
                    t["_borrar"] = True  # el evento ya no existe en Google
                elif ev_id and "eventTypeRestriction" in str(e):
                    t["gcal_firma"] = firma  # Google no deja cambiar este tipo de evento
                    reg(f"'{t['texto']}': Google no deja cambiar este evento; "
                        "el cambio queda solo en el widget")
                else:
                    raise

        # --- 3. importar eventos nuevos ---
        nuevas = []
        if not cfg_gcal.get("importar"):
            return nuevas
        for t in tareas:
            if t.get("origen") == "gcal" and t.get("gcal_id") in por_ev:
                t["gcal_serie"] = por_ev[t["gcal_id"]].get("recurringEventId")
        vistas = {t["gcal_serie"] for t in tareas
                  if t.get("origen") == "gcal" and t.get("gcal_serie") and not t.get("hecha")
                  and not t.get("_borrar") and (a_dt(t.get("vence")) or datetime.min) >= ahora_n}
        conocidos = {t.get("gcal_id"): t for t in tareas if t.get("gcal_id")}
        propias = {t.get("gcal_id") for t in tareas if t.get("gcal_id") and t.get("origen") != "gcal"}
        # la próxima repetición de una serie va a la misma categoría que la anterior
        cat_serie = {}
        for t in sorted((t for t in tareas if t.get("gcal_serie")),
                        key=lambda t: t.get("vence") or ""):
            cat_serie[t["gcal_serie"]] = t.get("cat")
        for ev in items:
            serie = ev.get("recurringEventId")
            if ev["id"] in conocidos:
                if serie and not conocidos[ev["id"]].get("hecha"):
                    vistas.add(serie)
                continue
            privado = ev.get("extendedProperties", {}).get("private", {})
            if privado.get("tareas_widget") or privado.get("tareas_widget_dia"):
                continue
            if serie and serie in propias:  # repetición de una serie creada por el widget
                continue
            if ev["id"] in ignorados or (serie and serie in ignorados):
                continue
            titulo, dt, hecho = leer_evento(ev)
            if not dt:
                continue
            fin = ev.get("end", {})
            try:
                if hecho:
                    raise ValueError  # las tildadas (✔) se traen aunque ya hayan pasado
                if "dateTime" in fin:
                    termina = datetime.fromisoformat(fin["dateTime"].replace("Z", "+00:00"))
                    if termina < ahora:
                        continue  # ya pasó
                elif "date" in fin and date.fromisoformat(fin["date"]) <= ahora_n.date():
                    continue
            except ValueError:
                pass
            if serie and not hecho:
                if serie in vistas:
                    continue  # solo la próxima repetición
                vistas.add(serie)
            cat = cat_por_color(ev.get("colorId"), categorias)
            if cat is None:
                cat = cat_serie.get(serie) if serie else None
            if cat is None:
                cat = int(cfg_gcal.get("cat_importadas", 1))
            nueva = {"texto": titulo, "cat": cat,
                     "vence": de_dt(dt), "gcal_id": ev["id"], "origen": "gcal",
                     "gcal_serie": serie, "gcal_rfirma": firma_remota(ev), "hecha": hecho,
                     "gcal_color": ev.get("colorId")}
            nueva["gcal_firma"] = firma_local(nueva)
            nuevas.append(nueva)
            reg(f"Importado de Google: '{titulo}' {de_dt(dt)}")
        return nuevas

    def cortar_serie(self, svc, cal, serie, desde):
        """Termina un evento repetido de Google justo antes de 'desde' (esta y las
        siguientes se borran; las anteriores quedan). Si 'desde' es la primera, la borra toda."""
        try:
            ev = svc.events().get(calendarId=cal, eventId=serie).execute()
        except Exception as e:
            if "404" in str(e) or "410" in str(e):
                return
            raise
        if solo_lectura(ev) or ev.get("status") == "cancelled":
            return
        dt = a_dt(desde)
        ini = ev.get("start", {})
        try:
            if "date" in ini:
                primera = date.fromisoformat(ini["date"])
                if not dt or dt.date() <= primera:
                    raise LookupError
                hasta = (dt.date() - timedelta(days=1)).strftime("%Y%m%d")
            else:
                primera = datetime.fromisoformat(ini["dateTime"].replace("Z", "+00:00"))
                if not dt or dt.astimezone() <= primera:
                    raise LookupError
                hasta = (dt.astimezone(timezone.utc) - timedelta(seconds=1)).strftime("%Y%m%dT%H%M%SZ")
        except LookupError:
            svc.events().delete(calendarId=cal, eventId=serie).execute()
            self.registro.append(f"widget → Google: se borra la serie '{ev.get('summary', '')}'")
            return
        reglas = []
        for r in ev.get("recurrence", []):
            if r.startswith("RRULE:"):
                partes = [x for x in r[6:].split(";")
                          if x and not x.startswith(("UNTIL=", "COUNT="))]
                r = "RRULE:" + ";".join(partes + ["UNTIL=" + hasta])
            reglas.append(r)
        svc.events().patch(calendarId=cal, eventId=serie, body={"recurrence": reglas}).execute()
        self.registro.append(f"widget → Google: la serie '{ev.get('summary', '')}' "
                             f"termina antes del {dt:%d/%m}")

    def sincronizar_dias(self, dias, cfg_gcal):
        """Un evento de día completo por día con la lista diaria en la descripción."""
        svc = self.conectar()
        cal = cfg_gcal.get("calendario") or "primary"
        reg = getattr(self, "registro", None)
        reg = reg.append if reg is not None else (lambda x: None)
        for clave, dia in sorted(dias.items()):
            items = dia.get("items", [])
            cuenta = [i for i in items if not i.get("paso")]
            ev_id = dia.get("gcal_id")
            if not items:
                if ev_id:
                    try:
                        svc.events().delete(calendarId=cal, eventId=ev_id).execute()
                    except Exception:
                        pass
                    dia["gcal_id"] = dia["gcal_firma"] = None
                continue
            d = date.fromisoformat(clave)
            hechas = sum(1 for i in cuenta if i.get("hecha"))
            lineas = []
            for i in items:
                if i.get("paso"):
                    lineas.append(f"→ {i['texto']}  (pasó al día siguiente)")
                else:
                    lineas.append(("☑ " if i.get("hecha") else "☐ ") + i["texto"])
            cuerpo = {
                "summary": f"📋 Día {d:%d/%m}  ·  {hechas}/{len(cuenta)} hechas",
                "description": "\n".join(lineas) + "\n\n(lista del día · Tareas Widget)",
                "start": {"date": clave},
                "end": {"date": (d + timedelta(days=1)).isoformat()},
                "transparency": "transparent",  # no figura como "ocupado"
                "reminders": {"useDefault": False},
                "extendedProperties": {"private": {"tareas_widget_dia": clave}},
            }
            firma = json.dumps([cuerpo["summary"], cuerpo["description"]], ensure_ascii=False)
            if ev_id and dia.get("gcal_firma") == firma:
                continue
            try:
                if ev_id:
                    svc.events().update(calendarId=cal, eventId=ev_id, body=cuerpo).execute()
                else:
                    ev = svc.events().insert(calendarId=cal, body=cuerpo).execute()
                    dia["gcal_id"] = ev["id"]
            except Exception as e:
                if ev_id and ("404" in str(e) or "410" in str(e)):
                    ev = svc.events().insert(calendarId=cal, body=cuerpo).execute()
                    dia["gcal_id"] = ev["id"]
                else:
                    raise
            dia["gcal_firma"] = firma
            reg(f"Lista del día → Google: {cuerpo['summary']}")

    @staticmethod
    def zona():
        try:
            import tzlocal
            return str(tzlocal.get_localzone())
        except Exception:
            off = datetime.now().astimezone().utcoffset()
            h = int(off.total_seconds() // 3600)
            # Etc/GMT tiene el signo invertido
            return f"Etc/GMT{'+' if h <= 0 else '-'}{abs(h)}"


# ==========================================================
# APLICACIÓN
# ==========================================================
class App:
    def __init__(self):
        compartida = leer_json(CONFIG, {})
        self._cfg_base = {k: v for k, v in compartida.items() if k not in CLAVES_LOCALES}
        self.cfg = fusionar(CONFIG_DEF, compartida)
        local = leer_json(CONFIG_LOCAL, None)
        if isinstance(local, dict):
            self.cfg.update({k: v for k, v in local.items() if k in CLAVES_LOCALES})
        self._stat_cfg = self.stat(CONFIG)
        datos = leer_json(DATOS, {"tareas": []})
        if not isinstance(datos, dict):
            datos = {"tareas": []}
        self._base = json.loads(json.dumps(datos))
        self._stat_datos = self.stat(DATOS)
        self.tareas = datos.get("tareas", []) if isinstance(datos, dict) else []
        # eventos de Google que se sacaron del widget sin borrarlos de Google
        self.gcal_ignorados = datos.get("gcal_ignorados", []) if isinstance(datos, dict) else []
        # lista diaria: {"2026-12-04": {"items": [...], "iniciado": True, "gcal_id": ...}}
        self.diario = datos.get("diario", {}) if isinstance(datos, dict) else {}
        # ids de Google Tasks / eventos a borrar en la próxima sync (se guardan en el
        # archivo: si se borra en una PC, la que sincroniza con Google lo borra allá)
        self.gtasks_borrar = datos.get("gtasks_borrar", [])
        self._ult_id = 0
        self.dia_ver = date.today()
        self.asegurar_dia()
        self.borradas_gcal = datos.get("gcal_borrar", [])
        self.visible = True
        self.compacto = False
        self.cat_rapida = 0
        self.lejos_abiertas = set()   # categorías con "más adelante" desplegado
        self.toasts = []
        self.listo = False
        self.ticks = 0
        self.gcal = GoogleCal()
        self.gcal_estado = ""
        self.gcal_ocupado = False
        self.timers = {}      # "general" / "tarea"
        self.ui_timers = {}
        self._tick_id = None
        # alarmas antes de un traslado / hito del plan, con cuenta regresiva en el widget
        self.cuentas = []
        self.cuentas_avisadas = set()
        self.cuentas_posponer = {}
        self.cuentas_ocultas = set()
        self.cuentas_listas = set()   # alarmas a las que se les dio "Listo"
        self.ui_cuenta = None
        self._tick_cuenta = None

        # --- ventana "fantasma": es la que aparece en la barra de tareas ---
        self.root = tk.Tk()
        self.root.title("Tareas")
        self.root.geometry("1x1+-3000+-3000")
        try:
            self.root.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        self.root.iconphoto(True, self.crear_icono())
        self.root.protocol("WM_DELETE_WINDOW", self.salir)
        self.root.bind("<Map>", self.click_barra_tareas)

        try:
            nivel = tuple(int(x) for x in self.root.tk.call("info", "patchlevel").split(".")[:3])
        except Exception:
            nivel = (8, 6, 0)
        self.BELL = "🔔" if nivel >= (8, 6, 10) else "⏰"

        # --- widget flotante ---
        self.win = tk.Toplevel(self.root, bg=BG)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", self.cfg["topmost"])
        self.win.geometry(f"{self.cfg['w']}x100+{self.cfg['x']}+{self.cfg['y']}")
        self.win.bind("<Escape>", lambda e: self.ocultar())

        self.armar_cabecera()
        self.cuerpo = tk.Frame(self.win, bg=BG, padx=8, pady=4)
        self.cuerpo.pack(fill="both", expand=True)
        self.armar_pie()

        self.cola = queue.Queue()  # pedidos de otros hilos (bandeja, atajo, otra copia)
        self.bandeja = None
        self.modo_icono = self.cfg.get("icono", "bandeja")
        if self.modo_icono == "bandeja" and not pystray:
            self.modo_icono = "barra"  # falta la librería: queda en la barra de tareas
        self.render()
        if self.modo_icono == "barra":
            self.root.after(300, self.root.iconify)
        else:
            self.root.after(300, self.root.withdraw)  # sin botón en la barra de tareas
        if self.modo_icono == "bandeja":
            self.iniciar_bandeja()
        if self.cfg.get("atajo", True):
            self.iniciar_atajo()
        self.procesar_cola()
        self.root.after(800, self.marcar_listo)
        if INICIO_MIN:
            self.ocultar()
        self.revisar()
        self.restaurar_timer()
        self.root.after(4000, self.vigilar_archivos)
        self.root.after(15000, self.bucle_drive)
        if self.cfg["gcal"]["activo"]:
            self.root.after(3000, self.sync_gcal)

    def marcar_listo(self):
        self.listo = True

    # ------------------------------------------------------
    # ICONO (4 cuadraditos de colores)
    # ------------------------------------------------------
    def crear_icono(self):
        img = tk.PhotoImage(width=32, height=32)
        cols = [c["color"] for c in self.cfg["categorias"]]
        img.put(BG, to=(0, 0, 32, 32))
        for i, (x, y) in enumerate([(2, 2), (17, 2), (2, 17), (17, 17)]):
            img.put(cols[i], to=(x, y, x + 13, y + 13))
        self._icono = img
        return img

    # ------------------------------------------------------
    # CABECERA
    # ------------------------------------------------------
    def boton(self, padre, txt, cmd, hover="#333333", fg="white", bg=BG2, tam=10):
        b = tk.Label(padre, text=txt, bg=bg, fg=fg, font=(FUENTE, tam, "bold"),
                     padx=6, cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        return b

    def armar_cabecera(self):
        self.cab = tk.Frame(self.win, bg=BG2)
        self.cab.pack(fill="x")
        # los botones se empaquetan primero: si falta lugar, se recorta el texto, no los botones
        self.boton(self.cab, "×", self.salir, hover="#aa0000").pack(side="right")
        self.boton(self.cab, "—", self.ocultar).pack(side="right")
        self.boton(self.cab, "⚙", self.ajustes).pack(side="right")
        self.boton(self.cab, "⏱", lambda: self.menu_timer()).pack(side="right")
        self.boton(self.cab, "▦", self.abrir_plan).pack(side="right")
        self.boton(self.cab, "+", lambda: self.dialogo_tarea()).pack(side="right")
        self.titulo = tk.Label(self.cab, text="▾ TAREAS", bg=BG2, fg="white",
                               font=(FUENTE, 10, "bold"), padx=8, pady=4, cursor="hand2")
        self.titulo.pack(side="left")
        self.campana = tk.Label(self.cab, text=self.BELL, bg=BG2, fg=GRIS,
                                font=(FUENTE, 10), cursor="hand2")
        self.campana.pack(side="left")
        self.campana.bind("<Button-1>", lambda e: self.mostrar_alertas())
        self.resumen = tk.Label(self.cab, text="", bg=BG2, fg=GRIS, font=(FUENTE, 8), anchor="w")
        self.resumen.pack(side="left", padx=6, fill="x", expand=True)


        for w in (self.cab, self.titulo, self.resumen):
            w.bind("<Button-1>", self.click_mover)
            w.bind("<B1-Motion>", self.arrastrar)
            w.bind("<ButtonRelease-1>", lambda e: self.guardar_config())
            w.bind("<MouseWheel>", self.rueda)
            w.bind("<Button-4>", lambda e: self.rueda(e, 1))
            w.bind("<Button-5>", lambda e: self.rueda(e, -1))
            w.bind("<Button-3>", self.menu_general)
        # clic (sin arrastrar) en "TAREAS" pliega / despliega todo el widget
        self.titulo.bind("<ButtonRelease-1>", self.soltar_titulo)

    def armar_pie(self):
        self.pie = tk.Frame(self.win, bg=BG, padx=8, pady=6)
        self.pie.pack(fill="x")
        self.puntos = []
        for i in range(4):
            p = tk.Label(self.pie, text="●", bg=BG, font=(FUENTE, 11), cursor="hand2")
            p.pack(side="left")
            p.bind("<Button-1>", lambda e, i=i: self.elegir_cat_rapida(i))
            self.puntos.append(p)
        self.entrada = tk.Entry(self.pie, bg=BG3, fg="white", insertbackground="white",
                                relief="flat", font=(FUENTE, 10), highlightthickness=1)
        self.entrada.pack(side="left", fill="x", expand=True, padx=(6, 4), ipady=2)
        self.entrada.bind("<Return>", self.alta_rapida)
        self.entrada.bind("<Button-1>", self.foco_entrada)
        self.entrada.bind("<FocusIn>", self.quitar_placeholder)
        self.entrada.bind("<FocusOut>", self.poner_placeholder)
        self.boton(self.pie, "…", self.alta_detallada, bg=BG).pack(side="left")
        self.placeholder = True
        self.poner_placeholder()
        self.elegir_cat_rapida(0)

    def foco_entrada(self, e=None):
        # las ventanas sin borde en Windows necesitan forzar el foco
        self.win.focus_force()
        self.entrada.focus_set()

    def poner_placeholder(self, e=None):
        if not self.entrada.get():
            self.placeholder = True
            self.entrada.configure(fg=GRIS)
            self.entrada.insert(0, "Nueva tarea…  (@mañana 10:00)")

    def quitar_placeholder(self, e=None):
        if self.placeholder:
            self.entrada.delete(0, "end")
            self.entrada.configure(fg="white")
            self.placeholder = False

    def elegir_cat_rapida(self, i):
        self.cat_rapida = i
        cats = self.cfg["categorias"]
        for j, p in enumerate(self.puntos):
            p.configure(fg=cats[j]["color"], text="◉" if j == i else "●")
        self.entrada.configure(highlightbackground=cats[i]["color"],
                               highlightcolor=cats[i]["color"])

    def alta_rapida(self, e=None):
        if self.placeholder:
            return
        txt = self.entrada.get().strip()
        if not txt:
            return
        texto, dt = separar_rapida(txt)
        self.agregar(texto, self.cat_rapida, dt, None if dt else [], extra=self.extra_tipo())
        self.entrada.delete(0, "end")

    def alta_detallada(self):
        txt = "" if self.placeholder else self.entrada.get().strip()
        texto, dt = separar_rapida(txt) if txt else ("", None)
        self.dialogo_tarea(None, texto, self.cat_rapida, dt)
        self.entrada.delete(0, "end")
        self.poner_placeholder()

    # ------------------------------------------------------
    # MOVER / ANCHO / MOSTRAR / OCULTAR
    # ------------------------------------------------------
    def soltar_titulo(self, e):
        self.guardar_config()
        if abs(e.x_root - self._x0) < 4 and abs(e.y_root - self._y0) < 4:
            self.alternar_compacto()

    def click_mover(self, e):
        self._x0, self._y0 = e.x_root, e.y_root
        self._dx = e.x_root - self.win.winfo_x()
        self._dy = e.y_root - self.win.winfo_y()

    def arrastrar(self, e):
        self.cfg["x"] = e.x_root - self._dx
        self.cfg["y"] = e.y_root - self._dy
        self.win.geometry(f"+{self.cfg['x']}+{self.cfg['y']}")

    def rueda(self, e, delta=None):
        d = delta if delta is not None else (1 if e.delta > 0 else -1)
        self.cfg["w"] = max(260, min(900, self.cfg["w"] + 20 * d))
        self.render()
        self.guardar_config()

    def ocultar(self):
        self.win.withdraw()
        self.visible = False

    def mostrar(self):
        self.win.deiconify()
        self.win.attributes("-topmost", self.cfg["topmost"])
        self.win.lift()
        self.visible = True
        self.render()

    def click_barra_tareas(self, e):
        # el usuario hizo clic en el botón de la barra de tareas
        if e.widget is not self.root or not self.listo or self.modo_icono != "barra":
            return
        if self.visible:
            self.ocultar()
        else:
            self.mostrar()
        self.root.after(10, self.root.iconify)

    def alternar_compacto(self):
        self.compacto = not self.compacto
        self.titulo.configure(text="▸ TAREAS" if self.compacto else "▾ TAREAS")
        self.render()

    def buscar_actualizacion(self, avisar=False):
        """Baja del GitHub la última versión; si es más nueva, ofrece instalarla."""
        if getattr(self, "_buscando_act", False):
            return
        self._buscando_act = True

        def bajar():
            import urllib.request
            try:
                req = urllib.request.Request(URL_ACTUALIZAR + "tareas_widget.pyw" +
                                             f"?t={int(_reloj.time())}",
                                             headers={"User-Agent": "TareasWidget",
                                                      "Cache-Control": "no-cache"})
                with urllib.request.urlopen(req, timeout=25) as r:
                    datos = r.read()
                texto = datos.decode("utf-8")
                m = re.search(r'^VERSION = "([^"]+)"', texto, re.M)
                if not m:
                    raise ValueError("el archivo bajado no parece el widget")
                compile(texto, "tareas_widget.pyw", "exec")   # que no esté cortado
                res = (m.group(1), datos, None)
            except Exception as ex:
                res = (None, None, str(ex))
            self.cola.put(lambda: self.fin_buscar_actualizacion(*res, avisar=avisar))
        threading.Thread(target=bajar, daemon=True).start()

    def fin_buscar_actualizacion(self, version, datos, error, avisar=False):
        self._buscando_act = False
        if error:
            if avisar:
                messagebox.showerror("Actualizar", "No se pudo revisar el GitHub:\n\n" + error[:300]
                                     + "\n\n(¿hay internet? probá de nuevo en un rato)",
                                     parent=self.win)
            return
        if numero_version(version) <= numero_version(VERSION):
            self.version_nueva = None
            if avisar:
                messagebox.showinfo("Actualizar", f"Ya tenés la última versión ({VERSION}).",
                                    parent=self.win)
            return
        self.version_nueva = version
        if not avisar:
            return   # se ofrece en el menú: "⬆ Actualizar a la …"
        if not messagebox.askyesno("Actualizar",
                                   f"Hay una versión nueva: {version}\n(tenés la {VERSION})\n\n"
                                   "¿Instalarla ahora? El widget se cierra y se abre solo.\n"
                                   "La versión actual queda guardada como\n"
                                   "tareas_widget.anterior.pyw por las dudas.", parent=self.win):
            return
        aqui = os.path.abspath(__file__)
        carpeta = os.path.dirname(aqui)
        try:
            with open(aqui, "rb") as f:
                actual = f.read()
            with open(os.path.join(carpeta, "tareas_widget.anterior.pyw"), "wb") as f:
                f.write(actual)
            tmp = aqui + ".nuevo"
            with open(tmp, "wb") as f:
                f.write(datos)
            os.replace(tmp, aqui)
        except OSError as ex:
            messagebox.showerror("Actualizar", f"No se pudo guardar la versión nueva:\n\n{ex}",
                                 parent=self.win)
            return

        def leeme():   # el instructivo también, si se puede (no es indispensable)
            import urllib.request
            try:
                with urllib.request.urlopen(URL_ACTUALIZAR + "LEEME.md", timeout=20) as r:
                    txt = r.read()
                with open(os.path.join(carpeta, "LEEME.md"), "wb") as f:
                    f.write(txt)
            except Exception:
                pass
        leeme()
        self.guardar_config()
        self.guardar_tareas()
        import subprocess
        exe = sys.executable
        if exe.lower().endswith("python.exe"):
            exe = exe[:-10] + "pythonw.exe"
        try:
            subprocess.Popen([exe, aqui, "--actualizado"], cwd=carpeta,
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        except OSError as ex:
            messagebox.showinfo("Actualizar", f"Quedó instalada la {version}.\n"
                                f"Cerrá el widget y abrilo de nuevo.\n\n({ex})", parent=self.win)

    def salir(self):
        if not messagebox.askyesno("Tareas", "¿Cerrar el widget?\n\n"
                                   "Mientras esté cerrado no habrá avisos.\n"
                                   "(Para ocultarlo usá  —  )", parent=self.win):
            if self.modo_icono == "barra":
                self.root.after(10, self.root.iconify)
            return
        self.guardar_config()
        self.guardar_tareas()
        self.soltar_turno_google()
        if self.bandeja:
            try:
                self.bandeja.stop()
            except Exception:
                pass
        self.root.destroy()

    # ------------------------------------------------------
    # BANDEJA (junto al reloj) Y ATAJO DE TECLADO
    # ------------------------------------------------------
    def iniciar_bandeja(self):
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        dib = ImageDraw.Draw(img)
        cols = [c["color"] for c in self.cfg["categorias"]]
        for i, (x, y) in enumerate([(2, 2), (34, 2), (2, 34), (34, 34)]):
            dib.rounded_rectangle((x, y, x + 28, y + 28), radius=6, fill=cols[i])
        pedir = lambda cmd: (lambda icon, item: self.cola.put(cmd))
        menu = pystray.Menu(
            pystray.MenuItem("Mostrar / ocultar", pedir("alternar"), default=True),
            pystray.MenuItem("Nueva tarea…", pedir("nueva")),
            pystray.MenuItem("Temporizador…", pedir("timer")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Salir", pedir("salir")))
        self.bandeja = pystray.Icon(APP, img, "Tareas", menu)
        threading.Thread(target=self.bandeja.run, daemon=True).start()

    def iniciar_atajo(self):
        if os.name != "nt":
            return
        import ctypes
        from ctypes import wintypes

        def bucle():
            user32 = ctypes.windll.user32
            # MOD_ALT | MOD_CONTROL | MOD_NOREPEAT  +  T
            if not user32.RegisterHotKey(None, 1, 0x0001 | 0x0002 | 0x4000, ord("T")):
                log_error("No se pudo registrar Ctrl+Alt+T (lo usa otro programa)")
                return
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312:  # WM_HOTKEY
                    self.cola.put("alternar")
        threading.Thread(target=bucle, daemon=True).start()

    def procesar_cola(self):
        try:
            while True:
                cmd = self.cola.get_nowait()
                if callable(cmd):  # trabajo que un hilo pide hacer en el hilo de la ventana
                    try:
                        cmd()
                    except Exception:
                        log_error(traceback.format_exc())
                elif cmd == "alternar":
                    if self.visible:
                        self.ocultar()
                    else:
                        self.mostrar()
                        self.win.focus_force()
                elif cmd == "mostrar":
                    self.mostrar()
                    self.win.focus_force()
                elif cmd == "nueva":
                    self.mostrar()
                    self.dialogo_tarea()
                elif cmd == "timer":
                    self.mostrar()
                    self.dialogo_timer()
                elif cmd == "salir":
                    self.mostrar()
                    self.salir()
                elif cmd == "cerrar":  # lo pide una versión más nueva
                    self.guardar_config()
                    self.guardar_tareas()
                    if self.bandeja:
                        try:
                            self.bandeja.stop()
                        except Exception:
                            pass
                    try:
                        self._candado.shutdown(socket.SHUT_RDWR)
                    except Exception:
                        pass
                    try:
                        self._candado.close()
                    except Exception:
                        pass
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        except tk.TclError:
            return  # la ventana ya se cerró
        self.root.after(150, self.procesar_cola)

    # ------------------------------------------------------
    # DATOS
    # ------------------------------------------------------
    @staticmethod
    def stat(path):
        try:
            st = os.stat(path)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def nuevo_id(self):
        # único entre computadoras: microsegundos + azar
        n = _reloj.time_ns() // 1000 * 10 + random.randrange(10)
        self._ult_id = max(n, self._ult_id + 1)
        return self._ult_id

    def guardar_config(self):
        local = {k: self.cfg.get(k) for k in CLAVES_LOCALES}
        if _js(local) != getattr(self, "_local_escrito", None):
            guardar_json(CONFIG_LOCAL, local)
            self._local_escrito = _js(local)
        compartida = {k: v for k, v in self.cfg.items() if k not in CLAVES_LOCALES}
        if _js(compartida) == _js(self._cfg_base):
            return
        if self.stat(CONFIG) != self._stat_cfg:  # la otra PC cambió ajustes: combinar
            disco = leer_json(CONFIG, None)
            if isinstance(disco, dict):
                disco = {k: v for k, v in disco.items() if k not in CLAVES_LOCALES}
                compartida = fusionar_claves(self._cfg_base, compartida, disco)
                self.cfg.update(compartida)
        guardar_json(CONFIG, compartida)
        self._cfg_base = json.loads(json.dumps(compartida))
        self._stat_cfg = self.stat(CONFIG)

    def datos_actuales(self):
        return {"tareas": self.tareas, "gcal_ignorados": self.gcal_ignorados[-500:],
                "diario": self.diario, "gcal_borrar": self.borradas_gcal,
                "gtasks_borrar": self.gtasks_borrar}

    def marcar_modificadas(self):
        """Pone la hora de modificación a lo que cambió desde la última lectura/escritura."""
        ahora = _reloj.time()
        base_t = {t.get("id"): _sin_mod(t) for t in self._base.get("tareas", [])}
        for t in self.tareas:
            if base_t.get(t.get("id")) != _sin_mod(t):
                t["mod"] = ahora
        for k, dia in self.diario.items():
            base_d = {i.get("id"): _sin_mod(i)
                      for i in self._base.get("diario", {}).get(k, {}).get("items", [])}
            for it in dia.get("items", []):
                if base_d.get(it.get("id")) != _sin_mod(it):
                    it["mod"] = ahora

    def guardar_tareas(self):
        self.leer_cambios_externos(dibujar=False)  # no pisar lo que escribió la otra PC
        self.marcar_modificadas()
        datos = self.datos_actuales()
        guardar_json(DATOS, datos)
        self._base = json.loads(json.dumps(datos))
        self._stat_datos = self.stat(DATOS)

    def fusionar_datos(self, disco, base=None):
        if base is None:
            self.marcar_modificadas()  # lo cambiado acá, con su hora, antes de comparar
            base = self._base
        self.tareas[:] = fusionar_lista(base.get("tareas", []), self.tareas, disco.get("tareas", []))
        self.gcal_ignorados[:] = fusionar_conjunto(base.get("gcal_ignorados"), self.gcal_ignorados,
                                                   disco.get("gcal_ignorados"))
        self.borradas_gcal[:] = fusionar_conjunto(base.get("gcal_borrar"), self.borradas_gcal,
                                                  disco.get("gcal_borrar"))
        self.gtasks_borrar[:] = fusionar_conjunto(base.get("gtasks_borrar"), self.gtasks_borrar,
                                                  disco.get("gtasks_borrar"))
        bd, dd = base.get("diario", {}), disco.get("diario", {})
        nuevo = {}
        for k in set(self.diario) | set(dd):
            b, l, d = bd.get(k, {}), self.diario.get(k), dd.get(k)
            if l is None:
                if k not in bd:
                    nuevo[k] = json.loads(json.dumps(d))
                continue
            if d is None:
                if k not in bd:
                    nuevo[k] = l
                continue
            campos = fusionar_claves(b, l, d, claves_lista=("items",))
            items = fusionar_lista(b.get("items", []), l.get("items", []), d.get("items", []))
            # si las dos PCs pasaron lo pendiente al día nuevo, queda uno solo
            vistos, sin_dup = set(), []
            for it in sorted(items, key=lambda i: not i.get("gtask_id")):
                o = it.get("de_id")
                if o is not None and o in vistos:
                    continue
                vistos.add(o) if o is not None else None
                sin_dup.append(it)
            orden = {id(it): n for n, it in enumerate(items)}
            sin_dup.sort(key=lambda it: orden[id(it)])
            l.clear()
            l.update(campos)
            l["items"] = sin_dup
            nuevo[k] = l
        self.diario.clear()
        self.diario.update(nuevo)

    def editando(self):
        """True si el usuario está escribiendo en el cuerpo del widget (no redibujar)."""
        try:
            w = self.win.focus_get()
        except (KeyError, tk.TclError):
            return False
        while w is not None:
            if w is self.cuerpo:
                return True
            w = w.master
        return False

    def leer_cambios_externos(self, dibujar=True):
        """Si otra computadora modificó los archivos (OneDrive), combinar los cambios."""
        hubo = False
        # copias en conflicto que crea OneDrive (tareas-NOMBREPC.json)
        for extra in glob.glob(os.path.join(BASE, "tareas-*.json")):
            disco = leer_json(extra, None)
            if isinstance(disco, dict) and "tareas" in disco:
                self.fusionar_datos(disco)
                hubo = True
                try:
                    os.remove(extra)
                except OSError:
                    pass
                self.registrar([f"Combinada la copia en conflicto {os.path.basename(extra)}"])
        st = self.stat(DATOS)
        if st and st != self._stat_datos:
            disco = leer_json(DATOS, None)
            if isinstance(disco, dict):  # si está a medio escribir, se reintenta después
                self._stat_datos = st
                if _js(disco) != _js(self._base):
                    self.fusionar_datos(disco)
                    self._base = json.loads(json.dumps(disco))
                    hubo = True
        if hubo and dibujar:
            self.marcar_modificadas()
            datos = self.datos_actuales()
            if _js(datos) != _js(self._base):
                guardar_json(DATOS, datos)
                self._base = json.loads(json.dumps(datos))
                self._stat_datos = self.stat(DATOS)
            self.render()
            if self.cfg["gcal"]["activo"]:
                self.programar_sync(4000)
        # ajustes compartidos
        st = self.stat(CONFIG)
        if st and st != self._stat_cfg:
            disco = leer_json(CONFIG, None)
            if isinstance(disco, dict):
                self._stat_cfg = st
                disco = {k: v for k, v in disco.items() if k not in CLAVES_LOCALES}
                if _js(disco) != _js(self._cfg_base):
                    compartida = {k: v for k, v in self.cfg.items() if k not in CLAVES_LOCALES}
                    self.cfg.update(fusionar_claves(self._cfg_base, compartida, disco))
                    self.cfg = fusionar(CONFIG_DEF, self.cfg)
                    self._cfg_base = disco
                    if dibujar:
                        self.render()
        return hubo

    def vigilar_archivos(self):
        try:
            if not self.editando():
                self.leer_cambios_externos()
        except Exception:
            log_error("Leer cambios de otra PC: " + traceback.format_exc())
        self.root.after(4000, self.vigilar_archivos)

    # --- turno para Google: una sola PC sincroniza a la vez ---
    def turno_google(self, forzar=False):
        """True si esta PC puede sincronizar con Google ahora (y renueva el turno)."""
        turno = leer_json(TURNO_GOOGLE, {})
        ahora = _reloj.time()
        otra = turno.get("pc") not in (None, PC) and turno.get("hasta", 0) > ahora
        if otra and not forzar:
            self.gcal_estado = f"GCal: lo hace {turno['pc']}"
            return False
        dur = int(self.cfg["gcal"].get("minutos", 5)) * 60 * 2 + 120
        guardar_json(TURNO_GOOGLE, {"pc": PC, "hasta": ahora + dur})
        return True

    def soltar_turno_google(self):
        if leer_json(TURNO_GOOGLE, {}).get("pc") == PC:
            guardar_json(TURNO_GOOGLE, {"pc": PC, "hasta": 0})

    # --- Google Drive: puente con la app del celular ---
    def bucle_drive(self):
        try:
            self.sync_drive()
        except Exception:
            log_error("Drive: " + traceback.format_exc())
        self.root.after(60000, self.bucle_drive)

    def sync_drive(self, forzar=False):
        """Baja el archivo de Drive, combina con lo de acá y sube el resultado."""
        if not self.cfg.get("drive") or getattr(self, "_drive_ocupado", False):
            return
        if not os.path.exists(GCAL_TOKEN) or not self.turno_google(forzar):
            return
        if not forzar and _reloj.time() < getattr(self, "_drive_pausa", 0):
            return   # error que hay que arreglar a mano: no insiste cada minuto
        self._drive_ocupado = True

        def bajar():
            try:
                remoto, fid, mt = self.gcal.drive_bajar()
                self.cola.put(lambda: self.fusionar_drive(remoto, fid, mt))
            except Exception as ex:
                self._drive_ocupado = False
                expl = explicar_error_google(ex)
                if expl:   # hay que hacer algo a mano: se vuelve a probar en 30 min
                    self._drive_pausa = _reloj.time() + 1800
                    self.drive_estado = "Drive: " + expl.split("\n")[0]
                else:
                    self.drive_estado = f"Drive: error ({ex})"
                log_error("Drive (bajar): " + traceback.format_exc())
        threading.Thread(target=bajar, daemon=True).start()

    def cfg_drive(self):
        return {k: self.cfg.get(k) for k in CLAVES_DRIVE_CFG if k in self.cfg}

    def fusionar_drive(self, remoto, fid, mt):
        try:
            self.guardar_tareas()   # lo de acá, con sus horas de cambio
            base = leer_json(DRIVE_BASE, None) or {}
            cambios = []
            if isinstance(remoto, dict) and isinstance(remoto.get("datos"), dict):
                if _js(remoto["datos"]) != _js(base.get("datos")):
                    self.fusionar_datos(remoto["datos"], base=base.get("datos") or {})
                    cambios.append("datos")
                rc = remoto.get("config") or {}
                if _js(rc) != _js(base.get("config")):
                    nuevo = fusionar_claves(base.get("config") or {}, self.cfg_drive(), rc)
                    self.cfg.update(nuevo)
                    self.guardar_config()
                    cambios.append("ajustes")
                if cambios:
                    self.guardar_tareas()
                    self.render()
                    self.registrar([f"Drive: traídos cambios del celular ({', '.join(cambios)})"])
            paquete = {"version": 1, "pc": PC, "cuando": datetime.now().isoformat(timespec="seconds"),
                       "datos": json.loads(json.dumps(self.datos_actuales())),
                       "config": json.loads(json.dumps(self.cfg_drive()))}
            igual = (isinstance(remoto, dict) and _js(remoto.get("datos")) == _js(paquete["datos"])
                     and _js(remoto.get("config")) == _js(paquete["config"]))
        except Exception:
            self._drive_ocupado = False
            log_error("Drive (combinar): " + traceback.format_exc())
            return
        if igual:
            guardar_json(DRIVE_BASE, remoto)
            self._drive_ocupado = False
            self.drive_estado = f"Drive: al día ({datetime.now():%H:%M})"
            return

        def subir():
            try:
                # si el celular subió algo mientras tanto, no pisarlo: se combina la próxima vez
                if fid and self.gcal.drive_meta()[1] != mt:
                    self.drive_estado = "Drive: hubo un cambio recién, se combina en un rato"
                    return
                self.gcal.drive_subir(paquete, fid)
                guardar_json(DRIVE_BASE, paquete)
                self.drive_estado = f"Drive: subido ({datetime.now():%H:%M})"
            except Exception as ex:
                self.drive_estado = f"Drive: error ({ex})"
                log_error("Drive (subir): " + traceback.format_exc())
            finally:
                self._drive_ocupado = False
        threading.Thread(target=subir, daemon=True).start()

    def registrar(self, lineas):
        try:
            with open(SYNC_LOG, "a", encoding="utf-8") as f:
                for x in lineas:
                    f.write(f"[{datetime.now():%d/%m %H:%M:%S}] [{PC}] {x}\n")
        except OSError:
            pass

    def avisos_defecto(self):
        lista = self.cfg.get("avisos_def")
        if lista is None:
            lista = [self.cfg.get("aviso_def", 60)]
        return sorted({int(x) for x in lista if int(x) != 0}, reverse=True)   # negativos = después

    def agregar(self, texto, cat, dt, avisos=None, email=False, extra=None):
        if avisos is None:
            avisos = self.avisos_defecto()
        t = {"id": self.nuevo_id(), "texto": texto, "cat": cat, "vence": de_dt(dt),
             "avisos": list(avisos), "avisados": [], "email": email, "hecha": False,
             "avisado_previo": False, "avisado_vencida": False,
             "creada": de_dt(datetime.now())}
        if extra:
            t.update(extra)
        self.tareas.append(t)
        self.cambio()
        return t

    def cambio(self, sync=True):
        self.reorg_si_adelantada()
        self.guardar_tareas()
        self.render()
        if sync and self.cfg["gcal"]["activo"]:
            self.programar_sync(1500)

    def reorg_si_adelantada(self):
        """Si terminaste antes de tiempo algo del plan (quedó hecho en un horario que todavía no
        llegó), lo hecho pasa a antes de ahora y lo que falta se reorganiza desde ahora: no
        ocupa el lugar ni demora a las demás."""
        hoy = date.today().isoformat()
        dia = self.diario.get(hoy)
        if not dia or (self.cfg.get("plan") or {}).get("reorg_auto"):
            return
        if not any(i.get("plan") == hoy and i.get("hecha") for i in
                   list(self.tareas) + list(dia.get("items", []))):
            return
        try:
            filas, _ = plan_hoy(self)
        except Exception:
            log_error("Reorganizar al terminar antes:\n" + traceback.format_exc())
            return
        n = datetime.now()
        ahora = n.hour * 60 + n.minute
        if any(not f.get("pausa") and f["it"]["obj"].get("hecha") and f["ini"] > ahora + 0.5
               for f in filas):
            dia["desde"] = hhmm(ahora)

    def tarea_por_id(self, tid):
        return next((t for t in self.tareas if t["id"] == tid), None)

    def alternar_hecha(self, t):
        if t["hecha"]:
            self.desmarcar(t)
        else:
            self.completar(t)
        self.cambio()

    def completar(self, t):
        """Marca hecha; si se repite, crea la próxima."""
        marcar_hecha(t)
        self.generar_siguiente(t)

    def generar_siguiente(self, t):
        rep = t.get("repetir")
        if not rep or t.get("origen") == "gcal":
            return None
        base = a_dt(t.get("vence")) or datetime.now().replace(hour=9, minute=0, second=0,
                                                              microsecond=0)
        sig_dt = proxima_fecha(base, rep)
        nueva = {k: v for k, v in t.items()
                 if not k.startswith("gcal") and k not in ("id", "mod", "rep_sig", "tiempo_seg")}
        nueva.update(id=self.nuevo_id(), hecha=False, vence=de_dt(sig_dt),
                     creada=de_dt(datetime.now()))
        reset_avisos(nueva)
        if t.get("gcal_id"):
            # la serie de Google pasa a la próxima (se corre su comienzo);
            # la hecha se sube como evento suelto "✔ …" para que quede en el calendario
            nueva["gcal_id"] = t.pop("gcal_id")
            nueva["gcal_rfirma"] = t.pop("gcal_rfirma", None)
            t.pop("gcal_firma", None)
        self.tareas.append(nueva)
        # la hecha queda como historial; si la destildás, se deshace la repetición
        t["rep_sig"] = nueva["id"]
        t.pop("repetir", None)
        return nueva

    def desmarcar(self, t):
        marcar_hecha(t, False)
        sig = self.tarea_por_id(t.pop("rep_sig", None)) if t.get("rep_sig") else None
        if sig and not sig["hecha"]:
            # todavía no se usó la próxima: se saca y esta vuelve a repetirse
            t["repetir"] = sig.get("repetir")
            if t.get("gcal_id") and self.cfg["gcal"]["activo"]:
                self.borradas_gcal.append(t["gcal_id"])  # el "✔" suelto
            for k in ("gcal_id", "gcal_rfirma", "gcal_firma"):
                t.pop(k, None)
            if sig.get("gcal_id"):  # la serie vuelve a esta
                t["gcal_id"] = sig["gcal_id"]
                t["gcal_rfirma"] = sig.get("gcal_rfirma")
            self.tareas.remove(sig)

    def eliminar(self, t, preguntar=True):
        if (preguntar and t.get("origen") == "gcal" and t.get("gcal_serie")
                and t.get("gcal_id") and self.cfg["gcal"]["activo"]):
            return self.dialogo_eliminar_serie(t)
        if t.get("gcal_id") and self.cfg["gcal"]["activo"]:
            if t.get("origen") != "gcal":
                self.borradas_gcal.append(t["gcal_id"])
            else:
                r = messagebox.askyesnocancel(
                    "Google Calendar", f"¿Borrar también \"{t['texto']}\" de Google Calendar?\n\n"
                    "Sí: se borra el evento.\nNo: solo se saca del widget.\n"
                    "Cancelar: no se borra nada.", parent=self.win) if preguntar else False
                if r is None:
                    return
                if r:
                    self.borradas_gcal.append(t["gcal_id"])
                else:
                    self.gcal_ignorados.append(t["gcal_id"])
        self.tareas.remove(t)
        self.cambio()

    def dialogo_eliminar_serie(self, t):
        """Evento repetido de Google: esta fecha, esta y las siguientes, o solo del widget."""
        d = self.dialogo("Eliminar evento repetido")
        tk.Label(d, text=f"\"{t['texto']}\" se repite en Google Calendar.\n¿Qué querés borrar?",
                 bg=BG, fg="white", font=(FUENTE, 10), justify="left").pack(anchor="w", pady=(0, 10))
        serie = t["gcal_serie"]

        def de_la_serie():
            return [x for x in self.tareas if x.get("gcal_serie") == serie and not x.get("hecha")]

        def toda():
            self.borradas_gcal.append(f"serie:{serie}@{t.get('vence') or ''}")
            self.gcal_ignorados.append(serie)
            for x in de_la_serie():
                self.tareas.remove(x)
            fin()

        def esta():
            self.borradas_gcal.append(t["gcal_id"])
            self.tareas.remove(t)
            fin()

        def widget():
            self.gcal_ignorados.append(serie)   # no se trae más; en Google queda igual
            for x in de_la_serie():
                self.tareas.remove(x)
            fin()

        def fin():
            d.destroy()
            self.cambio()

        for txt, cmd, col in (("Esta y todas las siguientes (también en Google)", toda, "#7a2a2a"),
                              ("Solo esta fecha (también en Google)", esta, BG3),
                              ("Sacarla del widget (en Google queda igual)", widget, BG3),
                              ("Cancelar", d.destroy, BG2)):
            self.boton(d, txt, cmd, bg=col, tam=9).pack(fill="x", pady=2, ipady=3)
        return d

    def posponer(self, t, delta):
        base = max(a_dt(t.get("vence")) or datetime.now(), datetime.now())
        if delta == "manana":
            nueva = datetime.combine(date.today() + timedelta(days=1),
                                     (a_dt(t.get("vence")) or datetime.now()).time())
        else:
            nueva = base + delta
        t["vence"] = de_dt(nueva)
        reset_avisos(t)
        self.cambio()

    def mover_cat(self, t, cat):
        t["cat"] = cat
        self.cambio()

    def limpiar_completadas_viejas(self):
        """Saca del widget las tildadas de días anteriores (en Google quedan como están)."""
        if not self.cfg.get("limpiar_completadas", True):
            return
        hoy = date.today().isoformat()
        if getattr(self, "_limpiado", None) == hoy:
            return
        self._limpiado = hoy
        viejas = [t for t in self.tareas if t.get("hecha")
                  and (t.get("hecha_hora") or t.get("vence") or hoy)[:10] < hoy]
        if not viejas:
            return
        for t in viejas:
            if t.get("origen") == "gcal" and t.get("gcal_id"):
                self.gcal_ignorados.append(t["gcal_id"])   # que no se vuelva a importar
            self.tareas.remove(t)
        self.cambio(sync=False)

    def borrar_completadas(self):
        hechas = [t for t in self.tareas if t["hecha"]]
        if not hechas or not messagebox.askyesno(
                "Borrar completadas", f"¿Sacar del widget las {len(hechas)} tareas tildadas?\n\n"
                "Las que vinieron de Google quedan en Google.", parent=self.win):
            return
        for t in hechas:
            self.eliminar(t, preguntar=False)

    # ------------------------------------------------------
    # DIBUJO
    # ------------------------------------------------------
    def estado_vence(self, t):
        """(texto, color, en_alerta)"""
        dt = a_dt(t.get("vence"))
        if not dt:
            return "", GRIS, False
        if t["hecha"]:
            return dt.strftime("%d/%m"), GRIS, False
        ahora = datetime.now()
        diff = (dt - ahora).total_seconds()
        avs = avisos_de(t)
        alerta = ahora >= dt - timedelta(minutes=max(avs[0], 0) if avs else 0)
        hhmm = dt.strftime("%H:%M")
        if diff < 0:
            return f"{self.BELL} vencida {humanizar(diff)}", ROJO, True
        if dt.date() == date.today():
            txt, col = f"hoy {hhmm}", AMARILLO
        elif dt.date() == date.today() + timedelta(days=1):
            txt, col = f"mañana {hhmm}", "#cccccc"
        elif diff < 6 * 86400:
            txt, col = f"{DIAS[dt.weekday()]} {hhmm}", "#aaaaaa"
        else:
            txt, col = dt.strftime("%d/%m"), GRIS
        if alerta:
            return f"{self.BELL} {txt}", NARANJA, True
        return txt, col, False

    def orden(self, t):
        dt = a_dt(t.get("vence"))
        return (t["hecha"], dt is None, dt or datetime.max, t.get("creada") or "")

    def render(self):
        """Redibuja el widget sin sacarte de lo que estás escribiendo."""
        self.ocultar_tip()
        foco = None
        try:
            w = self.win.focus_get()
        except (KeyError, tk.TclError):
            w = None
        if isinstance(w, tk.Entry) and self.editando():
            if getattr(w, "_editando_item", False) and not getattr(w, "_hecho", False):
                # estás corrigiendo el texto de un ítem: se redibuja cuando termines
                if not getattr(self, "_render_pend", None):
                    def otra_vez():
                        self._render_pend = None
                        self.render()
                    self._render_pend = self.root.after(1500, otra_vez)
                return
            if getattr(w, "_rid", None):
                foco = (w._rid, "" if getattr(w, "_ph", False) else w.get(),
                        w.index("insert"))
        self._render()
        if foco:
            def buscar(x):
                for h in x.winfo_children():
                    if getattr(h, "_rid", None) == foco[0]:
                        return h
                    r = buscar(h)
                    if r is not None:
                        return r
                return None
            e = buscar(self.cuerpo)
            if e is not None:
                e._ph = False
                e.configure(fg="white")
                e.delete(0, "end")
                e.insert(0, foco[1])
                e.focus_set()
                e.icursor(foco[2])

    def _render(self):
        for w in self.cuerpo.winfo_children():
            w.destroy()
        cats = self.cfg["categorias"]
        pend = [t for t in self.tareas if not t["hecha"]]
        alertas = [t for t in pend if self.estado_vence(t)[2]]

        self.campana.configure(text=f"{self.BELL} {len(alertas)}" if alertas else self.BELL,
                               fg=NARANJA if alertas else GRIS)
        n_pend = sum(1 for t in pend if not self.es_habitual(t))   # sin contar las habituales
        if self.bandeja:
            self.bandeja.title = f"Tareas · {n_pend} pendientes" + (
                f" · {len(alertas)} avisos" if alertas else "")
        self.resumen.configure(text=f"{n_pend} pendientes" +
                               (f"  ·  {self.gcal_estado}" if self.gcal_estado else ""))

        if self.compacto:
            self.cuerpo.pack_forget()
            self.pie.pack_forget()
            self.ajustar()
            return
        if not self.cuerpo.winfo_ismapped():
            self.pie.pack_forget()
            self.cuerpo.pack(fill="both", expand=True)
            self.pie.pack(fill="x")

        ancho_txt = self.cfg["w"] - 150
        self.render_diario(ancho_txt)
        dibujado = True  # la sección HOY siempre va arriba: línea antes de la 1ª categoría
        habituales = [t for t in self.tareas if self.es_habitual(t)]
        secciones = [(ci, cat, [t for t in self.tareas if t.get("cat", 0) == ci
                                and not (habituales and t in habituales)])
                     for ci, cat in enumerate(cats)]
        if habituales:   # las que se repiten van juntas en su propia lista
            secciones.append((CAT_HABITUALES, {"nombre": "Habituales", "color": COLOR_HABITUALES},
                              habituales))
        for ci, cat, lista in secciones:
            if self.cfg["ocultar_completadas"]:
                lista = [t for t in lista if not t["hecha"]]
            if not lista:
                continue
            if dibujado:
                tk.Frame(self.cuerpo, height=1, bg=DIV).pack(fill="x", pady=(6, 4))
            dibujado = True
            n = sum(1 for t in lista if not t["hecha"])
            plegada = ci in self.cfg.get("cats_colapsadas", [])
            cab = tk.Frame(self.cuerpo, bg=BG, cursor="hand2")
            cab.pack(fill="x")
            flecha = tk.Label(cab, text="▸" if plegada else "▾", bg=BG, fg=cat["color"],
                              font=(FUENTE, 9), cursor="hand2")
            flecha.pack(side="left")
            h = tk.Label(cab, text=f"{cat['nombre'].upper()}  ·  {n}",
                         bg=BG, fg=cat["color"], font=(FUENTE, 8, "bold"), anchor="w",
                         cursor="hand2")
            h.pack(side="left")
            if plegada:
                # resumen: lo más urgente queda a la vista aunque esté plegada
                pend_cat = [t for t in lista if not t["hecha"]]
                avis = sum(1 for t in pend_cat if self.estado_vence(t)[2])
                prox = sorted((t for t in pend_cat if t.get("vence")), key=self.orden)
                extra = ""
                if prox:
                    extra = "próx: " + self.estado_vence(prox[0])[0].replace(self.BELL, "").strip()
                if avis:
                    extra = f"{self.BELL} {avis}" + (f"  ·  {extra}" if extra else "")
                tk.Label(cab, text=extra, bg=BG, fg=NARANJA if avis else "#555555",
                         font=(FUENTE, 8), cursor="hand2").pack(side="right")
            for w in [cab] + list(cab.winfo_children()):
                w.bind("<Button-1>", lambda e, ci=ci: self.plegar_cat(ci))
                w.bind("<Button-3>", self.menu_general)
            if plegada:
                continue
            lejos = self.lejanas(lista)
            for t in sorted(lista, key=self.orden):
                if t not in lejos:
                    self.fila(t, self.color_de(t), ancho_txt)
            if lejos:
                abierta = ci in self.lejos_abiertas
                if abierta:
                    for t in sorted(lejos, key=self.orden):
                        self.fila(t, self.color_de(t), ancho_txt)
                hasta = min(a_dt(t["vence"]) for t in lejos)
                txt = ("▴ ocultar lo de más adelante" if abierta else
                       f"▸ +{len(lejos)} más adelante (desde el {hasta:%d/%m})")
                ml = tk.Label(self.cuerpo, text=txt, bg=BG, fg="#666666", font=(FUENTE, 8),
                              cursor="hand2", anchor="w")
                ml.pack(fill="x", padx=(22, 0), pady=(1, 0))
                ml.bind("<Button-1>", lambda e, ci=ci: self.alternar_lejos(ci))
                ml.bind("<Enter>", lambda e, w=ml: w.configure(fg="white"))
                ml.bind("<Leave>", lambda e, w=ml: w.configure(fg="#666666"))

        if not dibujado:
            tk.Label(self.cuerpo, text="Sin tareas.  Escribí abajo y Enter.",
                     bg=BG, fg=GRIS, font=(FUENTE, 9)).pack(pady=6)
        self.ajustar()
        pw = getattr(self, "plan_win", None)
        if pw:
            try:
                pw.dibujar()
            except tk.TclError:
                self.plan_win = None

    def es_habitual(self, t):
        """Tareas que se repiten (del widget o eventos repetidos de Google)."""
        if not self.cfg.get("lista_habituales", True):
            return False
        return bool(t.get("repetir") or t.get("rep_sig") or t.get("gcal_serie"))

    def color_de(self, t):
        cats = self.cfg["categorias"]
        ci = t.get("cat", 0)
        return cats[ci]["color"] if 0 <= ci < len(cats) else GRIS

    def lejanas(self, lista):
        """Pendientes que vencen después de los próximos N días (se muestran plegadas)."""
        try:
            dias = int(self.cfg.get("dias_vista", 14) or 0)
        except (TypeError, ValueError):
            dias = 0
        if dias <= 0:
            return []
        limite = date.today() + timedelta(days=dias)
        hoy = date.today().isoformat()
        out = []
        for t in lista:
            dt = a_dt(t.get("vence"))
            if (not t.get("hecha") and dt and dt.date() > limite and t.get("plan") != hoy
                    and not self.timer_de_tarea(t["id"])):
                out.append(t)
        return out

    def alternar_lejos(self, ci):
        self.lejos_abiertas ^= {ci}
        self.render()

    def fila(self, t, color, ancho_txt):
        hecha = t["hecha"]
        fila = tk.Frame(self.cuerpo, bg=BG)
        fila.pack(fill="x", pady=1)
        tk.Frame(fila, bg=color if not hecha else "#333333", width=3).pack(side="left", fill="y")
        chk = tk.Label(fila, text="☑" if hecha else "☐", bg=BG,
                       fg=GRIS if hecha else color, font=(FUENTE, 11), cursor="hand2", padx=4)
        chk.pack(side="left", anchor="n")
        vtxt, vcol, _ = self.estado_vence(t)
        if t.get("repetir") and not hecha:
            vtxt = (vtxt + "  ↻").strip()
        bp = self.boton_plan(fila, t)
        bn = self.boton_notas(fila, t)
        due = tk.Label(fila, text=vtxt, bg=BG, fg=vcol, font=(FUENTE, 8))
        due.pack(side="right", anchor="n", pady=3)
        bc = self.campanita(fila, t)
        corriendo = self.timer_de_tarea(t["id"])
        if corriendo or t.get("tiempo_seg", 0) >= 60:
            ttxt = "⏱ ▶" if corriendo else f"⏱ {fmt_dur(t['tiempo_seg'])}"
            tk.Label(fila, text=ttxt, bg=BG, fg=COLOR_TIMER if corriendo else "#8a7aa0",
                     font=(FUENTE, 8)).pack(side="right", anchor="n", pady=3, padx=(0, 6))
        fuente = (FUENTE, 10, "overstrike") if hecha else (FUENTE, 10)
        marca = "  ⟳" if t.get("gcal_id") else ""
        txt = tk.Label(fila, text=t["texto"] + marca, bg=BG, fg=GRIS if hecha else "white",
                       font=fuente, anchor="w", justify="left", wraplength=ancho_txt)
        txt.pack(side="left", fill="x", expand=True)

        chk.bind("<Button-1>", lambda e: self.alternar_hecha(t))
        for w in (fila, txt, due):
            w.bind("<Double-Button-1>", lambda e: self.dialogo_tarea(t))
            w.bind("<Button-3>", lambda e: self.menu_tarea(e, t))
            w.bind("<Enter>", lambda e: [x.configure(bg="#1a1a1a") for x in (fila, txt, due, chk, bn)
                                         + ([bp] if bp else []) + ([bc] if bc else [])])
            w.bind("<Leave>", lambda e: [x.configure(bg=BG) for x in (fila, txt, due, chk, bn)
                                         + ([bp] if bp else []) + ([bc] if bc else [])])

    def campanita(self, fila, t):
        """🔔 junto a la fecha con los avisos que faltan; al pasar el mouse dice cuándo."""
        dt = a_dt(t.get("vence"))
        avs = avisos_de(t)
        if t.get("hecha") or not dt or not avs or self.estado_vence(t)[2]:
            return None   # en alerta la fecha ya muestra su campanita
        hechos = set(t.get("avisados") or [])
        faltan = [m for m in avs if m not in hechos and dt - timedelta(minutes=m) > datetime.now()]
        col = "#b08a3a" if faltan else "#4a4a4a"
        b = tk.Label(fila, text="🔔" + (str(len(faltan)) if len(faltan) > 1 else ""), bg=BG,
                     fg=col, font=(FUENTE, 8), cursor="hand2", padx=1)
        b.pack(side="right", anchor="n", pady=3)
        lineas = ["Avisos:"]
        for m in avs:
            cuando = dt - timedelta(minutes=m)
            ya = m in hechos or cuando <= datetime.now()
            lineas.append(f"{'✓' if ya else '•'} {fmt_anticipo(m)}  ·  "
                          f"{DIAS[cuando.weekday()]} {cuando:%d/%m %H:%M}"
                          + ("  (ya pasó)" if ya else ""))
        lineas.append("(clic para cambiarlos)")
        b.bind("<Button-1>", lambda e: self.dialogo_tarea(t))
        b.bind("<Enter>", lambda e: self.mostrar_tip(b, "\n".join(lineas)), add="+")
        b.bind("<Leave>", lambda e: self.ocultar_tip(), add="+")
        return b

    def mostrar_tip(self, w, texto):
        self.ocultar_tip()
        tip = tk.Toplevel(self.win)
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        tk.Label(tip, text=texto, bg="#2a2a2a", fg="white", font=(FUENTE, 9), justify="left",
                 padx=8, pady=5, relief="solid", bd=1).pack()
        tip.update_idletasks()
        x = w.winfo_rootx() + w.winfo_width() - tip.winfo_reqwidth()
        tip.geometry(f"+{max(0, x)}+{w.winfo_rooty() + w.winfo_height() + 4}")
        self._tip = tip

    def ocultar_tip(self):
        tip = getattr(self, "_tip", None)
        if tip is not None:
            try:
                tip.destroy()
            except tk.TclError:
                pass
        self._tip = None

    # --- plan del día ---
    def abrir_plan(self):
        if getattr(self, "plan_win", None) and self.plan_win.top.winfo_exists():
            self.plan_win.top.deiconify()
            self.plan_win.top.lift()
            return
        self.plan_win = PlanVentana(self)

    def boton_plan(self, fila, x):
        """▦ a la derecha de la fila: un clic la agrega al plan de hoy (o la saca)."""
        hoy = date.today().isoformat()
        en = x.get("plan") == hoy
        if x.get("hecha") and not en:
            return None
        col = "#4FD1C5" if en else "#4a4a4a"
        b = tk.Label(fila, text="▦", bg=BG, fg=col, font=(FUENTE, 9), cursor="hand2", padx=2)
        b.pack(side="right", anchor="n", pady=1)

        def alternar(e=None):
            if x.get("plan") == hoy:
                x.pop("plan", None)
            else:
                x["plan"] = hoy
                x.setdefault("sigla", sigla_auto(x["texto"]))
            self.guardar_tareas()
            self.render()
        b.bind("<Button-1>", alternar)
        b.bind("<Enter>", lambda e: b.configure(fg="white"), add="+")
        b.bind("<Leave>", lambda e: b.configure(fg=col), add="+")
        return b

    def boton_notas(self, fila, x):
        """✎ a la derecha de la fila: abre las notas (amarillo si tiene)."""
        tiene = bool((x.get("notas") or "").strip())
        col = AMARILLO if tiene else "#4a4a4a"
        b = tk.Label(fila, text="✎", bg=BG, fg=col, font=(FUENTE, 9), cursor="hand2", padx=2)
        b.pack(side="right", anchor="n", pady=1)
        b.bind("<Button-1>", lambda e: self.dialogo_notas(x))
        b.bind("<Enter>", lambda e: b.configure(fg="white"), add="+")
        b.bind("<Leave>", lambda e: b.configure(fg=col), add="+")
        return b

    def dialogo_notas(self, x):
        """Ventanita para ver, escribir y agregar notas a una tarea o ítem del día."""
        for d0 in getattr(self, "_notas_abiertas", []):
            if getattr(d0, "obj", None) is x and d0.winfo_exists():
                d0.lift()
                return
        d = tk.Toplevel(self.win, bg=BG, padx=12, pady=10)
        d.obj = x
        self._notas_abiertas = [v for v in getattr(self, "_notas_abiertas", [])
                                if v.winfo_exists()] + [d]
        d.title("Notas · " + x.get("texto", "")[:40])
        d.attributes("-topmost", True)
        d.geometry(f"420x320+{max(0, self.cfg['x'] - 60)}+{self.cfg['y'] + 40}")
        d.minsize(300, 200)
        tk.Label(d, text="✎  " + x.get("texto", ""), bg=BG, fg=AMARILLO, font=(FUENTE, 10, "bold"),
                 anchor="w", justify="left", wraplength=390).pack(fill="x")
        # abajo primero (botones y nota rápida), así el texto no los empuja fuera
        fb = tk.Frame(d, bg=BG)
        fb.pack(side="bottom", fill="x", pady=(8, 0))
        fila = tk.Frame(d, bg=BG)
        fila.pack(side="bottom", fill="x")
        caja = tk.Frame(d, bg=BG3)
        caja.pack(fill="both", expand=True, pady=(6, 6))
        sb = tk.Scrollbar(caja)
        sb.pack(side="right", fill="y")
        t = tk.Text(caja, bg=BG3, fg="white", insertbackground="white", relief="flat",
                    font=(FUENTE, 10), wrap="word", undo=True, yscrollcommand=sb.set,
                    padx=6, pady=4, height=8, width=40)
        t.pack(side="left", fill="both", expand=True)
        sb.configure(command=t.yview)
        t.insert("1.0", x.get("notas") or "")
        nueva = tk.Entry(fila, bg=BG3, fg="white", insertbackground="white", relief="flat",
                         font=(FUENTE, 9))
        nueva.pack(side="left", fill="x", expand=True, ipady=3)
        self.placeholder_en(nueva, "+ nota rápida (Enter: se agrega con fecha y hora)")

        def guardar():
            txt = t.get("1.0", "end").strip()
            if txt == (x.get("notas") or "").strip():
                return
            if txt:
                x["notas"] = txt
            else:
                x.pop("notas", None)
            self.guardar_tareas()
            self.render()

        def agregar(ev=None):
            v = nueva.get().strip()
            if getattr(nueva, "_ph", False) or not v:
                return
            previo = t.get("1.0", "end").strip()
            t.insert("end", ("\n" if previo else "") + f"{datetime.now():%d/%m %H:%M} · {v}")
            t.see("end")
            nueva.delete(0, "end")
            guardar()

        def cerrar(ev=None):
            guardar()
            d.destroy()
        nueva.bind("<Return>", agregar)
        nueva.bind("<Button-1>", lambda ev: (d.focus_force(), nueva.focus_set()))
        d.agregar = agregar
        self.boton(fb, "Guardar y cerrar", cerrar, bg="#245c34", hover="#2f7a45",
                   tam=9).pack(side="right")
        self.boton(fb, "Guardar", guardar, bg=BG3, tam=9).pack(side="right", padx=6)
        tk.Label(fb, text="se guarda también al cerrar", bg=BG, fg=GRIS,
                 font=(FUENTE, 8)).pack(side="left")
        d.protocol("WM_DELETE_WINDOW", cerrar)
        d.bind("<Escape>", cerrar)
        d.focus_force()
        t.focus_set()
        t.mark_set("insert", "end")

    def opcion_plan(self, m, x):
        hoy = date.today().isoformat()
        if x.get("plan") == hoy:
            m.add_command(label="▦ Quitar del plan de hoy",
                          command=lambda: (x.pop("plan", None), self.guardar_tareas(), self.render()))
        elif not x.get("hecha"):
            def agregar():
                x["plan"] = hoy
                x.setdefault("sigla", sigla_auto(x["texto"]))
                self.guardar_tareas()
                self.render()
                self.abrir_plan()
            m.add_command(label="▦ Agregar al plan de hoy", command=agregar)

    def ajustar(self):
        self.win.update_idletasks()
        h = self.win.winfo_reqheight()
        self.win.geometry(f"{self.cfg['w']}x{h}+{self.cfg['x']}+{self.cfg['y']}")

    # ------------------------------------------------------
    # MENÚS
    # ------------------------------------------------------
    def menu(self):
        return tk.Menu(self.win, tearoff=0, bg=BG2, fg="white",
                       activebackground="#333333", activeforeground="white")

    def menu_tarea(self, e, t):
        m = self.menu()
        m.add_command(label="Editar…", command=lambda: self.dialogo_tarea(t))
        m.add_command(label="Marcar pendiente" if t["hecha"] else "Marcar hecha ✔",
                      command=lambda: self.alternar_hecha(t))
        sub = self.menu()
        for i, c in enumerate(self.cfg["categorias"]):
            sub.add_command(label=f"● {c['nombre']}", foreground=c["color"],
                            command=lambda i=i: self.mover_cat(t, i))
        m.add_cascade(label="Mover a", menu=sub)
        pos = self.menu()
        pos.add_command(label="+1 hora", command=lambda: self.posponer(t, timedelta(hours=1)))
        pos.add_command(label="Mañana", command=lambda: self.posponer(t, "manana"))
        pos.add_command(label="+1 semana", command=lambda: self.posponer(t, timedelta(days=7)))
        m.add_cascade(label="Posponer", menu=pos)
        tim = self.menu()
        self.menu_timer(t=t, m=tim)
        m.add_cascade(label="⏱ Temporizador", menu=tim)
        self.opcion_plan(m, t)
        if t.get("tiempo_seg"):
            m.add_command(label=f"Borrar tiempo registrado ({fmt_dur(t['tiempo_seg'])})",
                          command=lambda: (t.update(tiempo_seg=0), self.cambio(sync=False)))
        m.add_separator()
        m.add_command(label="Eliminar", foreground=ROJO, command=lambda: self.eliminar(t))
        m.tk_popup(e.x_root, e.y_root)

    def menu_general(self, e):
        m = self.menu()
        m.add_command(label=f"Tareas Widget  ·  versión {VERSION}", state="disabled")
        nueva = getattr(self, "version_nueva", None)
        m.add_command(label=(f"⬆ Actualizar a la {nueva}" if nueva else "Buscar actualización…"),
                      foreground=VERDE_ACT if nueva else None,
                      command=lambda: self.buscar_actualizacion(avisar=True))
        m.add_separator()
        m.add_command(label="Nueva tarea…", command=lambda: self.dialogo_tarea())
        m.add_command(label="▦ Plan del día (fichas / Gantt)…", command=self.abrir_plan)
        m.add_command(label="Ajustes…", command=self.ajustes)
        hoy_ = date.today().isoformat()
        tapadas = [c for c in self.cuentas
                   if (hoy_, c["key"]) in self.cuentas_ocultas | self.cuentas_listas]
        if tapadas:   # cerraste la cuenta regresiva: se puede volver a mostrar
            m.add_command(label=f"⏰ Volver a mostrar la cuenta regresiva ({tapadas[0]['texto']} "
                                f"{tapadas[0]['cuando']:%H:%M})", command=self.mostrar_cuentas)
        m.add_separator()
        self._v_top = tk.BooleanVar(value=self.cfg["topmost"])
        self._v_oc = tk.BooleanVar(value=self.cfg["ocultar_completadas"])
        m.add_checkbutton(label="Siempre visible", variable=self._v_top,
                          command=lambda: self.set_cfg("topmost", self._v_top.get()))
        m.add_checkbutton(label="Ocultar completadas", variable=self._v_oc,
                          command=lambda: self.set_cfg("ocultar_completadas", self._v_oc.get()))
        m.add_command(label="Borrar completadas", command=self.borrar_completadas)
        m.add_command(label="Modo compacto", command=self.alternar_compacto)
        m.add_command(label="Plegar todas las listas", command=lambda: self.plegar_todo(True))
        m.add_command(label="Desplegar todas las listas", command=lambda: self.plegar_todo(False))
        if self.cfg["gcal"]["activo"]:
            m.add_command(label="Sincronizar Google Calendar ahora",
                          command=lambda: (self.sync_gcal(forzar=True),
                                           self.sync_drive(forzar=True)))
            if self.gcal.cuenta:
                m.add_command(label=f"Cuenta de Google: {self.gcal.cuenta}", state="disabled")
            m.add_command(label="Abrir Google Tasks en el navegador",
                          command=lambda: __import__("webbrowser").open(
                              "https://tasks.google.com/" + (f"?authuser={self.gcal.cuenta}"
                                                              if self.gcal.cuenta else "")))
        m.add_separator()
        m.add_command(label="Abrir carpeta de datos", command=lambda: os.startfile(BASE)
                      if hasattr(os, "startfile") else None)
        m.add_command(label="Ocultar", command=self.ocultar)
        m.add_command(label="Salir", command=self.salir)
        m.tk_popup(e.x_root, e.y_root)

    def plegar_cat(self, ci):
        pl = set(self.cfg.get("cats_colapsadas", []))
        pl ^= {ci}
        self.cfg["cats_colapsadas"] = sorted(pl)
        self.guardar_config()
        self.render()

    def plegar_todo(self, plegar):
        self.cfg["cats_colapsadas"] = (list(range(len(self.cfg["categorias"]))) + [CAT_HABITUALES]
                                       if plegar else [])
        self.cfg["diario_colapsado"] = plegar
        self.guardar_config()
        self.render()

    def set_cfg(self, k, v):
        self.cfg[k] = v
        self.win.attributes("-topmost", self.cfg["topmost"])
        self.guardar_config()
        self.render()

    # ------------------------------------------------------
    # DIÁLOGO NUEVA / EDITAR TAREA
    # ------------------------------------------------------
    def dialogo(self, titulo):
        d = tk.Toplevel(self.win, bg=BG, padx=14, pady=12)
        d.title(titulo)
        d.attributes("-topmost", True)
        d.resizable(False, False)
        d.transient(self.win)
        d.geometry(f"+{max(0, self.cfg['x'] - 60)}+{self.cfg['y'] + 40}")
        d.bind("<Escape>", lambda e: d.destroy())   # Esc = cerrar sin guardar (como Cancelar)

        def adentro():
            try:
                f = d.focus_get()
            except (KeyError, tk.TclError):
                f = None
            return f is not None and str(f).startswith(str(d))

        # que el teclado (Esc, Enter) vaya a esta ventana aunque se abra desde el widget
        d.after(80, lambda: None if not d.winfo_exists() or adentro() else d.focus_force())
        d.bind("<Button-1>", lambda e: None if adentro() or isinstance(
            e.widget, (tk.Entry, tk.Text)) else d.focus_force(), add="+")
        return d

    def calendario(self, d, entrada, alternar=False, boton=None):
        """Almanaque desplegable debajo de 'entrada'; un clic en un día la completa."""
        viejo = getattr(d, "_cal", None)
        if viejo is not None and viejo.winfo_exists():
            if alternar:
                viejo.destroy()
            return
        try:
            elegido = parse_fecha(entrada.get(), "00:00")
        except ValueError:
            elegido = None
        elegido = elegido.date() if elegido else None
        mes = [(elegido or date.today()).replace(day=1)]
        top = tk.Toplevel(d, bg="#444444", padx=1, pady=1)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        d._cal = top
        caja = tk.Frame(top, bg=BG2, padx=6, pady=6)
        caja.pack()
        nombres = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                   "septiembre", "octubre", "noviembre", "diciembre"]

        def mover(n):
            m = mes[0].month - 1 + n
            mes[0] = date(mes[0].year + m // 12, m % 12 + 1, 1)
            pintar()

        def elegir(dia):
            entrada.delete(0, "end")
            entrada.insert(0, dia.strftime("%d/%m/%Y"))
            top.destroy()
            entrada.focus_set()

        def pintar():
            for w in caja.winfo_children():
                w.destroy()
            cab = tk.Frame(caja, bg=BG2)
            cab.grid(row=0, column=0, columnspan=7, sticky="ew", pady=(0, 4))
            for txt, n, lado in (("‹", -1, "left"), ("›", 1, "right")):
                b = tk.Label(cab, text=txt, bg=BG2, fg="white", font=(FUENTE, 12, "bold"),
                             cursor="hand2", padx=6)
                b.pack(side=lado)
                b.bind("<Button-1>", lambda e, n=n: mover(n))
            tk.Label(cab, text=f"{nombres[mes[0].month - 1]} {mes[0].year}", bg=BG2, fg="white",
                     font=(FUENTE, 9, "bold")).pack(side="left", expand=True)
            for i, n in enumerate("LMMJVSD"):
                tk.Label(caja, text=n, bg=BG2, fg=GRIS, font=(FUENTE, 8), width=3).grid(
                    row=1, column=i)
            dia = mes[0] - timedelta(days=mes[0].weekday())
            hoy = date.today()
            for fila in range(6):
                for col in range(7):
                    otro_mes = dia.month != mes[0].month
                    sel = dia == elegido
                    fondo = "#2f6f8f" if sel else (BG3 if dia == hoy else BG2)
                    color = "#555555" if otro_mes else ("white" if not dia < hoy else "#888888")
                    b = tk.Label(caja, text=str(dia.day), bg=fondo, fg=color, width=3,
                                 font=(FUENTE, 9, "bold" if dia == hoy else "normal"),
                                 cursor="hand2", pady=2)
                    b.grid(row=fila + 2, column=col, padx=1, pady=1)
                    b.bind("<Button-1>", lambda e, x=dia: elegir(x))
                    b.bind("<Enter>", lambda e, w=b: w.configure(bg="#3a3a3a"))
                    b.bind("<Leave>", lambda e, w=b, f=fondo: w.configure(bg=f))
                    dia += timedelta(days=1)
            atajos = tk.Frame(caja, bg=BG2)
            atajos.grid(row=8, column=0, columnspan=7, pady=(4, 0))
            for txt, delta in (("Hoy", 0), ("Mañana", 1), ("+1 sem", 7)):
                b = tk.Label(atajos, text=txt, bg=BG3, fg="white", font=(FUENTE, 8), padx=6,
                             cursor="hand2")
                b.pack(side="left", padx=2)
                b.bind("<Button-1>", lambda e, n=delta: elegir(hoy + timedelta(days=n)))
        pintar()
        top.update_idletasks()
        top.geometry(f"+{entrada.winfo_rootx()}+{entrada.winfo_rooty() + entrada.winfo_height() + 2}")
        top.bind("<Escape>", lambda e: top.destroy())
        top.bind("<MouseWheel>", lambda e: mover(-1 if e.delta > 0 else 1))

        def afuera(e):   # clic en otro lado del diálogo: se cierra
            if top.winfo_exists() and e.widget not in (entrada, boton):
                top.destroy()
        d.bind("<Button-1>", afuera, add="+")
        entrada.bind("<Key>", lambda e: top.destroy() if top.winfo_exists()
                      and e.keysym != "Escape" else None, add="+")
        d.bind("<Escape>", lambda e: (top.destroy() if top.winfo_exists() else d.destroy()))

    def lbl(self, padre, txt):
        return tk.Label(padre, text=txt, bg=BG, fg="#bbbbbb", font=(FUENTE, 9), anchor="w")

    def ent(self, padre, valor="", ancho=30, **kw):
        e = tk.Entry(padre, bg=BG3, fg="white", insertbackground="white", relief="flat",
                     font=(FUENTE, 10), width=ancho, highlightthickness=1,
                     highlightbackground="#333333", highlightcolor="#777777", **kw)
        e.insert(0, valor)
        return e

    def editor_avisos(self, padre, avisos):
        """Editor de lista de anticipos. Modifica 'avisos' (lista de minutos) in situ."""
        caja = tk.Frame(padre, bg=BG)
        chips = tk.Frame(caja, bg=BG)
        chips.pack(fill="x", anchor="w")
        fila = tk.Frame(caja, bg=BG)
        fila.pack(fill="x", anchor="w", pady=(4, 0))

        def pintar():
            for w in chips.winfo_children():
                w.destroy()
            avisos.sort(reverse=True)
            if not avisos:
                tk.Label(chips, text="solo al vencer", bg=BG, fg=GRIS,
                         font=(FUENTE, 9)).pack(side="left")
            for m in avisos:
                fondo = "#5a4320" if m < 0 else "#3a3150"   # los de "después", ámbar
                ch = tk.Frame(chips, bg=fondo)
                ch.pack(side="left", padx=(0, 4), pady=2)
                tk.Label(ch, text=f"{self.BELL} {fmt_anticipo(m)}", bg=fondo, fg="white",
                         font=(FUENTE, 9), padx=6).pack(side="left")
                x = tk.Label(ch, text="×", bg=fondo, fg="#ff9999", font=(FUENTE, 9, "bold"),
                             padx=4, cursor="hand2")
                x.pack(side="left")
                x.bind("<Button-1>", lambda e, m=m: (avisos.remove(m), pintar()))

        sentido = [1]   # 1 = antes de vencer · -1 = después

        def sumar(m):
            m = abs(m) * sentido[0]
            if m != 0 and m not in avisos:
                avisos.append(m)
            pintar()

        def cambiar_sentido(e=None):
            sentido[0] *= -1
            b_sent.configure(text="después ⇄" if sentido[0] < 0 else "antes ⇄",
                             bg="#7a5a1a" if sentido[0] < 0 else BG3)

        def sumar_txt(e=None):
            try:
                m = parse_anticipo(e_av.get())
            except ValueError:
                messagebox.showerror("Aviso", "Ejemplos: 30  ·  45m  ·  2h  ·  1h30  ·  3d",
                                     parent=padre)
                return "break"
            e_av.delete(0, "end")
            sumar(m)
            return "break"

        b_sent = tk.Label(fila, text="antes ⇄", bg=BG3, fg="white", font=(FUENTE, 8, "bold"),
                          padx=6, cursor="hand2")
        b_sent.pack(side="left", padx=(0, 4), ipady=2)
        b_sent.bind("<Button-1>", cambiar_sentido)
        e_av = self.ent(fila, "", 7)
        e_av.pack(side="left", ipady=2)
        e_av.bind("<Return>", sumar_txt)
        self.boton(fila, "+ Agregar", sumar_txt, bg=BG3, tam=8).pack(side="left", padx=(4, 10))
        for txt, m in (("15m", 15), ("1h", 60), ("3h", 180), ("1d", 1440), ("1 sem", 10080)):
            self.boton(fila, txt, lambda m=m: sumar(m), bg=BG3, tam=8).pack(side="left", padx=(0, 3))
        pintar()
        return caja

    def dialogo_tarea(self, t=None, texto="", cat=None, dt=None):
        if not self.visible:
            self.mostrar()
        nueva = t is None
        d = self.dialogo("Nueva tarea" if nueva else "Editar tarea")
        cats = self.cfg["categorias"]
        if not nueva:
            texto, cat, dt = t["texto"], t.get("cat", 0), a_dt(t.get("vence"))
        cat = self.cat_rapida if cat is None else cat

        self.lbl(d, "Tarea").grid(row=0, column=0, sticky="w")
        e_txt = self.ent(d, texto, 40)
        e_txt.grid(row=1, column=0, columnspan=2, sticky="we", ipady=3, pady=(0, 8))

        self.lbl(d, "Color / categoría").grid(row=2, column=0, sticky="w")
        fc = tk.Frame(d, bg=BG)
        fc.grid(row=3, column=0, columnspan=2, sticky="w", pady=(0, 8))
        v_cat = tk.IntVar(value=cat)
        chips = []

        def pintar_chips():
            for i, ch in enumerate(chips):
                sel = v_cat.get() == i
                ch.configure(bg=cats[i]["color"] if sel else BG3,
                             fg="#111111" if sel else cats[i]["color"])
        for i, c in enumerate(cats):
            ch = tk.Label(fc, text=c["nombre"], font=(FUENTE, 9, "bold"),
                          padx=8, pady=3, cursor="hand2")
            ch.pack(side="left", padx=(0, 4))
            ch.bind("<Button-1>", lambda e, i=i: (v_cat.set(i), pintar_chips()))
            chips.append(ch)
        pintar_chips()

        self.lbl(d, "Vence (dd/mm/aaaa, hoy, mañana, +3)        Hora").grid(
            row=4, column=0, columnspan=2, sticky="w")
        ff = tk.Frame(d, bg=BG)
        ff.grid(row=5, column=0, columnspan=2, sticky="w")
        e_f = self.ent(ff, dt.strftime("%d/%m/%Y") if dt else "", 14)
        e_f.pack(side="left", ipady=3)
        b_cal = tk.Label(ff, text="📅", bg=BG3, fg="white", font=(FUENTE, 10), cursor="hand2",
                         padx=5)
        b_cal.pack(side="left", padx=(2, 0), ipady=2)
        e_h = self.ent(ff, dt.strftime("%H:%M") if dt else "09:00", 6)
        e_h.pack(side="left", padx=6, ipady=3)
        # clic en la fecha (o en 📅): calendario para elegir el día; igual se puede escribir
        e_f.bind("<Button-1>", lambda e: self.calendario(d, e_f), add="+")
        b_cal.bind("<Button-1>", lambda e: self.calendario(d, e_f, alternar=True, boton=b_cal))

        fr = tk.Frame(d, bg=BG)
        fr.grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 8))

        def rapido(txt):
            e_f.delete(0, "end")
            e_f.insert(0, txt)
        for txt, val in (("Hoy", "hoy"), ("Mañana", "mañana"), ("+1 sem", "+7"), ("Sin fecha", "")):
            self.boton(fr, txt, lambda v=val: rapido(v), bg=BG3, tam=8).pack(side="left", padx=(0, 4))

        # repetir (las que vienen de Google se repiten desde Google)
        rep_actual = dict(t.get("repetir") or {}) if t else {}
        v_rep = tk.StringVar(value=dict(REPETIR_OPC)[rep_actual.get("tipo", "")])
        e_n = None
        if not (t and t.get("origen") == "gcal"):
            frp = tk.Frame(d, bg=BG)
            frp.grid(row=7, column=0, columnspan=2, sticky="w", pady=(0, 8))
            self.lbl(frp, "Repetir").pack(side="left", padx=(0, 8))
            om = tk.OptionMenu(frp, v_rep, *[n for _, n in REPETIR_OPC])
            om.configure(bg=BG3, fg="white", relief="flat", highlightthickness=0,
                         font=(FUENTE, 9), activebackground="#333333", activeforeground="white")
            om.nametowidget(om.menuname).configure(bg=BG2, fg="white")
            om.pack(side="left")
            e_n = self.ent(frp, str(rep_actual.get("n", 2)), 4)
            l_n = self.lbl(frp, "días")

            def ver_n(*_):
                if v_rep.get() == dict(REPETIR_OPC)["n"]:
                    e_n.pack(side="left", padx=(6, 4), ipady=2)
                    l_n.pack(side="left")
                else:
                    e_n.pack_forget()
                    l_n.pack_forget()
            v_rep.trace_add("write", ver_n)
            ver_n()

        self.lbl(d, "Avisos  (además siempre avisa al vencer)").grid(row=8, column=0,
                                                                   columnspan=2, sticky="w")
        avisos = avisos_de(t) if t else self.avisos_defecto()
        self.editor_avisos(d, avisos).grid(row=9, column=0, columnspan=2, sticky="w")
        v_mail = tk.BooleanVar(value=t.get("email", False) if t else False)
        tk.Checkbutton(d, text="Enviar mail", variable=v_mail, bg=BG, fg="#bbbbbb",
                       selectcolor=BG3, activebackground=BG, activeforeground="white",
                       highlightthickness=0, font=(FUENTE, 9)).grid(row=10, column=0, sticky="w",
                                                                    pady=(6, 0))

        fb = tk.Frame(d, bg=BG)
        fb.grid(row=11, column=0, columnspan=2, sticky="e", pady=(12, 0))

        def leer_repetir():
            tipo = {n: k for k, n in REPETIR_OPC}.get(v_rep.get(), "")
            if not tipo:
                return None
            rep = {"tipo": tipo}
            if tipo == "n":
                try:
                    rep["n"] = max(1, int(e_n.get().strip()))
                except ValueError:
                    raise ValueError("n")
            return rep

        def guardar(e=None):
            txt = e_txt.get().strip()
            if not txt:
                return
            try:
                nueva_dt = parse_fecha(e_f.get(), e_h.get())
            except ValueError:
                messagebox.showerror("Fecha", "No entiendo la fecha u hora.\n"
                                     "Ejemplos: 15/12/2026  ·  15/12  ·  hoy  ·  mañana  ·  +3",
                                     parent=d)
                return
            try:
                rep = leer_repetir()
            except ValueError:
                messagebox.showerror("Repetir", "Poné cada cuántos días (un número).", parent=d)
                return
            if rep and not nueva_dt:  # para repetirse necesita fecha: hoy a la hora elegida
                try:
                    nueva_dt = parse_fecha("hoy", e_h.get() or "09:00")
                except ValueError:
                    nueva_dt = parse_fecha("hoy", "09:00")
            if rep and rep["tipo"] == "mes":
                rep["dia_mes"] = nueva_dt.day
            aviso = sorted(set(avisos), reverse=True)
            if nueva:
                self.agregar(txt, v_cat.get(), nueva_dt, aviso, v_mail.get(),
                             extra=dict(self.extra_tipo(), **({"repetir": rep} if rep else {})))
            else:
                if rep:
                    t["repetir"] = rep
                else:
                    t.pop("repetir", None)
                if de_dt(nueva_dt) != t.get("vence") or aviso != avisos_de(t):
                    reset_avisos(t)
                t.pop("aviso_min", None)
                t.update(texto=txt, cat=v_cat.get(), vence=de_dt(nueva_dt),
                         avisos=aviso, email=v_mail.get())
                self.cambio()
            d.destroy()

        self.boton(fb, "Guardar", guardar, bg="#245c34", hover="#2f7a45").pack(side="right")
        self.boton(fb, "Cancelar", d.destroy, bg=BG3).pack(side="right", padx=6)
        if not nueva:
            self.boton(fb, "Eliminar", lambda: (self.eliminar(t), d.destroy()),
                       bg="#550000", hover="#aa0000").pack(side="left")
        d.bind("<Return>", guardar)
        d.bind("<Escape>", lambda e: d.destroy())
        e_txt.focus_force()

    # ------------------------------------------------------
    # AJUSTES
    # ------------------------------------------------------
    def autorizar_google(self, parent=None, despues=None):
        """Abre la pantalla de permisos de Google (en el navegador) y avisa cómo quedó."""
        def mostrar(tipo, titulo, texto):
            p = parent if parent is not None and parent.winfo_exists() else self.win
            getattr(messagebox, tipo)(titulo, texto, parent=p)
            if despues:
                despues()

        def tarea():
            try:
                self.gcal.servicio = None
                self.gcal.serv_drive = None
                self.gcal.conectar(interactivo=True)
                if self.gcal.tiene_tasks:
                    texto = (f"Conectado OK con la cuenta:\n{self.gcal.cuenta}\n\n"
                             "Google Calendar ✔\nGoogle Tasks ✔\nGoogle Drive "
                             + ("✔" if self.gcal.tiene_drive else "✘ (tildá todas las "
                                                                   "casillas de permisos)"))
                    self.cola.put(lambda: mostrar("showinfo", "Google", texto))
                    if self.gcal.tiene_drive and self.cfg.get("drive"):
                        self.cola.put(lambda: self.sync_drive(forzar=True))
                else:
                    texto = ("Google Calendar quedó conectado, pero NO se dio el permiso\n"
                             "de Google Tasks.\n\nVolvé a apretar Conectar y, en la pantalla de "
                             "Google,\ntildá TODAS las casillas de permisos.")
                    self.cola.put(lambda: mostrar("showwarning", "Google", texto))
            except Exception as ex:
                err = str(ex)
                self.cola.put(lambda: mostrar("showerror", "Google", err))
        threading.Thread(target=tarea, daemon=True).start()

    def ajustes(self):
        top = self.dialogo(f"Ajustes  ·  versión {VERSION}")
        top.configure(padx=0, pady=0)
        # contenido con barra de desplazamiento; Guardar / Cancelar siempre a la vista
        fb = tk.Frame(top, bg=BG2, padx=14, pady=8)
        fb.pack(side="bottom", fill="x")
        barra = tk.Scrollbar(top, orient="vertical")
        lienzo = tk.Canvas(top, bg=BG, highlightthickness=0, yscrollcommand=barra.set)
        barra.configure(command=lienzo.yview)
        d = tk.Frame(lienzo, bg=BG, padx=14, pady=12)
        lienzo.create_window(0, 0, window=d, anchor="nw")
        cfg = self.cfg
        cats = [dict(c) for c in cfg["categorias"]]

        def titulo(txt, fila):
            tk.Label(d, text=txt, bg=BG, fg="white", font=(FUENTE, 10, "bold")).grid(
                row=fila, column=0, columnspan=3, sticky="w", pady=(10, 4))

        titulo("Categorías (máx. 4)", 0)
        e_cats, v_google = [], []
        for i, c in enumerate(cats):
            sw = tk.Label(d, text="   ", bg=c["color"], cursor="hand2", relief="flat")
            sw.grid(row=1 + i, column=0, sticky="w", pady=2)

            def cambiar_color(e, i=i, sw=sw):
                col = colorchooser.askcolor(cats[i]["color"], parent=d)[1]
                if col:
                    cats[i]["color"] = col
                    sw.configure(bg=col)
            sw.bind("<Button-1>", cambiar_color)
            en = self.ent(d, c["nombre"], 20)
            en.grid(row=1 + i, column=1, sticky="w", padx=6, ipady=2)
            e_cats.append(en)
            vg = tk.BooleanVar(value=c.get("google", True))
            tk.Checkbutton(d, text="Google", variable=vg, bg=BG, fg="#bbbbbb", selectcolor=BG3,
                           activebackground=BG, activeforeground="white",
                           font=(FUENTE, 8)).grid(row=1 + i, column=2, sticky="w")
            v_google.append(vg)

        titulo("General", 5)
        vars_ = {}

        def chk(txt, clave, fila, valor):
            v = tk.BooleanVar(value=valor)
            tk.Checkbutton(d, text=txt, variable=v, bg=BG, fg="#bbbbbb", selectcolor=BG3,
                           activebackground=BG, activeforeground="white",
                           font=(FUENTE, 9)).grid(row=fila, column=0, columnspan=3, sticky="w")
            vars_[clave] = v
        chk("Siempre visible (encima de todo)", "topmost", 6, cfg["topmost"])
        chk("Sonido en los avisos", "sonido", 7, cfg["sonido"])
        chk("Mostrar el widget cuando hay un aviso", "mostrar_al_avisar", 8, cfg["mostrar_al_avisar"])
        f_comp = tk.Frame(d, bg=BG)
        f_comp.grid(row=9, column=0, columnspan=3, sticky="w")
        for txt, clave in (("Ocultar tareas completadas", "ocultar_completadas"),
                           ("Cada día nuevo, sacar las completadas de días anteriores",
                            "limpiar_completadas"),
                           ("Las que se repiten, en su propia lista (HABITUALES)",
                            "lista_habituales")):
            v = tk.BooleanVar(value=cfg.get(clave, CONFIG_DEF[clave]))
            tk.Checkbutton(f_comp, text=txt, variable=v, bg=BG, fg="#bbbbbb", selectcolor=BG3,
                           activebackground=BG, activeforeground="white",
                           font=(FUENTE, 9)).pack(anchor="w")
            vars_[clave] = v
        f_dv = tk.Frame(f_comp, bg=BG)
        f_dv.pack(anchor="w", padx=(4, 0), pady=(2, 2))
        tk.Label(f_dv, text="Mostrar las tareas de los próximos", bg=BG, fg="#bbbbbb",
                 font=(FUENTE, 9)).pack(side="left")
        e_dv = self.ent(f_dv, str(cfg.get("dias_vista", 14)), 4)
        e_dv.pack(side="left", padx=4)
        tk.Label(f_dv, text="días (0 = todas)", bg=BG, fg="#bbbbbb",
                 font=(FUENTE, 9)).pack(side="left")
        chk("Iniciar con Windows (oculto)", "startup", 10, startup_activo())

        titulo("Mail (opcional)", 11)
        m = cfg["email"]
        chk("Enviar mail en los avisos de tareas marcadas", "mail_activo", 12, m["activo"])
        campos = {}
        for fila, (clave, txt) in enumerate([("smtp", "Servidor SMTP"), ("puerto", "Puerto"),
                                             ("usuario", "Usuario / mail"),
                                             ("clave", "Contraseña de app"),
                                             ("para", "Enviar a")], start=13):
            self.lbl(d, txt).grid(row=fila, column=0, sticky="w")
            en = self.ent(d, str(m.get(clave, "")), 28, show="•" if clave == "clave" else "")
            en.grid(row=fila, column=1, columnspan=2, sticky="w", padx=6, pady=1, ipady=2)
            campos[clave] = en

        def datos_mail():
            md = {k: e.get().strip() for k, e in campos.items()}
            md["puerto"] = int(md["puerto"] or 587)
            md["activo"] = vars_["mail_activo"].get()
            return md

        def probar_mail():
            md = datos_mail()

            def tarea():
                try:
                    enviar_mail(md, "Tareas Widget - prueba", "¡El mail funciona!")
                    def ok():
                        campos["puerto"].delete(0, "end")
                        campos["puerto"].insert(0, str(md["puerto"]))
                        messagebox.showinfo("Mail", f"Enviado OK (puerto {md['puerto']}).\n"
                                            "Apretá Guardar para conservarlo.", parent=d)
                    self.root.after(0, ok)
                except Exception as ex:
                    err = str(ex)
                    self.root.after(0, lambda: messagebox.showerror("Mail", err, parent=d))
            threading.Thread(target=tarea, daemon=True).start()
        self.boton(d, "Probar mail", probar_mail, bg=BG3).grid(row=18, column=1, sticky="w", padx=6, pady=4)

        titulo("Google Calendar (opcional)", 19)
        g = cfg["gcal"]
        disp = GoogleCal.disponible()
        chk("Sincronizar con Google Calendar", "gcal_activo", 20, g["activo"])
        chk("Importar eventos del calendario como tareas", "gcal_importar", 21, g["importar"])
        self.lbl(d, "Categoría de importados").grid(row=22, column=0, sticky="w")
        v_gcat = tk.StringVar(value=cats[g["cat_importadas"]]["nombre"])
        i_gcat = [g["cat_importadas"]]  # se guarda la posición, no el nombre (que puede cambiar)
        om = tk.OptionMenu(d, v_gcat, *[c["nombre"] for c in cats])
        def refrescar_gcat(*_):
            # si renombrás categorías en esta ventana, la lista muestra los nombres nuevos
            menu = om.nametowidget(om.menuname)
            menu.delete(0, "end")
            for i, en in enumerate(e_cats):
                nom = en.get().strip() or cats[i]["nombre"]
                menu.add_command(label=nom, command=lambda i=i, nom=nom: (
                    i_gcat.__setitem__(0, i), v_gcat.set(nom)))
            v_gcat.set(e_cats[i_gcat[0]].get().strip() or cats[i_gcat[0]]["nombre"])
        refrescar_gcat()
        for en in e_cats:
            en.bind("<KeyRelease>", refrescar_gcat, add="+")
        om.configure(bg=BG3, fg="white", relief="flat", highlightthickness=0, font=(FUENTE, 9))
        om.grid(row=22, column=1, sticky="w", padx=6)
        self.lbl(d, "ID del calendario").grid(row=23, column=0, sticky="w")
        e_cal = self.ent(d, g["calendario"], 28)
        e_cal.grid(row=23, column=1, columnspan=2, sticky="w", padx=6, ipady=2)
        estado = ("Librería instalada" if disp else
                  "Falta: pip install google-api-python-client google-auth-oauthlib")
        if disp:
            estado += " · " + ("credentials.json OK" if os.path.exists(GCAL_CRED)
                              else "falta credentials.json")
            estado += " · " + ("autorizado" if os.path.exists(GCAL_TOKEN) else "sin autorizar")
        pistas = []
        for ci, c in enumerate(cats):
            cols = [nom for k, (nom, _) in GCOLORES.items() if cat_por_color(k, cats) == ci]
            if cols:
                pistas.append(f"{' / '.join(cols)} → {c['nombre']}")
        estado += ("\nColor del evento en Google → categoría:\n  " + "\n  ".join(pistas) +
                   "\n  (sin color o Grafito → categoría de importados)")
        tk.Label(d, text=estado, bg=BG, fg=GRIS, font=(FUENTE, 8), wraplength=330,
                 justify="left").grid(row=24, column=0, columnspan=3, sticky="w")

        def conectar():
            self.autorizar_google(d)
        if disp:
            self.boton(d, "Conectar / autorizar", conectar, bg=BG3).grid(
                row=25, column=1, sticky="w", padx=6, pady=4)

        titulo("Avisos por defecto para tareas nuevas", 27)
        av_def = self.avisos_defecto()
        self.editor_avisos(d, av_def).grid(row=28, column=0, columnspan=3, sticky="w")

        titulo("Ícono  (se aplica al volver a abrir el widget)", 29)
        opciones_icono = {"bandeja": "Junto al reloj (bandeja)", "barra": "Barra de tareas",
                          "ninguno": "Ninguno (solo Ctrl+Alt+T)"}
        v_icono = tk.StringVar(value=opciones_icono.get(cfg.get("icono", "bandeja")))
        om_i = tk.OptionMenu(d, v_icono, *opciones_icono.values())
        om_i.configure(bg=BG3, fg="white", relief="flat", highlightthickness=0, font=(FUENTE, 9))
        om_i.grid(row=30, column=0, columnspan=2, sticky="w")
        chk("Ctrl+Alt+T muestra / oculta el widget", "atajo", 31, cfg.get("atajo", True))
        chk("Subir la lista del día a Google Calendar (un evento por día)", "diario_gcal", 34,
            cfg.get("diario_gcal", True))
        chk("Lista del día en Google Tasks (tildar y cargar desde el celular)", "diario_tasks", 35,
            cfg.get("diario_tasks", True))
        chk("Sincronizar con Google Drive (para la app del celular)", "drive", 37,
            cfg.get("drive", False))
        if disp:
            self.boton(d, "Conectar / autorizar", conectar, bg=BG3).grid(
                row=39, column=0, columnspan=3, sticky="w", pady=(2, 4))
        tk.Label(d, text=getattr(self, "drive_estado", "") or
                 "Guarda todo en una carpeta privada de la app en tu Drive. "
                 "La primera vez tocá «Conectar / autorizar» (acá abajo) y tildá todas las casillas.",
                 bg=BG, fg=GRIS, font=(FUENTE, 8), wraplength=330,
                 justify="left").grid(row=38, column=0, columnspan=3, sticky="w")
        self.lbl(d, "Lista de Google Tasks").grid(row=36, column=0, sticky="w")
        opciones_lista = {"principal": "La lista principal de la cuenta",
                          "propia": f"Una aparte: \"{NOMBRE_LISTA_TASKS}\""}
        v_lista = tk.StringVar(value=opciones_lista[cfg.get("gtasks_destino", "principal")])
        om_l = tk.OptionMenu(d, v_lista, *opciones_lista.values())
        om_l.configure(bg=BG3, fg="white", relief="flat", highlightthickness=0, font=(FUENTE, 9))
        om_l.grid(row=36, column=1, columnspan=2, sticky="w", padx=6)
        if not pystray:
            tk.Label(d, text="Para el ícono junto al reloj falta:  py -m pip install pystray pillow",
                     bg=BG, fg=NARANJA, font=(FUENTE, 8)).grid(row=32, column=0, columnspan=3, sticky="w")

        def guardar():
            cfg["icono"] = next(k for k, v in opciones_icono.items() if v == v_icono.get())
            cfg["atajo"] = vars_["atajo"].get()
            cfg["diario_gcal"] = vars_["diario_gcal"].get()
            cfg["diario_tasks"] = vars_["diario_tasks"].get()
            activar_drive = vars_["drive"].get() and not cfg.get("drive")
            cfg["drive"] = vars_["drive"].get()
            cfg["gtasks_destino"] = next(k for k, v in opciones_lista.items() if v == v_lista.get())
            cfg["avisos_def"] = sorted(set(av_def), reverse=True)
            for i, en in enumerate(e_cats):
                cats[i]["nombre"] = en.get().strip() or cats[i]["nombre"]
                cats[i]["google"] = v_google[i].get()
            cfg["categorias"] = cats
            for k in ("topmost", "sonido", "mostrar_al_avisar", "ocultar_completadas",
                      "limpiar_completadas", "lista_habituales"):
                cfg[k] = vars_[k].get()
            try:
                cfg["dias_vista"] = max(0, int(e_dv.get().strip() or 0))
            except ValueError:
                pass
            cfg["email"] = datos_mail()
            g["activo"] = vars_["gcal_activo"].get()
            g["importar"] = vars_["gcal_importar"].get()
            g["calendario"] = e_cal.get().strip() or "primary"
            vieja = g["cat_importadas"]
            g["cat_importadas"] = i_gcat[0]
            mover = [t for t in self.tareas if t.get("origen") == "gcal" and t.get("cat") == vieja
                     and cat_por_color(t.get("gcal_color"), cats) is None]
            if g["cat_importadas"] != vieja and mover and messagebox.askyesno(
                    "Categoría de importados",
                    f"¿Pasar también las {len(mover)} tareas ya importadas de Google que están en "
                    f"{cats[vieja]['nombre'].upper()} a {cats[g['cat_importadas']]['nombre'].upper()}?",
                    parent=d):
                for t in mover:
                    t["cat"] = g["cat_importadas"]
                self.guardar_tareas()
            try:
                if vars_["startup"].get() != startup_activo():
                    set_startup(vars_["startup"].get())
            except OSError as ex:
                messagebox.showerror("Inicio con Windows", str(ex), parent=d)
            self.guardar_config()
            self.win.attributes("-topmost", cfg["topmost"])
            self.root.iconphoto(True, self.crear_icono())
            self.elegir_cat_rapida(self.cat_rapida)
            self.render()
            if g["activo"]:
                self.sync_gcal()
            if activar_drive:
                tok = leer_json(GCAL_TOKEN, {}) or {}
                if SCOPE_DRIVE not in (tok.get("scopes") or []):
                    if messagebox.askyesno(
                            "Google Drive", "Para sincronizar con Drive falta darle el permiso.\n\n"
                            "¿Abrir ahora la pantalla de Google?\n"
                            "(se abre en el navegador: tildá TODAS las casillas y aceptá)",
                            parent=d):
                        self.autorizar_google()
                else:
                    self.root.after(500, lambda: self.sync_drive(forzar=True))
            top.destroy()

        self.boton(fb, "Guardar", guardar, bg="#245c34", hover="#2f7a45").pack(side="right")
        self.boton(fb, "Cancelar", top.destroy, bg=BG3).pack(side="right", padx=6)
        top.bind("<Escape>", lambda e: top.destroy())

        # tamaño: lo que entre en la pantalla; si no entra, barra lateral
        d.update_idletasks()
        alto = d.winfo_reqheight()
        alto_max = max(300, self.root.winfo_screenheight() - 160)
        # se puede achicar de alto arrastrando el borde; se recuerda el alto elegido
        inicial = min(alto, alto_max, int(self.cfg.get("ajustes_alto") or alto_max))
        lienzo.configure(width=d.winfo_reqwidth(), height=inicial,
                         scrollregion=(0, 0, d.winfo_reqwidth(), alto))
        lienzo.pack(side="left", fill="both", expand=True)
        top.resizable(False, True)
        top.update_idletasks()
        top.minsize(top.winfo_reqwidth() + 20, 200)
        y = min(self.cfg["y"] + 40, max(0, self.root.winfo_screenheight() - inicial - 140))
        top.geometry(f"+{max(0, self.cfg['x'] - 60)}+{y}")

        ultimo_alto = [None]

        def ajustar_barra(e=None):
            visible = lienzo.winfo_height()
            if visible > 1:
                ultimo_alto[0] = visible
            if visible > 1 and visible < alto:
                if not barra.winfo_ismapped():
                    barra.pack(side="right", fill="y", before=lienzo)
            elif barra.winfo_ismapped():
                barra.pack_forget()
                lienzo.yview_moveto(0)
        lienzo.bind("<Configure>", ajustar_barra)
        ajustar_barra()

        def rueda(e):
            try:
                if e.widget.winfo_toplevel() is not top or lienzo.winfo_height() >= alto:
                    return
            except (AttributeError, KeyError, tk.TclError):
                return
            paso = -1 if (getattr(e, "num", 0) == 4 or e.delta > 0) else 1
            lienzo.yview_scroll(paso * 3, "units")
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            top.bind_all(ev, rueda, add="+")

        def al_cerrar(e):
            if e.widget is top:
                h = ultimo_alto[0]
                if h and h != self.cfg.get("ajustes_alto"):
                    self.cfg["ajustes_alto"] = h
                    self.guardar_config()
                for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                    top.unbind_all(ev)
        top.bind("<Destroy>", al_cerrar)

    # ------------------------------------------------------
    # AVISOS
    # ------------------------------------------------------
    # ------------------------------------------------------
    # LISTA DIARIA ("HOY")
    # ------------------------------------------------------
    def items_dia(self, clave):
        return self.diario.setdefault(clave, {"items": []}).setdefault("items", [])

    def extra_tipo(self):
        """Lo nuevo arranca con el tipo de labor de lo último que le pusiste tipo."""
        t = (self.cfg.get("plan") or {}).get("ultimo_tipo")
        tipos = [x.get("nombre") for x in (self.cfg.get("plan") or {}).get("tipos") or []]
        return {"tipo": t} if t and t in tipos else {}

    def nuevo_item(self, texto, **extra):
        it = {"id": self.nuevo_id(), "texto": texto, "hecha": False}
        it.update(extra)
        return it

    def asegurar_dia(self):
        """Crea la lista de hoy y le pasa lo no hecho del último día anterior."""
        hoy = date.today().isoformat()
        dia = self.diario.setdefault(hoy, {"items": []})
        if dia.get("iniciado"):
            return False
        dia["iniciado"] = True
        previos = sorted(k for k in self.diario if k < hoy and self.diario[k].get("iniciado"))
        if previos:
            ant = self.diario[previos[-1]]
            arrastre = []
            for it in ant.get("items", []):
                if not it.get("hecha") and not it.get("paso"):
                    it["paso"] = True  # en el día viejo queda como "→ pasó"
                    nuevo = self.nuevo_item(it["texto"], desde=it.get("desde") or previos[-1],
                                            de_id=it.get("id"))
                    if it.get("gtask_id"):  # misma tarea de Google, se le cambia la fecha
                        nuevo["gtask_id"] = it.pop("gtask_id")
                        nuevo["gt_rfirma"] = it.pop("gt_rfirma", None)
                        it.pop("gt_firma", None)
                    arrastre.append(nuevo)
            dia["items"] = arrastre + dia.get("items", [])
        # historial: guardar los últimos 150 días
        for k in sorted(self.diario)[:-150]:
            del self.diario[k]
        return True

    def cambio_dia(self, foco=False):
        self._foco_diario = foco
        self.reorg_si_adelantada()
        self.guardar_tareas()
        self.render()
        if self.cfg["gcal"]["activo"] and (self.cfg.get("diario_gcal", True)
                                           or self.cfg.get("diario_tasks", True)):
            self.programar_sync()

    def programar_sync(self, ms=2500):
        if getattr(self, "_sync_after", None):
            self.root.after_cancel(self._sync_after)
        self._sync_after = self.root.after(ms, self.sync_gcal)

    def mover_dia(self, paso):
        hoy = date.today()
        claves = sorted(k for k in self.diario if self.diario[k].get("items") and k <= hoy.isoformat())
        actual = self.dia_ver.isoformat()
        if paso < 0:
            ant = [k for k in claves if k < actual]
            if ant:
                self.dia_ver = date.fromisoformat(ant[-1])
        else:
            sig = [k for k in claves if k > actual]
            self.dia_ver = date.fromisoformat(sig[0]) if sig else hoy
        self.render()

    def etiqueta_dia(self, d):
        hoy = date.today()
        if d == hoy:
            return "HOY"
        if d == hoy - timedelta(days=1):
            return f"AYER  {d:%d/%m}"
        return f"{DIAS[d.weekday()].upper()}  {d:%d/%m}"

    def render_diario(self, ancho_txt):
        col = self.cfg.get("diario_color", COLOR_DIA)
        es_hoy = self.dia_ver == date.today()
        clave = self.dia_ver.isoformat()
        items = self.diario.get(clave, {}).get("items", [])
        cuenta = [i for i in items if not i.get("paso")]
        hechas = sum(1 for i in cuenta if i.get("hecha"))

        cab = tk.Frame(self.cuerpo, bg=BG)
        cab.pack(fill="x")
        hay_ant = any(k < clave and self.diario[k].get("items") for k in self.diario)
        izq = tk.Label(cab, text="◀", bg=BG, fg=col if hay_ant else "#333333", font=(FUENTE, 8),
                       cursor="hand2" if hay_ant else "")
        izq.pack(side="left")
        izq.bind("<Button-1>", lambda e: self.mover_dia(-1))
        tit = tk.Label(cab, text=("▸" if self.cfg.get("diario_colapsado") else "▾") +
                       f" {self.etiqueta_dia(self.dia_ver)}  ·  {hechas}/{len(cuenta)} ",
                       bg=BG, fg=col, font=(FUENTE, 8, "bold"), cursor="hand2")
        tit.pack(side="left")
        tit.bind("<Button-1>", lambda e: self.set_cfg("diario_colapsado",
                                                      not self.cfg.get("diario_colapsado")))
        der = tk.Label(cab, text="▶", bg=BG, fg=GRIS if es_hoy else col, font=(FUENTE, 8),
                       cursor="" if es_hoy else "hand2")
        der.pack(side="left")
        der.bind("<Button-1>", lambda e: self.mover_dia(1))
        if self.cfg.get("diario_colapsado"):
            tk.Label(cab, text="(clic para abrir)", bg=BG, fg="#555555",
                     font=(FUENTE, 7)).pack(side="left", padx=4)
            return
        if not es_hoy:
            volver = tk.Label(cab, text="volver a hoy", bg=BG, fg=col, font=(FUENTE, 8, "underline"),
                              cursor="hand2")
            volver.pack(side="right")
            volver.bind("<Button-1>", lambda e: (setattr(self, "dia_ver", date.today()), self.render()))

        if es_hoy:
            items = self.items_en_orden_plan(items)
        self._filas_dia = []
        for it in items:
            self.fila_diaria(it, col, ancho_txt + 40, es_hoy)

        if es_hoy:
            fila = tk.Frame(self.cuerpo, bg=BG)
            fila.pack(fill="x", pady=(2, 0))
            tk.Frame(fila, bg=col, width=3).pack(side="left", fill="y")
            e = tk.Entry(fila, bg=BG, fg="white", insertbackground="white", relief="flat",
                         font=(FUENTE, 9), highlightthickness=0)
            e.pack(side="left", fill="x", expand=True, padx=(8, 0), ipady=1)
            e._rid = "agregar_dia"   # para no perder lo escrito si se redibuja
            self.placeholder_en(e, "+ agregar al día…  (Enter, y seguí escribiendo)")

            def agregar(ev=None):
                txt = e.get().strip()
                if getattr(e, "_ph", False) or not txt:
                    return
                self.items_dia(date.today().isoformat()).append(
                    self.nuevo_item(txt, **self.extra_tipo()))
                e.delete(0, "end")   # vacío antes de redibujar (si no, se conserva lo escrito)
                self.cambio_dia(foco=True)
            e.bind("<Return>", agregar)
            e.bind("<Button-1>", lambda ev: (self.win.focus_force(), e.focus_set()))
            if getattr(self, "_foco_diario", False):
                self._foco_diario = False
                self.root.after(30, lambda: (self.win.focus_force(), e.focus_set()))

    def orden_plan_hoy(self):
        """Claves de lo que se puede mover en el plan de hoy, en el orden del Gantt."""
        try:
            filas, _ = plan_hoy(self)
        except Exception:
            log_error("Orden del plan:\n" + traceback.format_exc())
            return []
        claves = []
        for f in filas:
            k = f["it"]["key"]   # una tarea partida cuenta una vez (por su primera parte)
            if not f.get("pausa") and (f.get("fija") or not f.get("bloque")) \
                    and k not in claves:
                claves.append(k)
        return claves

    def items_en_orden_plan(self, items):
        """La lista de HOY con lo que está en el plan en el mismo orden que el Gantt (lo que no
        está en el plan queda en su lugar)."""
        hoy = date.today().isoformat()
        if not any(i.get("plan") == hoy and not i.get("paso") for i in items):
            return items
        orden = self.orden_plan_hoy()
        pos = {k: n for n, k in enumerate(orden)}
        en_plan = [i for i in items if f"d{i.get('id')}" in pos]
        if len(en_plan) < 2:
            return items
        en_plan.sort(key=lambda i: pos[f"d{i.get('id')}"])
        it_plan = iter(en_plan)
        return [next(it_plan) if f"d{i.get('id')}" in pos else i for i in items]

    def soltar_item_dia(self, it, y_root):
        """Arrastraste un ítem de HOY: cambia su lugar en la lista y en el plan (Gantt)."""
        filas = [(f, i) for f, i in getattr(self, "_filas_dia", []) if f.winfo_exists()]
        vis = [i for _, i in filas]
        if it not in vis:
            return
        destino = sum(1 for f, i in filas
                      if f.winfo_rooty() + f.winfo_height() / 2 < y_root and i is not it)
        nuevo = [i for i in vis if i is not it]
        nuevo.insert(destino, it)
        if nuevo == vis:
            return
        # en la lista guardada: mismo orden relativo (los "pasó al día siguiente" quedan)
        lista = self.items_dia(date.today().isoformat())
        slots = [n for n, i in enumerate(lista) if i in vis]
        for n, i in zip(slots, nuevo):
            lista[n] = i
        # en el plan: las del día ocupan los mismos lugares, en el orden nuevo
        dia = self.diario.setdefault(date.today().isoformat(), {"items": []})
        orden = self.orden_plan_hoy()
        claves_d = [f"d{i.get('id')}" for i in nuevo if f"d{i.get('id')}" in orden]
        if len(claves_d) >= 2:
            it_d = iter(claves_d)
            dia["orden"] = [next(it_d) if k.startswith("d") and k in claves_d else k
                            for k in orden]
            k_mov = f"d{it.get('id')}"
            if k_mov in (dia.get("fijas") or {}):   # al moverla deja de tener hora fija
                dia["fijas"] = {k: v for k, v in dia["fijas"].items() if k != k_mov}
        self.cambio_dia()

    def placeholder_en(self, e, texto):
        def poner(ev=None):
            if not e.get():
                e._ph = True
                e.configure(fg="#666666")
                e.insert(0, texto)

        def sacar(ev=None):
            if getattr(e, "_ph", False):
                e.delete(0, "end")
                e.configure(fg="white")
                e._ph = False
        e.bind("<FocusIn>", sacar, add="+")
        e.bind("<FocusOut>", poner, add="+")
        if getattr(self, "_foco_diario", False):
            e._ph = False
        else:
            poner()

    def fila_diaria(self, it, col, ancho_txt, editable):
        fila = tk.Frame(self.cuerpo, bg=BG)
        fila.pack(fill="x")
        apagada = it.get("hecha") or it.get("paso")
        tk.Frame(fila, bg="#333333" if apagada else col, width=3).pack(side="left", fill="y")
        if it.get("paso"):
            tk.Label(fila, text="→", bg=BG, fg="#555555", font=(FUENTE, 9), padx=5).pack(side="left")
            tk.Label(fila, text=it["texto"] + "   (pasó al día siguiente)", bg=BG, fg="#555555",
                     font=(FUENTE, 9), anchor="w", justify="left",
                     wraplength=ancho_txt).pack(side="left", fill="x", expand=True)
            return
        chk = tk.Label(fila, text="☑" if it.get("hecha") else "☐", bg=BG,
                       fg=GRIS if it.get("hecha") else col, font=(FUENTE, 10), cursor="hand2", padx=4)
        chk.pack(side="left", anchor="n")
        if editable:
            self.boton_plan(fila, it)
        self.boton_notas(fila, it)
        if it.get("desde"):
            tk.Label(fila, text=f"↻ {it['desde'][8:10]}/{it['desde'][5:7]}", bg=BG, fg="#666666",
                     font=(FUENTE, 7)).pack(side="right", anchor="n", pady=3)
        txt = tk.Label(fila, text=it["texto"], bg=BG, fg=GRIS if it.get("hecha") else "#dddddd",
                       font=(FUENTE, 9, "overstrike") if it.get("hecha") else (FUENTE, 9),
                       anchor="w", justify="left", wraplength=ancho_txt)
        txt.pack(side="left", fill="x", expand=True)

        def alternar(e=None):
            marcar_hecha(it, not it.get("hecha"))
            self.cambio_dia()
        chk.bind("<Button-1>", alternar)
        txt.bind("<Double-Button-1>", lambda e: self.editar_item(fila, txt, it))
        if editable:   # arrastrar para cambiar el orden (también en el plan)
            self._filas_dia.append((fila, it))
            arr = {}

            def apretar(e):
                arr.clear()
                arr.update(y=e.y_root, mov=False)

            def mover(e):
                if not arr or (not arr["mov"] and abs(e.y_root - arr["y"]) < 6):
                    return
                arr["mov"] = True
                txt.configure(cursor="sb_v_double_arrow")
                guia = getattr(self, "_guia_dia", None)
                if guia is None or not guia.winfo_exists():
                    guia = self._guia_dia = tk.Frame(self.cuerpo, height=2, bg=col)
                filas = [(f, i) for f, i in self._filas_dia if f.winfo_exists() and i is not it]
                antes = [f for f, i in filas if f.winfo_rooty() + f.winfo_height() / 2 < e.y_root]
                if antes:
                    y = antes[-1].winfo_y() + antes[-1].winfo_height()
                elif filas:
                    y = filas[0][0].winfo_y()
                else:
                    y = fila.winfo_y()
                guia.place(x=0, y=y - 1, relwidth=1)
                guia.lift()

            def soltar(e):
                g = getattr(self, "_guia_dia", None)
                if g is not None and g.winfo_exists():
                    g.place_forget()
                txt.configure(cursor="")
                if arr.get("mov"):
                    arr.clear()
                    self.soltar_item_dia(it, e.y_root)
                arr.clear()
            for w in (txt, fila):
                w.bind("<ButtonPress-1>", apretar, add="+")
                w.bind("<B1-Motion>", mover, add="+")
                w.bind("<ButtonRelease-1>", soltar, add="+")
        for w in (fila, txt, chk):
            w.bind("<Button-3>", lambda e: self.menu_item(e, it, editable))

    def editar_item(self, fila, lbl, it):
        e = tk.Entry(fila, bg=BG3, fg="white", insertbackground="white", relief="flat",
                     font=(FUENTE, 9))
        e.insert(0, it["texto"])
        e._editando_item = True
        lbl.pack_forget()
        e.pack(side="left", fill="x", expand=True)
        self.win.focus_force()
        e.focus_set()
        e.select_range(0, "end")

        def guardar(ev=None):
            if getattr(e, "_hecho", False):
                return
            e._hecho = True
            t = e.get().strip()
            if t:
                it["texto"] = t
            self.cambio_dia()
        e.bind("<Return>", guardar)
        e.bind("<Escape>", lambda ev: self.render())
        e.bind("<FocusOut>", guardar)

    def buscar_lista(self, it):
        for k, d in self.diario.items():
            if it in d.get("items", []):
                return k, d["items"]
        return None, None

    def menu_item(self, e, it, editable):
        m = self.menu()
        m.add_command(label="Marcar pendiente" if it.get("hecha") else "Marcar hecha ✔",
                      command=lambda: (it.update(hecha=not it.get("hecha")), self.cambio_dia()))
        clave, lista = self.buscar_lista(it)
        if clave == date.today().isoformat() and not it.get("hecha"):
            m.add_command(label="Pasar a mañana", command=lambda: self.pasar_a_manana(it))
        sub = self.menu()
        for i, c in enumerate(self.cfg["categorias"]):
            sub.add_command(label=f"● {c['nombre']}", foreground=c["color"],
                            command=lambda i=i: self.convertir_item(it, i))
        m.add_cascade(label="Convertir en tarea importante", menu=sub)
        if clave == date.today().isoformat():
            self.opcion_plan(m, it)
        m.add_separator()
        m.add_command(label="Eliminar", foreground=ROJO,
                      command=lambda: self.eliminar_item(it))
        m.tk_popup(e.x_root, e.y_root)

    def soltar_gtask(self, it):
        if it.get("gtask_id"):
            self.gtasks_borrar.append(it["gtask_id"])
        for k in ("gtask_id", "gt_firma", "gt_rfirma"):
            it.pop(k, None)

    def eliminar_item(self, it):
        _, lista = self.buscar_lista(it)
        if lista:
            lista.remove(it)
            self.soltar_gtask(it)
            self.cambio_dia()

    def pasar_a_manana(self, it):
        self.soltar_gtask(it)
        _, lista = self.buscar_lista(it)
        manana = (date.today() + timedelta(days=1)).isoformat()
        lista.remove(it)
        it.setdefault("desde", date.today().isoformat())
        self.items_dia(manana).append(it)
        self.cambio_dia()

    def convertir_item(self, it, cat):
        self.soltar_gtask(it)
        _, lista = self.buscar_lista(it)
        if lista:
            lista.remove(it)
        self.agregar(it["texto"], cat, None, [])
        self.cambio_dia()

    def revisar(self):
        ahora = datetime.now()
        hubo = False
        if self.asegurar_dia():  # empezó un día nuevo
            self.dia_ver = date.today()
            self.cambio_dia()
        self.limpiar_completadas_viejas()
        for t in list(self.tareas):
            dt = a_dt(t.get("vence"))
            if t["hecha"] or not dt:
                continue
            if "avisos" not in t:  # migrar formato viejo
                t["avisos"] = avisos_de(t)
                t["avisados"] = list(t["avisos"]) if t.get("avisado_previo") else []
            hechos = t.setdefault("avisados", [])
            if ahora >= dt:
                if not t.get("avisado_vencida"):
                    t["avisado_vencida"] = True
                    t["avisados"] = hechos = ([m for m in hechos if m < 0]
                                              + [m for m in avisos_de(t) if m > 0])
                    self.notificar(t, "¡VENCIDA!")
                    hubo = True
                # avisos de "X después" (sigue sin tildar)
                despues = [m for m in avisos_de(t)
                           if m < 0 and m not in hechos and ahora >= dt - timedelta(minutes=m)]
                if despues:
                    hechos.extend(despues)
                    self.notificar(t, f"Venció hace {humanizar((dt - ahora).total_seconds())} "
                                      "y sigue pendiente")
                    hubo = True
                continue
            # anticipos que ya pasaron y no se avisaron (si se juntan varios, un solo aviso)
            pendientes = [m for m in avisos_de(t)
                          if m not in hechos and ahora >= dt - timedelta(minutes=m)]
            if pendientes:
                hechos.extend(pendientes)
                self.notificar(t, f"Vence en {humanizar((dt - ahora).total_seconds())}")
                hubo = True
        if hubo:
            self.guardar_tareas()
        if hubo or self.ticks % 4 == 0:
            self.render()
        try:
            self.revisar_cuentas()
        except Exception:
            log_error("Alarmas del plan:\n" + traceback.format_exc())
        self.ticks += 1
        if self.cfg["gcal"]["activo"]:
            if self.ticks % max(1, int(self.cfg["gcal"]["minutos"]) * 4) == 0:
                self.sync_gcal()
        if self.ticks % 1440 == 20:   # a los 5 min de abrir y después cada 6 h, en silencio
            self.buscar_actualizacion()
        self.root.after(15000, self.revisar)

    def sonar(self):
        if not self.cfg["sonido"] or not winsound:
            return
        try:
            winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except RuntimeError:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)

    def notificar(self, t, titulo):
        self.sonar()
        self.toast(t, titulo)
        if self.cfg["mostrar_al_avisar"] and not self.visible:
            self.mostrar()
        self.parpadear(self.cfg["categorias"][t.get("cat", 0)]["color"], 8)
        m = self.cfg["email"]
        if m["activo"] and t.get("email") and m.get("usuario"):
            cat = self.cfg["categorias"][t.get("cat", 0)]["nombre"]
            asunto = f"[Tareas] {titulo}: {t['texto']}"
            cuerpo = (f"Tarea: {t['texto']}\nCategoría: {cat}\n"
                      f"Vence: {a_dt(t['vence']):%d/%m/%Y %H:%M}\n")

            def tarea():
                try:
                    enviar_mail(m, asunto, cuerpo)
                except Exception as ex:
                    log_error(f"Mail: {ex}")
            threading.Thread(target=tarea, daemon=True).start()

    def mostrar_alertas(self):
        alertas = [t for t in self.tareas if not t["hecha"] and self.estado_vence(t)[2]]
        if not alertas:
            self.parpadear("#444444", 2)
            return
        for t in alertas:
            dt = a_dt(t["vence"])
            if datetime.now() >= dt:
                self.toast(t, "Vencida")
            else:
                self.toast(t, f"Vence en {humanizar((dt - datetime.now()).total_seconds())}")

    def parpadear(self, color, veces):
        if veces <= 0:
            for w in (self.cab, self.titulo, self.campana, self.resumen):
                w.configure(bg=BG2)
            return
        nuevo = color if self.cab.cget("bg") == BG2 else BG2
        for w in (self.cab, self.titulo, self.campana, self.resumen):
            w.configure(bg=nuevo)
        self.root.after(250, lambda: self.parpadear(color, veces - 1))

    def toast(self, t, titulo):
        for tw in self.toasts:
            if getattr(tw, "tid", None) == t["id"]:
                tw.destroy()
        self.toasts = [tw for tw in self.toasts if tw.winfo_exists()]
        color = self.cfg["categorias"][t.get("cat", 0)]["color"]
        vencida = "VENCIDA" in titulo.upper()

        tw = tk.Toplevel(self.root, bg=color)
        tw.tid = t["id"]
        tw.overrideredirect(True)
        tw.attributes("-topmost", True)
        caja = tk.Frame(tw, bg=BG2, padx=12, pady=10)
        caja.pack(fill="both", expand=True, padx=(5, 1), pady=1)
        tk.Label(caja, text=f"{self.BELL}  {titulo}", bg=BG2,
                 fg=ROJO if vencida else color, font=(FUENTE, 10, "bold"),
                 anchor="w").pack(fill="x")
        tk.Label(caja, text=t["texto"], bg=BG2, fg="white", font=(FUENTE, 11),
                 wraplength=300, justify="left", anchor="w").pack(fill="x", pady=(4, 2))
        dt = a_dt(t["vence"])
        cat = self.cfg["categorias"][t.get("cat", 0)]["nombre"]
        tk.Label(caja, text=f"{cat}  ·  {dt:%d/%m %H:%M}", bg=BG2, fg=GRIS,
                 font=(FUENTE, 8), anchor="w").pack(fill="x")
        fb = tk.Frame(caja, bg=BG2)
        fb.pack(fill="x", pady=(8, 0))

        def cerrar():
            if tw.winfo_exists():
                tw.destroy()
            self.apilar_toasts()

        def accion(f):
            tr = self.tarea_por_id(t["id"])
            if tr:
                f(tr)
            cerrar()
        self.boton(fb, "✔ Hecha", lambda: accion(lambda x: (self.completar(x), self.cambio())),
                   bg="#245c34", hover="#2f7a45", tam=9).pack(side="left")
        self.boton(fb, "+10 min", lambda: accion(lambda x: self.posponer(x, timedelta(minutes=10))),
                   bg=BG3, tam=9).pack(side="left", padx=4)
        self.boton(fb, "+1 h", lambda: accion(lambda x: self.posponer(x, timedelta(hours=1))),
                   bg=BG3, tam=9).pack(side="left")
        self.boton(fb, "Mañana", lambda: accion(lambda x: self.posponer(x, "manana")),
                   bg=BG3, tam=9).pack(side="left", padx=4)
        self.boton(fb, "×", cerrar, bg=BG3, hover="#aa0000", tam=9).pack(side="right")

        self.toasts.append(tw)
        self.apilar_toasts()
        if not vencida:
            tw.after(60000, cerrar)

    def apilar_toasts(self):
        self.toasts = [tw for tw in self.toasts if tw.winfo_exists()]
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        y = sh - 60
        for tw in reversed(self.toasts):
            tw.update_idletasks()
            w, h = max(340, tw.winfo_reqwidth()), tw.winfo_reqheight()
            if not getattr(tw, "arrastrable", False):
                self.hacer_arrastrable(tw)
                pos = self.cfg.get("alarma_pos")
                if str(getattr(tw, "tid", "")).startswith("cuenta") and pos:
                    # el cartel de alarma vuelve a donde lo dejaste la última vez
                    tw.movido = True
                    px = min(max(0, int(pos[0])), sw - 80)
                    py = min(max(0, int(pos[1])), sh - 60)
                    tw.geometry(f"{w}x{h}+{px}+{py}")
            if getattr(tw, "movido", False):
                continue   # lo moviste con el mouse: queda donde lo pusiste
            y -= h + 10
            tw.geometry(f"{w}x{h}+{sw - w - 16}+{y}")

    def hacer_arrastrable(self, tw):
        """Los carteles se pueden mover arrastrándolos (de cualquier parte que no sea un botón)."""
        tw.arrastrable = True
        ini = {}

        def apretar(e):
            ini.update(x=e.x_root, y=e.y_root, wx=tw.winfo_x(), wy=tw.winfo_y())

        def mover(e):
            if not ini:
                return
            tw.movido = True
            ini["px"] = ini["wx"] + e.x_root - ini["x"]
            ini["py"] = ini["wy"] + e.y_root - ini["y"]
            tw.geometry(f"+{ini['px']}+{ini['py']}")

        def soltar(e):
            if ini.get("px") is not None:
                if str(getattr(tw, "tid", "")).startswith("cuenta"):
                    self.cfg["alarma_pos"] = [ini["px"], ini["py"]]
                    self.guardar_config()
                self.apilar_toasts()   # los demás se reacomodan sin él
            ini.clear()

        def todos(w):
            yield w
            for h in w.winfo_children():
                yield from todos(h)
        for w in todos(tw):
            if w.bind("<Button-1>"):   # es un botón: no se toca
                continue
            w.bind("<Button-1>", apretar, add="+")
            w.bind("<B1-Motion>", mover, add="+")
            w.bind("<ButtonRelease-1>", soltar, add="+")
            try:
                w.configure(cursor="fleur")
            except tk.TclError:
                pass

    # ------------------------------------------------------
    # ALARMAS DEL PLAN (antes de un traslado o de un hito)
    # ------------------------------------------------------
    def revisar_cuentas(self):
        """Busca en el plan de hoy los traslados / hitos con alarma, avisa cuando llega el
        momento y deja la cuenta regresiva del más próximo arriba en el widget."""
        hoy = date.today()
        pausas = self.diario.get(hoy.isoformat(), {}).get("pausas", [])
        hitos = self.diario.get(hoy.isoformat(), {}).get("hitos", [])
        if not any(o.get("aviso") for o in list(pausas) + list(hitos)):
            self.cuentas = []
            self.pintar_cuenta()
            return
        filas, _ = plan_hoy(self)
        ahora = datetime.now()
        cero = datetime.combine(hoy, time())
        inis = {}
        for f in filas:
            k = f["it"]["key"]
            if f["it"].get("clase") in ("p", "h"):
                inis[k] = min(inis.get(k, f["ini"]), f["ini"])
        cuentas, disparar = [], []
        for k, ini in inis.items():
            o = next(f["it"]["obj"] for f in filas if f["it"]["key"] == k)
            try:
                av = int(o.get("aviso") or 0)
            except (TypeError, ValueError):
                av = 0
            if not av or o.get("hecha"):
                continue
            cuando = cero + timedelta(minutes=round(ini))
            if cuando + timedelta(minutes=1) <= ahora:
                continue   # ya pasó
            c = {"key": k, "texto": o.get("texto") or ("Hito" if k[0] == "h" else "Traslado"),
                 "icono": "◆" if k[0] == "h" else "🚗" if o.get("clase") == "traslado" else "⏰",
                 "cuando": cuando, "aviso": av}
            cuentas.append(c)
            id_av = (hoy.isoformat(), k)
            disparo = cuando - timedelta(minutes=av)
            if ahora >= disparo:
                pos = self.cuentas_posponer.get(id_av)
                if id_av not in self.cuentas_avisadas:
                    self.cuentas_avisadas.add(id_av)
                    disparar.append(c)
                elif pos and ahora >= pos and ahora < cuando:
                    self.cuentas_posponer.pop(id_av, None)
                    disparar.append(c)
            elif ahora < disparo - timedelta(minutes=2):
                # se movió para más tarde (se reorganizó): la alarma vuelve a quedar armada
                self.cuentas_avisadas.discard(id_av)
                self.cuentas_ocultas.discard(id_av)
                self.cuentas_listas.discard(id_av)
        cuentas.sort(key=lambda c: c["cuando"])
        self.cuentas = cuentas
        self.pintar_cuenta()
        for c in disparar:
            self.cuentas_ocultas.discard((hoy.isoformat(), c["key"]))   # vuelve a verse
            self.alarma_cuenta(dict(c))
        if disparar:
            self.pintar_cuenta()

    def alarma_cuenta(self, c):
        """Suena y muestra un cartel que queda arriba con la cuenta regresiva."""
        for tw in self.toasts:
            if getattr(tw, "tid", None) == "cuenta" + c["key"]:
                tw.destroy()
        self.toasts = [tw for tw in self.toasts if tw.winfo_exists()]
        self.sonar_alarma()
        if self.cfg["mostrar_al_avisar"] and not self.visible:
            self.mostrar()
        self.parpadear(NARANJA, 8)
        tw = tk.Toplevel(self.root, bg=NARANJA)
        tw.tid = "cuenta" + c["key"]
        tw.overrideredirect(True)
        tw.attributes("-topmost", True)
        caja = tk.Frame(tw, bg=BG2, padx=12, pady=10)
        caja.pack(fill="both", expand=True, padx=(5, 1), pady=1)
        titulo = tk.Label(caja, text="", bg=BG2, fg=NARANJA, font=(FUENTE, 10, "bold"),
                          anchor="w")
        titulo.pack(fill="x")
        reloj = tk.Label(caja, text="", bg=BG2, fg="white", font=("Consolas", 22, "bold"),
                         anchor="w")
        reloj.pack(fill="x", pady=(4, 2))
        fb = tk.Frame(caja, bg=BG2)
        fb.pack(fill="x", pady=(6, 0))

        def cerrar():
            if tw.winfo_exists():
                tw.destroy()
            self.apilar_toasts()

        def posponer(m):
            self.cuentas_posponer[(date.today().isoformat(), c["key"])] = (
                datetime.now() + timedelta(minutes=m))
            cerrar()

        def tic(n=0):
            if not tw.winfo_exists():
                return
            if (date.today().isoformat(), c["key"]) in self.cuentas_listas:
                cerrar()
                return
            # sigue al plan: si cambiaste la hora del traslado, el cartel se actualiza
            act = next((x for x in self.cuentas if x["key"] == c["key"]), None)
            if act:
                c.update(act)
            rest = (c["cuando"] - datetime.now()).total_seconds()
            if (rest <= -60 or (not act and rest > 0)   # ya pasó, o lo sacaste / sin alarma
                    or rest > (c["aviso"] + 2) * 60):   # lo pasaste para más tarde: vuelve a avisar
                cerrar()
                return
            titulo.configure(text=f"{self.BELL}  {c['icono']} {c['texto']} a las "
                                  f"{c['cuando']:%H:%M}")
            if n % 2 == 0:   # que no lo tape la ventana del plan (también va arriba de todo)
                try:
                    # en Windows, sacar y volver a poner "siempre arriba" lo trae adelante
                    tw.attributes("-topmost", False)
                    tw.attributes("-topmost", True)
                    tw.lift()
                except tk.TclError:
                    pass
            reloj.configure(text="¡Ahora!" if rest <= 0 else "faltan " + fmt_reloj(math.ceil(rest)),
                            fg=ROJO if rest <= 120 else NARANJA)
            tw.after(500, lambda: tic(n + 1))
        self.boton(fb, "Listo", lambda: self.cuenta_lista(c["key"]), bg="#245c34",
                   hover="#2f7a45", tam=9).pack(side="left")
        self.boton(fb, "Avisame en 5 min", lambda: posponer(5), bg=BG3,
                   tam=9).pack(side="left", padx=4)
        self.boton(fb, "Ver plan", lambda: (self.abrir_plan(), cerrar()), bg=BG3,
                   tam=9).pack(side="left")
        self.toasts.append(tw)
        self.apilar_toasts()
        tic()

    def mostrar_cuentas(self):
        """Vuelve a mostrar la cuenta regresiva que cerraste con × (o con «Listo»)."""
        hoy = date.today().isoformat()
        self.cuentas_ocultas = {k for k in self.cuentas_ocultas if k[0] != hoy}
        self.cuentas_listas = {k for k in self.cuentas_listas if k[0] != hoy}
        self.pintar_cuenta()

    def cuenta_lista(self, key):
        """«Listo» en el cartel: se cierra y deja de mostrarse la franja en el plan."""
        self.cuentas_listas.add((date.today().isoformat(), key))
        for tw in self.toasts:
            if getattr(tw, "tid", None) == "cuenta" + key and tw.winfo_exists():
                tw.destroy()
        self.apilar_toasts()
        self.franja_plan()

    def franja_plan(self):
        """En la ventana del plan, franja naranja con la cuenta mientras la alarma está activa."""
        pw = getattr(self, "plan_win", None)
        try:
            if not pw or not pw.top.winfo_exists():
                return
        except tk.TclError:
            return
        hoy = date.today().isoformat()
        ahora = datetime.now()
        c = next((c for c in self.cuentas
                  if (hoy, c["key"]) not in self.cuentas_listas
                  and ahora >= c["cuando"] - timedelta(minutes=c["aviso"])), None)
        if not c:
            if pw.f_cuenta.winfo_ismapped():
                pw.f_cuenta.pack_forget()
            return
        rest = (c["cuando"] - ahora).total_seconds()
        col = ROJO if rest <= 120 else NARANJA
        pw.f_cuenta.configure(bg=col)
        pw.l_cuenta.configure(bg=col, text=(
            f"{self.BELL}  {c['icono']} {c['texto']} a las {c['cuando']:%H:%M}   ·   "
            + ("¡Ahora!" if rest <= 0 else "faltan " + fmt_reloj(math.ceil(rest)))))
        pw.b_cuenta.bind("<Button-1>", lambda e, k=c["key"]: self.cuenta_lista(k))
        if not pw.f_cuenta.winfo_ismapped():
            pw.f_cuenta.pack(fill="x", before=pw.cuerpo_p)

    def sonar_alarma(self):
        """Pitidos fuertes (no depende del sonido de notificaciones de Windows)."""
        if not winsound:
            return

        def tarea():
            try:
                winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS)
                for _ in range(3):
                    for fr in (880, 1175, 1480):
                        winsound.Beep(fr, 160)
                    _reloj.sleep(0.4)
            except Exception:
                try:
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                except Exception:
                    pass
        threading.Thread(target=tarea, daemon=True).start()

    def pintar_cuenta(self):
        """Franja con la cuenta regresiva hasta el próximo traslado / hito con alarma."""
        hoy = date.today().isoformat()
        c = next((c for c in self.cuentas if (hoy, c["key"]) not in self.cuentas_ocultas), None)
        if self._tick_cuenta:
            self.root.after_cancel(self._tick_cuenta)
            self._tick_cuenta = None
        if not c:
            if self.ui_cuenta:
                self.ui_cuenta["frame"].destroy()
                self.ui_cuenta = None
                self.ajustar()
            self.tic_cuenta()   # la franja del plan sigue aunque la del widget esté oculta
            return
        if not self.ui_cuenta:
            frame = tk.Frame(self.win, bg=BG)
            frame.pack(fill="x", before=self.cuerpo)
            fila = tk.Frame(frame, bg=BG, padx=8, pady=3)
            fila.pack(fill="x")
            reloj = tk.Label(fila, text="", bg=BG, fg="white", font=("Consolas", 13, "bold"),
                             cursor="hand2", anchor="w")
            reloj.pack(side="left")
            cruz = self.boton(fila, "×", lambda: None, bg=BG, hover="#aa0000", tam=9)
            cruz.pack(side="right")
            txt = tk.Label(fila, text="", bg=BG, fg="#bbbbbb", font=(FUENTE, 9), anchor="w",
                           cursor="hand2")
            txt.pack(side="left", fill="x", expand=True, padx=8)
            tk.Frame(frame, height=1, bg=DIV).pack(fill="x")
            for w in (reloj, txt):
                w.bind("<Button-1>", lambda e: self.abrir_plan())
            self.ui_cuenta = {"frame": frame, "reloj": reloj, "txt": txt, "cruz": cruz}
            self.ajustar()
        ui = self.ui_cuenta
        ui["c"] = c
        ui["cruz"].bind("<Button-1>", lambda e, k=c["key"]: (
            self.cuentas_ocultas.add((date.today().isoformat(), k)), self.pintar_cuenta()))
        ui["txt"].configure(text=f"{c['icono']} {c['texto']} a las {c['cuando']:%H:%M}")
        if self._tick_cuenta:
            self.root.after_cancel(self._tick_cuenta)
            self._tick_cuenta = None
        self.tic_cuenta()

    def tic_cuenta(self):
        self._tick_cuenta = None
        try:
            self.franja_plan()
        except tk.TclError:
            pass
        ui = self.ui_cuenta
        if not ui:
            if self.cuentas:
                self._tick_cuenta = self.root.after(500, self.tic_cuenta)
            else:
                self.franja_plan()
            return
        c = ui["c"]
        rest = (c["cuando"] - datetime.now()).total_seconds()
        if rest <= 0:
            ui["reloj"].configure(text="¡Ahora!", fg=ROJO)
        else:
            col = (ROJO if rest <= 120 else NARANJA if rest <= c["aviso"] * 60 else "white")
            ui["reloj"].configure(text=fmt_reloj(math.ceil(rest)), fg=col)
        self._tick_cuenta = self.root.after(500, self.tic_cuenta)

    # ------------------------------------------------------
    # TEMPORIZADOR
    # ------------------------------------------------------
    def menu_timer(self, e=None, t=None, m=None):
        propio = m is None
        m = m or self.menu()
        slot = "tarea" if t else "general"
        titulo = f"⏱ Temporizador para: {t['texto'][:30]}" if t else "⏱ Temporizador general"
        m.add_command(label=titulo, state="disabled")
        m.add_separator()
        for mins in (5, 10, 15, 25, 45, 60):
            m.add_command(label=f"{mins} min", command=lambda mm=mins: self.iniciar_timer(mm * 60, t))
        m.add_command(label="Otro tiempo…", command=lambda: self.dialogo_timer(t))
        m.add_separator()
        m.add_command(label="Cronómetro (cuenta hacia arriba)",
                      command=lambda: self.iniciar_timer(None, t))
        if slot in self.timers:
            m.add_separator()
            m.add_command(label="Pausar / seguir", command=lambda: self.pausar_timer(slot))
            m.add_command(label="Detener", foreground=ROJO, command=lambda: self.detener_timer(slot))
        if propio:
            x = e.x_root if e else self.win.winfo_pointerx()
            y = e.y_root if e else self.win.winfo_pointery()
            m.tk_popup(x, y)

    def dialogo_timer(self, t=None):
        d = self.dialogo("Temporizador" + (" de la tarea" if t else " general"))
        self.lbl(d, "Nombre (opcional)").grid(row=0, column=0, sticky="w")
        e_n = self.ent(d, t["texto"] if t else "", 30)
        e_n.grid(row=1, column=0, columnspan=2, sticky="we", ipady=3, pady=(0, 8))
        self.lbl(d, "Tiempo  (25 · 1h30 · 90s · 10:30)").grid(row=2, column=0, sticky="w")
        e_t = self.ent(d, str(int(self.cfg["timer_ultimo"]) // 60), 10)
        e_t.grid(row=3, column=0, sticky="w", ipady=3)
        fr = tk.Frame(d, bg=BG)
        fr.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 8))
        for mins in (5, 10, 15, 25, 45, 60, 90):
            self.boton(fr, str(mins), lambda v=mins: (e_t.delete(0, "end"), e_t.insert(0, str(v))),
                       bg=BG3, tam=8).pack(side="left", padx=(0, 4))

        def iniciar(e=None, crono=False):
            nombre = e_n.get().strip() or None
            if crono:
                total = None
            else:
                try:
                    total = parse_duracion(e_t.get())
                except ValueError:
                    messagebox.showerror("Temporizador", "No entiendo el tiempo.\n"
                                         "Ejemplos: 25  ·  1h30  ·  90s  ·  10:30", parent=d)
                    return
            d.destroy()
            self.iniciar_timer(total, t, nombre)

        fb = tk.Frame(d, bg=BG)
        fb.grid(row=5, column=0, columnspan=2, sticky="e", pady=(8, 0))
        self.boton(fb, "Iniciar", iniciar, bg="#245c34", hover="#2f7a45").pack(side="right")
        self.boton(fb, "Cronómetro", lambda: iniciar(crono=True), bg=BG3).pack(side="right", padx=6)
        self.boton(fb, "Cancelar", d.destroy, bg=BG3).pack(side="right")
        d.bind("<Return>", iniciar)
        d.bind("<Escape>", lambda e: d.destroy())
        e_t.focus_force()
        e_t.select_range(0, "end")

    # Hay dos "slots": "general" (sin tarea) y "tarea" (suma tiempo a una tarea).
    def iniciar_timer(self, total, t=None, nombre=None):
        slot = "tarea" if t else "general"
        if slot in self.timers:
            self.detener_timer(slot, silencioso=True)
        if total:
            self.cfg["timer_ultimo"] = total
        if not nombre:
            if t:
                nombre = t["texto"]
            elif total is None:
                nombre = "Cronómetro"
            else:
                nombre = f"Temporizador {fmt_dur(total) if total >= 60 else str(total) + 's'}"
        color = self.cfg["categorias"][t.get("cat", 0)]["color"] if t else COLOR_TIMER
        self.timers[slot] = {"nombre": nombre, "tid": t["id"] if t else None, "color": color,
                             "total": total, "acumulado": 0.0, "desde": _reloj.time(),
                             "pausado": False}
        self.guardar_timer()
        if not self.visible:
            self.mostrar()
        self.armar_barra_timer(slot)
        self.render()
        self.tick_timer()

    def timer_de_tarea(self, tid):
        tm = self.timers.get("tarea")
        return tm if tm and tm.get("tid") == tid else None

    @staticmethod
    def transcurrido(tm):
        return tm["acumulado"] + (0 if tm["pausado"] else _reloj.time() - tm["desde"])

    def pausar_timer(self, slot):
        tm = self.timers.get(slot)
        if not tm:
            return
        ahora = _reloj.time()
        if tm["pausado"]:
            tm["desde"] = ahora
            tm["pausado"] = False
        else:
            tm["acumulado"] += ahora - tm["desde"]
            tm["pausado"] = True
        self.guardar_timer()
        self.tick_timer()

    def sumar_timer(self, slot, seg):
        tm = self.timers.get(slot)
        if tm and tm["total"]:
            tm["total"] += seg
            self.guardar_timer()
            self.tick_timer()

    def registrar_tiempo(self, tid, seg):
        t = self.tarea_por_id(tid) if tid else None
        if t and seg >= 1:
            t["tiempo_seg"] = int(t.get("tiempo_seg", 0) + seg)
            self.guardar_tareas()

    def cerrar_timer(self, slot):
        tm = self.timers.pop(slot, None)
        ui = self.ui_timers.pop(slot, None)
        if ui:
            ui["frame"].destroy()
        if not self.timers:
            self.root.title("Tareas")
        self.guardar_timer()
        self.ajustar()
        return tm

    def detener_timer(self, slot, silencioso=False):
        tm = self.timers.get(slot)
        if not tm:
            return
        seg = self.transcurrido(tm)
        if tm["total"]:
            seg = min(seg, tm["total"])
        self.cerrar_timer(slot)
        self.registrar_tiempo(tm["tid"], seg)
        if not silencioso:
            self.render()

    def terminar_timer(self, slot, cerrado=False):
        tm = self.cerrar_timer(slot)
        if not tm:
            return
        self.registrar_tiempo(tm["tid"], tm["total"])
        self.render()
        for i in range(3):
            self.root.after(i * 1100, self.sonar)
        if not self.visible:
            self.mostrar()
        self.parpadear(tm["color"], 10)
        self.toast_timer(tm, cerrado)

    def guardar_timer(self):
        self.cfg["timer_estado"] = dict(self.timers)
        self.guardar_config()

    def restaurar_timer(self):
        est = self.cfg.get("timer_estado")
        if isinstance(est, dict) and "desde" in est:  # formato viejo: un solo timer
            est = {"tarea" if est.get("tid") else "general": est}
        if not isinstance(est, dict):
            return
        for slot in ("general", "tarea"):
            tm = est.get(slot)
            if not isinstance(tm, dict) or "desde" not in tm:
                continue
            self.timers[slot] = tm
            if tm["total"] and self.transcurrido(tm) >= tm["total"]:
                self.root.after(1500, lambda s=slot: self.terminar_timer(s, cerrado=True))
            else:
                self.armar_barra_timer(slot)
        self.render()
        self.tick_timer()

    def armar_barra_timer(self, slot):
        viejo = self.ui_timers.pop(slot, None)
        if viejo:
            viejo["frame"].destroy()
        tm = self.timers[slot]
        frame = tk.Frame(self.win, bg=BG)
        # el general siempre arriba, el de la tarea debajo
        if slot == "tarea" and "general" in self.ui_timers:
            frame.pack(fill="x", after=self.ui_timers["general"]["frame"])
        else:
            frame.pack(fill="x", after=self.cab)
        fila = tk.Frame(frame, bg=BG, padx=8, pady=3)
        fila.pack(fill="x")
        reloj = tk.Label(fila, text="", bg=BG, fg=tm["color"], width=7, anchor="w",
                         font=("Consolas", 15, "bold"), cursor="hand2")
        reloj.pack(side="left")
        reloj.bind("<Button-1>", lambda e: self.pausar_timer(slot))
        info = tk.Frame(fila, bg=BG)
        info.pack(side="left", fill="x", expand=True, padx=6)
        icono = "⏱ " if slot == "general" else "▸ "
        tk.Label(info, text=icono + tm["nombre"], bg=BG, fg="white", font=(FUENTE, 9), anchor="w",
                 justify="left", wraplength=max(80, self.cfg["w"] - 250)).pack(fill="x")
        sub = tk.Label(info, text="", bg=BG, fg=GRIS, font=(FUENTE, 8), anchor="w")
        sub.pack(fill="x")
        self.boton(fila, "■", lambda: self.detener_timer(slot), bg=BG, hover="#aa0000").pack(side="right")
        if tm["total"]:
            self.boton(fila, "+5", lambda: self.sumar_timer(slot, 300), bg=BG, tam=9).pack(side="right")
        pausa = self.boton(fila, "❚❚", lambda: self.pausar_timer(slot), bg=BG)
        pausa.pack(side="right")
        prog = tk.Canvas(frame, height=3, bg="#222222", highlightthickness=0)
        prog.pack(fill="x")
        rect = prog.create_rectangle(0, 0, 0, 3, fill=tm["color"], width=0)
        tk.Frame(frame, height=1, bg=DIV).pack(fill="x")
        for w in (fila, info):
            w.bind("<Button-1>", self.click_mover)
            w.bind("<B1-Motion>", self.arrastrar)
            w.bind("<ButtonRelease-1>", lambda e: self.guardar_config())
        self.ui_timers[slot] = {"frame": frame, "reloj": reloj, "sub": sub, "pausa": pausa,
                                "prog": prog, "rect": rect}
        self.ajustar()

    def tick_timer(self):
        if self._tick_id:
            self.root.after_cancel(self._tick_id)
            self._tick_id = None
        if not self.timers:
            return
        titulos = []
        for slot in ("general", "tarea"):
            tm, ui = self.timers.get(slot), self.ui_timers.get(slot)
            if not tm or not ui:
                continue
            trans = self.transcurrido(tm)
            if tm["total"]:
                rest = tm["total"] - trans
                if rest <= 0:
                    self.terminar_timer(slot)
                    continue
                txt = fmt_reloj(math.ceil(rest))
                frac = min(1.0, trans / tm["total"])
                col = ROJO if rest <= 10 else NARANJA if rest <= 60 else tm["color"]
                sub = f"de {fmt_reloj(tm['total'])}  ·  termina {datetime.now() + timedelta(seconds=rest):%H:%M}"
            else:
                txt = fmt_reloj(trans)
                frac = (trans % 3600) / 3600
                col = tm["color"]
                sub = "cronómetro"
            if tm["pausado"]:
                col = GRIS
                sub = "en pausa  ·  clic en el reloj para seguir"
            ui["reloj"].configure(text=txt, fg=col)
            ui["sub"].configure(text=sub)
            ui["pausa"].configure(text="▶" if tm["pausado"] else "❚❚")
            ui["prog"].coords(ui["rect"], 0, 0, ui["prog"].winfo_width() * frac, 3)
            ui["prog"].itemconfigure(ui["rect"], fill=col)
            titulos.append(f"⏱ {txt} · {tm['nombre']}")
        if titulos:
            self.root.title("   ".join(titulos))
        if self.timers:
            self._tick_id = self.root.after(250, self.tick_timer)

    def toast_timer(self, tm, cerrado=False):
        color = tm["color"]
        tw = tk.Toplevel(self.root, bg=color)
        tw.tid = None
        tw.overrideredirect(True)
        tw.attributes("-topmost", True)
        caja = tk.Frame(tw, bg=BG2, padx=12, pady=10)
        caja.pack(fill="both", expand=True, padx=(5, 1), pady=1)
        tk.Label(caja, text="⏱  ¡Tiempo cumplido!", bg=BG2, fg=color,
                 font=(FUENTE, 10, "bold"), anchor="w").pack(fill="x")
        tk.Label(caja, text=tm["nombre"], bg=BG2, fg="white", font=(FUENTE, 11),
                 wraplength=300, justify="left", anchor="w").pack(fill="x", pady=(4, 2))
        sub = fmt_reloj(tm["total"])
        if cerrado:
            sub += "  ·  terminó mientras el widget estaba cerrado"
        tk.Label(caja, text=sub, bg=BG2, fg=GRIS, font=(FUENTE, 8), anchor="w").pack(fill="x")
        fb = tk.Frame(caja, bg=BG2)
        fb.pack(fill="x", pady=(8, 0))

        def cerrar():
            if tw.winfo_exists():
                tw.destroy()
            self.apilar_toasts()

        def otra_vez(seg):
            cerrar()
            tt = self.tarea_por_id(tm["tid"]) if tm["tid"] else None
            self.iniciar_timer(seg, tt, tm["nombre"])

        t = self.tarea_por_id(tm["tid"]) if tm["tid"] else None
        if t and not t["hecha"]:
            self.boton(fb, "✔ Tarea hecha",
                       lambda: (self.completar(t), self.cambio(), cerrar()),
                       bg="#245c34", hover="#2f7a45", tam=9).pack(side="left", padx=(0, 4))
        self.boton(fb, "+5 min", lambda: otra_vez(300), bg=BG3, tam=9).pack(side="left")
        self.boton(fb, "Repetir", lambda: otra_vez(tm["total"]), bg=BG3, tam=9).pack(side="left", padx=4)
        self.boton(fb, "×", cerrar, bg=BG3, hover="#aa0000", tam=9).pack(side="right")
        self.toasts.append(tw)
        self.apilar_toasts()
        tw.after(180000, cerrar)

    # ------------------------------------------------------
    # GOOGLE CALENDAR
    # ------------------------------------------------------
    def limpiar_repeticiones(self):
        """De cada evento repetido importado deja solo la próxima repetición pendiente."""
        ahora = datetime.now()
        series = {}
        for t in self.tareas:
            if t.get("origen") == "gcal" and t.get("gcal_serie"):
                series.setdefault(t["gcal_serie"], []).append(t)
        borrar = []
        for lista in series.values():
            futuras = sorted((t for t in lista if not t.get("hecha")
                              and (a_dt(t.get("vence")) or datetime.min) >= ahora),
                             key=lambda t: t["vence"])
            if not futuras:
                continue  # todavía no llegó la siguiente: se deja la que está
            # las tildadas se quedan (tachadas) hasta "Borrar completadas"
            borrar += [t for t in lista if t is not futuras[0] and not t.get("hecha")]
        for t in borrar:
            self.tareas.remove(t)  # solo del widget, el evento sigue en Google
        if borrar:
            self.guardar_tareas()
            self.render()

    def sync_gcal(self, forzar=False):
        if not self.cfg["gcal"]["activo"]:
            return
        if self.gcal_ocupado:
            self.gcal_pendiente = True  # repetir apenas termine la actual
            return
        self.gcal_pendiente = False
        self.leer_cambios_externos(dibujar=False)
        if not self.turno_google(forzar):
            self.render()  # otra PC está sincronizando: los cambios llegan por OneDrive
            return
        if not GoogleCal.disponible():
            self.gcal_estado = "GCal: falta librería"
            self.render()
            return
        self.gcal_ocupado = True
        self.gcal_estado = "GCal ⟳"
        copia = json.loads(json.dumps(self.tareas))
        limite = (date.today() - timedelta(days=30)).isoformat()
        dias = {k: json.loads(json.dumps(v)) for k, v in self.diario.items()
                if k >= limite and k <= date.today().isoformat()} \
            if self.cfg.get("diario_gcal", True) else {}
        borrar = list(self.borradas_gcal)
        self.borradas_gcal.clear()
        hoy = date.today().isoformat()
        usar_tasks = self.cfg.get("diario_tasks", True)
        items_hoy = json.loads(json.dumps(self.diario.get(hoy, {}).get("items", [])))
        gt_borrar = list(self.gtasks_borrar)
        self.gtasks_borrar.clear()
        vinculados = {it.get("gtask_id") for d in self.diario.values()
                      for it in d.get("items", []) if it.get("gtask_id")}
        lista_id = self.cfg.get("gtasks_lista")
        destino = self.cfg.get("gtasks_destino", "principal")
        cfg_g = dict(self.cfg["gcal"])
        cats = [dict(c) for c in self.cfg["categorias"]]
        ignorados = set(self.gcal_ignorados)

        def tarea():
            try:
                hechos_borrar = []
                if borrar:
                    svc = self.gcal.conectar()
                    self.gcal.registro = []
                    for ev_id in borrar:
                        try:
                            if ev_id.startswith("serie:"):   # "serie:<id>@<desde>"
                                serie, _, desde = ev_id[6:].partition("@")
                                self.gcal.cortar_serie(svc, cfg_g["calendario"] or "primary",
                                                       serie, desde)
                            else:
                                svc.events().delete(calendarId=cfg_g["calendario"],
                                                    eventId=ev_id).execute()
                        except Exception as ex:
                            if ev_id.startswith("serie:"):
                                if es_error_de_red(str(ex)):
                                    self.borradas_gcal.append(ev_id)   # reintentar después
                                else:
                                    log_error("GCal (cortar serie): " + traceback.format_exc())
                    hechos_borrar = list(self.gcal.registro)
                nuevas = self.gcal.sincronizar(copia, cfg_g, cats, ignorados)
                self.gcal.registro[:0] = hechos_borrar
                res_tasks, err_tasks = None, None
                if usar_tasks:
                    try:
                        lid, nuevos = self.gcal.sincronizar_tasks(hoy, items_hoy, gt_borrar,
                                                                  vinculados, lista_id, destino)
                        res_tasks = (hoy, lid, items_hoy, nuevos)
                        if hoy in dias:  # que el resumen del día ya incluya lo del celular
                            dias[hoy]["items"] = [i for i in items_hoy if not i.get("_borrar")] + nuevos
                    except Exception as ex:
                        log_error("Google Tasks: " + traceback.format_exc())
                        err_tasks = str(ex)
                        self.gtasks_borrar.extend(gt_borrar)
                if dias:
                    self.gcal.sincronizar_dias(dias, cfg_g)
                self.root.after(0, lambda: self.fin_sync(copia, nuevas, None, dias,
                                                         res_tasks, err_tasks))
            except Exception as ex:
                log_error("GCal: " + traceback.format_exc())
                err = str(ex)
                self.root.after(0, lambda: self.fin_sync(None, [], err))
        threading.Thread(target=tarea, daemon=True).start()

    def fin_tasks(self, res_tasks, err_tasks):
        if err_tasks and es_error_de_red(err_tasks):
            return   # sin conexión: se reintenta en la próxima sincronización
        if err_tasks:
            if err_tasks != getattr(self, "tasks_ultimo_error", None):
                self.tasks_ultimo_error = err_tasks
                messagebox.showerror("Google Tasks",
                                     "No se pudo sincronizar la lista del día con Google Tasks:\n\n"
                                     + (explicar_error_google(err_tasks) or err_tasks[:600]) +
                                     "\n\nSi dice 'has not been used' o 'disabled': habilitá la\n"
                                     "Google Tasks API en Google Cloud.\n"
                                     "Si dice 'permiso': ⚙ → Conectar / autorizar.",
                                     parent=self.win)
            return
        self.tasks_ultimo_error = None
        if not res_tasks:
            return
        clave, lid, items_c, nuevos = res_tasks
        if lid != self.cfg.get("gtasks_lista"):
            self.cfg["gtasks_lista"] = lid
            self.guardar_config()
        lista = self.items_dia(clave)
        por_id = {i["id"]: i for i in items_c if "id" in i}
        cambio = bool(nuevos)
        for it in list(lista):
            c = por_id.get(it.get("id"))
            if not c:
                continue
            if c.get("_borrar"):
                lista.remove(it)
                cambio = True
                continue
            for k in ("gtask_id", "gt_firma", "gt_rfirma"):
                it[k] = c.get(k)
            if c.get("_remoto"):
                it["texto"], it["hecha"] = c["texto"], c["hecha"]
                cambio = True
        for n in nuevos:
            lista.append(self.nuevo_item(n["texto"], gtask_id=n["gtask_id"],
                                         gt_firma=n["gt_firma"], gt_rfirma=n["gt_rfirma"]))
        if cambio:
            self.render()

    def fin_sync(self, copia, nuevas, error, dias=None, res_tasks=None, err_tasks=None):
        self.gcal_ocupado = False
        if not error:
            self.fin_tasks(res_tasks, err_tasks)
        for k, d in (dias or {}).items():
            if k in self.diario:
                self.diario[k]["gcal_id"] = d.get("gcal_id")
                self.diario[k]["gcal_firma"] = d.get("gcal_firma")
        if getattr(self, "gcal_pendiente", False):
            self.root.after(500, self.sync_gcal)
        if error and es_error_de_red(error):
            # sin conexión un rato: no molesta con un cartel, lo vuelve a intentar solo
            self.gcal_estado = f"GCal: sin conexión ({datetime.now():%H:%M}), reintenta"
            self.render()
            self.root.after(120000, self.sync_gcal)
            return
        if error:
            expl = explicar_error_google(error)
            self.gcal_estado = ("GCal: hay que volver a autorizar (⚙)" if expl and
                                "autorización" in expl else "GCal: error")
            self.render()
            if error != getattr(self, "gcal_ultimo_error", None):
                self.gcal_ultimo_error = error
                messagebox.showerror("Google Calendar",
                                     "No se pudo sincronizar:\n\n" + (expl or error[:800] +
                                     "\n\n(el detalle completo está en tareas_error.log)"),
                                     parent=self.win)
            return
        self.gcal_ultimo_error = None
        # volcar ids de eventos creados en las tareas reales
        por_id = {t["id"]: t for t in copia}
        borrar = []
        for t in self.tareas:
            c = por_id.get(t["id"])
            if not c:
                continue
            if c.get("_borrar"):
                borrar.append(t)  # el evento se borró en Google
                continue
            for k in ("gcal_id", "gcal_firma", "gcal_rfirma", "gcal_serie", "gcal_color"):
                if k in c:
                    t[k] = c[k]
            if c.get("_cat"):  # le cambiaron el color en Google
                t["cat"] = c["cat"]
            if c.get("_remoto"):  # cambió en Google
                antes = t.get("hecha")
                for k in ("texto", "vence", "hecha", "avisados", "avisado_vencida",
                          "avisado_previo"):
                    t[k] = c.get(k)
                if t.get("hecha") and not antes and t.get("repetir"):
                    self.generar_siguiente(t)  # la tildaron en Google: crear la próxima
        for t in borrar:
            self.tareas.remove(t)
        conocidos = {t.get("gcal_id") for t in self.tareas}
        for n in nuevas:
            if n["gcal_id"] not in conocidos:
                self.agregar(n["texto"], n["cat"], a_dt(n["vence"]), None,
                             extra={k: n.get(k) for k in ("gcal_id", "origen", "gcal_serie",
                                                     "gcal_rfirma", "gcal_firma", "gcal_color")})
        self.limpiar_repeticiones()
        self.gcal_estado = f"GCal {datetime.now():%H:%M}"
        registro = getattr(self.gcal, "registro", [])
        if registro:
            try:
                viejas = []
                if os.path.exists(SYNC_LOG):
                    with open(SYNC_LOG, encoding="utf-8") as f:
                        viejas = f.readlines()[-300:]
                with open(SYNC_LOG, "w", encoding="utf-8") as f:
                    f.writelines(viejas)
                    for linea in registro:
                        f.write(f"[{datetime.now():%d/%m %H:%M:%S}] [{PC}] {linea}\n")
            except OSError:
                pass
        self.guardar_tareas()
        self.render()


# ==========================================================
# PLAN DEL DÍA: FICHAS + GANTT
# ==========================================================
MARCOS = [("simple", "Rectángulo"), ("esquinas", "Esquinas marcadas"), ("redondo", "Redondo"),
          ("zigzag", "Zigzag a los costados"), ("punteado", "Punteado"), ("doble", "Doble"),
          ("carpeta", "Carpeta (pestaña arriba)")]
TIPOS_DEF = [{"nombre": "Traslado", "marco": "punteado"},
             {"nombre": "Labor física", "marco": "zigzag"},
             {"nombre": "Trabajo en compu", "marco": "esquinas"},
             {"nombre": "Estudio", "marco": "doble"},
             {"nombre": "Organización", "marco": "carpeta"},
             {"nombre": "Relajación / esparcimiento", "marco": "redondo"}]
PLAN_DEF = {"inicio": "09:00", "imprevistos": 30, "imprev_pct": 10, "setup": 5, "preparacion": 15,
            "tipos": TIPOS_DEF, "agrupar": False}


def parse_dur_plan(txt):
    """Minutos. Por defecto en HORAS: '1/4' · '1/2' · '3/4' · '1' · '1 1/4' · '1,5' · '2h'.
    En minutos si dice 'min' o 'm': '20 min' · '45m'. También '1h30'."""
    import re
    t = " ".join((txt or "").strip().lower().replace(",", ".").split())
    hm = re.fullmatch(r"(\d+(?:\.\d+)?)\s*hs?\s*(\d+)\s*(?:m|min)?", t)   # 1h30
    if hm:
        return max(1, round(float(hm.group(1)) * 60 + int(hm.group(2))))
    if t.endswith("min") or t.endswith("m"):
        return max(1, round(float(t.rstrip("min").strip())))
    t = t.replace("hs", "").replace("h", "").strip()
    total = 0.0
    for parte in t.split():        # "1 1/4" -> 1 + 1/4
        if "/" in parte:
            a, _, b = parte.partition("/")
            total += float(a) / float(b)
        else:
            total += float(parte)
    if total <= 0:
        raise ValueError
    return max(1, round(total * 60))


def fmt_horas(m):
    """Duración en fracciones de hora: 1/4 · 1/2 · 3/4 · 1 · 1 1/4 … (o minutos si no da justo)."""
    m = int(round(m))
    if m % 15:
        return fmt_min(m)   # 20 min · 3 h 50
    ent, cuartos = divmod(m // 15, 4)
    frac = {0: "", 1: "1/4", 2: "1/2", 3: "3/4"}[cuartos]
    return (f"{ent} {frac}" if ent and frac else str(ent) if ent else frac) + " h"


def fmt_min(m):
    m = int(round(m))
    if m < 60:
        return f"{m} min"
    return f"{m // 60} h" + (f" {m % 60:02d}" if m % 60 else "")


def sigla_auto(texto):
    chicas = {"de", "del", "la", "el", "los", "las", "y", "a", "al", "en", "con", "por", "para", "un",
              "una"}
    pal = [p for p in "".join(c if c.isalnum() else " " for c in texto).split() if p]
    sig = [p[0] for p in pal if p.lower() not in chicas] or [p[0] for p in pal]
    return ("".join(sig[:4]) or "?").upper()


def calcular_plan(items, cfg_plan, pausas=(), orden=None, hitos=(), fijas_t=None, escala=None):
    """items: lista de dicts {key, obj, ...}. Devuelve (filas, info) con horarios en minutos
    desde la medianoche. Orden: dependencias primero, después mayor valor (importancia × urgencia)."""
    try:
        h, _, m = (cfg_plan.get("inicio") or "09:00").partition(":")
        inicio = int(h) * 60 + int(m or 0)
    except ValueError:
        inicio = 9 * 60
    prep = max(0, int(cfg_plan.get("preparacion") or 0))
    # reorganizado "desde ahora" antes del arranque (p. ej. quedó el arranque de otro día):
    # manda el "desde", así lo pendiente empieza ahora y no a la hora del arranque
    try:
        h_d, _, m_d = (cfg_plan.get("desde") or "").partition(":")
        desde_m = int(h_d) * 60 + int(m_d or 0) if h_d else None
    except ValueError:
        desde_m = None
    if desde_m is not None and desde_m < inicio:
        inicio, prep = desde_m, 0
    escala = escala or {}

    def dur_de(it):
        """Duración de la tarea; las LIBRES se achican o estiran según 'escala'."""
        d = int(it["obj"].get("dur") or 30)
        f = escala.get(it["key"])
        return d if f is None else max(5, int(round(d * f / 5)) * 5)
    setup_def = max(0, int(cfg_plan.get("setup") or 0))
    # imprevistos: un % de cada tarea según su importancia (el % es para importancia 4;
    # 3 → 3/4 de eso, 2 → la mitad, 1 → un cuarto)
    try:
        pct4 = max(0.0, float(cfg_plan.get("imprev_pct", 10) or 0))
    except (TypeError, ValueError):
        pct4 = 10.0

    def imp_de(it, dur):
        return dur * pct4 / 100 * int(it["obj"].get("imp") or 2) / 4
    claves = {it["key"] for it in items}
    total_dur = sum(dur_de(it) for it in items) or 1

    def deps(it):   # "hasta" (termina cuando empieza otra) no traba el comienzo
        return [d for d in it["obj"].get("deps") or [] if d.get("key") in claves
                and d.get("key") != it["key"] and d.get("modo") != "hasta"]

    def hasta(it):
        return next((d["key"] for d in it["obj"].get("deps") or []
                     if d.get("modo") == "hasta" and d.get("key") != it["key"]), None)

    def setup_de(x, tras_pausa):
        su = setup_def if x.get("setup") in (None, "") else int(x["setup"])
        if tras_pausa and x.get("setup") in (None, ""):
            su = 0   # después de una pausa no hace falta setup
        return su

    pendientes = list(items)
    hechos = {}
    filas = []
    cursor = inicio + prep

    # pausas (tiempo muerto): a una hora fija o después de una tarea
    def hora_min(p):
        try:
            h, _, m = str(p.get("hora") or "").partition(":")
            return int(h) * 60 + int(m or 0)
        except ValueError:
            return None
    # HITOS: un momento fijo ("en cancha 14:45"). Lo que se le pone antes se arma para atrás
    # desde esa hora; el resto del plan va hacia adelante y deja ese bloque libre.
    por_clave = {it["key"]: it for it in items}
    pausa_de = {f"p{p.get('id')}": p for p in pausas}
    bloques, en_bloque = [], set()
    for h in sorted((h for h in hitos or () if hora_min(h) is not None), key=hora_min):
        hm = hora_min(h)
        t = hm
        filas_b = []
        for k in h.get("antes") or []:
            if k in en_bloque:
                continue
            if k in por_clave:
                it = por_clave[k]
                x = it["obj"]
                dur = dur_de(it)
                su = setup_def if x.get("setup") in (None, "") else int(x["setup"])
                imp_t = imp_de(it, dur)
                fin = t
                ini = fin - imp_t - dur
                filas_b.append({"key": k, "it": it, "setup": su, "ini_setup": ini - su, "ini": ini,
                                "fin_tarea": ini + dur, "fin": fin, "imprev": imp_t, "dur": dur,
                                "valor": int(x.get("imp") or 2) * int(x.get("urg") or 2),
                                "orden": None, "bloque": h.get("id")})
                t = ini - su
            elif k in pausa_de:
                pz = pausa_de[k]
                dur = int(pz.get("dur") or 15)
                filas_b.append({"key": k, "pausa": True, "bloque": h.get("id"),
                                "it": {"key": k, "obj": pz, "clase": "p", "color": "#666666"},
                                "setup": 0, "ini_setup": t - dur, "ini": t - dur,
                                "fin_tarea": t, "fin": t, "imprev": 0, "dur": dur, "valor": 0,
                                "orden": None})
                t -= dur
            else:
                continue
            en_bloque.add(k)
        hdur = int(h.get("dur") or 0)
        fila_h = {"key": f"h{h.get('id')}", "pausa": True, "hito": True,
                  "it": {"key": f"h{h.get('id')}", "obj": h, "clase": "h", "color": "#C9A227"},
                  "setup": 0, "ini_setup": hm, "ini": hm, "fin_tarea": hm + hdur,
                  "fin": hm + hdur, "imprev": 0, "dur": hdur, "valor": 0, "orden": None}
        bloques.append({"id": h.get("id"), "B0": t, "fin": hm + hdur,
                        "filas": filas_b[::-1] + [fila_h], "elasticos": []})
    # tareas con horario fijo (barra corrida con el mouse en el Gantt)
    for k, hora in (fijas_t or {}).items():
        # 'HH:MM' = empieza a esa hora; {"ini", "fin"} = empieza y/o termina a esa hora
        h_ini, h_fin = (hora.get("ini"), hora.get("fin")) if isinstance(hora, dict) else (hora, None)
        T, T_fin = hora_min({"hora": h_ini}), hora_min({"hora": h_fin})
        if k in en_bloque or k not in por_clave or (T is None and T_fin is None):
            continue
        it = por_clave[k]
        x = it["obj"]
        dur = dur_de(it)
        if T is not None and T_fin is not None:
            dur = max(5, T_fin - T)     # empieza y termina a una hora: dura lo que hay entre
        elif T_fin is not None:
            T = T_fin - dur             # solo la hora de fin: se arma para atrás
        su = setup_de(x, False)
        imp_t = imp_de(it, dur)
        fila = {"key": k, "it": it, "setup": su, "ini_setup": T - su, "ini": T,
                "fin_tarea": T + dur, "fin": T + dur + imp_t, "imprev": imp_t, "dur": dur,
                "valor": int(x.get("imp") or 2) * int(x.get("urg") or 2), "orden": None,
                "bloque": f"f{k}", "fija": True, "fin_fijo": T_fin is not None,
                "solo_fin": h_ini is None}
        bloques.append({"id": f"f{k}", "B0": T - su, "fin": fila["fin"], "filas": [fila],
                        "elasticos": []})
        en_bloque.add(k)
    bloques.sort(key=lambda b: b["B0"])
    pendientes[:] = [it for it in pendientes if it["key"] not in en_bloque]
    # "termina cuando empieza X" con X de horario fijo: se estira hasta ahí
    bloque_de = {f["key"]: b for b in bloques for f in b["filas"]}
    for it in list(pendientes):
        if hasta(it) in bloque_de:
            bloque_de[hasta(it)]["elasticos"].append(it)
            pendientes.remove(it)
    for b in bloques:
        for f in b["filas"]:
            if not f.get("pausa"):
                hechos[f["key"]] = f
    pausas = [p for p in pausas if f"p{p.get('id')}" not in en_bloque]

    def espera(b):
        """Barra fijada cuya dependencia todavía no se ubicó: se mete cuando esté."""
        pend = {i["key"] for i in pendientes}
        return any(d["key"] in pend for f in b["filas"] if f.get("fija") for d in deps(f["it"]))

    def nada_antes():
        """Todavía no se ubicó ninguna tarea pendiente (lo hecho no cuenta)."""
        return not any(not f.get("pausa") and not f["it"]["obj"].get("hecha") for f in filas)

    def meter_bloque(b=None):
        nonlocal cursor
        b = b or bloques[0]
        bloques.remove(b)
        fija = next((f for f in b["filas"] if f.get("fija")), None)
        if fija:
            # una barra fijada a mano igual respeta sus dependencias y no se pisa con lo anterior
            # si todavía no hay nada antes, puede ir antes del arranque (la pusiste ahí a mano)
            necesita = [min(cursor, fija["ini_setup"]) if nada_antes() else cursor]
            for d in deps(fija["it"]):
                g = hechos.get(d["key"])
                if g is not None and g is not fija:
                    necesita.append(g["ini"] - fija["setup"] if d.get("modo") == "junto"
                                    else g["fin"])
            delta = max(necesita) - fija["ini_setup"]
            if delta > 0.5:
                for f in b["filas"]:
                    for k in ("ini_setup", "ini", "fin_tarea", "fin"):
                        f[k] += delta
                    f["corrida"] = delta
                b["B0"] += delta
                b["fin"] += delta
        if piso is not None and cursor < piso and b["elasticos"]:
            cursor = min(piso, b["B0"])
        for n, it in enumerate(b["elasticos"]):   # se estiran hasta el bloque
            x = it["obj"]
            su = setup_de(x, not filas or filas[-1].get("pausa"))
            ini = cursor + su
            dur = dur_de(it)
            fin = b["B0"] if n == len(b["elasticos"]) - 1 and b["B0"] > ini else ini + dur
            # una pausa con hora en el medio (el almuerzo) la corta y sigue después
            partes = []
            while fijas and ini + 5 <= hora_min(fijas[0]) < fin - 5:
                h = hora_min(fijas[0])
                partes.append({"key": f"{it['key']}#{len(partes) + 1}", "it": it,
                               "setup": su if not partes else 0,
                               "ini_setup": cursor if not partes else ini, "ini": ini,
                               "fin_tarea": h, "fin": h, "imprev": 0, "dur": h - ini,
                               "valor": int(x.get("imp") or 2) * int(x.get("urg") or 2),
                               "orden": None, "parte": True, "bloque": "parte",
                               "elastica": True})
                filas.append(partes[-1])
                cursor = h
                poner_pausa(fijas.pop(0), h)
                ini = cursor
            for k, pa in enumerate(partes):
                pa["partes"], pa["n_parte"] = len(partes) + 1, k + 1
            fila = {"key": it["key"], "it": it, "setup": su, "ini_setup": cursor, "ini": ini,
                    "fin_tarea": fin, "fin": fin, "imprev": 0, "dur": fin - ini,
                    "valor": int(x.get("imp") or 2) * int(x.get("urg") or 2), "orden": None,
                    "elastica": True}
            if partes:
                fila.update({"setup": 0, "parte": True, "partes": len(partes) + 1,
                             "n_parte": len(partes) + 1})
            filas.append(fila)
            hechos[it["key"]] = fila
            cursor = fin
        if cursor < b["B0"] - 4:  # lo que sobra antes de arrancar lo del hito
            filas.append({"key": f"l{b['id']}", "pausa": True, "libre": True,
                          "it": {"key": f"l{b['id']}", "clase": "l", "color": "#444444",
                                 "obj": {"texto": "libre", "clase": "libre"}},
                          "setup": 0, "ini_setup": cursor, "ini": cursor, "fin_tarea": b["B0"],
                          "fin": b["B0"], "imprev": 0, "dur": b["B0"] - cursor, "valor": 0,
                          "orden": None})
        elif cursor > b["B0"] + 0.5 and not any(f.get("fija") for f in b["filas"]):
            # no llega al hito: lo de antes se pasa (una barra fijada a mano no: va a su hora)
            for f in b["filas"]:
                f["tarde"] = cursor - b["B0"]
        filas.extend(b["filas"])
        cursor = max(cursor, b["fin"])

    fijas = sorted((p for p in pausas if hora_min(p) is not None and not p.get("despues")),
                   key=hora_min)
    tras = {}
    for p in pausas:
        if p.get("despues"):
            tras.setdefault(p["despues"], []).append(p)

    def poner_pausa(p, ini):
        nonlocal cursor
        dur = int(p.get("dur") or 15)
        # otra pausa que tiene que empezar en punto (el almuerzo) corta a esta, que sigue después
        partes = []
        while fijas and fijas[0] is not p and fijas[0].get("corta") \
                and ini + 1 <= hora_min(fijas[0]) < ini + dur - 0.5:
            h = hora_min(fijas[0])
            partes.append({"key": f"p{p.get('id')}#{len(partes) + 1}", "pausa": True,
                           "it": {"key": f"p{p.get('id')}", "obj": p, "clase": "p",
                                  "color": "#666666"},
                           "setup": 0, "ini_setup": ini, "ini": ini, "fin_tarea": h, "fin": h,
                           "imprev": 0, "dur": h - ini, "valor": 0, "orden": None})
            filas.append(partes[-1])
            dur -= h - ini
            cursor = max(cursor, h)
            poner_pausa(fijas.pop(0), h)
            ini = cursor
        f = {"key": f"p{p.get('id')}", "pausa": True,
             "it": {"key": f"p{p.get('id')}", "obj": p, "clase": "p", "color": "#666666"},
             "setup": 0, "ini_setup": ini, "ini": ini, "fin_tarea": ini + dur, "fin": ini + dur,
             "imprev": 0, "dur": dur, "valor": 0, "orden": None}
        if partes:
            f["sigue"] = True   # la continuación: no avisa que quedó corrida
            for n_, pa in enumerate(partes + [f]):
                pa["partes"], pa["n_parte"] = len(partes) + 1, n_ + 1
        filas.append(f)
        cursor = max(cursor, f["fin"])

    def pausas_fijas_vencidas():
        # la pausa empieza a su hora, o cuando termina la tarea que estaba en curso
        while fijas and hora_min(fijas[0]) <= cursor:
            p_ = fijas.pop(0)
            # una tarea espontánea es algo que ya pasó: queda a su hora, no se corre;
            # lo mismo lo que tenía hora antes de reorganizar
            ya_paso = p_.get("clase") == "espontanea" or (piso is not None
                                                           and hora_min(p_) < piso)
            poner_pausa(p_, hora_min(p_) if ya_paso else cursor)

    rango = {k: n for n, k in enumerate(orden or [])}   # orden puesto a mano (arrastrando)
    n_tarea = 0
    # "reorganizar desde ahora": lo que no está hecho no puede empezar antes de esa hora
    # (lo hecho va primero, en su lugar; lo que está a medias termina después de esa hora)
    piso = hora_min({"hora": cfg_plan.get("desde")})
    cursor_antes = None
    ec = cfg_plan.get("en_curso") or {}
    ec_ini = hora_min({"hora": ec.get("ini")}) if ec.get("key") else None

    def av(it):
        """Avance (%) de una tarea; la que está en curso (automático) suma el tiempo que lleva,
        dejando siempre al menos 5 min por hacer."""
        a = float(it["obj"].get("avance") or 0)
        if (piso is not None and ec_ini is not None and it["key"] == ec.get("key")
                and not it["obj"].get("hecha") and piso > ec_ini):
            d = dur_de(it)
            if d > 5:
                a = max(a, min(100.0 * (d - 5) / d, a + 100.0 * (piso - ec_ini) / d))
        return a
    if piso is not None:
        # lo hecho ya pasó: a la hora en que se tildó (si se sabe) o, si no, todo seguido
        # terminando a la hora desde la que se reorganizó. Nunca después de ahora.
        hoy_s = date.today().isoformat()
        ya_hechas = [it for it in pendientes if it["obj"].get("hecha")]
        sin_hora = []
        for it in ya_hechas:
            hh = str(it["obj"].get("hecha_hora") or "")
            if hh.startswith(hoy_s) and len(hh) >= 16:
                fin_h = min(piso, int(hh[11:13]) * 60 + int(hh[14:16]))
            else:
                sin_hora.append(it)
                continue
            d_ = dur_de(it)
            fila_y = {"key": it["key"], "it": it, "setup": 0, "ini_setup": fin_h - d_,
                      "ini": fin_h - d_, "fin_tarea": fin_h, "fin": fin_h, "imprev": 0,
                      "dur": d_, "valor": int(it["obj"].get("imp") or 2)
                      * int(it["obj"].get("urg") or 2), "orden": None}
            filas.append(fila_y)
            hechos[it["key"]] = fila_y
            pendientes.remove(it)
        # lo que ya ocupa ese tiempo (pausas con hora, lo tildado con hora): no se pisa
        ocupado = [(hora_min(p), hora_min(p) + int(p.get("dur") or 15)) for p in pausas
                   if hora_min(p) is not None and not p.get("despues") and hora_min(p) < piso]
        ocupado += [(f_["ini"], f_["fin"]) for f_ in filas]
        ocupado += [(piso - dur_de(i) * av(i) / 100, piso)
                    for i in pendientes if not i["obj"].get("hecha")
                    and av(i) > 0]   # lo hecho de lo que está a medias
        t_ = piso
        for it in reversed(sorted(sin_hora, key=lambda i: rango.get(i["key"], 999))):
            d_ = dur_de(it)
            movido = True
            while movido:
                movido = False
                for a_, b_ in ocupado:
                    if a_ < t_ - 0.5 and b_ > t_ - d_ + 0.5:   # se pisa: va antes de eso
                        t_ = a_
                        movido = True
            ocupado.append((t_ - d_, t_))
            fila_y = {"key": it["key"], "it": it, "setup": 0, "ini_setup": t_ - d_,
                      "ini": t_ - d_, "fin_tarea": t_, "fin": t_, "imprev": 0, "dur": d_,
                      "valor": int(it["obj"].get("imp") or 2) * int(it["obj"].get("urg") or 2),
                      "orden": None}
            t_ -= d_
            filas.append(fila_y)
            hechos[it["key"]] = fila_y
            pendientes.remove(it)
    # barras fijadas a mano antes del arranque: van primero, a su hora
    while (bloques and nada_antes() and bloques[0]["B0"] < cursor - 0.5
           and any(f.get("fija") for f in bloques[0]["filas"]) and not espera(bloques[0])):
        meter_bloque()
    while pendientes:
        pausas_fijas_vencidas()
        if piso is not None and cursor < piso and not any(
                i["obj"].get("hecha") for i in pendientes):
            while fijas and hora_min(fijas[0]) < piso:   # lo que ya pasó, a su hora
                p_ = fijas.pop(0)
                poner_pausa(p_, hora_min(p_))   # ya pasó: a su hora
            if cursor < piso:
                cursor_antes, cursor = cursor, piso
        for b in [b for b in bloques if b.get("esperaba") and not espera(b)]:
            b["esperaba"] = False
            if cursor > b["B0"] + 0.5:   # se le pasó la hora esperando: va ahora, corrida
                meter_bloque(b)
        listos = [it for it in pendientes if all(d["key"] in hechos for d in deps(it))]
        if not listos:  # dependencias circulares: se ignoran
            listos = pendientes
        if piso is not None:
            ya = [i for i in listos if i["obj"].get("hecha")]
            a_medias = [i for i in listos if av(i) > 0]
            if ya:
                listos = ya            # lo hecho ya pasó: va antes de ahora
            elif a_medias and cursor_antes is not None:
                listos = a_medias      # lo que estabas haciendo sigue primero
        if fijas and not fijas[0].get("corta") and hora_min(fijas[0]) > cursor + 0.5:
            # una pausa con hora (sin "corta"): no empezar algo que no termina antes;
            # se elige lo que entra y, si no entra nada y falta poco, se espera libre
            h_p = hora_min(fijas[0])
            tras_pausa = not filas or filas[-1].get("pausa")

            def entra(i):
                if i["obj"].get("partir"):
                    return True
                o_ = i["obj"]
                su_ = setup_def if o_.get("setup") in (None, "") else int(o_["setup"])
                if tras_pausa and o_.get("setup") in (None, ""):
                    su_ = 0
                return cursor + su_ + dur_de(i) + imp_de(i, dur_de(i)) <= h_p + 0.5
            cabe = [i for i in listos if entra(i)]
            if cabe:
                listos = cabe
            elif h_p - cursor <= 20:
                if h_p - cursor >= 1:
                    filas.append({"key": f"lp{len(filas)}", "pausa": True, "libre": True,
                                  "it": {"key": f"lp{len(filas)}", "clase": "l", "color": "#444444",
                                         "obj": {"texto": "libre", "clase": "libre"}},
                                  "setup": 0, "ini_setup": cursor, "ini": cursor, "fin_tarea": h_p,
                                  "fin": h_p, "imprev": 0, "dur": h_p - cursor, "valor": 0,
                                  "orden": None})
                p_ = fijas.pop(0)
                cursor = h_p
                poner_pausa(p_, h_p)
                continue
        # mayor valor; si empatan, mayor importancia, mayor urgencia y la más corta.
        # Una tarea que destraba a otra más prioritaria hereda esa prioridad
        # (si CA vale 12 y depende de AT, AT pasa adelante como si valiera 12).
        def base(it):
            i_, u_ = int(it["obj"].get("imp") or 2), int(it["obj"].get("urg") or 2)
            return (-(i_ * u_), -i_, -u_)
        ef_memo = {}

        def ef(it, camino=()):
            if it["key"] in ef_memo:
                return ef_memo[it["key"]]
            r = base(it)
            for d in pendientes:
                if d["key"] not in camino and d["key"] != it["key"] and \
                        any(x["key"] == it["key"] for x in deps(d)):
                    r = min(r, ef(d, camino + (it["key"],)))
            ef_memo[it["key"]] = r
            return r
        # lo que necesita una barra fijada a mano va primero (así la barra no se corre)
        urge, pila = set(), [d["key"] for b in bloques for f in b["filas"] if f.get("fija")
                             for d in deps(f["it"])]
        while pila:
            k = pila.pop()
            if k not in urge and k in por_clave:
                urge.add(k)
                pila += [d["key"] for d in deps(por_clave[k])]
        o = lambda it: ((0 if it["key"] in urge else 1),) + ef(it) + base(it) + \
            (dur_de(it),)
        # el orden a mano manda (siempre respetando las dependencias): si una tarea no puede
        # empezar todavía, lo que la traba toma su lugar
        r_memo = {}

        def r_ef(it, camino=()):
            if it["key"] not in r_memo:
                r = rango.get(it["key"], len(rango) + 1)
                for d in pendientes:
                    if d["key"] not in camino and d["key"] != it["key"] and \
                            any(x["key"] == it["key"] for x in deps(d)):
                        r = min(r, r_ef(d, camino + (it["key"],)))
                r_memo[it["key"]] = r
            return r_memo[it["key"]]
        a_mano = [i for i in listos if r_ef(i) <= len(rango)] if rango else []
        if a_mano:
            listos = [min(a_mano, key=lambda i: (r_ef(i), rango.get(i["key"], len(rango))))]
        ult = [f for f in filas if not f.get("pausa")]
        if cfg_plan.get("agrupar") and ult and not a_mano:
            # seguir con el mismo tipo mientras haya (aprovechar la salida, el setup, etc.)
            tipo_act = ult[-1]["it"]["obj"].get("tipo")
            mismos = [i for i in listos if tipo_act and i["obj"].get("tipo") == tipo_act]
            if mismos:
                listos = mismos
        if cfg_plan.get("agrupar") and not a_mano:
            # primero el grupo que tiene la tarea más prioritaria (lista para empezar);
            # si empatan, el orden de la lista de tipos (▲▼ en "Tipos…")
            orden_t = {t["nombre"]: n for n, t in enumerate(cfg_plan.get("tipos") or [])}
            mejor = sorted(listos, key=lambda i: (o(i), orden_t.get(i["obj"].get("tipo"), 999)))[0]
            empatan = [i for i in listos if o(i)[:4] == o(mejor)[:4]]
            grupo = min(orden_t.get(i["obj"].get("tipo"), 999) for i in empatan)
            listos = [i for i in listos if orden_t.get(i["obj"].get("tipo"), 999) == grupo]
        it = sorted(listos, key=o)[0]
        x = it["obj"]
        dur = dur_de(it)
        su = setup_def if x.get("setup") in (None, "") else int(x["setup"])
        if not filas or filas[-1].get("pausa"):  # después de una pausa no hace falta setup
            su = 0 if x.get("setup") in (None, "") else su
        imp_t = imp_de(it, dur)
        junto = [hechos[d["key"]] for d in deps(it) if d.get("modo") == "junto" and d["key"] in hechos]
        despues = [hechos[d["key"]] for d in deps(it) if d.get("modo") != "junto"
                   and d["key"] in hechos]
        if junto:
            ini_tarea = max(f["ini"] for f in junto)
            ini_setup = ini_tarea - su
        else:
            ini_setup = max([cursor] + [f["fin"] for f in despues])
            ini_tarea = ini_setup + su
            if cursor_antes is not None and av(it) > 0 and not despues:
                # a medias: lo hecho queda antes de ahora y lo que falta, después
                ini_tarea = max(cursor_antes + su, piso - dur * av(it) / 100)
                ini_setup = ini_tarea - su
                cursor_antes = None
        fila = {"key": it["key"], "it": it, "setup": su, "ini_setup": ini_setup, "ini": ini_tarea,
                "fin_tarea": ini_tarea + dur, "fin": ini_tarea + dur + imp_t, "imprev": imp_t,
                "dur": dur, "valor": int(x.get("imp") or 2) * int(x.get("urg") or 2),
                "orden": n_tarea + 1}
        if it["key"] == ec.get("key") and not x.get("hecha") and piso is not None:
            fila["en_curso"] = True
            fila["av_impl"] = av(it)   # avance contando el tiempo que lleva

        def proximo_bloque():
            for b in bloques:
                if espera(b):
                    b["esperaba"] = True
                else:
                    return b
            return None
        prox = proximo_bloque()
        if (x.get("partir") or any(p.get("corta") for p in fijas)) and not junto:
            # se puede partir: lo que tiene hora fija la corta y sigue después
            # (o una pausa con hora marcada "corta la tarea en curso", como el almuerzo)
            partes, t, resto, corto = [], ini_tarea, dur, False
            while True:
                cortes = []
                if fijas and (x.get("partir") or fijas[0].get("corta")):
                    cortes.append((hora_min(fijas[0]), "p"))
                if prox and x.get("partir"):
                    cortes.append((prox["B0"], "b"))
                c = min(cortes) if cortes else None
                if c is None or t + resto <= c[0] + 0.5:
                    break   # entra (si se pasa, es solo por los imprevistos: no se corta)
                if c[0] - t >= 5:   # un pedazo antes del corte
                    partes.append({"key": f"{it['key']}#{len(partes) + 1}", "it": it,
                                   "setup": su if not partes else 0,
                                   "ini_setup": (ini_setup if not partes else t), "ini": t,
                                   "fin_tarea": c[0], "fin": c[0], "imprev": 0, "dur": c[0] - t,
                                   "valor": fila["valor"], "orden": None, "parte": True,
                                   "bloque": "parte"})
                    resto -= c[0] - t
                cursor = max(cursor, c[0] if partes else cursor)
                if c[1] == "p":
                    poner_pausa(fijas.pop(0), max(cursor, c[0]))
                else:
                    meter_bloque(prox)
                corto = True
                t = max(cursor, t)
                prox = proximo_bloque()
            if corto and not partes:
                continue   # el corte vino antes de empezar: se vuelve a elegir
            if partes:
                filas.extend(partes)
                fila.update({"setup": 0, "ini_setup": t, "ini": t, "fin_tarea": t + resto,
                             "fin": t + resto + imp_t, "dur": resto, "parte": True,
                             "partes": len(partes) + 1})
                for n, pa in enumerate(partes):
                    pa["partes"] = len(partes) + 1
                    pa["n_parte"] = n + 1
                fila["n_parte"] = len(partes) + 1
                prox = None   # lo que queda ya entra antes del próximo corte
        if fijas and fijas[0].get("corta"):
            # el trabajo entra antes de una pausa "en punto" y solo se pasan los imprevistos:
            # se achican, así la pausa empieza a su hora
            h_c = hora_min(fijas[0])
            if fila["fin_tarea"] <= h_c + 0.5 < fila["fin"]:
                fila["imprev"] = max(0, h_c - fila["fin_tarea"])
                fila["fin"] = max(fila["fin_tarea"], h_c)
        if prox and fila["fin"] > prox["B0"] + 0.5 and ini_setup < prox["fin"]:
            meter_bloque(prox)   # no entra antes del hito: primero el hito y lo suyo
            continue
        pendientes.remove(it)
        n_tarea += 1
        hechos[it["key"]] = fila
        filas.append(fila)
        cursor = max(cursor, fila["fin"])
        for p in tras.pop(it["key"], []):
            poner_pausa(p, cursor)
    # lo que queda con hora (pausas e hitos/barras fijas), en orden; una tarea que se estira
    # hasta un hito se ubica antes, así el almuerzo la corta en vez de quedar suelto
    while fijas:
        if bloques and hora_min(fijas[0]) > cursor + 0.5 and (
                bloques[0]["elasticos"] or bloques[0]["B0"] <= hora_min(fijas[0])):
            meter_bloque()
        else:
            p = fijas.pop(0)
            poner_pausa(p, hora_min(p) if p.get("clase") == "espontanea"
                        else max(cursor, hora_min(p)))
    for lst in tras.values():  # "después de" una tarea que ya no está en el plan
        for p in lst:
            poner_pausa(p, cursor)
    while bloques:
        meter_bloque()
    filas.sort(key=lambda f: round(f["ini_setup"], 3))   # estable: los empates quedan igual
    n, num = 0, {}
    for f in filas:  # números de orden según como quedó en el tiempo
        if not f.get("pausa"):
            if f["it"]["key"] not in num:   # las partes de una tarea llevan el mismo número
                n += 1
                num[f["it"]["key"]] = n
            f["orden"] = num[f["it"]["key"]]
    for f in filas:   # pausas con hora que quedaron más tarde: aviso ⚠
        o_ = f["it"]["obj"]
        if f.get("pausa") and not f.get("libre") and not f.get("hito") and not f.get("bloque") \
                and not f.get("sigue") and o_.get("hora") and o_.get("clase") != "espontanea" and not o_.get("despues"):
            hp = hora_min(o_)
            if hp is not None and f["ini"] > hp + 0.5:
                f["corrida"] = f["ini"] - hp
    # "termina cuando empieza X" que igual se pasa de X: aviso ⚠
    fila_de = {f["key"]: f for f in filas}
    for f in filas:
        if f.get("pausa") or f.get("hito"):
            continue
        k_h = hasta(f["it"])
        g = fila_de.get(k_h)
        if g is not None and g is not f and f["fin_tarea"] > g["ini"] + 0.5 and \
                f["ini"] < g["ini"] + 60 * 6 and not f.get("corrida"):
            f["corrida"] = f["fin_tarea"] - g["ini"]
            f["pasa_de"] = (g["it"]["obj"].get("texto") or "?", g["ini"])
    cursor = max([cursor] + [f["fin"] for f in filas])
    tareas_f = [f for f in filas if not f.get("pausa")]
    info = {"inicio": inicio, "prep": prep, "fin": cursor,
            "imprev": sum(f.get("imprev") or 0 for f in filas if not f.get("pausa")),
            "setup": sum(f["setup"] for f in tareas_f), "tareas": sum(f["dur"] for f in tareas_f),
            "pausas": sum(f["dur"] for f in filas if f.get("pausa")
                          and f["it"]["obj"].get("clase") not in ("traslado", "libre", "espontanea")
                          and not f.get("hito")),
            "libre": sum(f["dur"] for f in filas if f.get("libre")),
            "traslados": sum(f["dur"] for f in filas if f.get("pausa")
                             and f["it"]["obj"].get("clase") == "traslado"),
            "espontaneas": sum(f["dur"] for f in filas if f.get("pausa")
                               and f["it"]["obj"].get("clase") == "espontanea"),
            "n": len({f["it"]["key"] for f in tareas_f})}
    if piso is not None and piso >= inicio + prep:
        # reorganizado después del arranque: la preparación ya pasó; no se muestra y el
        # Gantt empieza en lo primero que hay (lo hecho, o ahora)
        info["prep"] = 0
        info["inicio"] = min([piso] + [f["ini_setup"] for f in filas])
    return filas, info


def calcular_plan_libre(items, cfg_plan, pausas=(), orden=None, hitos=(), fijas_t=None):
    """Como calcular_plan, pero las tareas de duración LIBRE se achican o se estiran (todas en
    la misma proporción) para que lo de antes del primer hito entre justo: sin llegar tarde,
    sin pasar tareas a después del hito y sin dejar tiempo libre."""
    libres = [it["key"] for it in items if it["obj"].get("libre") and not it["obj"].get("hecha")]
    args = (items, cfg_plan, pausas, orden, hitos, fijas_t)
    base = calcular_plan(*args)
    horas = []
    for h in hitos or ():
        try:
            hh, _, mm = str(h.get("hora") or "").partition(":")
            horas.append(int(hh) * 60 + int(mm or 0))
        except ValueError:
            pass
    if not libres or not horas:
        return base
    hm = min(horas)

    def puntaje(res):
        filas = res[0]
        tarde = max([f.get("tarde", 0) for f in filas if f.get("hito")] or [0])
        despues = sum(f["dur"] for f in filas if not f.get("bloque") and not f.get("hito")
                      and not f.get("libre") and f["ini"] >= hm - 0.5)
        libre = sum(f["dur"] for f in filas if f.get("libre") and f["fin"] <= hm + 0.5)
        corrida = 0   # pausas con hora (el almuerzo) que quedaron más tarde de su hora
        for f in filas:
            if f.get("pausa") and not f.get("libre") and not f.get("hito"):
                o_ = f["it"]["obj"]
                if o_.get("hora") and not o_.get("despues"):
                    try:
                        hh, _, mm = str(o_["hora"]).partition(":")
                        corrida += max(0, f["ini"] - (int(hh) * 60 + int(mm or 0)))
                    except ValueError:
                        pass
        return round(tarde / 5), round(despues / 5), round(corrida / 5), round(libre / 5)
    mejor, p_mejor, f_mejor = base, puntaje(base), 1.0
    for n in range(5, 301, 5):   # de 5 % a 300 %
        f = n / 100
        res = calcular_plan(*args, escala={k: f for k in libres})
        p = puntaje(res)
        if (p, abs(f - 1)) < (p_mejor, abs(f_mejor - 1)):
            mejor, p_mejor, f_mejor = res, p, f
    if f_mejor != 1.0:
        for fl in mejor[0]:
            if not fl.get("pausa") and fl["it"]["key"] in libres:
                fl["dur_orig"] = int(fl["it"]["obj"].get("dur") or 30)
        mejor[1]["escala_libre"] = f_mejor
    return mejor


def colores_pausa(p):
    """(texto, borde, relleno, fondo ficha): gris para pausas, rojito suave para traslados."""
    if p.get("clase") == "traslado":
        return "#d9a3a3", "#a65e5e", "#5c3434", "#24191a"
    if p.get("clase") == "espontanea":   # algo que surgió: rojo
        return "#ff9b9b", "#d24a4a", "#8c2a2a", "#2c1515"
    if p.get("clase") == "libre":
        return "#6f6f6f", "#3e3e3e", "#1c1c1c", "#131313"
    if p.get("clase") == "hito":
        return "#F2CC60", "#C9A227", "#6e5a1c", "#272110"
    return "#888888", "#666666", "#3a3a3a", "#1a1a1a"


def texto_sobre(color):
    """Negro o blanco según qué se lea mejor sobre ese color."""
    try:
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    except (ValueError, TypeError):
        return "white"
    return "#111111" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "white"


def frac_h(m):
    """Duración en cuartos de hora: '1/2 h', '1 1/4 h'; si no da justo, '≈ 1 3/4 h'."""
    m = int(round(m))
    if m % 15 == 0 or m < 8:
        return fmt_horas(m) if m % 15 == 0 else f"{m} min"
    return "≈ " + fmt_horas(max(15, round(m / 15) * 15))


def mezclar(c1, c2, t):
    """Color entre c1 y c2 (t = 0 → c1, t = 1 → c2)."""
    try:
        a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    except (ValueError, TypeError):
        return c1
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def marcar_hecha(o, valor=True):
    """Tilda / destilda y anota a qué hora se terminó (para ubicarla en el plan del día)."""
    o["hecha"] = bool(valor)
    if valor:
        o["hecha_hora"] = datetime.now().isoformat(timespec="minutes")
    else:
        o.pop("hecha_hora", None)


def hhmm(minutos):
    m = int(round(minutos))
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def hora_a_min(txt):
    """'13:30', '13.30', '13 30', '1330', '9' → minutos desde la medianoche (o None)."""
    t = str(txt or "").strip().lower().replace("hs", "").replace("h", ":").strip().rstrip(":")
    m = re.fullmatch(r"(\d{1,2})(?:\s*[:.,\s]\s*(\d{1,2}))?", t) or re.fullmatch(r"(\d{1,2})(\d{2})", t)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mi > 59:
        return None
    return h * 60 + mi


def items_plan(app):
    """Lo que está en el plan de hoy: tareas del widget e ítems de la lista diaria."""
    hoy = date.today().isoformat()
    out = []
    cats = app.cfg["categorias"]
    for t in app.tareas:
        if t.get("plan") == hoy:
            out.append({"key": f"t{t['id']}", "obj": t, "clase": "t",
                        "color": cats[t.get("cat", 0) % len(cats)]["color"]})
    for it in app.diario.get(hoy, {}).get("items", []):
        if it.get("plan") == hoy and not it.get("paso"):
            out.append({"key": f"d{it['id']}", "obj": it, "clase": "d",
                        "color": app.cfg.get("diario_color", COLOR_DIA)})
    for x in out:
        x["obj"].setdefault("sigla", sigla_auto(x["obj"]["texto"]))
    return out


def plan_hoy(app, en_curso=True):
    """El plan de hoy calculado igual que en la ventana del plan (aunque esté cerrada).
    En automático, la tarea en curso cuenta como avance el tiempo que lleva (ver en_curso)."""
    dia = app.diario.get(date.today().isoformat(), {})
    cfgp = json.loads(json.dumps(PLAN_DEF))
    cfgp.update(app.cfg.get("plan") or {})
    desde = dia.get("desde")
    if cfgp.get("reorg_auto"):
        n_ = datetime.now()
        desde = hhmm(n_.hour * 60 + n_.minute)
        if en_curso:
            actualizar_en_curso(app)
    extra = {"desde": desde}
    if cfgp.get("reorg_auto") and en_curso and dia.get("en_curso"):
        extra["en_curso"] = dia["en_curso"]
    orden = dia.get("orden") if isinstance(dia.get("orden"), list) and dia.get("orden") else None
    return calcular_plan_libre(items_plan(app), dict(cfgp, **extra), dia.get("pausas", []),
                               orden, dia.get("hitos", []), dia.get("fijas", {}))


def actualizar_en_curso(app):
    """Modo automático: anota qué tarea estás haciendo y desde cuándo (la que el plan pone
    ahora). Así el tiempo que pasa cuenta como avance y no hace falta ir cargándolo: la tarea
    no vuelve a empezar desde ahora cada minuto. Cambia cuando la tildás (pasa a la siguiente)."""
    hoy = date.today().isoformat()
    dia = app.diario.get(hoy)
    if dia is None:
        return
    ec = dia.get("en_curso")
    por = {i["key"]: i for i in items_plan(app)}
    if ec and ec.get("key") in por and not por[ec["key"]]["obj"].get("hecha"):
        return   # sigue la misma
    filas, _ = plan_hoy(app, en_curso=False)
    n = datetime.now()
    ahora = n.hour * 60 + n.minute
    cand = next((f for f in filas if not f.get("pausa") and not f["it"]["obj"].get("hecha")
                 and f["ini_setup"] <= ahora + 0.5 < f["fin"]), None)
    nuevo = {"key": cand["it"]["key"], "ini": hhmm(ahora)} if cand else None
    if nuevo != ec:
        if nuevo:
            dia["en_curso"] = nuevo
        else:
            dia.pop("en_curso", None)


class PlanVentana:
    W, H, GAP = 118, 62, 30   # fichas

    def __init__(self, app):
        self.app = app
        self.vista = "fichas"
        self.ver_ref = True
        a = app
        if "plan" not in a.cfg or not isinstance(a.cfg["plan"], dict):
            a.cfg["plan"] = json.loads(json.dumps(PLAN_DEF))
        for k, v in PLAN_DEF.items():
            a.cfg["plan"].setdefault(k, json.loads(json.dumps(v)))
        self.migrar_tipos()
        self.top = tk.Toplevel(a.win, bg=BG)
        self.top.title("Plan del día")
        self.top.attributes("-topmost", a.cfg["topmost"])
        geo = a.cfg.get("plan_geo") or "1120x580"
        self.top.geometry(geo)
        self.top.minsize(520, 300)
        self.top.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.top.bind("<Escape>", lambda e: self.borrar_medida() if self.medida else self.cerrar())
        # deshacer / rehacer (Ctrl+Z / Ctrl+Y)
        self.deshacer_pila, self.rehacer_pila, self.estado = [], [], None
        for sec in ("<Control-z>", "<Control-Z>"):
            self.top.bind(sec, lambda e: self.deshacer())
        for sec in ("<Control-y>", "<Control-Y>", "<Control-Shift-Z>"):
            self.top.bind(sec, lambda e: self.rehacer())

        # barra superior
        bar = tk.Frame(self.top, bg=BG2, padx=8, pady=6)
        bar.pack(fill="x")
        # lo de la derecha se empaqueta primero: si falta ancho se recortan los campos, no esto
        der = tk.Frame(bar, bg=BG2)
        der.pack(side="right")
        self.b_fichas = tk.Label(bar, text="  Fichas  ", font=(FUENTE, 10, "bold"), cursor="hand2")
        self.b_gantt = tk.Label(bar, text="  Gantt  ", font=(FUENTE, 10, "bold"), cursor="hand2")
        self.b_fichas.pack(side="left")
        self.b_gantt.pack(side="left", padx=(2, 14))
        self.b_fichas.bind("<Button-1>", lambda e: self.cambiar_vista("fichas"))
        self.b_gantt.bind("<Button-1>", lambda e: self.cambiar_vista("gantt"))

        # campos de tiempo: en la misma fila si entran; si no, bajan a una segunda fila
        fila2 = tk.Frame(self.top, bg=BG2, padx=8)
        campos = tk.Frame(self.top, bg=BG2)
        self.entradas = {}

        def campo(txt, clave, ancho, sufijo=""):
            tk.Label(campos, text=txt, bg=BG2, fg="#bbbbbb", font=(FUENTE, 9)).pack(side="left")
            e = tk.Entry(campos, width=ancho, bg=BG3, fg="white", insertbackground="white",
                         relief="flat", font=(FUENTE, 9), justify="center")
            v0 = a.cfg["plan"].get(clave, PLAN_DEF.get(clave, ""))
            e.insert(0, (f"{v0:g}" if isinstance(v0, float) else str(v0)))
            e.pack(side="left", padx=(3, 2), ipady=2)
            e.bind("<Return>", lambda ev: self.leer_campos())
            e.bind("<FocusOut>", lambda ev: self.leer_campos())
            self.entradas[clave] = e
            lb = None
            if sufijo:
                lb = tk.Label(campos, text=sufijo, bg=BG2, fg=GRIS, font=(FUENTE, 8))
                lb.pack(side="left")
            tk.Label(campos, text="  ", bg=BG2).pack(side="left")
            return lb
        campo("Arranque", "inicio", 6)
        a.boton(campos, "ahora", self.desde_ahora, bg=BG3, tam=8).pack(side="left", padx=(0, 10))
        self.b_reorg = a.boton(campos, "⟳ Reorganizar desde ahora", self.reorganizar, bg="#1f4f5c",
                               hover="#2a6878", tam=8)
        self.b_reorg.pack(side="left", padx=(0, 2))
        self.b_quitar = a.boton(campos, "✕", lambda: self.reorganizar(quitar=True), bg=BG3,
                                hover="#7a2a2a", tam=8)
        self.v_auto = tk.BooleanVar(value=bool(a.cfg["plan"].get("reorg_auto")))

        def auto():
            if not self.v_auto.get():
                self.guardar_en_curso()
            a.cfg["plan"]["reorg_auto"] = self.v_auto.get()
            if not self.v_auto.get():   # al apagarlo queda reorganizado en este minuto
                self.reorganizar()
            a.guardar_config()
            self.dibujar()
        self.chk_auto = tk.Checkbutton(campos, text="auto", variable=self.v_auto, command=auto,
                                       bg=BG2, fg="#bbbbbb", selectcolor=BG3,
                                       activebackground=BG2, activeforeground="white",
                                       font=(FUENTE, 8))
        self.chk_auto.pack(side="left", padx=(0, 10), after=self.b_reorg)
        self.top.after(60000, self.cada_minuto)
        self.lbl_imp = campo("Imprevistos", "imprev_pct", 4, "%")
        campo("Setup", "setup", 3, "min")
        campo("Preparación", "preparacion", 3, "min")

        campos.pack(in_=bar, side="left")
        campos.lift()
        self._dos_filas = False

        def acomodar(e=None):
            self.top.update_idletasks()
            necesita = (self.b_fichas.winfo_reqwidth() + self.b_gantt.winfo_reqwidth() + 16 +
                        campos.winfo_reqwidth() + der.winfo_reqwidth() + 30)
            dos = self.top.winfo_width() < necesita
            if dos != self._dos_filas:
                self._dos_filas = dos
                campos.pack_forget()
                if dos:
                    fila2.pack(fill="x", after=bar)
                    campos.pack(in_=fila2, side="left", pady=(0, 6))
                else:
                    fila2.pack_forget()
                    campos.pack(in_=bar, side="left")
                campos.lift()
        self.top.bind("<Configure>", lambda e: acomodar() if e.widget is self.top else None,
                      add="+")

        a.boton(der, "Tipos…", self.editar_tipos, bg=BG3, tam=9).pack(side="right")
        self.b_guard = a.boton(der, "Guardados ▾", self.menu_guardados, bg=BG3, tam=9)
        self.b_guard.pack(side="right", padx=(0, 6))
        a.boton(der, "↶", lambda: self.deshacer(), bg=BG3, tam=10).pack(side="right",
                                                                          padx=(0, 6))
        self.b_auto = a.boton(der, "↺ Orden automático", lambda: self.poner_orden(None),
                              bg="#6b4a12", hover="#8a6018", tam=9)
        self.v_agrupar = tk.BooleanVar(value=bool(a.cfg["plan"].get("agrupar")))

        def agrupar():
            self.cfgp["agrupar"] = self.v_agrupar.get()
            self.app.guardar_config()
            self.dibujar()
        tk.Checkbutton(der, text="Agrupar por tipo", variable=self.v_agrupar, command=agrupar,
                       bg=BG2, fg="#bbbbbb", selectcolor=BG3, activebackground=BG2,
                       activeforeground="white", font=(FUENTE, 9)).pack(side="right", padx=6)
        a.boton(der, "+ Pausa", lambda: self.editar_pausa(), bg="#444444", hover="#555555",
                tam=9).pack(side="right")
        a.boton(der, "+ Hito", lambda: self.editar_hito(), bg="#6e5a1c", hover="#8c7424",
                tam=9).pack(side="right", padx=(0, 6))
        a.boton(der, "+ Traslado", lambda: self.editar_pausa(clase="traslado"), bg="#6b3a3a",
                hover="#8a4a4a", tam=9).pack(side="right", padx=(0, 6))
        a.boton(der, "+ Surgió", lambda: self.editar_pausa(clase="espontanea"), bg="#8c2a2a",
                hover="#a83636", tam=9).pack(side="right", padx=(0, 6))
        a.boton(der, "+ Tareas", self.elegir_tareas, bg="#245c34", hover="#2f7a45",
                tam=9).pack(side="right", padx=6)

        # pie: resumen / ayuda
        self.pie = tk.Label(self.top, text="", bg=BG2, fg="#bbbbbb", font=(FUENTE, 9),
                            anchor="w", padx=10, pady=4)
        self.pie.pack(side="bottom", fill="x")

        cuerpo = tk.Frame(self.top, bg=BG)
        cuerpo.pack(fill="both", expand=True)
        # franja de alarma (traslado / hito cerca): aunque el plan tape el cartel, se ve acá
        self.cuerpo_p = cuerpo
        self.f_cuenta = tk.Frame(self.top, bg=NARANJA, padx=10, pady=4)
        self.l_cuenta = tk.Label(self.f_cuenta, text="", bg=NARANJA, fg="#111111",
                                 font=(FUENTE, 12, "bold"), anchor="w")
        self.l_cuenta.pack(side="left", fill="x", expand=True)
        self.b_cuenta = a.boton(self.f_cuenta, "Listo", lambda: None, bg="#245c34",
                                hover="#2f7a45", tam=9)
        self.b_cuenta.pack(side="right")
        self.ref = tk.Frame(cuerpo, bg=BG2, width=230)
        self.ref_lienzo = tk.Canvas(self.ref, bg=BG2, highlightthickness=0, width=230)
        self.ref_lienzo.pack(fill="both", expand=True)
        # con las referencias ocultas queda una pestañita a la derecha para volver a mostrarlas
        self.ref_tira = tk.Label(cuerpo, text="◂\n\n" + "\n".join("Referencias"), bg=BG2,
                                 fg="#bbbbbb", font=(FUENTE, 8, "bold"), cursor="hand2",
                                 padx=5, pady=10, anchor="n")
        self.ref_tira.bind("<Button-1>", lambda e: self.alternar_ref())
        self.ref_tira.bind("<Enter>", lambda e: self.ref_tira.configure(fg="white", bg=BG3))
        self.ref_tira.bind("<Leave>", lambda e: self.ref_tira.configure(fg="#bbbbbb", bg=BG2))
        self.lienzo = tk.Canvas(cuerpo, bg=BG, highlightthickness=0)
        self.lienzo.pack(side="left", fill="both", expand=True)
        self.lienzo.bind("<Configure>", lambda e: self.dibujar())
        self.lienzo.bind("<Motion>", self.mover_mouse)
        self.lienzo.bind("<Leave>", lambda e: self.lienzo.delete("reloj"))
        self.lienzo.bind("<Double-Button-1>", self.doble_clic)
        self.lienzo.bind("<Button-3>", self.clic_derecho)
        self.lienzo.bind("<Button-1>", self.clic)
        self.lienzo.bind("<B1-Motion>", self.arrastrar)
        self.lienzo.bind("<ButtonRelease-1>", self.soltar)
        # medir: Ctrl+clic en un punto y Ctrl+clic en otro (o Ctrl+arrastrar)
        self.lienzo.bind("<Control-Button-1>", self.medir_clic)
        self.lienzo.bind("<Control-B1-Motion>", self.medir_arrastrar)
        self.lienzo.bind("<Control-ButtonRelease-1>", lambda e: "break")
        self.medida = None   # [minuto A, minuto B o None, y]
        self._arr = None
        self.zonas = []   # (x1, y1, x2, y2, key)
        self.cambiar_vista(a.cfg.get("plan_vista", "fichas"))

    def migrar_tipos(self):
        """Una sola vez: 'Estudio / compu' pasa a 'Trabajo en compu' y se suman Estudio y
        Organización."""
        cp = self.app.cfg["plan"]
        if cp.get("tipos_v2"):
            return
        tipos = cp.setdefault("tipos", [])
        nombres = {t["nombre"] for t in tipos}
        viejo, nuevo = "Estudio / compu", "Trabajo en compu"
        if viejo in nombres and nuevo not in nombres:
            for t in tipos:
                if t["nombre"] == viejo:
                    t["nombre"] = nuevo
            objs = list(self.app.tareas) + [i for dd in self.app.diario.values()
                                            for i in dd.get("items", [])]
            cambio = False
            for o in objs:
                if o.get("tipo") == viejo:
                    o["tipo"] = nuevo
                    cambio = True
            if cambio:
                self.app.guardar_tareas()
        nombres = {t["nombre"] for t in tipos}
        pos = next((n + 1 for n, t in enumerate(tipos) if t["nombre"] == nuevo), len(tipos))
        for nom, marco in (("Organización", "carpeta"), ("Estudio", "doble")):
            if nom not in nombres:
                tipos.insert(pos, {"nombre": nom, "marco": marco})
        cp["tipos_v2"] = True
        self.app.guardar_config()

    # ---------- planes guardados (3 lugares) ----------
    CLAVES_GUARD = ("inicio", "imprevistos", "imprev_pct", "setup", "preparacion", "agrupar")

    def guardados(self):
        g = self.app.cfg.get("plan_guardados")
        if not isinstance(g, list) or len(g) != 3:
            g = (list(g) if isinstance(g, list) else [])[:3]
            g += [None] * (3 - len(g))
        return g

    def menu_guardados(self):
        m = self.app.menu()
        g = self.guardados()
        m.add_command(label="Cargar:", state="disabled")
        for n, gg in enumerate(g):
            m.add_command(label=f"   {n + 1}.  {gg['nombre']}" if gg else f"   {n + 1}.  (vacío)",
                          state="normal" if gg else "disabled",
                          command=lambda n=n: self.cargar_plan(n))
        m.add_separator()
        sub = self.app.menu()
        for n, gg in enumerate(g):
            sub.add_command(label=f"{n + 1}.  " + (f"{gg['nombre']}  (reemplazar)" if gg
                                                   else "(vacío)"),
                            command=lambda n=n: self.guardar_plan(n))
        m.add_cascade(label="Guardar el plan de hoy en", menu=sub)
        if any(g):
            sub2 = self.app.menu()
            for n, gg in enumerate(g):
                if gg:
                    sub2.add_command(label=f"{n + 1}.  {gg['nombre']}", foreground=ROJO,
                                     command=lambda n=n: self.borrar_plan(n))
            m.add_cascade(label="Borrar", menu=sub2)
        b = self.b_guard
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def guardar_plan(self, n):
        a = self.app
        self.leer_campos()
        g = self.guardados()
        d = a.dialogo("Guardar plan")
        d.attributes("-topmost", True)
        d.transient(self.top)
        a.lbl(d, f"Nombre para el lugar {n + 1}").grid(row=0, column=0, sticky="w")
        e = a.ent(d, (g[n] or {}).get("nombre") or ["Día de trabajo", "Día de partido",
                                                     "Fin de semana"][n], 24)
        e.grid(row=1, column=0, sticky="w", ipady=2, pady=4)
        a.lbl(d, "Guarda: arranque, imprevistos, setup, preparación, agrupar,\n"
                 "las tareas del plan, las pausas, los traslados y los hitos.").grid(
            row=2, column=0, sticky="w")
        hora_de = {f["key"]: f["ini"] for f in getattr(self, "filas", [])}

        def ok(ev=None):
            tareas = []
            for i in self.items():
                tareas.append({"key": i["key"], "texto": i["obj"]["texto"]})
            pausas = []
            for p in self.pausas():
                q = json.loads(json.dumps(p))
                k = f"p{p.get('id')}"
                if k in hora_de:
                    q["_hora"] = hhmm(hora_de[k])
                pausas.append(q)
            g[n] = {"nombre": e.get().strip() or f"Plan {n + 1}",
                    "cfg": {k: self.cfgp.get(k) for k in self.CLAVES_GUARD},
                    "tareas": tareas, "pausas": pausas,
                    "hitos": json.loads(json.dumps(self.hitos()))}
            a.cfg["plan_guardados"] = g
            a.guardar_config()
            d.destroy()
            self.pie.configure(text=f"Guardado en {n + 1}: {g[n]['nombre']}", fg="#4FD1C5")
        fb = tk.Frame(d, bg=BG)
        fb.grid(row=3, column=0, sticky="e", pady=(12, 0))
        a.boton(fb, "Guardar", ok, bg="#245c34", hover="#2f7a45").pack(side="right")
        a.boton(fb, "Cancelar", d.destroy, bg=BG3).pack(side="right", padx=6)
        d.bind("<Return>", ok)
        e.focus_force()
        e.select_range(0, "end")

    def borrar_plan(self, n):
        g = self.guardados()
        g[n] = None
        self.app.cfg["plan_guardados"] = g
        self.app.guardar_config()

    def cargar_plan(self, n):
        a = self.app
        gg = self.guardados()[n]
        if not gg:
            return
        hoy = date.today().isoformat()
        if (self.pausas() or self.hitos()) and not messagebox.askyesno(
                "Cargar plan", f"Cargar «{gg['nombre']}»?\n\nReemplaza las pausas, traslados "
                "e hitos de hoy. Las tareas del plan se suman a las que ya están.",
                parent=self.top):
            return
        for k in self.CLAVES_GUARD:
            if k in gg.get("cfg", {}):
                self.cfgp[k] = gg["cfg"][k]
                if k in self.entradas:
                    self.entradas[k].delete(0, "end")
                    self.entradas[k].insert(0, str(gg["cfg"][k]))
        self.v_agrupar.set(bool(self.cfgp.get("agrupar")))
        # tareas: las importantes por id; las del día, por el texto (cada día son otras)
        claves = {}
        dia = a.diario.setdefault(hoy, {"items": []})
        for t in gg.get("tareas", []):
            obj = None
            if t["key"].startswith("t"):
                obj = next((x for x in a.tareas if f"t{x['id']}" == t["key"]), None) or \
                    next((x for x in a.tareas if x["texto"] == t["texto"] and not x.get("hecha")),
                         None)
            if obj is None:
                obj = next((x for x in dia.get("items", []) if x["texto"] == t["texto"]
                            and not x.get("paso")), None)
            if obj is None or obj.get("hecha"):
                continue
            obj["plan"] = hoy
            obj.setdefault("sigla", sigla_auto(obj["texto"]))
            claves[t["key"]] = ("t" if obj in a.tareas else "d") + str(obj["id"])
        # pausas y traslados con ids nuevos
        pausas = []
        for p in gg.get("pausas", []):
            q = json.loads(json.dumps(p))
            viejo = f"p{q.get('id')}"
            q["id"] = a.nuevo_id()
            claves[viejo] = f"p{q['id']}"
            if q.get("despues"):
                if q["despues"] in claves:
                    q["despues"] = claves[q["despues"]]
                else:   # esa tarea hoy no está: a la hora que tenía
                    q.pop("despues")
                    q["hora"] = q.get("_hora") or q.get("hora") or "13:00"
            q.pop("_hora", None)
            pausas.append(q)
        hitos = []
        for h in gg.get("hitos", []):
            q = json.loads(json.dumps(h))
            viejo = f"h{q.get('id')}"
            q["id"] = a.nuevo_id()
            claves[viejo] = f"h{q['id']}"
            q["antes"] = [claves[k] for k in q.get("antes") or [] if k in claves]
            hitos.append(q)
        # dependencias "termina cuando empieza" de las tareas apuntan a las pausas nuevas
        for x in list(a.tareas) + dia.get("items", []):
            if x.get("plan") == hoy:
                for dd in x.get("deps") or []:
                    if dd.get("key") in claves and dd["key"][0] in "ph":
                        dd["key"] = claves[dd["key"]]
        dia["pausas"] = pausas
        dia["hitos"] = hitos
        dia.pop("fijas", None)
        dia.pop("orden", None)
        a.guardar_config()
        self.guardar()
        self.pie.configure(text=f"Cargado: {gg['nombre']}", fg="#4FD1C5")

    # ---------- orden a mano ----------
    def orden(self):
        o = self.app.diario.get(date.today().isoformat(), {}).get("orden")
        return o if isinstance(o, list) and o else None

    def poner_orden(self, claves):
        dia = self.app.diario.setdefault(date.today().isoformat(), {"items": []})
        if claves:
            dia["orden"] = claves
        else:
            dia.pop("orden", None)
        self.guardar()

    def mover_a(self, key, idx):
        mov = lambda f: not f.get("pausa") and (f.get("fija") or not f.get("bloque"))
        claves = [f["key"] for f in self.filas if mov(f)]
        if key not in claves:
            return
        dia = self.app.diario.get(date.today().isoformat(), {})
        if key in (dia.get("fijas") or {}):   # al moverla de lugar deja de tener hora fija
            dia["fijas"] = {k: v for k, v in dia["fijas"].items() if k != key}
        claves.remove(key)
        idx = max(0, min(idx, len(claves)))
        claves.insert(idx, key)
        self.poner_orden(claves)
        # si una dependencia no lo deja ir ahí, avisar
        real = [f["key"] for f in self.filas if mov(f)]
        if key in real and real.index(key) != idx:
            f = next(f for f in self.filas if f["key"] == key)
            previas = [g["it"]["obj"].get("sigla") for g in self.filas
                       if g["key"] in real and real.index(g["key"]) < real.index(key)
                       and claves.index(g["key"]) > idx]
            self.pie.configure(text=f"{f['it']['obj'].get('sigla')} depende de "
                               f"{', '.join(previas) or 'otra tarea'}: "
                               f"{'van' if len(previas) > 1 else 'va'} antes, justo delante.",
                               fg=NARANJA)
            self.top.after(5000, lambda: self.pie.configure(fg="#bbbbbb"))

    def destino(self, e):
        """Lugar (índice entre las tareas) donde caería lo arrastrado + línea guía."""
        x, y = self.lienzo.canvasx(e.x), self.lienzo.canvasy(e.y)
        rect = {k: (x1, y1, x2, y2) for x1, y1, x2, y2, k in self.zonas}
        otras = [f for f in self.filas if not f.get("pausa") and f["key"] != self._arr["f"]["key"]
                 and f["key"] in rect and (f.get("fija") or not f.get("bloque"))]
        if not otras:
            return 0, None
        if self.vista == "gantt":
            idx = sum(1 for f in otras if (rect[f["key"]][1] + rect[f["key"]][3]) / 2 < y)
            if idx < len(otras):
                yy = rect[otras[idx]["key"]][1]
            else:
                yy = rect[otras[-1]["key"]][3]
            x1, x2 = rect[otras[0]["key"]][0], rect[otras[0]["key"]][2]
            return idx, (x1, yy, x2, yy)
        # fichas: en orden de lectura (renglón y después columna)
        tops = sorted({r[1] for r in rect.values()})
        fila_de = lambda yy: max([n for n, t in enumerate(tops) if t - self.GAP / 2 <= yy] or [0])
        fc = fila_de(y)
        antes = lambda f: (fila_de(rect[f["key"]][1]) < fc or
                           (fila_de(rect[f["key"]][1]) == fc and
                            (rect[f["key"]][0] + rect[f["key"]][2]) / 2 < x))
        idx = sum(1 for f in otras if antes(f))
        if idx < len(otras):
            r = rect[otras[idx]["key"]]
            xx = r[0] - self.GAP / 2
        else:
            r = rect[otras[-1]["key"]]
            xx = r[2] + self.GAP / 2
        return idx, (xx, r[1] - 6, xx, r[3] + 6)

    # ---------- datos ----------
    @property
    def cfgp(self):
        return self.app.cfg["plan"]

    def items(self):
        return items_plan(self.app)

    def tipo_de(self, obj):
        return next((t for t in self.cfgp.get("tipos") or [] if t["nombre"] == obj.get("tipo")),
                    None)

    def guardar(self):
        self.app.guardar_tareas()
        self.app.render()   # redibuja también esta ventana
        try:   # la cuenta regresiva del widget sigue al plan nuevo
            self.app.revisar_cuentas()
        except Exception:
            log_error("Alarmas del plan:\n" + traceback.format_exc())

    # ---------- deshacer ----------
    def foto(self):
        """Estado del plan (tareas, día de hoy y ajustes del plan) sin las marcas de hora."""
        def limpio(o):
            if isinstance(o, dict):
                return {k: limpio(v) for k, v in o.items() if k != "mod"}
            if isinstance(o, list):
                return [limpio(v) for v in o]
            return o
        a = self.app
        return json.dumps({"tareas": limpio(a.tareas),
                           "dia": limpio(a.diario.get(date.today().isoformat())),
                           "plan": a.cfg.get("plan")}, sort_keys=True)

    def anotar(self):
        """Si algo cambió desde la última vez, guarda cómo estaba (para Ctrl+Z)."""
        f = self.foto()
        if self.estado is not None and f != self.estado:
            self.deshacer_pila.append(self.estado)
            del self.deshacer_pila[:-50]
            self.rehacer_pila.clear()
        self.estado = f

    def volver_a(self, f):
        a = self.app
        d = json.loads(f)
        a.tareas[:] = d["tareas"]
        hoy = date.today().isoformat()
        if d["dia"] is None:
            a.diario.pop(hoy, None)
        else:
            a.diario[hoy] = d["dia"]
        a.cfg["plan"] = d["plan"]
        for k, e in self.entradas.items():
            e.delete(0, "end")
            e.insert(0, str(d["plan"].get(k, "")))
        self.v_agrupar.set(bool(d["plan"].get("agrupar")))
        self.estado = f
        a.guardar_config()
        self.guardar()

    def deshacer(self):
        self.anotar()
        if not self.deshacer_pila:
            self.pie.configure(text="No hay nada para deshacer.", fg=GRIS)
            return
        self.rehacer_pila.append(self.estado)
        self.volver_a(self.deshacer_pila.pop())
        self.pie.configure(text="Deshecho (Ctrl+Y para rehacer).", fg="#4FD1C5")

    def rehacer(self):
        self.anotar()
        if not self.rehacer_pila:
            return
        self.deshacer_pila.append(self.estado)
        self.volver_a(self.rehacer_pila.pop())
        self.pie.configure(text="Rehecho.", fg="#4FD1C5")

    def leer_campos(self):
        p = self.cfgp
        for k, e in self.entradas.items():
            v = e.get().strip()
            if k == "inicio":
                try:
                    h, _, m = v.replace(".", ":").partition(":")
                    v = f"{int(h) % 24:02d}:{int(m or 0) % 60:02d}"
                except ValueError:
                    v = p.get("inicio", "09:00")
                e.delete(0, "end")
                e.insert(0, v)
            elif k == "imprev_pct":   # admite decimales (7,5)
                try:
                    v = max(0.0, round(float(v.replace(",", ".") or 0), 2))
                except ValueError:
                    v = p.get(k, 10)
            else:
                try:
                    v = max(0, int(float(v or 0)))
                except ValueError:
                    v = p.get(k, 0)
            p[k] = v
        self.app.guardar_config()
        self.dibujar()

    def cada_minuto(self):
        """Mueve la línea de ahora (y, en automático, lo pendiente) cada minuto."""
        try:
            if not self.top.winfo_exists():
                return
            if self._arr is None:   # no en medio de un arrastre
                self.dibujar()
        except tk.TclError:
            return
        self.top.after(60000, self.cada_minuto)

    def guardar_en_curso(self):
        """Al dejar el automático: lo que lleva la tarea en curso queda como su avance."""
        dia = self.app.diario.get(date.today().isoformat(), {})
        ec = dia.pop("en_curso", None)
        if not ec:
            return
        f = next((f for f in getattr(self, "filas", []) if not f.get("pausa")
                  and f["it"]["key"] == ec.get("key") and f.get("av_impl")), None)
        if f and not f["it"]["obj"].get("hecha"):
            pct = int(f["av_impl"])
            if pct > int(f["it"]["obj"].get("avance") or 0):
                f["it"]["obj"]["avance"] = pct

    def reorganizar(self, quitar=False):
        """Lo que no está hecho pasa a empezar desde ahora (✕: vuelve al plan desde el arranque)."""
        dia = self.app.diario.setdefault(date.today().isoformat(), {"items": []})
        if self.cfgp.get("reorg_auto"):   # con automático, el botón lo deja fijo en este minuto
            self.guardar_en_curso()
            self.app.cfg["plan"]["reorg_auto"] = False
            self.v_auto.set(False)
            self.app.guardar_config()
        if quitar:
            dia.pop("desde", None)
        else:
            n = datetime.now()
            dia["desde"] = hhmm(n.hour * 60 + n.minute)
        self.guardar()

    def desde_ahora(self):
        if any(i["obj"].get("hecha") or int(i["obj"].get("avance") or 0) > 0
               for i in self.items()):
            # el día ya empezó (hay cosas hechas): no se corre todo, se reorganiza lo que falta
            self.reorganizar()
            self.pie.configure(fg=NARANJA, text=(
                "Como ya hay tareas hechas, en vez de mover el arranque se reorganizó lo que "
                "falta desde ahora (lo hecho queda en su lugar)."))
            return
        n = datetime.now()
        m = (n.hour * 60 + n.minute + 4) // 5 * 5
        e = self.entradas["inicio"]
        e.delete(0, "end")
        e.insert(0, hhmm(m))
        self.leer_campos()

    def cambiar_vista(self, v):
        self.vista = v
        self.app.cfg["plan_vista"] = v
        for b, nombre in ((self.b_fichas, "fichas"), (self.b_gantt, "gantt")):
            sel = nombre == v
            b.configure(bg=COLOR_DIA if sel else BG3, fg="#111111" if sel else "white")
        self.dibujar()

    def cerrar(self):
        try:
            self.app.cfg["plan_geo"] = self.top.geometry()
            self.app.guardar_config()
        except tk.TclError:
            pass
        self.top.destroy()
        self.app.plan_win = None

    def pausas(self):
        return self.app.diario.get(date.today().isoformat(), {}).get("pausas", [])

    def hitos(self):
        return self.app.diario.get(date.today().isoformat(), {}).get("hitos", [])

    def fijas_t(self):
        """Horarios fijos de hoy (barras corridas con el mouse): {clave: 'HH:MM'}."""
        return self.app.diario.get(date.today().isoformat(), {}).get("fijas", {})

    def horas_de(self, key):
        """(empieza, termina) fijados a mano para hoy, como 'HH:MM' o None."""
        v = self.fijas_t().get(key)
        if isinstance(v, dict):
            return v.get("ini"), v.get("fin")
        return v, None

    def poner_horas(self, key, ini, fin):
        """Guarda la hora de comienzo y/o de fin de una tarea (None = automática)."""
        dia = self.app.diario.setdefault(date.today().isoformat(), {"items": []})
        fj = dict(dia.get("fijas") or {})
        if ini is None and fin is None:
            fj.pop(key, None)
        elif fin is None:
            fj[key] = ini
        else:
            fj[key] = {k: v for k, v in (("ini", ini), ("fin", fin)) if v}
        if fj:
            dia["fijas"] = fj
        else:
            dia.pop("fijas", None)
        self.guardar()

    def fijar(self, key, minutos, f=None):
        dia = self.app.diario.setdefault(date.today().isoformat(), {"items": []})
        fj = dict(dia.get("fijas") or {})
        ini_v, fin_v = self.horas_de(key)
        if minutos is None:
            fj.pop(key, None)
        elif fin_v and f is not None:   # tenía hora de fin: se corre todo junto
            delta = minutos - f["ini"]
            fin_n = hhmm(hora_a_min(fin_v) + delta)
            fj[key] = {"ini": hhmm(minutos), "fin": fin_n} if ini_v else {"fin": fin_n}
        else:
            fj[key] = hhmm(minutos)
        if fj:
            dia["fijas"] = fj
        else:
            dia.pop("fijas", None)
        self.guardar()

    def hito_de(self, key):
        return next((h for h in self.hitos() if key in (h.get("antes") or [])), None)

    def poner_antes(self, key, h):
        """Agrega 'key' a lo de antes del hito h (lo más lejos del hito, o sea más temprano)."""
        for o in self.hitos():
            if key in (o.get("antes") or []):
                o["antes"].remove(key)
        if h is not None:
            h.setdefault("antes", []).append(key)

    def campo_aviso(self, d, valor, fila):
        """Fila «Alarma: [10] min antes» de los diálogos de hito y pausa. Devuelve el Entry."""
        a = self.app
        a.lbl(d, "Alarma").grid(row=fila, column=0, sticky="w", pady=(8, 0))
        fa = tk.Frame(d, bg=BG)
        fa.grid(row=fila, column=1, columnspan=3, sticky="w", pady=(8, 0))
        e = a.ent(fa, str(valor or ""), 5)
        e.pack(side="left", ipady=2)
        a.lbl(fa, " min antes  ").pack(side="left")
        for m in (5, 10, 15, 30):
            a.boton(fa, str(m), lambda m=m: (e.delete(0, "end"), e.insert(0, str(m))),
                    bg=BG3, tam=8).pack(side="left", padx=(0, 3))
        a.boton(fa, "sin", lambda: e.delete(0, "end"), bg=BG3, tam=8).pack(side="left")
        tk.Label(d, text="(suena y avisa; en el widget queda la cuenta regresiva)", bg=BG,
                 fg=GRIS, font=(FUENTE, 8)).grid(row=fila + 1, column=1, columnspan=3,
                                                 sticky="w")
        return e

    @staticmethod
    def poner_aviso(o, txt):
        """Guarda la alarma (minutos antes) en el hito / pausa; vacío o 0 = sin alarma."""
        txt = (txt or "").strip()
        try:
            txt = re.sub(r"\s*min(utos?)?\.?$", "", txt.lower())   # "10 min" = 10
            m = parse_anticipo(txt) if txt and txt != "0" else 0
        except (ValueError, ZeroDivisionError):
            m = 0
        if m:
            o["aviso"] = m
        else:
            o.pop("aviso", None)

    def editar_hito(self, h=None):
        a = self.app
        nuevo = h is None
        h = h if h is not None else {"texto": "", "hora": "", "dur": 0, "clase": "hito",
                                     "antes": []}
        antes = list(h.get("antes") or [])
        d = a.dialogo("Nuevo hito" if nuevo else "Hito")
        d.attributes("-topmost", True)
        d.transient(self.top)
        a.lbl(d, "Qué").grid(row=0, column=0, sticky="w")
        e_n = a.ent(d, h.get("texto", ""), 24)
        e_n.grid(row=0, column=1, columnspan=3, sticky="w", ipady=2, pady=2)
        a.lbl(d, "A las").grid(row=1, column=0, sticky="w")
        e_h = a.ent(d, h.get("hora") or "", 6)
        e_h.grid(row=1, column=1, sticky="w", ipady=2, pady=2)
        a.lbl(d, "(ej: 14:45 = estar en cancha a esa hora)").grid(row=1, column=2, columnspan=2,
                                                                   sticky="w", padx=4)
        a.lbl(d, "Dura").grid(row=2, column=0, sticky="w")
        e_d = a.ent(d, fmt_horas(h["dur"]).replace(" h", "") if h.get("dur") else "", 8)
        e_d.grid(row=2, column=1, sticky="w", ipady=2)
        fd = tk.Frame(d, bg=BG)
        fd.grid(row=2, column=2, columnspan=2, sticky="w", padx=(4, 0))
        a.lbl(fd, "h ").pack(side="left")
        for txt in ("—", "1/2", "1", "1 1/2", "2"):
            a.boton(fd, txt, lambda v=txt: (e_d.delete(0, "end"),
                                            e_d.insert(0, "" if v == "—" else v)),
                    bg=BG3, tam=8).pack(side="left", padx=(0, 3))

        tk.Label(d, text="Lo de antes (se arma para atrás desde la hora del hito)", bg=BG,
                 fg="white", font=(FUENTE, 9, "bold")).grid(row=3, column=0, columnspan=4,
                                                             sticky="w", pady=(12, 2))
        lista = tk.Frame(d, bg=BG)
        lista.grid(row=4, column=0, columnspan=4, sticky="w")
        agr = tk.Frame(d, bg=BG)
        agr.grid(row=5, column=0, columnspan=4, sticky="w", pady=(6, 0))
        nuevos = []   # traslados creados desde acá (se guardan solo si se guarda el hito)

        def nombre(k):
            it = next((i for i in self.items() if i["key"] == k), None)
            if it:
                return f"{it['obj'].get('sigla')} · {it['obj']['texto']}", it["obj"].get("dur")
            p = next((p for p in self.pausas() + nuevos if f"p{p.get('id')}" == k), None)
            if p:
                return p.get("texto", "Pausa"), p.get("dur")
            return None, None

        def armar():
            for w in lista.winfo_children() + agr.winfo_children():
                w.destroy()
            vis = [k for k in antes if nombre(k)[0]][::-1]   # de más temprano a más tarde
            if not vis:
                a.lbl(lista, "(opcional: si querés, sumá el traslado y lo que tengas que hacer "
                             "antes)").grid(row=0, column=0, columnspan=4, sticky="w")
            for n, k in enumerate(vis):
                txt, dur = nombre(k)
                a.lbl(lista, f"{txt}  ·  {fmt_horas(dur or 30)}").grid(row=n, column=0,
                                                                      sticky="w", padx=(0, 8))

                def mover(k=k, paso=0):
                    i = antes.index(k)
                    j = i - paso   # en la lista guardada el 0 es lo más cercano al hito
                    if 0 <= j < len(antes):
                        antes[i], antes[j] = antes[j], antes[i]
                    armar()
                a.boton(lista, "▲", lambda k=k: mover(k, -1), bg=BG3, tam=8).grid(row=n, column=1)
                a.boton(lista, "▼", lambda k=k: mover(k, 1), bg=BG3, tam=8).grid(row=n, column=2,
                                                                                  padx=2)
                a.boton(lista, "×", lambda k=k: (antes.remove(k), armar()), bg="#550000",
                        hover="#aa0000", tam=8).grid(row=n, column=3)
            a.lbl(lista, "◆ " + (e_n.get().strip() or "hito")).grid(row=max(1, len(vis)),
                                                                    column=0, sticky="w")
            otros = [i for i in self.items() if i["key"] not in antes]
            otros_p = [p for p in self.pausas() if f"p{p.get('id')}" not in antes]
            opc = ([(f"{i['obj'].get('sigla')} · {i['obj']['texto']}", i["key"]) for i in otros]
                   + [(f"{p.get('texto')} ({fmt_horas(p.get('dur') or 15)})", f"p{p.get('id')}")
                      for p in otros_p])
            a.boton(agr, "+ Traslado", agregar_traslado, bg="#6b3a3a", hover="#8a4a4a",
                    tam=8).pack(side="left", padx=(0, 8))
            if opc:
                a.lbl(agr, "o sumar antes:").pack(side="left")
                v = tk.StringVar(value=opc[0][0])
                om = tk.OptionMenu(agr, v, *[t for t, _ in opc])
                om.configure(bg=BG3, fg="white", relief="flat", highlightthickness=0,
                             font=(FUENTE, 9))
                om.pack(side="left", padx=4)
                a.boton(agr, "Agregar", lambda: (antes.append(dict(opc)[v.get()]), armar()),
                        bg="#245c34", hover="#2f7a45", tam=8).pack(side="left")

        def agregar_traslado():
            p = {"texto": "Traslado", "dur": 30, "clase": "traslado", "id": a.nuevo_id(),
                 "aviso": 10}
            nuevos.append(p)
            antes.append(f"p{p['id']}")
            armar()

        def guardar(ev=None):
            # acepta 14:45 · 14.45 · 14,45 · 1445 · 14:45hs · 14
            txt = re.sub(r"[^0-9:]", "", e_h.get().replace(".", ":").replace(",", ":"))
            if ":" not in txt and len(txt) in (3, 4):
                txt = txt[:-2] + ":" + txt[-2:]
            try:
                hh, _, mm = txt.partition(":")
                hora = f"{int(hh) % 24:02d}:{int(mm or 0) % 60:02d}"
            except ValueError:
                error.configure(text="Falta la hora del hito (por ejemplo 14:45)")
                e_h.focus_force()
                return
            try:
                dur = parse_dur_plan(e_d.get()) if e_d.get().strip() else 0
            except (ValueError, ZeroDivisionError):
                error.configure(text="Duración: en horas (1/2 · 1 · 1 1/2) o en minutos (90 min)")
                return
            h["texto"] = e_n.get().strip() or "Hito"
            h["hora"], h["dur"], h["clase"] = hora, dur, "hito"
            self.poner_aviso(h, e_av.get())
            dia = a.diario.setdefault(date.today().isoformat(), {"items": []})
            for p in nuevos:
                if f"p{p['id']}" in antes:
                    dia.setdefault("pausas", []).append(p)
            for k in antes:   # lo que estaba en otro hito pasa a este
                o = self.hito_de(k)
                if o is not None and o is not h:
                    o["antes"].remove(k)
            h["antes"] = antes
            if nuevo:
                h["id"] = a.nuevo_id()
                dia.setdefault("hitos", []).append(h)
            d.destroy()
            self.guardar()

        def borrar():
            if h in self.hitos():
                self.hitos().remove(h)
            d.destroy()
            self.guardar()
        e_av = self.campo_aviso(d, h.get("aviso"), 6)
        error = tk.Label(d, text="", bg=BG, fg=ROJO, font=(FUENTE, 9, "bold"))
        error.grid(row=8, column=0, columnspan=4, sticky="w", pady=(8, 0))
        fb = tk.Frame(d, bg=BG)
        fb.grid(row=9, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        a.boton(fb, "Guardar", guardar, bg="#245c34", hover="#2f7a45").pack(side="right")
        a.boton(fb, "Cancelar", d.destroy, bg=BG3).pack(side="right", padx=6)
        if not nuevo:
            a.boton(fb, "Eliminar", borrar, bg="#550000", hover="#aa0000").pack(side="left")
        armar()
        d.bind("<Return>", guardar)
        e_n.focus_force()

    def editar_pausa(self, p=None, clase=None):
        a = self.app
        nueva = p is None
        if nueva:
            ahora = datetime.now()
            ahora_5 = (ahora.hour * 60 + ahora.minute + 2) // 5 * 5   # termina ahora
            p = ({"texto": "Traslado", "dur": 30, "clase": "traslado", "aviso": 10}
                 if clase == "traslado"
                 else {"texto": "Tarea espontánea", "dur": 15, "clase": "espontanea",
                       "hora": hhmm(ahora_5 - 15), "corta": True}
                 if clase == "espontanea" else {"texto": "Pausa", "dur": 15})
        tras = p.get("clase") == "traslado"
        espo = p.get("clase") == "espontanea"
        v_hecha = tk.BooleanVar(value=bool(p.get("hecha")) or (espo and nueva))
        nom = "Traslado" if tras else "Tarea espontánea" if espo else "Pausa"
        d = a.dialogo(("Nuevo traslado" if tras else "Algo que surgió" if espo else "Nueva pausa")
                      if nueva else nom)
        d.attributes("-topmost", True)
        d.transient(self.top)
        tareas = [i for i in self.items()]
        etiquetas = [f"{i['obj'].get('sigla')} · {i['obj']['texto']}" for i in tareas]
        hitos = self.hitos()
        et_hitos = [f"◆ {h.get('texto')} {h.get('hora')}" for h in hitos]
        h_act = None if nueva else self.hito_de(f"p{p.get('id')}")
        if nueva:
            inicial = ("hito" if tras and hitos else "hora" if espo
                       else "despues" if tareas else "hora")
        else:
            inicial = ("hito" if h_act is not None else
                       "despues" if p.get("despues") and tareas else "hora")
        v_cuando = tk.StringVar(value=inicial)
        a.lbl(d, "Nombre").grid(row=0, column=0, sticky="w")
        e_n = a.ent(d, p.get("texto", nom), 22)
        e_n.grid(row=0, column=1, columnspan=3, sticky="w", ipady=2, pady=2)
        fr = tk.Frame(d, bg=BG)
        fr.grid(row=1, column=1, columnspan=3, sticky="w", pady=(0, 6))
        for txt in (("Traslado", "Ida", "Vuelta", "Viaje") if tras else
                    ("Tarea espontánea", "Imprevisto", "Llamada", "Consulta") if espo else
                    ("Pausa", "Almuerzo", "Descanso", "Mate")):
            # almuerzo va a una hora fija; las demás, inmediatamente después de una tarea
            a.boton(fr, txt, lambda v=txt: (e_n.delete(0, "end"), e_n.insert(0, v),
                                            v_cuando.set("hora" if v == "Almuerzo" or espo
                                                         or not tareas else "despues"),
                                            v_corta.set(True) if v == "Almuerzo" else None),
                    bg=BG3, tam=8).pack(side="left", padx=(0, 3))
        a.lbl(d, "Duración").grid(row=2, column=0, sticky="w")
        fd = tk.Frame(d, bg=BG)
        fd.grid(row=2, column=1, columnspan=3, sticky="w")
        e_d = a.ent(fd, fmt_horas(p.get("dur") or 15).replace(" h", ""), 8)
        e_d.pack(side="left", ipady=2)
        a.lbl(fd, " h  ").pack(side="left")
        for txt in ("1/4", "1/2", "3/4", "1"):
            a.boton(fd, txt, lambda v=txt: (e_d.delete(0, "end"), e_d.insert(0, v)),
                    bg=BG3, tam=8).pack(side="left", padx=(0, 3))

        tk.Label(d, text="Cuándo", bg=BG, fg="white", font=(FUENTE, 9, "bold")).grid(
            row=3, column=0, sticky="w", pady=(10, 2))
        rb = dict(bg=BG, fg="#bbbbbb", selectcolor=BG3, activebackground=BG,
                  activeforeground="white", font=(FUENTE, 9))
        tk.Radiobutton(d, text="A las", variable=v_cuando, value="hora", **rb).grid(
            row=4, column=0, sticky="w")
        fhr = tk.Frame(d, bg=BG)
        fhr.grid(row=4, column=1, columnspan=3, sticky="w")
        e_h = a.ent(fhr, p.get("hora") or "13:00", 6)
        e_h.pack(side="left", ipady=2)
        a.lbl(fhr, "  termina a las ").pack(side="left")
        e_fin = a.ent(fhr, "", 6)
        e_fin.pack(side="left", ipady=2)
        # comienzo, fin y duración van juntos: lo último que tocaste (comienzo o fin) manda
        ancla = ["fin" if espo and nueva else "ini"]
        ocupado = [False]
        v_h, v_fin, v_d = tk.StringVar(value=e_h.get()), tk.StringVar(), tk.StringVar(
            value=e_d.get())
        e_h.configure(textvariable=v_h)
        e_fin.configure(textvariable=v_fin)
        e_d.configure(textvariable=v_d)

        def recalcular(origen):
            if ocupado[0]:
                return
            if origen in ("ini", "fin"):
                ancla[0] = origen
                v_cuando.set("hora")
            try:
                du = parse_dur_plan(v_d.get())
            except (ValueError, ZeroDivisionError):
                return
            ocupado[0] = True
            try:
                if ancla[0] == "fin":
                    mf = hora_a_min(v_fin.get())
                    if mf is not None and origen != "ini":
                        v_h.set(hhmm(mf - du))
                else:
                    mi = hora_a_min(v_h.get())
                    if mi is not None and origen != "fin":
                        v_fin.set(hhmm(mi + du))
            finally:
                ocupado[0] = False
        if espo and nueva:
            v_fin.set(hhmm(ahora_5))
        recalcular(None)
        v_h.trace_add("write", lambda *_: recalcular("ini"))
        v_fin.trace_add("write", lambda *_: recalcular("fin"))
        v_d.trace_add("write", lambda *_: recalcular("dur"))
        v_corta = tk.BooleanVar(value=bool(p.get("corta")))
        tk.Checkbutton(d, text="Empezar en punto: si hay algo en curso,\n"
                               "se corta y sigue después",
                       variable=v_corta, command=lambda: v_cuando.set("hora"), bg=BG,
                       fg="#bbbbbb", selectcolor=BG3, activebackground=BG,
                       activeforeground="white", font=(FUENTE, 8), justify="left").grid(
            row=5, column=1, columnspan=3, sticky="w", pady=(2, 4))
        if tareas:
            tk.Radiobutton(d, text="Después de", variable=v_cuando, value="despues", **rb).grid(
                row=6, column=0, sticky="w")
            act = next((e for i, e in zip(tareas, etiquetas) if i["key"] == p.get("despues")),
                       etiquetas[0])
            v_tarea = tk.StringVar(value=act)
            # elegir una tarea = "después de" (manda sobre la hora)
            v_tarea.trace_add("write", lambda *_: v_cuando.set("despues"))
            om = tk.OptionMenu(d, v_tarea, *etiquetas)
            om.configure(bg=BG3, fg="white", relief="flat", highlightthickness=0,
                         font=(FUENTE, 9))
            om.grid(row=6, column=1, columnspan=3, sticky="w")
        if hitos:
            tk.Radiobutton(d, text="Antes de", variable=v_cuando, value="hito", **rb).grid(
                row=7, column=0, sticky="w")
            v_hito = tk.StringVar(value=et_hitos[hitos.index(h_act)] if h_act is not None
                                  else et_hitos[-1])
            v_hito.trace_add("write", lambda *_: v_cuando.set("hito"))
            omh = tk.OptionMenu(d, v_hito, *et_hitos)
            omh.configure(bg=BG3, fg="#F2CC60", relief="flat", highlightthickness=0,
                          font=(FUENTE, 9))
            omh.grid(row=7, column=1, columnspan=3, sticky="w")

        def guardar(ev=None):
            try:
                dur = parse_dur_plan(e_d.get())
            except (ValueError, ZeroDivisionError):
                messagebox.showerror("Duración", "En horas: 1/4 · 1/2 · 1\nEn minutos: 20 min",
                                     parent=d)
                return
            p["texto"] = e_n.get().strip() or nom
            p["dur"] = dur
            self.poner_aviso(p, e_av.get())
            if espo:
                if v_hecha.get():
                    p["hecha"] = True
                else:
                    p.pop("hecha", None)
            if v_corta.get():
                p["corta"] = True
            else:
                p.pop("corta", None)
            if v_cuando.get() == "hito" and hitos:
                pass   # va pegado al hito (se arma para atrás); hora / después no cuentan
            elif v_cuando.get() == "despues" and tareas:
                p["despues"] = tareas[etiquetas.index(v_tarea.get())]["key"]
                p.pop("hora", None)
            else:
                try:
                    h, _, m = e_h.get().strip().replace(".", ":").partition(":")
                    p["hora"] = f"{int(h) % 24:02d}:{int(m or 0) % 60:02d}"
                except ValueError:
                    messagebox.showerror("Hora", "Poné la hora así: 13:00", parent=d)
                    return
                p.pop("despues", None)
            if nueva:
                p["id"] = a.nuevo_id()
                dia = a.diario.setdefault(date.today().isoformat(), {"items": []})
                dia.setdefault("pausas", []).append(p)
            k = f"p{p['id']}"
            if v_cuando.get() == "hito" and hitos:
                h = hitos[et_hitos.index(v_hito.get())]
                if self.hito_de(k) is not h:
                    self.poner_antes(k, h)
            else:
                self.poner_antes(k, None)
            d.destroy()
            self.guardar()

        def borrar():
            lst = self.pausas()
            if p in lst:
                lst.remove(p)
            d.destroy()
            self.guardar()
        e_av = self.campo_aviso(d, p.get("aviso"), 8)
        fb = tk.Frame(d, bg=BG)
        fb.grid(row=10, column=0, columnspan=4, sticky="ew", pady=(14, 0))
        a.boton(fb, "Guardar", guardar, bg="#245c34", hover="#2f7a45").pack(side="right")
        a.boton(fb, "Cancelar", d.destroy, bg=BG3).pack(side="right", padx=6)
        if not nueva:
            a.boton(fb, "Eliminar", borrar, bg="#550000", hover="#aa0000").pack(side="left")
        if espo:   # algo que surgió: se puede marcar hecha (al anotarla, ya viene hecha)
            tk.Checkbutton(fb, text="Hecha ✔", variable=v_hecha, bg=BG, fg="#bbbbbb",
                           selectcolor=BG3, activebackground=BG, activeforeground="white",
                           font=(FUENTE, 9, "bold")).pack(side="left", padx=(8, 0))
        d.bind("<Return>", guardar)
        e_n.focus_force()
        e_n.select_range(0, "end")

    # ---------- dibujo ----------
    def dibujar(self):
        if not self.top.winfo_exists():
            return
        self.anotar()
        items = self.items()
        orden = self.orden()
        desde = self.app.diario.get(date.today().isoformat(), {}).get("desde")
        if self.cfgp.get("reorg_auto"):   # automático: siempre desde este minuto
            n_ = datetime.now()
            desde = hhmm(n_.hour * 60 + n_.minute)
        filas, info = plan_hoy(self.app)
        if self.lbl_imp is not None:   # total de imprevistos, arriba al lado del %
            self.lbl_imp.configure(text=f"%  = {fmt_min(info['imprev'])}")
        if self.cfgp.get("reorg_auto"):
            self.b_reorg.configure(text=f"⟳ Desde ahora: automático ({desde})")
            self.b_quitar.pack_forget()
        elif desde:
            self.b_reorg.configure(text=f"⟳ Reorganizado {desde} · actualizar")
            if not self.b_quitar.winfo_ismapped():
                self.b_quitar.pack(side="left", padx=(0, 10), after=self.b_reorg)
        else:
            self.b_reorg.configure(text="⟳ Reorganizar desde ahora")
            self.b_quitar.pack_forget()
        if orden:
            self.b_auto.pack(side="left", padx=(0, 6))
        else:
            self.b_auto.pack_forget()
        self.filas = filas
        c = self.lienzo
        c.delete("all")
        self.zonas = []
        if not items and not self.pausas() and not self.hitos():
            c.create_text(30, 40, anchor="nw", fill=GRIS, font=(FUENTE, 11),
                          text="No hay tareas en el plan de hoy.\n\n"
                               "Tocá  “+ Tareas”  arriba a la derecha,\n"
                               "o clic derecho sobre una tarea del widget → “Agregar al plan de hoy”.")
        elif self.vista == "fichas":
            self.dibujar_fichas(filas)
        else:
            self.dibujar_gantt(filas, info)
        self.dibujar_referencias(items)
        hechas = sum(1 for f in filas if f["it"]["obj"].get("hecha") and not f.get("pausa"))
        self.pie.configure(text=(
            f"{info['n']} tareas · {hechas} hechas · tareas {fmt_horas(info['tareas'])} · "
            + (f"pausas {fmt_horas(info['pausas'])} · " if info["pausas"] else "")
            + (f"traslados {fmt_horas(info['traslados'])} · " if info["traslados"] else "")
            + (f"surgió {fmt_horas(info['espontaneas'])} · " if info["espontaneas"] else "")
            + (f"libre {fmt_horas(info['libre'])} · " if info["libre"] >= 1 else "") +
            f"setup {fmt_min(info['setup'])} · imprevistos {fmt_min(info['imprev'])} · "
            f"preparación {fmt_min(info['prep'])}   →   de {hhmm(info['inicio'])} a "
            f"{hhmm(info['fin'])}"
            + ("   ·   orden puesto a mano" if orden else "   ·   arrastrá para cambiar el orden")
            if filas else
            "Doble clic en una ficha: editar (sigla, tipo, importancia, urgencia, duración, "
            "dependencias)"), fg="#bbbbbb")
        # hitos: avisar si no se llega, o desde qué hora hay que arrancar lo de antes
        avisos, rojo = [], False
        for f in filas:
            if not f.get("hito"):
                continue
            h = f["it"]["obj"]
            previas = [g["ini_setup"] for g in filas if g.get("bloque") == h.get("id")]
            nom = f"◆ {h.get('texto', 'Hito')} {hhmm(f['ini'])}"
            if f.get("tarde"):
                rojo = True
                avisos.append(f"⚠ No llegás a {nom}: faltan {fmt_min(f['tarde'])}. Sacá o achicá "
                              "algo de antes, o arrancá más temprano.")
            elif previas:
                avisos.append(f"{nom}: arrancá lo de antes a las {hhmm(min(previas))}")
        if avisos:
            self.pie.configure(text="   ·   ".join(avisos) if rojo else
                               "   ·   ".join(avisos) + "   ·   " + self.pie.cget("text"),
                               fg=ROJO if rojo else "#bbbbbb")

    def marco(self, c, x1, y1, x2, y2, tipo, col, ancho=3, esc=1.0):
        """Marco de la ficha según el tipo. esc < 1 para los iconos chicos de referencias."""
        m = (tipo or {}).get("marco", "simple")
        if m == "redondo":
            r = min(28 * esc, (y2 - y1) / 2)
            pts = []
            for cx, cy, a0 in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0), (x1 + r, y2 - r, 90),
                               (x1 + r, y1 + r, 180)):
                for k in range(0, 91, 10):
                    ang = math.radians(a0 + k)
                    pts += [cx + r * math.cos(ang), cy + r * math.sin(ang)]
            c.create_polygon(pts, outline=col, fill=BG2, width=ancho)
            return
        if m == "carpeta":  # pestaña arriba a la izquierda, como una carpeta
            h, w = max(3, 9 * esc), min(x2 - x1 - 4, max(10, 44 * esc))
            k = max(1, 4 * esc)
            c.create_polygon(x1, y1, x1 + k, y1 - h, x1 + w - k, y1 - h, x1 + w, y1,
                             fill=col, outline=col)
        c.create_rectangle(x1, y1, x2, y2, outline=col, fill=BG2, width=ancho,
                           dash=(8, 4) if m == "punteado" else None)
        if m == "doble":
            g = max(3, 6 * esc)
            c.create_rectangle(x1 + g, y1 + g, x2 - g, y2 - g, outline=col, width=max(1, ancho - 1))
        elif m == "esquinas":
            k = max(6, 18 * esc)
            for (ax, ay, sx, sy) in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1),
                                     (x2, y2, -1, -1)):
                c.create_polygon(ax, ay, ax + sx * k, ay, ax, ay + sy * k, fill=col, outline=col)
        elif m == "zigzag":
            amp, paso = max(3, 7 * esc), max(4, 8 * esc)
            for x, sgn in ((x1 - 3, -1), (x2 + 3, 1)):
                pts, i, y = [], 0, y1
                while y <= y2:
                    pts += [x + (sgn * amp if i % 2 else 0), y]
                    y += paso
                    i += 1
                if len(pts) >= 4:
                    c.create_line(pts, fill=col, width=max(1, ancho - 1))

    def flecha(self, c, a, b, modo, col="#c0504d"):
        """a, b: (x1, y1, x2, y2) de dos fichas."""
        ax, ay = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2
        bx, by = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2

        def borde(r, px, py, qx, qy):
            # punto del borde del rectángulo r en la dirección de p→q
            cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            dx, dy = qx - px, qy - py
            if dx == dy == 0:
                return cx, cy
            hx, hy = (r[2] - r[0]) / 2 + 6, (r[3] - r[1]) / 2 + 6
            t = min(hx / abs(dx) if dx else 1e9, hy / abs(dy) if dy else 1e9)
            return cx + dx * t, cy + dy * t
        p = borde(a, ax, ay, bx, by)
        q = borde(b, bx, by, ax, ay)
        if modo == "junto":
            c.create_line(*p, *q, fill="#4FD1C5", width=2, dash=(4, 3), arrow="both")
        elif modo == "hasta":
            c.create_line(*p, *q, fill=NARANJA, width=2, dash=(5, 3), arrow="last",
                          arrowshape=(10, 12, 4))
        else:
            c.create_line(*p, *q, fill=col, width=2, arrow="last", arrowshape=(10, 12, 4))

    def dibujar_fichas(self, filas):
        c = self.lienzo
        ancho = max(300, c.winfo_width())
        cols = max(1, (ancho - 30) // (self.W + self.GAP))
        pos = {}
        for n, f in enumerate(filas):
            fila, col = divmod(n, cols)
            x1 = 30 + col * (self.W + self.GAP)
            y1 = 30 + fila * (self.H + self.GAP + 8)
            pos[f["key"]] = (x1, y1, x1 + self.W, y1 + self.H)
        for f in filas:  # flechas primero (quedan debajo)
            for d in f["it"]["obj"].get("deps") or []:
                if d.get("key") in pos and d.get("modo") == "hasta":
                    self.flecha(c, pos[f["key"]], pos[d["key"]], "hasta")
                elif d.get("key") in pos:
                    self.flecha(c, pos[d["key"]], pos[f["key"]], d.get("modo"))
        for f in filas:
            it = f["it"]
            x = it["obj"]
            x1, y1, x2, y2 = pos[f["key"]]
            if f.get("hito"):  # momento fijo: ficha dorada
                ct, cb, _, cf = colores_pausa({"clase": "hito"})
                c.create_rectangle(x1, y1, x2, y2, outline=ROJO if f.get("tarde") else cb,
                                   fill=cf, width=3)
                c.create_text((x1 + x2) / 2, (y1 + y2) / 2 - 6, fill=ct,
                              font=(FUENTE, 10, "bold"), width=self.W - 10,
                              text="◆ " + x.get("texto", "Hito"))
                c.create_text((x1 + x2) / 2, y2 - 10, fill=ct, font=(FUENTE, 8, "bold"),
                              text=hhmm(f["ini"]) + (f"–{hhmm(f['fin'])}" if f["dur"] else ""))
                self.zonas.append((x1, y1, x2, y2, f["key"]))
                continue
            if f.get("pausa"):  # tiempo muerto: ficha gris (traslado: rojito)
                ct, cb, _, cf = colores_pausa(x)
                c.create_rectangle(x1, y1, x2, y2, outline=cb, fill=cf, width=2, dash=(2, 3))
                c.create_text((x1 + x2) / 2, (y1 + y2) / 2 - 6,
                              text=("✔ " if x.get("hecha") else "") + x.get("texto", "Pausa"),
                              fill=ct, font=(FUENTE, 11, "italic"))
                c.create_text((x1 + x2) / 2, y2 - 10, fill=NARANJA if f.get("corrida") else GRIS,
                              font=(FUENTE, 7),
                              text=f"{fmt_horas(f['dur'])} · " + ("⚠ " if f.get("corrida") else "")
                              + hhmm(f["ini"]))
                self.zonas.append((x1, y1, x2, y2, f["key"]))
                continue
            hecha = x.get("hecha")
            col = "#555555" if hecha else it["color"]
            self.marco(c, x1, y1, x2, y2, self.tipo_de(x), col)
            c.create_text((x1 + x2) / 2, (y1 + y2) / 2 - 4, text=x.get("sigla") or "?",
                          fill=GRIS if hecha else "white", font=(FUENTE, 17, "bold"))
            c.create_text((x1 + x2) / 2, y2 - 9, fill=NARANJA if f.get("corrida") else GRIS,
                          font=(FUENTE, 7),
                          text=fmt_horas(f["dur"]) + (f"  ·  parte {f['n_parte']}/{f['partes']}"
                                                      if f.get("partes") else "")
                          + (f"  ·  ⚠ {hhmm(f['ini'])}" if f.get("corrida") else ""))
            av = int(x.get("avance") or 0)
            if av and not hecha:   # barrita de avance abajo
                c.create_line(x1 + 8, y2 - 3, x2 - 8, y2 - 3, fill=mezclar(col, BG, 0.6),
                              width=3)
                c.create_line(x1 + 8, y2 - 3, x1 + 8 + (x2 - x1 - 16) * av / 100, y2 - 3,
                              fill=col, width=3)
                c.create_text(x1 + 6, y1 + 9, anchor="w", text=f"{av}%", fill=col,
                              font=(FUENTE, 7, "bold"))
            # número de orden (círculo rojo)
            cx, cy, r = x2 - 2, y1 + 2, 11
            c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=ROJO, width=2, fill=BG)
            c.create_text(cx, cy, text=str(f["orden"]), fill=ROJO, font=(FUENTE, 8, "bold"))
            if hecha:  # tachada
                for k in range(-2, 3):
                    c.create_line(x1 + 6, y2 - 6 + k * 3, x2 - 6, y1 + 6 + k * 3,
                                  fill="#888888", width=1)
            self.zonas.append((x1, y1, x2, y2, f["key"]))
        alto = (len(filas) + cols - 1) // cols * (self.H + self.GAP + 8) + 40
        c.configure(scrollregion=(0, 0, ancho, alto))

    def dibujar_gantt(self, filas, info):
        c = self.lienzo
        ancho = max(500, c.winfo_width())
        cols = [("#", 26), ("Sigla", 56), ("Tipo", 40), ("Tarea", 170), ("I", 22), ("U", 22),
                ("Valor", 40), ("Dur.", 62), ("F/L", 40), ("Horario", 96)]
        colx = {}
        xx = 10
        for nombre, w in cols:
            colx[nombre] = xx
            xx += w
        x_tabla = 10
        x_gantt = x_tabla + sum(w for _, w in cols) + 44   # lugar para la hora de comienzo
        t0 = min([info["inicio"]] + [f["ini_setup"] for f in filas])  # lo de un hito puede ir antes
        t1 = max(info["fin"], t0 + 30)
        area = ancho - x_gantt - 80   # lugar para la hora de fin y el %
        ppm = area / (t1 - t0)
        X = lambda m: x_gantt + (m - t0) * ppm
        self.g_geo = (t0, ppm, x_gantt)
        self.colx = colx
        self.barras = {}
        self.imprev_zonas = []   # (x1, x2, yc, fila): lo rayado de imprevistos
        # avance (%): minutos hechos de cada tarea, repartidos en sus partes en orden
        hecho_min = {}
        for f in filas:
            if not f.get("pausa"):
                k = f["it"]["key"]
                if k not in hecho_min:
                    total = sum(g["dur"] for g in filas if not g.get("pausa")
                                and g["it"]["key"] == k)
                    pct = max([float(f["it"]["obj"].get("avance") or 0)]
                              + [g.get("av_impl", 0) for g in filas
                                 if not g.get("pausa") and g["it"]["key"] == k])
                    hecho_min[k] = total * pct / 100
        # vencida: parte de la barra ya quedó atrás de ahora y no está hecha (⚠ y rayado)
        n_v = datetime.now()
        ahora_v = n_v.hour * 60 + n_v.minute
        resto_v = dict(hecho_min)
        for f in filas:
            if f.get("pausa") or f["it"]["obj"].get("hecha"):
                continue
            k = f["it"]["key"]
            listo_v = min(f["dur"], resto_v.get(k, 0))
            resto_v[k] = resto_v.get(k, 0) - listo_v
            f["vencida"] = min(f["fin"], ahora_v) - (f["ini"] + listo_v) > 0.5
        fila_h, y0 = 30, 34
        # encabezados
        x = x_tabla
        for nombre, w in cols:
            c.create_text(x + 3, 16, anchor="w", text=nombre, fill="#bbbbbb",
                          font=(FUENTE, 9, "bold"))
            x += w
        # escala horaria
        paso = next((p for p in (15, 30, 60, 120, 180) if ppm * p >= 44), 240)
        m = (t0 + paso - 1) // paso * paso
        while m < t1:
            xx = X(m)
            fuerte = m % 60 == 0
            c.create_line(xx, 26, xx, y0 + fila_h * (len(filas) + 1) + 4,
                          fill="#2e2e2e" if fuerte else "#1f1f1f")
            c.create_text(xx, 16, text=hhmm(m), fill=GRIS if not fuerte else "#bbbbbb",
                          font=(FUENTE, 8))
            m += paso
        # ahora
        n = datetime.now()
        ahora = n.hour * 60 + n.minute
        if t0 <= ahora <= t1:
            c.create_line(X(ahora), 26, X(ahora), y0 + fila_h * (len(filas) + 1) + 4,
                          fill=NARANJA, dash=(3, 2))
        filas_y = {}
        renglones = []
        if info["prep"]:
            renglones.append(None)
        renglones += filas
        for n_r, f in enumerate(renglones):
            y = y0 + n_r * fila_h
            yc = y + fila_h / 2
            c.create_line(x_tabla, y + fila_h, ancho - 10, y + fila_h, fill="#1f1f1f")
            if f is None:  # preparación del plan
                c.create_text(colx["Tarea"] + 3, yc, anchor="w", fill=GRIS,
                              text="Preparación del plan", font=(FUENTE, 9, "italic"))
                c.create_text(colx["Horario"] + 3, yc, anchor="w", fill=GRIS,
                              font=(FUENTE, 8),
                              text=f"{hhmm(info['inicio'])}–{hhmm(info['inicio'] + info['prep'])}")
                c.create_rectangle(X(info["inicio"]), yc - 7, X(info["inicio"] + info["prep"]),
                                   yc + 7,
                                   outline="#666666", fill="#333333")
                continue
            it = f["it"]
            x = it["obj"]
            if f.get("hito"):  # momento fijo: rombo dorado y una línea vertical
                ct, cb, cr, _ = colores_pausa({"clase": "hito"})
                c.create_line(x_tabla, y, ancho - 10, y, fill=cb, width=1)
                c.create_text(colx["Tarea"] + 3, yc, anchor="w", fill=ct,
                              text="◆ " + x.get("texto", "Hito"), font=(FUENTE, 9, "bold"))
                if f["dur"]:
                    c.create_text(colx["Dur."] + 3, yc, anchor="w", fill=ct,
                                  text=fmt_horas(f["dur"]), font=(FUENTE, 9))
                    c.create_rectangle(X(f["ini"]), yc - 8, X(f["fin"]), yc + 8, outline=cb,
                                       fill=cr)
                c.create_text(colx["Horario"] + 3, yc, anchor="w",
                              fill=ROJO if f.get("tarde") else ct, font=(FUENTE, 9, "bold"),
                              text=hhmm(f["ini"]) + (f"–{hhmm(f['fin'])}" if f["dur"] else ""))
                xh = X(f["ini"])
                c.create_line(xh, 26, xh, y0 + fila_h * (len(renglones) + 1), fill=cb,
                              dash=(6, 3), width=2)
                c.create_polygon(xh, yc - 10, xh + 10, yc, xh, yc + 10, xh - 10, yc, fill=ct,
                                 outline=cb)
                filas_y[f["key"]] = (yc, f)
                self.zonas.append((x_tabla, y, ancho - 10, y + fila_h, f["key"]))
                continue
            if f.get("pausa"):  # tiempo muerto en gris (traslado: rojito, libre: punteado)
                ct, cb, cr, _ = colores_pausa(x)
                c.create_text(colx["Tarea"] + 3, yc, anchor="w", fill=ct,
                              text=("✔ " if x.get("hecha") else "") + x.get("texto", "Pausa")
                              + (f" ({f['n_parte']}/{f['partes']})" if f.get("partes") else ""),
                              font=(FUENTE, 9, "italic"))
                c.create_text(colx["Dur."] + 3, yc, anchor="w", fill=ct,
                              text=fmt_horas(f["dur"]), font=(FUENTE, 9))
                c.create_text(colx["Horario"] + 3, yc, anchor="w",
                              fill=ROJO if f.get("tarde") else NARANJA if f.get("corrida") else ct,
                              text=("⚠" if f.get("corrida") else "")
                              + f"{hhmm(f['ini'])}–{hhmm(f['fin'])}", font=(FUENTE, 9))
                if f.get("libre"):
                    c.create_rectangle(X(f["ini"]), yc - 8, X(f["fin"]), yc + 8, outline=cb,
                                       dash=(3, 3))
                else:
                    c.create_rectangle(X(f["ini"]), yc - 8, X(f["fin"]), yc + 8, outline=cb,
                                       fill=cr)
                self.horas_barra(c, X, f, yc, x_gantt - 30, ct)
                filas_y[f["key"]] = (yc, f)
                self.zonas.append((x_tabla, y, ancho - 10, y + fila_h, f["key"]))
                continue
            # con "agrupar por tipo", una línea más marcada entre grupos
            previa = next((r for r in reversed(renglones[:n_r]) if r and not r.get("pausa")),
                          None)
            if (self.cfgp.get("agrupar") and previa
                    and previa["it"]["obj"].get("tipo") != x.get("tipo")):
                c.create_line(x_tabla, y, ancho - 10, y, fill="#666666", width=2)
            tipo = self.tipo_de(x)
            if tipo:
                self.marco(c, colx["Tipo"] + 6, yc - 7, colx["Tipo"] + 32, yc + 7, tipo,
                           "#bbbbbb", ancho=1, esc=0.4)
            hecha = x.get("hecha")
            colr = "#555555" if hecha else it["color"]
            fg = GRIS if hecha else "white"
            fuente = (FUENTE, 9, "overstrike") if hecha else (FUENTE, 9)
            parte = f" ({f['n_parte']}/{f['partes']})" if f.get("partes") else ""
            vals = [str(f["orden"]), x.get("sigla") or "?", "", x["texto"] + parte,
                    str(x.get("imp") or 2),
                    str(x.get("urg") or 2), str(f["valor"]),
                    fmt_horas(f["dur"]) + (" ↦" if f.get("elastica") else ""),
                    "LIBRE" if x.get("libre") else "fija",
                    ("⚠" if f.get("corrida") or f.get("vencida") else "")
                    + f"{hhmm(f['ini'])}–{hhmm(f['fin'])}"]
            xx = x_tabla
            for (nombre, w), v in zip(cols, vals):
                if nombre == "Tarea":
                    fm = tkfont.Font(family=FUENTE, size=9)
                    if fm.measure(v) > w - 8:
                        while len(v) > 2 and fm.measure(v + "…") > w - 8:
                            v = v[:-1]
                        v = v.rstrip() + "…"
                colt = ROJO if nombre == "#" else (colr if nombre == "Sigla" else
                                                    (AMARILLO if nombre == "Valor" and not hecha
                                                     else fg))
                if nombre == "F/L":
                    colt = "#7CF29A" if x.get("libre") else "#555555"
                if nombre == "Dur." and f.get("dur_orig") and not f.get("elastica"):
                    colt = "#7CF29A"   # duración ajustada (libre)
                if nombre == "Horario" and f.get("tarde"):
                    colt = ROJO
                elif nombre == "Horario" and (f.get("corrida") or f.get("vencida")):
                    colt = NARANJA
                if nombre == "Tarea" and f.get("vencida"):
                    colt = NARANJA   # le falta y ya tendría que estar
                c.create_text(xx + 3, yc, anchor="w", text=v, fill=colt,
                              font=(FUENTE, 9, "bold") if nombre in ("Sigla", "Valor") else
                              (FUENTE, 7, "bold") if nombre == "F/L" else fuente)
                xx += w
            # barras: setup · tarea · imprevistos
            if f["setup"]:
                c.create_oval(X(f["ini_setup"]), yc - 5, X(f["ini"]), yc + 5, outline="#888888")
            av_impl = max([0] + [g.get("av_impl", 0) for g in filas
                                 if not g.get("pausa") and g["it"]["key"] == it["key"]])
            en_curso = av_impl > int(x.get("avance") or 0) and not hecha
            av = int(round(max(float(x.get("avance") or 0), av_impl)))
            if hecha or not av:
                c.create_rectangle(X(f["ini"]), yc - 8, X(f["fin_tarea"]), yc + 8,
                                   outline=colr, fill=colr if not hecha else BG3)
                if not hecha:   # sin avance todavía: 0%
                    c.create_text(X(f["fin"]) + 34, yc, anchor="w", text="0%",
                                  fill=mezclar(colr, BG, 0.35), font=(FUENTE, 8, "bold"))
                else:           # hecha: 100%
                    c.create_text(X(f["fin"]) + 34, yc, anchor="w", text="100%",
                                  fill="#777777", font=(FUENTE, 8, "bold"))
            else:   # lo que falta más apagado; lo hecho, lleno
                k = it["key"]
                listo = min(f["dur"], hecho_min.get(k, 0))
                hecho_min[k] = hecho_min.get(k, 0) - listo
                c.create_rectangle(X(f["ini"]), yc - 8, X(f["fin_tarea"]), yc + 8,
                                   outline=colr, fill=mezclar(colr, BG, 0.65))
                if listo > 0:
                    c.create_rectangle(X(f["ini"]), yc - 8, X(f["ini"] + listo), yc + 8,
                                       outline=colr, fill=colr)
                # en cada parte (si está partida, también en la primera)
                c.create_text(X(f["fin"]) + 34, yc, anchor="w",
                              text=("▶ " if en_curso else "") + f"{av}%",   # ▶ = en curso
                              fill=colr, font=(FUENTE, 8, "bold"))
            # lo que ya tendría que haber pasado y no está hecho: rayado oscuro encima
            desde_v = f["ini"] + (listo if av and not hecha and listo > 0 else 0)
            hasta_v = min(f["fin"], ahora)
            if not hecha and hasta_v > desde_v + 0.5:
                v1, v2 = X(desde_v), X(hasta_v)
                k = v1 - 16
                while k < v2:
                    p1x, p2x = max(v1, k), min(v2, k + 16)
                    if p2x > p1x:   # rayas en la otra diagonal que las de imprevistos
                        c.create_line(p1x, yc - 8 + (p1x - k), p2x, yc - 8 + (p2x - k),
                                      fill="#141414", width=2)
                    k += 6
                c.create_rectangle(v1, yc - 8, v2, yc + 8, outline=NARANJA)
            # duración escrita adentro de la barra (si entra)
            bx1, bx2 = X(f["ini"]), X(f["fin_tarea"])
            fm8 = tkfont.Font(family=FUENTE, size=8, weight="bold")
            txt_d = frac_h(f["dur"])
            if bx2 - bx1 < 8 + fm8.measure(txt_d):   # si no entra, sin la "h"
                txt_d = txt_d.replace(" h", "").replace("≈ ", "≈")
            if bx2 - bx1 >= 6 + fm8.measure(txt_d):
                fondo_b = colr if (hecha or not av or (listo if av else 0) >= f["dur"] / 2) \
                    else mezclar(colr, BG, 0.65)
                c.create_text((bx1 + bx2) / 2, yc, text=txt_d, font=(FUENTE, 8, "bold"),
                              fill=GRIS if hecha else texto_sobre(fondo_b))
            if f["imprev"] >= 0.5:
                a1, a2 = X(f["fin_tarea"]), X(f["fin"])
                self.imprev_zonas.append((a1, a2, yc, f))
                c.create_rectangle(a1, yc - 8, a2, yc + 8, outline=colr)
                k = a1 - 16
                while k < a2:  # rayado
                    p1x, p2x = max(a1, k), min(a2, k + 16)
                    if p2x > p1x:
                        c.create_line(p1x, yc + 8 - (p1x - k), p2x, yc + 8 - (p2x - k),
                                      fill=colr)
                    k += 5
            self.horas_barra(c, X, f, yc, x_gantt - 30)
            if hecha:
                c.create_line(X(f["ini"]), yc, X(f["fin"]), yc, fill="#999999", width=2)
            if f.get("fija"):  # horario fijo: marquita arriba del comienzo
                xi = X(f["ini"])
                c.create_polygon(xi - 5, yc - 14, xi + 5, yc - 14, xi, yc - 8, fill="white",
                                 outline="white")
            if not f.get("elastica") and not (f.get("bloque") and not f.get("fija")):
                self.barras[f["key"]] = (X(f["ini_setup"]), X(f["ini"]), X(f["fin_tarea"]), yc)
            filas_y[f["key"]] = (yc, f)
            self.zonas.append((x_tabla, y, ancho - 10, y + fila_h, f["key"]))
        # flechas de dependencias: del fin de una al comienzo de la otra
        for f in filas:
            for d in f["it"]["obj"].get("deps") or []:
                if d.get("key") in filas_y and f["key"] in filas_y:
                    ya, fa = filas_y[d["key"]]
                    yb = filas_y[f["key"]][0]
                    if d.get("modo") == "hasta":  # esta termina cuando empieza la otra
                        xa, xb = X(f["fin"]), X(fa["ini_setup"])
                        c.create_line(xa, yb, xb, yb, xb, ya, fill=NARANJA, dash=(5, 3),
                                      width=2, arrow="last", arrowshape=(8, 10, 3))
                    elif d.get("modo") == "junto":
                        xa = X(fa["ini"])
                        c.create_line(xa, ya, xa, yb, fill="#4FD1C5", dash=(4, 3), width=2,
                                      arrow="both")
                    else:
                        xa, xb = X(fa["fin"]), X(f["ini"] - f["setup"])
                        c.create_line(xa, ya, xa + 6, ya, xa + 6, yb, xb, yb, fill="#c0504d",
                                      width=2, arrow="last", arrowshape=(8, 10, 3))
        # fondo suave: lo que ya pasó (hasta ahora), de arriba hasta el hito
        if ahora > t0:
            # hasta la línea del hito (sin entrar en su fila); sin hito, todas las filas
            n_h = next((n for n, r in enumerate(renglones) if r and r.get("hito")),
                       len(renglones))
            fondo = c.create_rectangle(x_gantt, y0, X(min(ahora, t1)), y0 + fila_h * n_h,
                                       fill="#1b2a21", outline="")
            c.tag_lower(fondo)
        c.configure(scrollregion=(0, 0, ancho, y0 + fila_h * (len(renglones) + 1)))
        self.g_alto = y0 + fila_h * (len(renglones) + 1)
        # bordes de las barras (para que la medición se pegue a ellos) y la medición
        self.g_bordes = sorted({round(f[k], 2) for f in filas
                                for k in ("ini_setup", "ini", "fin_tarea", "fin") if k in f}
                               | ({ahora} if t0 <= ahora <= t1 else set()))
        self.pintar_medida()

    def horas_barra(self, c, X, f, yc, x_min, col="#9a9a9a"):
        """Hora exacta de comienzo (a la izquierda) y de fin (a la derecha) de la barra."""
        fm = (FUENTE, 7)
        ini = hhmm(f["ini_setup"])
        w = tkfont.Font(family=FUENTE, size=7).measure(ini)
        xi = max(X(f["ini_setup"]) - 3, x_min + w + 2)
        c.create_text(xi, yc, anchor="e", text=ini, fill=col, font=fm)
        c.create_text(X(f["fin"]) + 3, yc, anchor="w", text=hhmm(f["fin"]), fill=col, font=fm)

    def dibujar_referencias(self, items):
        if not self.ver_ref:
            self.ref.pack_forget()
            if not self.ref_tira.winfo_ismapped():
                self.ref_tira.pack(side="right", fill="y", before=self.lienzo)
            return
        self.ref_tira.pack_forget()
        if not self.ref.winfo_ismapped():
            self.ref.pack(side="right", fill="y", before=self.lienzo)
        c = self.ref_lienzo
        c.delete("all")
        y = 12
        c.create_text(10, y, anchor="nw", text="Referencias", fill="white",
                      font=(FUENTE, 10, "bold"))
        y += 26
        for it in sorted(items, key=lambda i: (i["obj"].get("sigla") or "")):
            x = it["obj"]
            c.create_text(10, y, anchor="nw", text=x.get("sigla") or "?", fill=it["color"],
                          font=(FUENTE, 9, "bold"))
            t = c.create_text(62, y, anchor="nw", text=x["texto"], fill="#cccccc", width=160,
                              font=(FUENTE, 8))
            y = c.bbox(t)[3] + 6
        y += 8
        c.create_text(10, y, anchor="nw", text="Tipos", fill="white", font=(FUENTE, 10, "bold"))
        y += 24
        for t in self.cfgp.get("tipos") or []:
            self.marco(c, 16, y, 48, y + 18, t, "#bbbbbb", ancho=1, esc=0.45)
            c.create_text(58, y + 9, anchor="w", text=t["nombre"], fill="#cccccc",
                          font=(FUENTE, 8))
            y += 28
        c.create_text(10, y + 6, anchor="nw", fill=GRIS, font=(FUENTE, 8), width=210,
                      text="Valor = importancia × urgencia.\nFlecha roja: empieza al terminar "
                           "la otra.\nLínea turquesa: empiezan juntas.\nNúmero rojo: orden.")
        # botón para plegar
        b = c.create_text(220, 14, anchor="ne", text="▸", fill=GRIS, font=(FUENTE, 11))
        c.tag_bind(b, "<Button-1>", lambda e: self.alternar_ref())

    def alternar_ref(self):
        self.ver_ref = not self.ver_ref
        self.dibujar()

    # ---------- mouse ----------
    def en(self, e):
        x, y = self.lienzo.canvasx(e.x), self.lienzo.canvasy(e.y)
        for x1, y1, x2, y2, k in self.zonas:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return next((f for f in self.filas if f["key"] == k), None)
        return None

    def mover_mouse(self, e):
        c = self.lienzo
        c.delete("reloj")
        if self.vista == "gantt" and getattr(self, "g_geo", None):
            t0, ppm, xg = self.g_geo
            x = c.canvasx(e.x)
            if x >= xg:   # línea con la hora exacta donde está el mouse
                m = t0 + (x - xg) / ppm
                alto = float(c.cget("scrollregion").split()[3]) if c.cget("scrollregion") else 400
                c.create_line(x, 24, x, alto, fill="#7a7a7a", dash=(2, 3), tags="reloj")
                c.create_rectangle(x - 20, 6, x + 20, 24, fill=BG3, outline="#7a7a7a",
                                   tags="reloj")
                c.create_text(x, 15, text=hhmm(m), fill="white", font=(FUENTE, 8, "bold"),
                              tags="reloj")
                if self.medida and self.medida[1] is None:   # esperando el segundo punto
                    self.pintar_medida(self.minuto_en(x), "reloj")
        f = self.en(e)
        if not f:
            self.lienzo.configure(cursor="")
            return
        if self.vista == "gantt" and not f.get("pausa"):
            xm, ym = self.lienzo.canvasx(e.x), self.lienzo.canvasy(e.y)
            z = next((z for z in getattr(self, "imprev_zonas", [])
                      if z[3]["key"] == f["key"] and z[0] + 2 < xm <= z[1] + 1
                      and abs(ym - z[2]) <= 9), None)
            if z:
                g, xo = z[3], z[3]["it"]["obj"]
                self.lienzo.configure(cursor="")
                self.pie.configure(fg="#bbbbbb", text=(
                    f"Imprevistos de {xo.get('sigla')} ({xo['texto']}):  {fmt_min(g['imprev'])}"
                    f"   ·   {self.pct_imprev(xo)} de {fmt_horas(g['dur'])} (importancia "
                    f"{xo.get('imp') or 2})   ·   {hhmm(g['fin_tarea'])}–{hhmm(g['fin'])}"))
                return
        modo = self.barra_en(e, f["key"])
        if (f.get("fija") and self.vista == "gantt" and f["key"] in self.barras
                and abs(self.lienzo.canvasx(e.x) - self.barras[f["key"]][1]) <= 8
                and -18 <= self.lienzo.canvasy(e.y) - self.barras[f["key"]][3] <= -5):
            self.lienzo.configure(cursor="hand2")
            self.pie.configure(fg="#bbbbbb", text=f"Fijada a las {hhmm(f['ini'])}. Clic en la "
                               "marquita para soltarla (vuelve a horario automático).")
            return
        self.lienzo.configure(cursor={"estirar": "sb_h_double_arrow", "correr": "fleur"}.get(
            modo, "hand2"))
        x = f["it"]["obj"]
        if modo:
            self.pie.configure(fg="#bbbbbb", text=(
                "Arrastrá el borde para cambiar la duración (con Shift, de a 5 min)"
                if modo == "estirar" else
                "Arrastrá la barra para fijarla a otra hora · clic derecho → volver al horario "
                "automático"))
            return
        if f.get("corrida") and f.get("pausa"):
            self.pie.configure(fg=NARANJA, text=(
                f"⚠ {x.get('texto', 'Pausa')}: la pusiste a las {hhmm(f['ini'] - f['corrida'])}, "
                f"pero queda a las {hhmm(f['ini'])} ({fmt_min(f['corrida'])} tarde) "
                + ("porque a esa hora hay otra cosa con horario fijo (una barra fijada o lo de "
                   "antes de un hito), que no se corta." if x.get("corta") else
                   "porque espera a que termine lo de antes. Para que empiece en punto: doble "
                   "clic → tildá «Empezar en punto».")))
            return
        if f.get("corrida") and f.get("pasa_de"):
            nom_h, ini_h = f["pasa_de"]
            self.pie.configure(fg=NARANJA, text=(
                f"⚠ {x.get('sigla')}: tenía que terminar cuando empieza {nom_h} "
                f"({hhmm(ini_h)}), pero termina {hhmm(f['fin_tarea'])}: "
                f"{fmt_min(f['corrida'])} de más. No entra lo de antes: achicá o sacá algo, "
                "o arrancá más temprano."))
            return
        if f.get("corrida"):
            pedido = (f"que termine a las {hhmm(f['fin_tarea'] - f['corrida'])}"
                      if f.get("solo_fin") else f"a las {hhmm(f['ini'] - f['corrida'])}")
            self.pie.configure(fg=NARANJA, text=(
                f"⚠ {x.get('sigla')}: la fijaste {pedido}, pero se corre "
                f"{fmt_min(f['corrida'])}: {hhmm(f['ini'])}–{hhmm(f['fin_tarea'])}, por lo que "
                "tiene que terminar antes (dependencias o la barra anterior)."))
            return
        if f.get("hito"):
            self.pie.configure(text=f"◆ {x.get('texto', 'Hito')}  a las {hhmm(f['ini'])}"
                               + (f"  ·  dura {fmt_horas(f['dur'])}" if f["dur"] else "")
                               + "   (doble clic: editar y armar lo de antes)", fg="#bbbbbb")
            return
        if f.get("libre"):
            self.pie.configure(text=f"Tiempo libre antes del hito: {fmt_horas(f['dur'])}  ·  "
                               f"{hhmm(f['ini'])}–{hhmm(f['fin'])}", fg="#bbbbbb")
            return
        if f.get("pausa"):
            self.pie.configure(text=f"{x.get('texto', 'Pausa')}  ·  {fmt_horas(f['dur'])}  ·  "
                               f"{hhmm(f['ini'])}–{hhmm(f['fin'])}   (doble clic: editar)",
                               fg="#bbbbbb")
            return
        tipo = self.tipo_de(x)
        venc = f.get("vencida") and not f.get("corrida")
        self.pie.configure(fg=NARANJA if venc else "#bbbbbb", text=(
            ("⚠ ya tendría que estar y no está tildada (tildala, clic derecho → Avance, "
             "o ⟳ Reorganizar)   ·   " if venc else "") +
            f"{f['orden']}.  {x.get('sigla')} = {x['texto']}   ·   {fmt_horas(f['dur'])}   ·   "
            f"importancia {x.get('imp') or 2} × urgencia {x.get('urg') or 2} = {f['valor']}"
            + (f"   ·   {x['avance']}% hecho" if x.get("avance") and not x.get("hecha") else "")
            + (f"   ·   LIBRE: de {fmt_horas(f['dur_orig'])} a {fmt_horas(f['dur'])}"
               if f.get("dur_orig") and f["dur_orig"] != f["dur"] else
               "   ·   duración LIBRE" if x.get("libre") else "")
            + (f"   ·   {tipo['nombre']}" if tipo else "")
            + (f"   ·   imprevistos {fmt_min(f['imprev'])} ({self.pct_imprev(x)})"
               if f.get("imprev", 0) >= 0.5 else "")
            + f"   ·   {hhmm(f['ini'])}–{hhmm(f['fin'])}"))

    # ---------- medir entre dos puntos del Gantt ----------
    def minuto_en(self, x):
        """Minuto del día en la x del Gantt, pegado a un borde de barra si está cerca."""
        t0, ppm, xg = self.g_geo
        m = t0 + (max(x, xg) - xg) / ppm
        cerca = min(getattr(self, "g_bordes", []) or [m], key=lambda b: abs(b - m))
        return cerca if abs(cerca - m) * ppm <= 6 else round(m)

    def medir_clic(self, e):
        if self.vista != "gantt" or not getattr(self, "g_geo", None):
            return "break"
        x, y = self.lienzo.canvasx(e.x), self.lienzo.canvasy(e.y)
        if x < self.g_geo[2]:
            return "break"
        m = self.minuto_en(x)
        if self.medida and self.medida[1] is None and m != self.medida[0]:
            self.medida[1] = m   # segundo punto
        else:
            self.medida = [m, None, y]
            self.pie.configure(fg="#4FD1C5", text=(
                f"Medir desde {hhmm(m)}: Ctrl+clic en el otro punto (se pega a los bordes de "
                "las barras)   ·   Esc borra la medición"))
        self.pintar_medida()
        return "break"

    def medir_arrastrar(self, e):
        if not self.medida or self.vista != "gantt":
            return "break"
        m = self.minuto_en(self.lienzo.canvasx(e.x))
        if m != self.medida[0]:
            self.medida[1] = m
            self.lienzo.delete("reloj")
            self.pintar_medida()
        return "break"

    def borrar_medida(self):
        self.medida = None
        self.lienzo.delete("medida")
        self.lienzo.delete("reloj")
        self.pie.configure(fg="#bbbbbb", text="")

    def pintar_medida(self, provisoria=None, tag="medida"):
        """Dos líneas verticales con una flecha entre ellas y el tiempo que hay en el medio."""
        c = self.lienzo
        if tag == "medida":
            c.delete("medida")
        if not self.medida or self.vista != "gantt" or not getattr(self, "g_geo", None):
            return
        a, b, y = self.medida
        b = provisoria if b is None else b
        t0, ppm, xg = self.g_geo
        X = lambda m: xg + (m - t0) * ppm
        col = "#4FD1C5"
        alto = getattr(self, "g_alto", 400)
        for m in (a, b):
            if m is None:
                continue
            c.create_line(X(m), 26, X(m), alto, fill=col, width=2, dash=(4, 2), tags=tag)
        if b is None or b == a:
            return
        x1, x2 = sorted((X(a), X(b)))
        c.create_line(x1, y, x2, y, fill=col, width=2, arrow="both", arrowshape=(7, 9, 3),
                      tags=tag)
        d = abs(b - a)
        txt = f"{fmt_min(d)}   {hhmm(min(a, b))}–{hhmm(max(a, b))}"
        xm = (x1 + x2) / 2
        t = c.create_text(xm, y - 14, text=txt, fill="#111111", font=(FUENTE, 9, "bold"),
                          tags=tag)
        bx = c.bbox(t)
        r = c.create_rectangle(bx[0] - 5, bx[1] - 2, bx[2] + 5, bx[3] + 2, fill=col,
                               outline=col, tags=tag)
        c.tag_raise(t, r)
        if tag == "medida" and self.medida[1] is not None:
            self.pie.configure(fg=col, text=(
                f"Entre {hhmm(min(a, b))} y {hhmm(max(a, b))} hay {fmt_min(d)}"
                "   ·   Ctrl+clic: medir otra vez   ·   Esc: borrar"))

    def pct_imprev(self, x):
        """El % de imprevistos que le toca a la tarea según su importancia, como texto."""
        try:
            p4 = float(self.cfgp.get("imprev_pct", 10) or 0)
        except (TypeError, ValueError):
            p4 = 10.0
        v = p4 * int(x.get("imp") or 2) / 4
        return f"{v:g}".replace(".", ",") + " %"

    def barra_en(self, e, key):
        """'estirar' (borde derecho), 'correr' (sobre la barra) o None."""
        if self.vista != "gantt" or key not in getattr(self, "barras", {}):
            return None
        x = self.lienzo.canvasx(e.x)
        xs, xi, xf, yc = self.barras[key]
        if abs(self.lienzo.canvasy(e.y) - yc) > 10:
            return None
        if abs(x - xf) <= 6:
            return "estirar"
        if xs - 3 <= x <= xf:
            return "correr"
        return None

    def alternar_libre(self, f):
        x = f["it"]["obj"]
        if x.get("libre"):
            x.pop("libre", None)
        else:
            x["libre"] = True
        self.guardar()

    def clic(self, e):
        f = self.en(e)
        if (f and not f.get("pausa") and self.vista == "gantt"
                and 0 <= self.lienzo.canvasx(e.x) - self.colx.get("F/L", -999) <= 40):
            self._arr = None   # clic en FIJA / LIBRE: cambia
            self.alternar_libre(f)
            return
        self._arr = ({"f": f, "x": e.x, "y": e.y, "mov": False}
                     if f and not f.get("pausa") else None)
        if (f and f.get("fija") and self.vista == "gantt" and f["key"] in self.barras
                and abs(self.lienzo.canvasx(e.x) - self.barras[f["key"]][1]) <= 8
                and -18 <= self.lienzo.canvasy(e.y) - self.barras[f["key"]][3] <= -5):
            self._arr = None   # clic en la marquita blanca: vuelve a horario automático
            self.fijar(f["key"], None)
            return
        if self._arr and self.vista == "gantt" and self.lienzo.canvasx(e.x) >= self.g_geo[2] - 4:
            self._arr["modo"] = self.barra_en(e, f["key"])
            if not self._arr["modo"]:
                self._arr = None
        if f and f.get("bloque") and not f.get("fija") and self.vista == "fichas":
            self._arr = None   # lo de antes de un hito se ordena en el hito

    def arrastrar(self, e):
        a = self._arr
        if not a:
            return
        if not a["mov"] and abs(e.x - a["x"]) + abs(e.y - a["y"]) < 6:
            return
        a["mov"] = True
        c = self.lienzo
        c.delete("guia")
        if a.get("modo"):
            t0, ppm, _ = self.g_geo
            f = a["f"]
            xs, xi, xf, yc = self.barras[f["key"]]
            if a["modo"] == "correr":
                c.configure(cursor="fleur")
                ini = f["ini"] + (e.x - a["x"]) / ppm
                ini = round(ini / 5) * 5
                a["valor"] = ini
                x1 = xi + (ini - f["ini"]) * ppm
                x2 = x1 + (xf - xi)
                txt = hhmm(ini)
            else:
                c.configure(cursor="sb_h_double_arrow")
                paso = 5 if e.state & 0x0001 else 15   # con Shift, de a 5 minutos
                fin = f["ini"] + (c.canvasx(e.x) - xi) / ppm
                dur = max(paso, round((fin - f["ini"]) / paso) * paso)
                a["valor"] = dur
                x1, x2 = xi, xi + dur * ppm
                txt = fmt_horas(dur)
            c.create_rectangle(x1, yc - 10, x2, yc + 10, outline=NARANJA, width=2, tags="guia")
            c.create_text(x2 + 6, yc - 12, anchor="w", text=txt, fill=NARANJA, tags="guia",
                          font=(FUENTE, 10, "bold"))
            return
        c.configure(cursor="fleur")
        _, linea = self.destino(e)
        if linea:
            c.create_line(*linea, fill=NARANJA, width=3, tags="guia")
        c.create_text(c.canvasx(e.x) + 14, c.canvasy(e.y), anchor="w", tags="guia",
                      text=a["f"]["it"]["obj"].get("sigla") or "?", fill=NARANJA,
                      font=(FUENTE, 12, "bold"))

    def soltar(self, e):
        a, self._arr = self._arr, None
        self.lienzo.delete("guia")
        self.lienzo.configure(cursor="")
        if not a:
            return
        if a["mov"] and a.get("modo") == "correr":
            if abs(a["valor"] - a["f"]["ini"]) >= 5:   # un toquecito sin querer no la fija
                self.fijar(a["f"]["key"], a["valor"], a["f"])
        elif a["mov"] and a.get("modo") == "estirar":
            if self.horas_de(a["f"]["key"])[1]:   # con hora de fin: se corre el fin
                self.poner_horas(a["f"]["key"], hhmm(a["f"]["ini"]),
                                 hhmm(a["f"]["ini"] + a["valor"]))
            else:
                a["f"]["it"]["obj"]["dur"] = a["valor"]
                self.guardar()
        elif a.get("modo"):
            return
        elif a["mov"]:
            self.mover_a(a["f"]["key"], self.destino_con(a, e))
        elif self.vista == "gantt" and self.lienzo.canvasx(e.x) < 10 + 26 + 56:
            # en el Gantt, clic en el número de orden / sigla = tildar
            self.alternar(a["f"])

    def destino_con(self, a, e):
        self._arr = a
        try:
            return self.destino(e)[0]
        finally:
            self._arr = None

    def doble_clic(self, e):
        f = self.en(e)
        if f and f.get("hito"):
            self.editar_hito(f["it"]["obj"])
        elif f and f.get("libre"):
            return
        elif f and f.get("pausa"):
            self.editar_pausa(f["it"]["obj"])
        elif f:
            self.editar(f["it"])

    def clic_derecho(self, e):
        f = self.en(e)
        if not f:
            return
        it = f["it"]
        x = it["obj"]
        m = self.app.menu()
        if f.get("libre"):
            return
        if f.get("hito"):
            m.add_command(label="Editar hito…", command=lambda: self.editar_hito(x))
            m.add_command(label="Eliminar hito", foreground=ROJO,
                          command=lambda: (self.hitos().remove(x), self.guardar()))
            m.tk_popup(e.x_root, e.y_root)
            return
        if f.get("pausa"):
            nom = {"traslado": "traslado", "espontanea": "tarea espontánea"}.get(
                x.get("clase"), "pausa")
            m.add_command(label=f"Editar {nom}…", command=lambda: self.editar_pausa(x))
            if x.get("clase") == "espontanea":
                m.add_command(label="Marcar pendiente" if x.get("hecha") else "Marcar hecha ✔",
                              command=lambda: (x.pop("hecha", None) if x.get("hecha")
                                               else x.update(hecha=True), self.guardar()))
            self.menu_hitos(m, f["key"])
            m.add_command(label=f"Eliminar {nom}", foreground=ROJO,
                          command=lambda: (self.pausas().remove(x), self.guardar()))
            m.tk_popup(e.x_root, e.y_root)
            return
        m.add_command(label="Marcar pendiente" if x.get("hecha") else "Marcar hecha ✔",
                      command=lambda: self.alternar(f))
        m.add_command(label="Editar ficha…", command=lambda: self.editar(it))
        sub_av = self.app.menu()
        for pc in (0, 10, 25, 50, 75, 90, 100):
            sub_av.add_command(label=f"{pc}%" + ("   ←" if int(x.get("avance") or 0) == pc else ""),
                               command=lambda pc=pc: self.poner_avance(f, pc))
        m.add_cascade(label=f"Avance ({100 if x.get('hecha') else int(x.get('avance') or 0)}%)",
                      menu=sub_av)
        m.add_command(label="Duración FIJA (que no se ajuste)" if x.get("libre") else
                      "Duración LIBRE (se ajusta para que entre)",
                      command=lambda: self.alternar_libre(f))
        m.add_separator()
        tareas_f = [g for g in self.filas if not g.get("pausa")
                    and (g.get("fija") or not g.get("bloque"))]
        if f.get("fija") or not f.get("bloque"):
            sub = self.app.menu()
            for n in range(len(tareas_f)):
                sub.add_command(label=f"{n + 1}" + ("   ← ahora" if tareas_f[n] is f else ""),
                                command=lambda n=n: self.mover_a(f["key"], n))
            m.add_cascade(label="Mover a la posición", menu=sub)
        self.menu_hitos(m, f["key"])
        if f.get("fija"):
            m.add_command(label=f"Soltar el horario fijo ({hhmm(f['ini'])})",
                          command=lambda: self.fijar(f["key"], None))
        elif not f.get("pausa") and not f.get("bloque"):
            m.add_command(label=f"Fijar el comienzo a las {hhmm(f['ini'])}  (o doble clic → "
                                "Empieza a las)",
                          command=lambda: self.fijar(f["key"], int(round(f["ini"]))))
        n_fijas = len(self.fijas_t())
        if n_fijas > 1:
            m.add_command(label=f"Soltar TODOS los horarios fijos ({n_fijas})",
                          command=self.soltar_fijas)
        if self.orden():
            m.add_command(label="Volver al orden automático",
                          command=lambda: self.poner_orden(None))
        m.add_separator()
        m.add_command(label="Quitar del plan", command=lambda: self.quitar(it))
        m.tk_popup(e.x_root, e.y_root)

    def soltar_fijas(self):
        """Todas las barras vuelven a horario automático (se van las marquitas blancas)."""
        dia = self.app.diario.get(date.today().isoformat(), {})
        if dia.pop("fijas", None):
            self.guardar()

    def menu_hitos(self, m, key):
        """Opciones 'Poner antes de ◆ …' / 'Sacar de ◆ …'."""
        actual = self.hito_de(key)
        for h in self.hitos():
            if h is not actual:
                m.add_command(label=f"Poner antes de ◆ {h.get('texto')} {h.get('hora')}",
                              command=lambda h=h: (self.poner_antes(key, h), self.guardar()))
        if actual is not None:
            m.add_command(label=f"Sacar de ◆ {actual.get('texto')}",
                          command=lambda: (self.poner_antes(key, None), self.guardar()))

    def poner_avance(self, f, pc):
        x = f["it"]["obj"]
        if pc >= 100:
            x.pop("avance", None)
            if not x.get("hecha"):
                self.alternar(f)   # 100 % = hecha
            return
        if pc:
            x["avance"] = pc
        else:
            x.pop("avance", None)
        if x.get("hecha"):
            self.alternar(f)
        else:
            self.guardar()

    def alternar(self, f):
        it = f["it"]
        x = it["obj"]
        if it["clase"] == "t":
            self.app.alternar_hecha(x)
        else:
            marcar_hecha(x, not x.get("hecha"))
            self.app.cambio_dia()

    def quitar(self, it):
        it["obj"].pop("plan", None)
        self.guardar()

    # ---------- diálogos ----------
    def elegir_tareas(self):
        a = self.app
        hoy = date.today().isoformat()
        d = a.dialogo("Agregar al plan de hoy")
        d.attributes("-topmost", True)
        d.transient(self.top)
        cand = []
        for it in a.diario.get(hoy, {}).get("items", []):
            if not it.get("hecha") and not it.get("paso"):
                cand.append(("HOY", a.cfg.get("diario_color", COLOR_DIA), it))
        cats = a.cfg["categorias"]
        for t in sorted((t for t in a.tareas if not t["hecha"]), key=a.orden):
            c = cats[t.get("cat", 0) % len(cats)]
            cand.append((c["nombre"], c["color"], t))
        if not cand:
            a.lbl(d, "No hay tareas pendientes.").pack(anchor="w")
        cont = tk.Frame(d, bg=BG)
        cont.pack(fill="both", expand=True)
        vs = []
        grupo = None
        for n, (g, col, x) in enumerate(cand):
            if g != grupo:
                tk.Label(cont, text=g.upper(), bg=BG, fg=col, font=(FUENTE, 8, "bold")).grid(
                    row=2 * n, column=0, sticky="w", pady=(8, 0))
                grupo = g
            v = tk.BooleanVar(value=x.get("plan") == hoy)
            vence = f"   ({a.estado_vence(x)[0]})" if x.get("vence") else ""
            tk.Checkbutton(cont, text=x["texto"] + vence, variable=v, bg=BG, fg="white",
                           selectcolor=BG3, activebackground=BG, activeforeground="white",
                           font=(FUENTE, 9), anchor="w").grid(row=2 * n + 1, column=0, sticky="w")
            vs.append((v, x))

        def ok():
            for v, x in vs:
                if v.get():
                    x["plan"] = hoy
                    x.setdefault("sigla", sigla_auto(x["texto"]))
                elif x.get("plan") == hoy:
                    x.pop("plan", None)
            d.destroy()
            self.guardar()
        fb = tk.Frame(d, bg=BG)
        fb.pack(fill="x", pady=(12, 0))
        a.boton(fb, "Listo", ok, bg="#245c34", hover="#2f7a45").pack(side="right")
        a.boton(fb, "Cancelar", d.destroy, bg=BG3).pack(side="right", padx=6)

    def editar(self, it):
        a = self.app
        x = it["obj"]
        d = a.dialogo("Ficha")
        d.attributes("-topmost", True)
        d.transient(self.top)
        a.lbl(d, x["texto"]).grid(row=0, column=0, columnspan=4, sticky="w")
        v_partir = tk.BooleanVar(value=bool(x.get("partir")))
        tk.Checkbutton(d, text="Se puede partir: una pausa con hora (almuerzo), un hito o una "
                               "barra fija la cortan y sigue después",
                       variable=v_partir, bg=BG, fg="#bbbbbb", selectcolor=BG3,
                       activebackground=BG, activeforeground="white", font=(FUENTE, 8),
                       wraplength=330, justify="left").grid(row=1, column=0, columnspan=4,
                                                            sticky="w", pady=(2, 6))

        a.lbl(d, "Sigla").grid(row=2, column=0, sticky="w")
        e_sig = a.ent(d, x.get("sigla") or sigla_auto(x["texto"]), 8)
        e_sig.grid(row=2, column=1, sticky="w", ipady=2)

        a.lbl(d, "Tipo").grid(row=3, column=0, sticky="w", pady=4)
        tipos = self.cfgp.get("tipos") or []
        nombres = ["(sin tipo)"] + [t["nombre"] for t in tipos]
        v_tipo = tk.StringVar(value=x["tipo"] if x.get("tipo") in nombres[1:] else nombres[0])
        om = tk.OptionMenu(d, v_tipo, *nombres)
        om.configure(bg=BG3, fg="white", relief="flat", highlightthickness=0, font=(FUENTE, 9))
        om.grid(row=3, column=1, columnspan=3, sticky="w", pady=4)

        aplicar = []   # guardar(), para el doble clic en un número

        def botonera(fila, txt, n, valor):
            a.lbl(d, txt).grid(row=fila, column=0, sticky="w", pady=2)
            f = tk.Frame(d, bg=BG)
            f.grid(row=fila, column=1, columnspan=3, sticky="w")
            v = tk.IntVar(value=int(valor))
            bs = []

            def pintar():
                for i, b in bs:
                    b.configure(bg=AMARILLO if v.get() == i else BG3,
                                fg="#111111" if v.get() == i else "white")
            for i in range(n, 0, -1):   # el más importante a la izquierda
                b = tk.Label(f, text=f" {i} ", font=(FUENTE, 10, "bold"), cursor="hand2", padx=4)
                b.pack(side="left", padx=(0, 3))
                b.bind("<Button-1>", lambda e, i=i: (v.set(i), pintar()))
                # doble clic en el número: lo elige y guarda la ficha
                b.bind("<Double-Button-1>", lambda e, i=i: (v.set(i), pintar(),
                                                            aplicar[0]() if aplicar else None))
                bs.append((i, b))
            tk.Label(f, text="← más" if n == 4 else "", bg=BG, fg=GRIS,
                     font=(FUENTE, 8)).pack(side="left", padx=(4, 0))
            pintar()
            return v
        v_imp = botonera(4, "Importancia", 4, x.get("imp") or 2)
        v_urg = botonera(5, "Urgencia", 3, x.get("urg") or 2)

        a.lbl(d, "Duración").grid(row=6, column=0, sticky="w", pady=4)
        e_dur = a.ent(d, fmt_horas(x.get("dur") or 30).replace(" h", ""), 8)
        e_dur.grid(row=6, column=1, sticky="w", ipady=2)
        fd = tk.Frame(d, bg=BG)
        fd.grid(row=6, column=2, columnspan=2, sticky="w", padx=(4, 0))
        a.lbl(fd, "h ").pack(side="left")
        for txt in ("1/4", "1/2", "3/4", "1", "1 1/2", "2"):
            bd = a.boton(fd, txt, lambda v=txt: (e_dur.delete(0, "end"), e_dur.insert(0, v)),
                         bg=BG3, tam=8)
            bd.pack(side="left", padx=(0, 3))
            bd.bind("<Double-Button-1>", lambda e: aplicar[0]() if aplicar else None)
        a.lbl(d, "Setup").grid(row=7, column=0, sticky="w")
        e_su = a.ent(d, "" if x.get("setup") in (None, "") else str(x["setup"]), 8)
        e_su.grid(row=7, column=1, sticky="w", ipady=2)
        a.lbl(d, f"min  (vacío = {self.cfgp.get('setup', 5)})").grid(row=7, column=2,
                                                                     columnspan=2, sticky="w")

        # dependencias
        otros = [o for o in self.items() if o["key"] != it["key"]]
        h_ini0, h_fin0 = self.horas_de(it["key"])
        a.lbl(d, "Empieza a las").grid(row=8, column=0, sticky="w", pady=(6, 0))
        fh = tk.Frame(d, bg=BG)
        fh.grid(row=8, column=1, columnspan=3, sticky="w", pady=(6, 0))
        e_hi = a.ent(fh, h_ini0 or "", 6)
        e_hi.pack(side="left", ipady=2)
        a.lbl(fh, "   termina a las ").pack(side="left")
        e_hf = a.ent(fh, h_fin0 or "", 6)
        e_hf.pack(side="left", ipady=2)
        tk.Label(d, text="vacío = automático · con las dos, dura lo que hay entre medio · "
                         "solo el fin: se arma para atrás", bg=BG, fg=GRIS, font=(FUENTE, 7)
                 ).grid(row=9, column=0, columnspan=4, sticky="w")
        tk.Label(d, text="Depende de", bg=BG, fg="white", font=(FUENTE, 9, "bold")).grid(
            row=10, column=0, columnspan=4, sticky="w", pady=(10, 2))
        actuales = {dd["key"]: dd.get("modo", "fin") for dd in x.get("deps") or []}
        opciones = {"—": None, "empieza después de": "fin", "empieza junto con": "junto",
                    "termina cuando empieza": "hasta"}
        inv = {v: k for k, v in opciones.items()}
        # también pausas, traslados e hitos (solo para "termina cuando empieza")
        otros = ([(o["key"], f"{o['obj'].get('sigla')} · {o['obj']['texto']}", o["color"], True)
                  for o in otros]
                 + [(f"p{p.get('id')}", p.get("texto", "Pausa"),
                     colores_pausa(p)[0], False) for p in self.pausas()]
                 + [(f"h{h.get('id')}", f"◆ {h.get('texto')} {h.get('hora')}", "#F2CC60", False)
                    for h in self.hitos()])
        v_deps = []
        for n, (k, txt, col, es_tarea) in enumerate(otros):
            v = tk.StringVar(value=inv.get(actuales.get(k), "—"))
            omd = tk.OptionMenu(d, v, *(opciones if es_tarea else
                                        ["—", "termina cuando empieza"]))
            omd.configure(bg=BG3, fg="white", relief="flat", highlightthickness=0,
                          font=(FUENTE, 8), width=19)
            omd.grid(row=11 + n, column=0, columnspan=2, sticky="w", pady=1)
            tk.Label(d, text=txt, bg=BG, fg=col, font=(FUENTE, 9), anchor="w").grid(
                row=11 + n, column=2, columnspan=2, sticky="w", padx=4)
            v_deps.append((v, k))
        if not otros:
            a.lbl(d, "(agregá más tareas al plan para encadenarlas)").grid(
                row=11, column=0, columnspan=4, sticky="w")

        def guardar(ev=None):
            try:
                dur = parse_dur_plan(e_dur.get())
            except (ValueError, ZeroDivisionError):
                messagebox.showerror("Duración", "No entiendo la duración.\n"
                                     "En horas: 1/4 · 1/2 · 3/4 · 1 · 1 1/4 · 1,5\n"
                                     "En minutos: 20 min", parent=d)
                return
            su = e_su.get().strip()
            try:
                su = None if su == "" else max(0, int(float(su)))
            except ValueError:
                su = None
            horas = []
            for e_h, nom in ((e_hi, "comienzo"), (e_hf, "fin")):
                t = e_h.get().strip()
                if not t:
                    horas.append(None)
                    continue
                m_ = hora_a_min(t)
                if m_ is None:
                    messagebox.showerror("Hora", f"No entiendo la hora de {nom}.\n"
                                         "Poné, por ejemplo: 13:00 · 13.30 · 9", parent=d)
                    return
                horas.append(hhmm(m_))
            if all(horas) and hora_a_min(horas[1]) <= hora_a_min(horas[0]):
                messagebox.showerror("Hora", "La hora de fin tiene que ser después de la de "
                                     "comienzo.", parent=d)
                return
            cambio_horas = tuple(horas) != (h_ini0, h_fin0)
            x["sigla"] = (e_sig.get().strip() or sigla_auto(x["texto"]))[:6].upper()
            if v_tipo.get() in nombres[1:]:
                x["tipo"] = v_tipo.get()
            else:
                x.pop("tipo", None)
            # la próxima tarea que cargues arranca con este tipo
            if self.cfgp.get("ultimo_tipo") != x.get("tipo"):
                self.app.cfg["plan"]["ultimo_tipo"] = x.get("tipo")
                self.app.guardar_config()
            x["imp"], x["urg"], x["dur"] = v_imp.get(), v_urg.get(), dur
            if v_partir.get():
                x["partir"] = True
            else:
                x.pop("partir", None)
            if su is None:
                x.pop("setup", None)
            else:
                x["setup"] = su
            x["deps"] = [{"key": k, "modo": opciones[v.get()]} for v, k in v_deps
                         if opciones.get(v.get())]
            if sum(1 for dd in x["deps"] if dd["modo"] == "hasta") > 1:  # una sola
                primero = next(dd for dd in x["deps"] if dd["modo"] == "hasta")
                x["deps"] = [dd for dd in x["deps"] if dd["modo"] != "hasta" or dd is primero]
            d.destroy()
            if cambio_horas:
                self.poner_horas(it["key"], *horas)   # también guarda
            else:
                self.guardar()
        fb = tk.Frame(d, bg=BG)
        fb.grid(row=12 + len(otros), column=0, columnspan=4, sticky="e", pady=(12, 0))
        a.boton(fb, "Guardar", guardar, bg="#245c34", hover="#2f7a45").pack(side="right")
        a.boton(fb, "Cancelar", d.destroy, bg=BG3).pack(side="right", padx=6)
        aplicar.append(guardar)
        d.bind("<Return>", guardar)
        e_sig.focus_force()
        e_sig.select_range(0, "end")

    def editar_tipos(self):
        a = self.app
        d = a.dialogo("Tipos de actividad")
        d.attributes("-topmost", True)
        d.transient(self.top)
        tipos = [dict(t, orig=t["nombre"]) for t in self.cfgp.get("tipos") or []]
        a.lbl(d, "Cada tipo se ve como un marco distinto en las fichas.").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        filas = []
        marcos_n = [n for _, n in MARCOS]

        def armar():
            for w in list(d.grid_slaves()):
                if int(w.grid_info()["row"]) >= 1:
                    w.destroy()
            filas.clear()
            for i, t in enumerate(tipos):
                e = a.ent(d, t["nombre"], 26)
                e.grid(row=1 + i, column=0, sticky="w", pady=2, ipady=2)
                v = tk.StringVar(value=dict(MARCOS).get(t.get("marco"), marcos_n[0]))
                om = tk.OptionMenu(d, v, *marcos_n)
                om.configure(bg=BG3, fg="white", relief="flat", highlightthickness=0,
                             font=(FUENTE, 8), width=18)
                om.grid(row=1 + i, column=1, padx=6)
                fl = tk.Frame(d, bg=BG)
                fl.grid(row=1 + i, column=2)
                for txt, delta in (("▲", -1), ("▼", 1)):
                    j = i + delta
                    activo = 0 <= j < len(tipos)
                    b = tk.Label(fl, text=txt, bg=BG, fg="white" if activo else "#333333",
                                 cursor="hand2" if activo else "", font=(FUENTE, 9))
                    b.pack(side="left", padx=1)
                    if activo:
                        b.bind("<Button-1>", lambda ev, i=i, j=j: (
                            leer(), tipos.__setitem__(slice(None), mover(tipos, i, j)), armar()))
                x = tk.Label(d, text="×", bg=BG, fg=ROJO, cursor="hand2", font=(FUENTE, 11))
                x.grid(row=1 + i, column=3, padx=(4, 0))
                x.bind("<Button-1>", lambda ev, i=i: (leer(), tipos.pop(i), armar()))
                filas.append((e, v))
            n = len(tipos) + 1
            a.boton(d, "+ Agregar tipo", lambda: (leer(), tipos.append(
                {"nombre": "Nuevo tipo", "marco": "doble"}), armar()), bg=BG3, tam=9).grid(
                row=n, column=0, sticky="w", pady=(8, 0))
            fb = tk.Frame(d, bg=BG)
            fb.grid(row=n + 1, column=0, columnspan=4, sticky="e", pady=(12, 0))
            a.boton(fb, "Guardar", guardar, bg="#245c34", hover="#2f7a45").pack(side="right")
            a.boton(fb, "Cancelar", d.destroy, bg=BG3).pack(side="right", padx=6)

        def mover(lst, i, j):
            lst = list(lst)
            lst[i], lst[j] = lst[j], lst[i]
            return lst

        def leer():
            inv = {n: k for k, n in MARCOS}
            for (e, v), t in zip(filas, tipos):
                t["nombre"] = e.get().strip() or t["nombre"]
                t["marco"] = inv.get(v.get(), "simple")

        def guardar():
            leer()
            # si renombraste un tipo, las fichas que lo usaban lo siguen usando
            renom = {t["orig"]: t["nombre"] for t in tipos if t.get("orig")}
            objs = list(self.app.tareas) + [i for dd in self.app.diario.values()
                                            for i in dd.get("items", [])]
            for o in objs:
                if o.get("tipo") in renom:
                    o["tipo"] = renom[o["tipo"]]
            self.cfgp["tipos"] = [{"nombre": t["nombre"], "marco": t["marco"]} for t in tipos]
            self.app.guardar_config()
            d.destroy()
            self.guardar()
        armar()


# ==========================================================
# INICIO (una sola instancia)
# ==========================================================
def escuchar_otras(app, candado):
    """Si se abre el programa otra vez, la copia nueva le pide a esta que se muestre."""
    while True:
        try:
            con, _ = candado.accept()
            with con:
                pedido = con.recv(32)
                if pedido.startswith(b"mostrar"):
                    con.sendall(VERSION.encode())  # la copia nueva compara versiones
                    app.cola.put("mostrar")
                elif pedido.startswith(b"cerrar"):
                    app.cola.put("cerrar")
        except OSError:
            return


def main():
    candado = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        candado.bind(("127.0.0.1", PUERTO_INSTANCIA))
        candado.listen(5)
    except OSError:
        # ya hay una copia abierta
        try:
            with socket.create_connection(("127.0.0.1", PUERTO_INSTANCIA), timeout=2) as c:
                c.sendall(b"mostrar")
                try:
                    otra = c.recv(64).decode(errors="ignore")
                except OSError:
                    otra = ""
            if otra == VERSION:
                return  # es esta misma versión: se muestra sola
            r = tk.Tk()
            r.withdraw()
            if otra:
                # "--actualizado": lo abrió "Buscar actualización", reemplaza a la vieja sin preguntar
                cerrar = "--actualizado" in sys.argv or messagebox.askyesno(
                    "Tareas Widget", f"Está abierta la versión {otra}.\n\n"
                    f"¿Cerrarla y abrir esta ({VERSION})?")
                r.destroy()
                if not cerrar:
                    return
                with socket.create_connection(("127.0.0.1", PUERTO_INSTANCIA), timeout=2) as c:
                    c.sendall(b"cerrar")
                for _ in range(40):  # esperar a que libere el puerto
                    _reloj.sleep(0.25)
                    candado.close()
                    candado = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    try:
                        candado.bind(("127.0.0.1", PUERTO_INSTANCIA))
                        candado.listen(5)
                        break
                    except OSError:
                        pass
                else:
                    return
            else:
                messagebox.showwarning(
                    "Tareas Widget",
                    "Ya hay un Tareas Widget abierto de una VERSIÓN ANTERIOR.\n\n"
                    "Cerralo: clic derecho en su ícono junto al reloj → Salir\n"
                    "(o Administrador de tareas → finalizar 'pythonw.exe'),\n"
                    "y después abrí este archivo de nuevo.")
                r.destroy()
                return
        except OSError:
            r = tk.Tk()
            r.withdraw()
            messagebox.showwarning(
                "Tareas Widget",
                "Ya hay un Tareas Widget abierto de una VERSIÓN ANTERIOR\n"
                "(puede estar oculto en la barra de tareas).\n\n"
                "Cerralo con la × del widget, o desde el Administrador de tareas\n"
                "(Ctrl+Shift+Esc → finalizar 'pythonw.exe' / 'Python'),\n"
                "y después abrí este archivo de nuevo.")
            r.destroy()
            return
    app = App()
    app._candado = candado
    threading.Thread(target=escuchar_otras, args=(app, candado), daemon=True).start()
    app.root.mainloop()


if __name__ == "__main__":
    main()
