"""Editor de pistas del modo Animar: la línea de tiempo (pistas y bloques) y lo que vale cada canal en cada
fotograma. No depende de Maya.

Una línea de tiempo tiene pistas. Cada pista es de expresiones (de toda la cara o de una zona), de parpadeo o de
audio, y lleva bloques:

* un bloque de expresión es una pose de la biblioteca (se guarda una copia de sus valores) puesta de ``inicio`` a
  ``inicio + duracion`` (en fotogramas), con una entrada y una salida suaves, una intensidad y, si se pide, en
  espejo. Estirarlo o comprimirlo es cambiar su duración: la expresión se sostiene más o menos tiempo y sus
  entradas y salidas se escalan con ella;
* un bloque de parpadeo cierra los dos ojos y los vuelve a abrir;
* un bloque de audio es un archivo de sonido que empieza en ``inicio``.

En una misma pista los bloques no se solapan. Si dos bloques de pistas distintas se solapan en el tiempo y mueven los
mismos canales, el que empieza después toma el relevo: durante el solape la cara pasa de una expresión a la otra
(transición automática). En los canales que solo mueve uno de los dos, cada uno sigue a lo suyo.

Lo que no mueve ningún bloque se queda en su reposo.

Una pista de expresión tiene un ``modo``:

* «normal»: una pose fija toda su zona (lo que no nombra va al reposo);
* «propios»: sus poses solo mueven los canales que nombran (el lip sync: las bocas no borran la emoción);
* «suma»: sus poses se suman encima de todo lo demás (los acentos de la voz).

Una pista con ``solapes`` deja que sus bloques se pisen (el lip sync, para que una boca pase a la siguiente).

Una pista de vida lleva bloques de «vida»: pequeños movimientos de cejas, cabeza y mirada (sacadas) que se suman
para que la cara nunca esté quieta del todo. Además la mirada se adelanta unos fotogramas a las expresiones
(``mirada_adelanto``) y una expresión repetida sale un poco distinta cada vez (``variar``).
"""

import copy
import json
import math
import os
import random
import zlib

from facerig import poses

VERSION = 1
TIPOS = ("expresion", "parpadeo", "audio", "vida", "captura")
MODOS = ("normal", "propios", "suma")
# zonas de las pistas de expresión (None: toda la cara)
ZONAS = (None, "boca", "ojos", "cejas", "mejillas", "mandibula")
DURACION_MINIMA = 2.0        # fotogramas
ENTRADA = 4.0                # fotogramas de entrada y salida suaves por defecto
INTENSIDAD = (0.0, 1.5)
# parpadeo: lo que dura (en segundos) y la parte que cierra (el resto abre, más despacio)
PARPADEO_DURA = 0.22
PARPADEO_CIERRA = 0.4
PARPADEO_CANALES = ("L_parpado_CTRL.parpadeo", "R_parpado_CTRL.parpadeo")
# parpadeo automático: cada cuánto (en segundos, al azar entre estos dos) y alguno doble de vez en cuando
PARPADEO_CADA = (2.0, 5.0)       # en reposo, unos 17 por minuto
PARPADEO_HABLANDO = (1.4, 3.2)   # mientras suena la voz (los bloques de audio), unos 26 por minuto
PARPADEO_DOBLE = 0.15
# la mirada se adelanta a las expresiones (fotogramas) y una expresión repetida varía (en tanto por uno)
MIRADA_ADELANTO = 3.0
VARIACION = 0.12
# vida: amplitudes a intensidad 1 (las de la mirada, en veces la escala de la mirada de la línea)
# (al 100 % se tiene que ver sin buscarlo: con la mitad, en el abuelo no se apreciaba ni al 200 %)
VIDA_RUIDO = {"L_ceja_CTRL.translateY": 0.15, "R_ceja_CTRL.translateY": 0.15, "C_cabeza_CTRL.rotateX": 3.0,
              "C_cabeza_CTRL.rotateY": 4.0, "C_cabeza_CTRL.rotateZ": 2.0}
VIDA_MIRADA = ("C_mirada_CTRL.translateX", "C_mirada_CTRL.translateY")
VIDA_SACADA = (0.12, 0.07)      # amplitud de las sacadas en X e Y (por la escala de la mirada: unos 7°)
VIDA_SACADA_CADA = (0.6, 2.5)   # segundos entre sacadas
# lo que tarda una sacada: 37 ms más 2,7 ms por grado (los ojos saltan; una de 10° dura 1-2 fotogramas), con
# VIDA_SACADA_GRADOS los grados de una sacada de amplitud VIDA_SACADA[0]
SACADA_BASE, SACADA_POR_GRADO, VIDA_SACADA_GRADOS = 0.037, 0.0027, 7.0
# acento de la voz: cejas arriba y un leve cabeceo, sumado
ACENTO = {"L_ceja_CTRL.translateY": 0.45, "R_ceja_CTRL.translateY": 0.45, "C_cabeza_CTRL.rotateX": 3.0}


# --- la línea de tiempo --------------------------------------------------------------------------------------

def nueva(fps=24.0):
    """Una línea de tiempo vacía con una pista de expresiones de toda la cara, una de parpadeo y una de audio."""
    linea = {"version": VERSION, "fps": float(fps), "pistas": [], "siguiente": 1}
    anadir_pista(linea, "expresion")
    anadir_pista(linea, "parpadeo")
    anadir_pista(linea, "audio")
    return linea


def _id(linea):
    n = linea.get("siguiente", 1)
    linea["siguiente"] = n + 1
    return n


def anadir_pista(linea, tipo="expresion", zona=None, nombre=None, modo="normal", solapes=False):
    """Añade una pista y la devuelve. Las de expresión van antes que las de parpadeo y audio."""
    if tipo not in TIPOS:
        raise ValueError("tipo de pista: " + str(tipo))
    if zona not in ZONAS:
        raise ValueError("zona de pista: " + str(zona))
    if modo not in MODOS:
        raise ValueError("modo de pista: " + str(modo))
    pista = {"id": _id(linea), "tipo": tipo, "zona": zona if tipo == "expresion" else None,
             "nombre": nombre or "", "silencio": False, "solo": False, "bloques": [],
             "modo": modo if tipo == "expresion" else "normal", "solapes": bool(solapes)}
    pistas = linea["pistas"]
    if tipo == "expresion":
        sitio = next((i for i, p in enumerate(pistas) if p["tipo"] != "expresion"), len(pistas))
        pistas.insert(sitio, pista)
    else:
        pistas.append(pista)
    return pista


def quitar_pista(linea, pista_id):
    linea["pistas"] = [p for p in linea["pistas"] if p["id"] != pista_id]


def pista(linea, pista_id):
    for p in linea["pistas"]:
        if p["id"] == pista_id:
            return p
    raise KeyError(pista_id)


def bloque(linea, bloque_id):
    """``(pista, bloque)`` del bloque con ese id."""
    for p in linea["pistas"]:
        for b in p["bloques"]:
            if b["id"] == bloque_id:
                return p, b
    raise KeyError(bloque_id)


def fin(b):
    return b["inicio"] + b["duracion"]


def _ordenar(p):
    p["bloques"].sort(key=lambda b: b["inicio"])


def hueco_libre(p, inicio, duracion, ignorar=None):
    """El inicio más cercano a ``inicio`` en el que cabe un bloque de ``duracion`` en la pista sin solaparse con otro
    (``ignorar``: el id de un bloque que no cuenta, el que se mueve). Si no cabe en ningún hueco, al final."""
    if p.get("solapes"):
        return inicio
    otros = sorted((b for b in p["bloques"] if b["id"] != ignorar), key=lambda b: b["inicio"])
    huecos = []
    previo = -math.inf
    for b in otros:
        huecos.append((previo, b["inicio"]))
        previo = fin(b)
    huecos.append((previo, math.inf))
    mejor = None
    for a, z in huecos:
        if z - a < duracion - 1e-9:
            continue
        x = min(max(inicio, a), z - duracion)
        if mejor is None or abs(x - inicio) < abs(mejor - inicio):
            mejor = x
    return mejor if mejor is not None else previo


AJUSTE_MINIMO = 6.0   # fotogramas: un hueco más corto no recorta el bloque (se va al hueco libre más cercano)
ENLACE = 6.0          # fotogramas: dos expresiones seguidas a menos de esto se funden sin volver a reposo


def hueco_en(p, t):
    """``(a, z)``: el hueco libre de la pista en el que cae el fotograma ``t`` (``None`` si cae encima de un bloque).
    ``z`` puede ser infinito."""
    if p.get("solapes"):
        return (t, math.inf)
    a = -math.inf
    for b in sorted(p["bloques"], key=lambda x: x["inicio"]):
        if b["inicio"] <= t < fin(b):
            return None
        if b["inicio"] > t:
            return (a, b["inicio"])
        a = max(a, fin(b))
    return (a, math.inf)


def duracion_que_cabe(p, t, duracion):
    """La duración de un bloque soltado en ``t``: la suya, o la del hueco donde cae si es más corto (y no tanto como
    AJUSTE_MINIMO). Así no salta lejos ni pisa al de al lado."""
    hueco = hueco_en(p, t)
    if hueco is None:
        return duracion
    libre = hueco[1] - t
    if libre >= duracion or libre < AJUSTE_MINIMO:
        return duracion
    return float(math.floor(libre))


def anadir_expresion(linea, pista_id, nombre, valores, inicio, duracion=None, intensidad=1.0, espejo=False):
    """Pone la pose ``nombre`` (``valores``: ``{"control.canal": valor}``) en la pista. Devuelve el bloque."""
    p = pista(linea, pista_id)
    if p["tipo"] != "expresion":
        raise ValueError("solo las pistas de expresión llevan expresiones")
    duracion = max(float(duracion if duracion is not None else linea["fps"]), DURACION_MINIMA)
    b = {"id": _id(linea), "tipo": "expresion", "pose": nombre, "valores": dict(valores),
         "inicio": 0.0, "duracion": duracion, "entrada": min(ENTRADA, duracion / 2.0),
         "salida": min(ENTRADA, duracion / 2.0), "intensidad": _intensidad(intensidad), "espejo": bool(espejo)}
    b["inicio"] = hueco_libre(p, float(inicio), duracion)
    p["bloques"].append(b)
    _ordenar(p)
    return b


def anadir_parpadeo(linea, pista_id, inicio, duracion=None, intensidad=1.0):
    p = pista(linea, pista_id)
    if p["tipo"] != "parpadeo":
        raise ValueError("los parpadeos van en una pista de parpadeo")
    duracion = max(float(duracion if duracion is not None else PARPADEO_DURA * linea["fps"]), DURACION_MINIMA)
    b = {"id": _id(linea), "tipo": "parpadeo", "inicio": 0.0, "duracion": duracion,
         "intensidad": _intensidad(intensidad)}
    b["inicio"] = hueco_libre(p, float(inicio), duracion)
    p["bloques"].append(b)
    _ordenar(p)
    return b


def anadir_vida(linea, pista_id, inicio, duracion, intensidad=1.0):
    p = pista(linea, pista_id)
    if p["tipo"] != "vida":
        raise ValueError("la vida va en una pista de vida")
    duracion = max(float(duracion), DURACION_MINIMA)
    b = {"id": _id(linea), "tipo": "vida", "inicio": 0.0, "duracion": duracion,
         "entrada": min(linea["fps"] * 0.5, duracion / 2.0), "salida": min(linea["fps"] * 0.5, duracion / 2.0),
         "intensidad": _intensidad(intensidad)}
    b["inicio"] = hueco_libre(p, float(inicio), duracion)
    p["bloques"].append(b)
    _ordenar(p)
    return b


def anadir_audio(linea, pista_id, ruta, inicio, duracion):
    p = pista(linea, pista_id)
    if p["tipo"] != "audio":
        raise ValueError("el sonido va en una pista de audio")
    duracion = max(float(duracion), 1.0)
    b = {"id": _id(linea), "tipo": "audio", "ruta": ruta, "inicio": 0.0, "duracion": duracion}
    b["inicio"] = hueco_libre(p, float(inicio), duracion)
    p["bloques"].append(b)
    _ordenar(p)
    return b


def anadir_captura(linea, pista_id, datos, inicio, duracion, video=""):
    """Un bloque de captura de vídeo: ``datos`` es el JSON del analizador (``captura_analizar.py``); su animación se
    suma a la de las expresiones. ``duracion`` en fotogramas de la escena."""
    p = pista(linea, pista_id)
    if p["tipo"] != "captura":
        raise ValueError("la captura va en una pista de captura")
    duracion = max(float(duracion), DURACION_MINIMA)
    b = {"id": _id(linea), "tipo": "captura", "datos": datos, "video": video, "inicio": 0.0, "duracion": duracion,
         "desfase": 0.0, "intensidad": 1.0, "zonas": {}, "suavizado": 1, "espejo": False, "reposo": None,
         "entrada": min(ENTRADA, duracion / 2.0), "salida": min(ENTRADA, duracion / 2.0)}
    b["inicio"] = hueco_libre(p, float(inicio), duracion)
    p["bloques"].append(b)
    _ordenar(p)
    return b


_CAPTURAS = {}   # (datos, fecha, fps, opciones) → curvas: el JSON se lee y se traduce una vez


def curvas_captura(b, fps):
    """``{canal: [desplazamiento por fotograma de la captura]}`` del bloque, con sus opciones; ``{}`` si su archivo
    de datos no se puede leer."""
    from facerig import captura
    ruta = b.get("datos") or ""
    try:
        fecha = os.path.getmtime(ruta)
    except OSError:
        return {}
    zonas = tuple(sorted((b.get("zonas") or {}).items()))
    clave = (ruta, fecha, float(fps), zonas, int(b.get("suavizado", 1)), bool(b.get("espejo")), b.get("reposo"))
    if clave not in _CAPTURAS:
        try:
            datos = captura.leer(ruta)
        except (OSError, ValueError):
            return {}
        _CAPTURAS.clear() if len(_CAPTURAS) > 16 else None
        _CAPTURAS[clave] = captura.curvas(datos, fps, reposo_fotograma=b.get("reposo"), espejo=bool(b.get("espejo")),
                                          zonas=dict(zonas), suavizado=int(b.get("suavizado", 1)))
    return _CAPTURAS[clave]


def largo_captura(b, fps):
    """Fotogramas (de la escena) que tiene la captura del bloque; 0 si no se puede leer."""
    c = curvas_captura(b, fps)
    return len(next(iter(c.values()))) if c else 0


def _valor_captura(serie, k):
    if not serie:
        return 0.0
    k = min(max(k, 0.0), len(serie) - 1.0)
    i = int(math.floor(k))
    j = min(i + 1, len(serie) - 1)
    return serie[i] + (serie[j] - serie[i]) * (k - i)


def _intensidad(v):
    return min(max(float(v), INTENSIDAD[0]), INTENSIDAD[1])


# --- editar bloques ------------------------------------------------------------------------------------------

def mover(linea, bloque_id, inicio, pista_id=None):
    """Mueve el bloque a ``inicio`` (y a otra pista del mismo tipo, si se da), al hueco libre más cercano."""
    p, b = bloque(linea, bloque_id)
    destino = p if pista_id is None else pista(linea, pista_id)
    if destino["tipo"] != b["tipo"]:
        destino = p
    b["inicio"] = hueco_libre(destino, float(inicio), b["duracion"], ignorar=b["id"])
    if destino is not p:
        p["bloques"].remove(b)
        destino["bloques"].append(b)
    _ordenar(destino)
    return b


def estirar(linea, bloque_id, borde, t):
    """Estira o comprime el bloque arrastrando su ``borde`` («inicio» o «fin») hasta el fotograma ``t``, sin pasar de
    sus vecinos de pista. Las entradas y salidas suaves se escalan con él (como al estirar un clip). El audio no se
    estira: su borde solo recorta."""
    p, b = bloque(linea, bloque_id)
    vecinos = [o for o in p["bloques"] if o["id"] != b["id"]]
    antes = max((fin(o) for o in vecinos if fin(o) <= b["inicio"] + 1e-9), default=-math.inf)
    despues = min((o["inicio"] for o in vecinos if o["inicio"] >= fin(b) - 1e-9), default=math.inf)
    viejo = b["duracion"]
    if borde == "inicio":
        final = fin(b)
        t = min(max(float(t), antes), final - DURACION_MINIMA)
        if b["tipo"] == "captura":  # recorta por delante: lo capturado se queda en su sitio
            b["desfase"] = b.get("desfase", 0.0) + (t - b["inicio"])
        b["inicio"], b["duracion"] = t, final - t
    else:
        t = max(min(float(t), despues), b["inicio"] + DURACION_MINIMA)
        b["duracion"] = t - b["inicio"]
    if b["tipo"] == "expresion" and viejo > 0:
        k = b["duracion"] / viejo
        b["entrada"], b["salida"] = b["entrada"] * k, b["salida"] * k
        _ajustar_suaves(b)
    return b


def _ajustar_suaves(b):
    b["entrada"] = min(max(b["entrada"], 0.0), b["duracion"])
    b["salida"] = min(max(b["salida"], 0.0), b["duracion"] - b["entrada"])


def poner(linea, bloque_id, **cambios):
    """Cambia la intensidad, el espejo, la entrada o la salida de un bloque (y en una captura: el desfase, el
    suavizado, el reposo y las intensidades por zona)."""
    _, b = bloque(linea, bloque_id)
    for k, v in cambios.items():
        if k == "intensidad":
            b[k] = _intensidad(v)
        elif k == "espejo":
            b[k] = bool(v)
        elif k in ("entrada", "salida"):
            b[k] = float(v)
        elif k == "nombre":
            b[k] = str(v)
        elif k == "desfase":
            b[k] = float(v)
        elif k == "suavizado":
            b[k] = max(int(v), 0)
        elif k == "reposo":
            b[k] = None if v is None else int(v)
        elif k == "zonas":   # {zona: intensidad}: se mezcla con las que tenía
            b[k] = dict(b.get("zonas") or {}, **{z: min(max(float(x), 0.0), 3.0) for z, x in dict(v).items()})
        else:
            raise KeyError(k)
    if b["tipo"] in ("expresion", "vida"):
        _ajustar_suaves(b)
    return b


def mezcla(b):
    """Cuánto del bloque es transición: (entrada + salida) / duración, de 0 a 1."""
    return min(max((b.get("entrada", 0.0) + b.get("salida", 0.0)) / max(b["duracion"], 1e-6), 0.0), 1.0)


def poner_mezcla(linea, bloque_id, cuanto):
    """Pone la transición del bloque en ``cuanto`` (0 a 1) de su duración, repartida entre entrada y salida como
    estaba (a medias si no tenía)."""
    _, b = bloque(linea, bloque_id)
    cuanto = min(max(float(cuanto), 0.0), 1.0)
    e, s = b.get("entrada", 0.0), b.get("salida", 0.0)
    r = e / (e + s) if e + s > 1e-6 else 0.5
    total = cuanto * b["duracion"]
    return poner(linea, bloque_id, entrada=round(total * r, 2), salida=round(total * (1.0 - r), 2))


def reemplazar(linea, bloque_id, nombre, valores):
    """Cambia la expresión de un bloque por otra, conservando su sitio, duración, intensidad y transiciones."""
    _, b = bloque(linea, bloque_id)
    if b["tipo"] != "expresion":
        raise ValueError("solo se cambia la expresión de un bloque de expresión")
    b["pose"], b["valores"] = nombre, dict(valores)
    b.pop("_valores", None)
    b.pop("retocada", None)
    return b


def mover_varios(linea, ids, df):
    """Mueve varios bloques ``df`` fotogramas, cada uno en su pista (sin pasar de 0 el primero)."""
    bloques = [bloque(linea, i)[1] for i in ids]
    if not bloques:
        return []
    df = max(float(df), -min(b["inicio"] for b in bloques))
    for b in sorted(bloques, key=lambda b: b["inicio"], reverse=df > 0):
        mover(linea, b["id"], b["inicio"] + df)
    return bloques


def escalar(linea, ids, origen, factor):
    """Estira o comprime en el tiempo varios bloques respecto a ``origen`` (sus inicios y duraciones por ``factor``;
    el audio solo se mueve)."""
    factor = max(float(factor), 0.05)
    for i in ids:
        p, b = bloque(linea, i)
        b["inicio"] = max(origen + (b["inicio"] - origen) * factor, 0.0)
        if b["tipo"] != "audio":
            viejo = b["duracion"]
            b["duracion"] = max(viejo * factor, DURACION_MINIMA)
            if b["tipo"] in ("expresion", "vida"):
                k = b["duracion"] / viejo
                b["entrada"], b["salida"] = b.get("entrada", 0.0) * k, b.get("salida", 0.0) * k
                _ajustar_suaves(b)
        _ordenar(p)


# --- secuencias (varios bloques guardados para soltarlos juntos) ---------------------------------------------

def copiar(linea, ids):
    """Los bloques ``ids`` como secuencia: cada uno con el tipo, la zona y el modo de su pista y el inicio relativo
    al primero."""
    elegidos = [bloque(linea, i) for i in ids]
    if not elegidos:
        return {"bloques": []}
    cero = min(b["inicio"] for _, b in elegidos)
    salida = []
    for p, b in sorted(elegidos, key=lambda pb: pb[1]["inicio"]):
        c = {k: copy.deepcopy(v) for k, v in b.items() if not k.startswith("_") and k != "id"}
        c["inicio"] = b["inicio"] - cero
        salida.append({"pista": {"tipo": p["tipo"], "zona": p["zona"], "modo": p.get("modo", "normal"),
                                 "solapes": bool(p.get("solapes")), "nombre": p.get("nombre", "")},
                       "bloque": c})
    return {"bloques": salida}


def pegar(linea, secuencia, t):
    """Pone una secuencia en ``t``: cada bloque en una pista como la suya (se crea si no hay). Devuelve los
    bloques nuevos."""
    nuevos = []
    for item in secuencia.get("bloques", []):
        q, c = item["pista"], item["bloque"]
        destino = next((p for p in linea["pistas"] if p["tipo"] == q["tipo"] and p["zona"] == q["zona"]
                        and p.get("modo", "normal") == q.get("modo", "normal")), None)
        if destino is None:
            destino = anadir_pista(linea, q["tipo"], q["zona"], q.get("nombre") or None, q.get("modo", "normal"),
                                   q.get("solapes", False))
        b = copy.deepcopy(c)
        b["id"] = _id(linea)
        b["inicio"] = hueco_libre(destino, float(t) + c["inicio"], b["duracion"])
        destino["bloques"].append(b)
        _ordenar(destino)
        nuevos.append(b)
    return nuevos


# --- marcadores ----------------------------------------------------------------------------------------------

def anadir_marcador(linea, t, nombre=""):
    m = {"id": _id(linea), "t": float(t), "nombre": nombre or ""}
    linea.setdefault("marcadores", []).append(m)
    linea["marcadores"].sort(key=lambda x: x["t"])
    return m


def marcador(linea, marcador_id):
    for m in linea.get("marcadores", []):
        if m["id"] == marcador_id:
            return m
    raise KeyError(marcador_id)


def mover_marcador(linea, marcador_id, t):
    marcador(linea, marcador_id)["t"] = max(float(t), 0.0)
    linea["marcadores"].sort(key=lambda x: x["t"])


def renombrar_marcador(linea, marcador_id, nombre):
    marcador(linea, marcador_id)["nombre"] = nombre or ""


def quitar_marcador(linea, marcador_id):
    linea["marcadores"] = [m for m in linea.get("marcadores", []) if m["id"] != marcador_id]


def marcador_vecino(linea, t, adelante=True):
    """El fotograma del marcador siguiente (o anterior) a ``t``; None si no hay."""
    ts = [m["t"] for m in linea.get("marcadores", [])]
    if adelante:
        return min((x for x in ts if x > t + 1e-6), default=None)
    return max((x for x in ts if x < t - 1e-6), default=None)


def cortar(linea, bloque_id, t):
    """Corta el bloque en el fotograma ``t``: quedan dos (devuelve los dos). La primera mitad termina sin salida y la
    segunda empieza sin entrada, así que juntas se ven como antes."""
    p, b = bloque(linea, bloque_id)
    t = float(t)
    if not b["inicio"] + DURACION_MINIMA <= t <= fin(b) - DURACION_MINIMA:
        return None
    segundo = copy.deepcopy(b)
    segundo["id"] = _id(linea)
    segundo["inicio"], segundo["duracion"] = t, fin(b) - t
    b["duracion"] = t - b["inicio"]
    if b["tipo"] in ("expresion", "vida"):
        segundo["entrada"] = 0.0
        b["salida"] = 0.0
        _ajustar_suaves(b)
        _ajustar_suaves(segundo)
    p["bloques"].append(segundo)
    _ordenar(p)
    return b, segundo


def duplicar(linea, bloque_id):
    """Una copia del bloque justo después de él (o en el siguiente hueco)."""
    p, b = bloque(linea, bloque_id)
    nuevo = copy.deepcopy(b)
    nuevo["id"] = _id(linea)
    nuevo["inicio"] = hueco_libre(p, fin(b), b["duracion"])
    p["bloques"].append(nuevo)
    _ordenar(p)
    return nuevo


def borrar(linea, ids):
    """Borra los bloques (un id o varios)."""
    ids = {ids} if isinstance(ids, int) else set(ids)
    for p in linea["pistas"]:
        p["bloques"] = [b for b in p["bloques"] if b["id"] not in ids]


def rango(linea):
    """``(primer fotograma, último)`` con bloques, o None si no hay ninguno."""
    bloques = [b for p in linea["pistas"] for b in p["bloques"]]
    if not bloques:
        return None
    return min(b["inicio"] for b in bloques), max(fin(b) for b in bloques)


# --- parpadeo automático -------------------------------------------------------------------------------------

def parpadeos_automaticos(linea, pista_id, inicio, final, semilla=1, cada=PARPADEO_CADA):
    """Llena la pista de parpadeo de ``inicio`` a ``final`` con parpadeos a intervalos naturales (al azar entre
    ``cada`` segundos, a veces dos seguidos). Quita los que ya había en ese tramo. Devuelve los nuevos."""
    p = pista(linea, pista_id)
    if p["tipo"] != "parpadeo":
        raise ValueError("los parpadeos van en una pista de parpadeo")
    fps = linea["fps"]
    p["bloques"] = [b for b in p["bloques"] if fin(b) <= inicio or b["inicio"] >= final]
    azar = random.Random(semilla)
    dura = max(PARPADEO_DURA * fps, DURACION_MINIMA)
    t = inicio + azar.uniform(0.3, 1.0) * cada[0] * fps
    voz = _tramos_audio(linea) if cada == PARPADEO_CADA else []
    nuevos = []
    while t + dura <= final:
        if hueco_libre(p, t, dura) == t:
            nuevos.append(anadir_parpadeo(linea, pista_id, t, dura))
            if azar.random() < PARPADEO_DOBLE and t + 2.6 * dura <= final:
                t2 = t + 1.6 * dura
                if hueco_libre(p, t2, dura) == t2:
                    nuevos.append(anadir_parpadeo(linea, pista_id, t2, dura))
        hablando = any(a <= t < z for a, z in voz)  # hablando se parpadea más
        t += azar.uniform(*(PARPADEO_HABLANDO if hablando else cada)) * fps
    if not nuevos and final - inicio >= dura:
        # una línea corta (menos que el primer intervalo): al menos un parpadeo, en medio
        t = inicio + (final - inicio - dura) / 2.0
        if hueco_libre(p, t, dura) == t:
            nuevos.append(anadir_parpadeo(linea, pista_id, t, dura))
    return nuevos


def _tramos_audio(linea):
    """``[(inicio, final)]`` de los bloques de audio de la línea (en fotogramas)."""
    return [(b["inicio"], fin(b)) for p in linea["pistas"] if p["tipo"] == "audio" for b in p["bloques"]]


def vida_automatica(linea, pista_id, inicio, final, intensidad=1.0):
    """Un bloque de vida de ``inicio`` a ``final`` (quita los que había en ese tramo)."""
    p = pista(linea, pista_id)
    p["bloques"] = [b for b in p["bloques"] if fin(b) <= inicio or b["inicio"] >= final]
    return anadir_vida(linea, pista_id, inicio, final - inicio, intensidad)


def _pista_con_nombre(linea, nombre, **kw):
    p = next((p for p in linea["pistas"] if p["nombre"] == nombre and p["tipo"] == "expresion"), None)
    return p or anadir_pista(linea, "expresion", None, nombre, **kw)


def pista_a_mano(linea, nombre="A mano"):
    """La pista (modo «suma»: solo mueve lo que nombra, encima de lo demás) donde va lo movido a mano en el visor; se
    crea si no hay."""
    return _pista_con_nombre(linea, nombre, modo="suma")


def poner_visemas(linea, eventos, nombre="Lip sync", inicio=None, final=None):
    """Pone en la pista ``nombre`` (modo «propios», con solapes; se crea si no hay) una boca por evento:
    ``{"t": fotograma del pico, "vis": "A"|"E"|"O"|"U"|"M"|"F", "intensidad": ..., "antes": ..., "despues": ...}``
    (fotogramas que tarda en llegar y en irse). Quita las bocas que había entre ``inicio`` y ``final``. Devuelve
    la pista."""
    p = _pista_con_nombre(linea, nombre, modo="propios", solapes=True)
    if inicio is not None and final is not None:
        p["bloques"] = [b for b in p["bloques"] if fin(b) <= inicio or b["inicio"] >= final]
    for e in eventos:
        antes, despues = max(float(e.get("antes", 2.0)), 1.0), max(float(e.get("despues", 2.0)), 1.0)
        nombre_pose = "vis_" + e["vis"]
        b = anadir_expresion(linea, p["id"], nombre_pose, poses.INCLUIDAS[nombre_pose], e["t"] - antes,
                             max(antes + despues, DURACION_MINIMA), e.get("intensidad", 1.0))
        b["entrada"], b["salida"] = antes, despues
        _ajustar_suaves(b)
    return p


def poner_acentos(linea, eventos, nombre="Acentos", inicio=None, final=None):
    """Pone en la pista ``nombre`` (modo «suma») un acento (cejas arriba y un leve cabeceo) por evento
    ``{"t": fotograma, "intensidad": ...}``. Devuelve la pista."""
    p = _pista_con_nombre(linea, nombre, modo="suma", solapes=True)
    if inicio is not None and final is not None:
        p["bloques"] = [b for b in p["bloques"] if fin(b) <= inicio or b["inicio"] >= final]
    fps = linea["fps"]
    for e in eventos:
        b = anadir_expresion(linea, p["id"], "acento", ACENTO, e["t"] - 0.12 * fps, 0.55 * fps,
                             e.get("intensidad", 1.0))
        b["entrada"], b["salida"] = 0.12 * fps, 0.35 * fps
        _ajustar_suaves(b)
    return p


# --- qué vale cada canal -------------------------------------------------------------------------------------

def _suave(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def envolvente(b, t, entrada=None):
    """Lo que pesa el bloque en ``t`` (0 fuera; sube en su entrada y baja en su salida). ``entrada`` cambia la suya
    (la de una transición)."""
    a, z = b["inicio"], fin(b)
    if t < a or t > z:
        return 0.0
    e = b.get("entrada", 0.0) if entrada is None else entrada
    s = b.get("salida", 0.0)
    w = 1.0
    if e > 1e-9:
        w = min(w, _suave((t - a) / e))
    if s > 1e-9:
        w = min(w, _suave((z - t) / s))
    return w


def _fin_enlazado(b):
    c = b.get("_sigue")
    return max(fin(b), c["inicio"] + max(c.get("entrada", 0.0), 1.0)) if c is not None else fin(b)


def _envolvente_enlazada(b, c, t, entrada=None):
    """Como ``envolvente``, pero sin salida: aguanta (también en el hueco) hasta que ``c``, la siguiente, ha
    entrado; ``c``, que va después, ya le quita el peso al entrar."""
    a = b["inicio"]
    if t < a or t > _fin_enlazado(b):
        return 0.0
    e = b.get("entrada", 0.0) if entrada is None else entrada
    return _suave((t - a) / e) if e > 1e-9 else 1.0


def parpadeo(b, t):
    """Cuánto cierra un bloque de parpadeo en ``t``: sube deprisa hasta cerrado y vuelve más despacio."""
    a, z = b["inicio"], fin(b)
    if t <= a or t >= z:
        return 0.0
    u = (t - a) / (z - a)
    if u < PARPADEO_CIERRA:
        v = _suave(u / PARPADEO_CIERRA)
    else:
        v = 1.0 - _suave((u - PARPADEO_CIERRA) / (1.0 - PARPADEO_CIERRA))
    return v * b.get("intensidad", 1.0)


def _zona_de(clave):
    return poses.zona(clave.split(".")[0])


def _mueve(p, b, clave):
    """¿El bloque ``b`` de la pista ``p`` mueve ese canal? Una pose fija toda su zona (lo que no nombra va al reposo),
    menos la cabeza, la mirada y la lengua, que solo se mueven si la pose las nombra. En las pistas «propios» y
    «suma», solo lo que nombra."""
    if p["zona"] is not None and _zona_de(clave) != p["zona"]:
        return False
    if clave in _valores(b):
        return True
    if p.get("modo", "normal") != "normal":
        return False
    return not poses.libre(clave.split(".")[0])


def _valores(b):
    v = b.get("_valores")
    if v is None:
        v = poses.espejar(b["valores"]) if b.get("espejo") else b["valores"]
        b["_valores"] = v
    return v


def _activas(linea):
    pistas = [p for p in linea["pistas"] if not p.get("silencio")]
    if any(p.get("solo") for p in pistas):
        pistas = [p for p in pistas if p.get("solo")]
    return pistas


def preparar(linea):
    """Lo que ``evaluar`` necesita de la línea, calculado una vez: los bloques de expresión y de parpadeo que suenan.
    Hay que volver a prepararla después de cambiarla."""
    for p in linea["pistas"]:
        for b in p["bloques"]:
            b.pop("_valores", None)
    expresiones, sumas, parpadeos, vidas, capturas = [], [], [], [], []
    for p in _activas(linea):
        if p["tipo"] == "captura":
            for b in p["bloques"]:
                b["_curvas"] = curvas_captura(b, linea["fps"])
                capturas.append(b)
        if p["tipo"] == "expresion":
            (sumas if p.get("modo") == "suma" else expresiones).extend((p, b) for b in p["bloques"])
        elif p["tipo"] == "parpadeo":
            parpadeos.extend(p["bloques"])
        elif p["tipo"] == "vida":
            vidas.extend(p["bloques"])
    expresiones.sort(key=lambda pb: (pb[1]["inicio"], pb[1]["id"]))
    # una expresión repetida sale un poco distinta (no las bocas del lip sync ni las retocadas)
    if linea.get("variar", True):
        # (un trozo pegado al anterior de la misma pose, como los de cortar, sigue con su misma variación)
        vistas = {}
        for p, b in expresiones:
            if p.get("modo", "normal") != "normal" or b.get("retocada"):
                continue
            previo = vistas.get(b["pose"])
            if previo is None:
                semilla = None
            elif abs(b["inicio"] - previo[0]) <= 1e-6:
                semilla = previo[1]
            else:
                semilla = b["id"]
            vistas[b["pose"]] = (fin(b), semilla)
            if semilla is not None:
                b["_valores"] = _variar(_valores(b), semilla)
    # expresiones seguidas en la misma pista: la de antes aguanta hasta que la siguiente ha entrado (sin reposo)
    for b in (b for p in linea["pistas"] for b in p["bloques"]):
        b.pop("_sigue", None)
    if linea.get("fundir", True):
        por_pista = {}
        for p, b in expresiones:
            if p.get("modo", "normal") == "normal":
                por_pista.setdefault(p["id"], []).append(b)
        for lista in por_pista.values():
            for b, c in zip(lista, lista[1:]):
                if 0.0 <= c["inicio"] - fin(b) <= ENLACE:
                    b["_sigue"] = c
    # cambios de expresión (para que la mirada se adelante y la vida haga una sacada)
    cambios = sorted(b["inicio"] for p, b in expresiones if p.get("modo", "normal") == "normal")
    for b in vidas:
        b["_sacadas"] = _sacadas(b, linea, cambios)
    return {"expresiones": expresiones, "sumas": sumas, "parpadeos": parpadeos, "vidas": vidas, "capturas": capturas,
            "adelanto": float(linea.get("mirada_adelanto", MIRADA_ADELANTO)),
            "escala_mirada": float(linea.get("escala_mirada", 1.0))}


def _azar(*cosas):
    return random.Random(zlib.crc32("|".join(str(c) for c in cosas).encode("utf-8")))


def _variar(valores, semilla):
    """Los valores con una pequeña variación (distinta en cada lado, así que también algo de asimetría)."""
    azar = _azar("variar", semilla)
    salida = {}
    for clave, v in sorted(valores.items()):
        salida[clave] = v * (1.0 + azar.uniform(-VARIACION, VARIACION)) if isinstance(v, (int, float)) else v
    return salida


def _sacadas(b, linea, cambios):
    """``[(fotograma, x, y)]``: a dónde mira la vida y desde cuándo (al azar cada poco, y justo antes de cada
    cambio de expresión)."""
    fps = linea["fps"]
    azar = _azar("sacadas", b["id"])
    adelanto = float(linea.get("mirada_adelanto", MIRADA_ADELANTO))
    tiempos = []
    t = b["inicio"] + azar.uniform(0.2, 1.0) * fps
    while t < fin(b):
        tiempos.append(t)
        t += azar.uniform(*VIDA_SACADA_CADA) * fps
    tiempos.extend(c - adelanto for c in cambios if b["inicio"] < c - adelanto < fin(b))
    tiempos.sort()
    salida = [(b["inicio"], 0.0, 0.0)]
    for t in tiempos:
        salida.append((t, azar.uniform(-1.0, 1.0) * VIDA_SACADA[0], azar.uniform(-1.0, 1.0) * VIDA_SACADA[1]))
    return salida


def _ruido(clave, semilla, t, fps):
    """Ruido suave de -1 a 1 (suma de tres senos de periodos largos)."""
    azar = _azar("ruido", clave, semilla)
    v = 0.0
    for peso in (0.55, 0.3, 0.15):
        periodo = azar.uniform(1.5, 6.0) * fps
        v += peso * math.sin(2.0 * math.pi * t / periodo + azar.uniform(0.0, 2.0 * math.pi))
    return v


def duracion_sacada(amplitud, fps):
    """Fotogramas que tarda una sacada de ``amplitud`` (en unidades de la mirada de la vida), al menos uno."""
    grados = amplitud / VIDA_SACADA[0] * VIDA_SACADA_GRADOS
    return max(1.0, (SACADA_BASE + SACADA_POR_GRADO * grados) * fps)


def vida(b, clave, t, fps, escala_mirada=1.0):
    """Lo que la vida del bloque ``b`` suma a un canal en ``t``."""
    peso = envolvente(b, t) * b.get("intensidad", 1.0)
    if peso <= 0.0:
        return 0.0
    if clave in VIDA_RUIDO:
        return peso * VIDA_RUIDO[clave] * _ruido(clave, b["id"], t, fps)
    if clave in VIDA_MIRADA:
        eje = VIDA_MIRADA.index(clave)
        sacadas = b.get("_sacadas") or [(b["inicio"], 0.0, 0.0)]
        valor = 0.0
        previo = (0.0, 0.0)
        for tt, x, y in sacadas:
            if t < tt:
                break
            paso = duracion_sacada(math.hypot(x - previo[0], y - previo[1]), fps)  # lo que tarda en saltar
            valor = previo[eje] + ((x, y)[eje] - previo[eje]) * _suave((t - tt) / paso)
            previo = (x, y)
        return peso * valor * escala_mirada
    return 0.0


def evaluar(linea, t, canales, defectos, limites=None, preparada=None):
    """``{canal: valor}`` en el fotograma ``t`` para los ``canales`` (``"control.canal"``) de ``defectos`` (su
    reposo). ``limites``: ``{canal: (mínimo, máximo)}`` para no pasarse con la intensidad."""
    prep = preparada or preparar(linea)
    activas = [(p, b) for p, b in prep["expresiones"] if b["inicio"] <= t <= _fin_enlazado(b)]
    adelanto = prep.get("adelanto", 0.0)
    if adelanto:
        t_mirada = t + adelanto
        activas_mirada = [(p, b) for p, b in prep["expresiones"] if b["inicio"] <= t_mirada <= _fin_enlazado(b)]
    salida = {}
    for clave in canales:
        reposo = defectos.get(clave, 0.0)
        tt, act = t, activas
        if adelanto and "mirada" in clave:  # la mirada va por delante de la expresión
            tt, act = t_mirada, activas_mirada
        mueven = []
        for p, b in act:
            if not _mueve(p, b, clave):
                continue
            c = b.get("_sigue")
            enlazado = c is not None and _mueve(p, c, clave)
            if tt > fin(b) and not enlazado:
                continue   # pasado su final, solo sigue si la siguiente toma este canal
            mueven.append((p, b))
        valor = reposo
        if mueven:
            # por capas: las poses enteras («normal») y, encima, lo que nombran las pistas «propios» (lip sync,
            # retoques). Las transiciones y los relevos, solo entre bloques de la misma capa; la de encima tapa a la
            # de debajo en lo que cubre (una emoción que empieza o acaba no le quita fuerza a la boca)
            capas = ([], [])
            for p, b in mueven:
                capas[_prioridad(p, b, clave)].append((p, b))
            delta_abajo, _ = _capa(capas[0], clave, tt, reposo)
            delta_arriba, cubre = _capa(capas[1], clave, tt, reposo)
            valor += delta_abajo * (1.0 - cubre) + delta_arriba
        for p, b in prep.get("sumas", ()):
            if b["inicio"] <= tt <= fin(b) and _mueve(p, b, clave):
                valor += envolvente(b, tt) * b.get("intensidad", 1.0) * (_valores(b)[clave] - reposo)
        for b in prep.get("vidas", ()):
            if b["inicio"] <= t <= fin(b):
                valor += vida(b, clave, t, linea["fps"], prep.get("escala_mirada", 1.0))
        for b in prep.get("capturas", ()):
            if b["inicio"] <= t <= fin(b) and clave in b["_curvas"]:
                w = envolvente(b, t) * b.get("intensidad", 1.0)
                valor += w * _valor_captura(b["_curvas"][clave], t - b["inicio"] + b.get("desfase", 0.0))
        if clave in PARPADEO_CANALES and prep["parpadeos"]:
            cierre = max((parpadeo(b, t) for b in prep["parpadeos"]), default=0.0)
            valor = max(valor, reposo + cierre * (1.0 - reposo))
        if limites and clave in limites:
            mn, mx = limites[clave]
            valor = min(max(valor, mn), mx)
        salida[clave] = valor
    return salida


def _capa(mueven, clave, tt, reposo):
    """Lo que pone en el canal una capa (``mueven``: ``[(pista, bloque)]`` que lo mueven, por orden de inicio):
    ``(cambio sobre el reposo, cuánto lo cubre de 0 a 1)``."""
    pesos = []
    for i, (p, b) in enumerate(mueven):
        # transición: si empieza dentro de otro de la capa que mueve este canal, entra a lo largo del solape
        entrada = None
        for _, o in mueven[:i]:
            if o["inicio"] < b["inicio"] < fin(o):
                solape = min(fin(o), fin(b)) - b["inicio"]
                if fin(o) < fin(b):
                    entrada = max(entrada or 0.0, solape, b.get("entrada", 0.0))
        c = b.get("_sigue")
        if c is not None and _mueve(p, c, clave):
            pesos.append(_envolvente_enlazada(b, c, tt, entrada))
        else:
            pesos.append(envolvente(b, tt, entrada))
    delta = 0.0
    queda = 1.0
    for i in range(len(mueven)):  # cada uno cede lo que toman los que empiezan después que él
        w = pesos[i]
        for j in range(i + 1, len(mueven)):
            w *= 1.0 - pesos[j]
        b = mueven[i][1]
        delta += w * b.get("intensidad", 1.0) * (_valores(b).get(clave, reposo) - reposo)
        queda *= 1.0 - pesos[i]
    return delta, 1.0 - queda


def _prioridad(p, b, clave):
    """La capa del bloque en ese canal: 1 si lo nombra en una pista «propios» o «suma» (lip sync, retoques), que va
    encima de las poses enteras de las pistas «normal» (0) aunque empiecen después."""
    return 1 if p.get("modo", "normal") != "normal" and clave in _valores(b) else 0


def canales_de(linea, bloque_id, canales):
    """De ``canales``, los que mueve el bloque (según su pista y su pose)."""
    p, b = bloque(linea, bloque_id)
    if b["tipo"] != "expresion":
        return []
    return [c for c in canales if _mueve(p, b, c)]


def _poner_valor(b, clave, valor):
    """Cambia el valor de un canal en la pose del bloque (si va en espejo, en el canal del otro lado)."""
    b["valores"].update(poses.espejar({clave: valor}) if b.get("espejo") else {clave: valor})
    b.pop("_valores", None)


def retocar(linea, bloque_id, t, deseados, defectos, umbral=0.05):
    """Retoca la pose del bloque para que en el fotograma ``t`` la cara dé ``deseados`` (``{canal: valor}``, lo que
    se ha movido con los tiradores). Tiene en cuenta cuánto pesa el bloque en ``t`` (entrada, salida, transiciones,
    intensidad): el valor de un canal es lineal en el de la pose, y la pendiente se mide. Si el bloque apenas pesa
    en ``t`` (menos de ``umbral``) no se toca ese canal. Devuelve los canales retocados."""
    p, b = bloque(linea, bloque_id)
    if b["tipo"] != "expresion":
        return []
    # lo que se ve (con su variación, si es una repetida) pasa a ser la pose del bloque
    preparar(linea)
    vistos = _valores(b)
    b["valores"] = poses.espejar(vistos) if b.get("espejo") else dict(vistos)
    b.pop("_valores", None)
    era = b.get("retocada")
    b["retocada"] = True
    cambiados = []
    for clave, quiero in deseados.items():
        if not _mueve(p, b, clave):
            continue
        reposo = defectos.get(clave, 0.0)
        objetivo = _valores(b).get(clave, reposo)
        ahora = evaluar(linea, t, [clave], defectos)[clave]
        _poner_valor(b, clave, objetivo + 1.0)
        pendiente = evaluar(linea, t, [clave], defectos)[clave] - ahora
        if abs(pendiente) < umbral:
            _poner_valor(b, clave, objetivo)
            continue
        _poner_valor(b, clave, objetivo + (quiero - ahora) / pendiente)
        cambiados.append(clave)
    if not cambiados and not era:
        b.pop("retocada", None)
    return cambiados


def restaurar_pose(linea, bloque_id, valores):
    """Devuelve el bloque a la pose de la biblioteca (``valores``), quitando los retoques."""
    _, b = bloque(linea, bloque_id)
    b["valores"] = dict(valores)
    b.pop("_valores", None)
    b.pop("retocada", None)


def muestrear(linea, canales, defectos, limites=None, inicio=None, final=None, paso=1.0):
    """``{canal: [(fotograma, valor)...]}`` de cada fotograma, solo de los canales que se mueven en algún momento.
    Por defecto del primer bloque al último, con un fotograma de reposo a cada lado."""
    r = rango(linea)
    if r is None:
        return {}
    inicio = math.floor(r[0]) - 1 if inicio is None else inicio
    final = math.ceil(r[1]) + 1 if final is None else final
    prep = preparar(linea)
    tiempos = []
    t = float(inicio)
    while t <= final + 1e-9:
        tiempos.append(t)
        t += paso
    curvas = {k: [] for k in canales}
    for t in tiempos:
        for k, v in evaluar(linea, t, canales, defectos, limites, prep).items():
            curvas[k].append((t, v))
    return {k: c for k, c in curvas.items() if any(abs(v - defectos.get(k, 0.0)) > 1e-6 for _, v in c)}


def simplificar(curva, tolerancia=1e-3):
    """Quita los puntos que se pueden sacar interpolando en línea entre sus vecinos (con ``tolerancia``): las claves
    de «Crear animación»."""
    if len(curva) <= 2:
        return list(curva)
    salida = [curva[0]]
    for i in range(1, len(curva) - 1):
        (t0, v0), (t1, v1), (t2, v2) = salida[-1], curva[i], curva[i + 1]
        u = (t1 - t0) / (t2 - t0) if t2 != t0 else 0.0
        if abs(v0 + (v2 - v0) * u - v1) > tolerancia:
            salida.append(curva[i])
    salida.append(curva[-1])
    return salida


# --- guardar -------------------------------------------------------------------------------------------------

def a_texto(linea):
    limpia = copy.deepcopy(linea)
    for p in limpia["pistas"]:
        for b in p["bloques"]:
            for k in [k for k in b if k.startswith("_")]:
                del b[k]
    return json.dumps(limpia, ensure_ascii=False, sort_keys=True)


def de_texto(texto, fps=24.0):
    """La línea guardada en ``texto``; una nueva si está vacío o no se entiende."""
    try:
        linea = json.loads(texto) if texto else None
    except ValueError:
        linea = None
    if not isinstance(linea, dict) or not isinstance(linea.get("pistas"), list):
        return nueva(fps)
    linea.setdefault("version", VERSION)
    linea.setdefault("fps", float(fps))
    mayor = 0
    for p in linea["pistas"]:
        p.setdefault("silencio", False)
        p.setdefault("solo", False)
        p.setdefault("nombre", "")
        p.setdefault("zona", None)
        p.setdefault("bloques", [])
        p.setdefault("modo", "normal")
        p.setdefault("solapes", False)
        mayor = max(mayor, p.get("id", 0), *(b.get("id", 0) for b in p["bloques"]))
    linea.setdefault("marcadores", [])
    for m in linea["marcadores"]:
        mayor = max(mayor, m.get("id", 0))
    linea["siguiente"] = max(linea.get("siguiente", 1), mayor + 1)
    return linea
