"""La voz para el editor de pistas: leer un WAV o AIFF, sacar de él la energía y el timbre de cada fotograma, y con
eso el lip sync (qué boca va en cada sílaba) y los acentos (los golpes de voz). No depende de Maya, y numpy
solo lo hace más rápido: sin él (Maya 2025 y 2026 no lo traen) va en Python puro.

Sin texto, cada sílaba es un pico de energía y su vocal se adivina por dónde está la energía en el espectro (la A
abre mucho, en la E y la I sube el agudo, la O y la U se quedan en el grave). Con el texto de la frase (en español,
que se lee como se escribe), las vocales salen del texto y se reparten por la voz según su energía; las m, b, p y v
cierran los labios y la f los muerde.
"""

import array
import bisect
import cmath
import math
import struct
import sys
import unicodedata

try:  # numpy lo hace más rápido, pero no hace falta (Maya 2025 y 2026 no lo traen)
    import numpy as _numpy
except ImportError:  # pragma: no cover - depende del Maya
    _numpy = None

# True: no usar numpy aunque esté (para las pruebas del camino sin numpy)
SIN_NUMPY = False

# energía (0-1) por debajo de la cual no se habla
SILENCIO = 0.08
# bandas del espectro (Hz)
BANDAS = ((150, 350), (350, 600), (600, 1000), (1000, 1700), (1700, 3200), (3200, 7000))
VOCALES = {"a": "A", "e": "E", "i": "E", "o": "O", "u": "U"}
LABIOS = {"m": "M", "b": "M", "p": "M", "v": "M", "f": "F"}
FUERTES = "aeo"
# sin numpy, el timbre se mira con el sonido rebajado a unos 16 kHz como poco (la banda más alta acaba en 7 kHz)
FRECUENCIA_TIMBRE = 16000


def _np():
    return None if SIN_NUMPY else _numpy


def con_numpy():
    """True si la voz se analiza con numpy (más rápido)."""
    return _np() is not None


# --- leer el sonido ------------------------------------------------------------------------------------------

def leer(ruta):
    """``(muestras, frecuencia)``: el sonido en mono, de -1 a 1 (una lista de números, o un array de numpy)."""
    if ruta.lower().endswith((".aif", ".aiff", ".aifc")):
        return _leer_aiff(ruta)
    return _leer_wav(ruta)


def _leer_wav(ruta):
    """WAV leído a mano: el módulo ``wave`` del Python de Maya 2025 y 2026 (3.11) no abre los WAV «extensibles»
    (los que sacan ffmpeg y muchos editores), ni los de coma flotante."""
    with open(ruta, "rb") as f:
        todo = f.read()
    if todo[:4] not in (b"RIFF", b"RIFX") or todo[8:12] != b"WAVE":
        raise ValueError("no es un WAV")
    orden = "<" if todo[:4] == b"RIFF" else ">"
    i, formato, canales, sr, bits, datos = 12, 1, 1, 44100, 16, b""
    while i + 8 <= len(todo):
        trozo, tam = todo[i:i + 4], struct.unpack(orden + "I", todo[i + 4:i + 8])[0]
        cuerpo = todo[i + 8:i + 8 + tam]
        if trozo == b"fmt ":
            formato, canales, sr, _, _, bits = struct.unpack(orden + "HHIIHH", cuerpo[:16])
            if formato == 0xFFFE and len(cuerpo) >= 26:  # extensible: el formato de verdad va en el subformato
                formato = struct.unpack(orden + "H", cuerpo[24:26])[0]
        elif trozo == b"data":
            datos = cuerpo
        i += 8 + tam + (tam & 1)
    if formato == 3:  # coma flotante
        return _a_mono_flotante(datos, canales, bits // 8, orden), sr
    if formato != 1:
        raise ValueError("WAV con formato {} (solo PCM o coma flotante)".format(formato))
    return _a_mono(datos, canales, (bits + 7) // 8, orden), sr


def _a_mono_flotante(datos, canales, ancho, orden):
    np = _np()
    tipo = {4: "f", 8: "d"}.get(ancho)
    if tipo is None:
        raise ValueError("muestras de {} bytes en coma flotante".format(ancho))
    if np is not None:
        x = np.frombuffer(datos[: len(datos) // ancho * ancho], dtype=orden + tipo).astype(np.float32)
        if canales > 1:
            x = x[: len(x) // canales * canales].reshape(-1, canales).mean(axis=1)
        return x
    a = array.array(tipo)
    a.frombytes(datos[: len(datos) // ancho * ancho])
    if (orden == "<") != (sys.byteorder == "little"):
        a.byteswap()
    x = list(a)
    if canales > 1:
        x = [sum(t) / canales for t in zip(*(x[j::canales] for j in range(canales)))]
    return x


def _a_mono(datos, canales, ancho, orden):
    np = _np()
    if np is not None:
        return _a_mono_numpy(np, datos, canales, ancho, orden)
    if ancho == 1:
        x = [(v - 128.0) / 128.0 for v in bytearray(datos)]
    elif ancho in (2, 4):
        a = array.array("h" if ancho == 2 else "i")
        if a.itemsize != ancho:
            a = array.array("l" if ancho == 4 else "h")
        a.frombytes(datos[: len(datos) // ancho * ancho])
        if (orden == "<") != (sys.byteorder == "little"):
            a.byteswap()
        escala = 32768.0 if ancho == 2 else float(1 << 31)
        x = [v / escala for v in a]
    elif ancho == 3:
        b = bytearray(datos)
        x = []
        for i in range(0, len(b) - 2, 3):
            v = b[i] | (b[i + 1] << 8) | (b[i + 2] << 16) if orden == "<" else b[i + 2] | (b[i + 1] << 8) | (b[i] << 16)
            if v >= 1 << 23:
                v -= 1 << 24
            x.append(v / float(1 << 23))
    else:
        raise ValueError("muestras de {} bytes".format(ancho))
    if canales > 1:
        x = [sum(t) / canales for t in zip(*(x[j::canales] for j in range(canales)))]
    return x


def _a_mono_numpy(np, datos, canales, ancho, orden):
    if ancho == 1:
        x = (np.frombuffer(datos, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif ancho == 2:
        x = np.frombuffer(datos, dtype=orden + "i2").astype(np.float32) / 32768.0
    elif ancho == 3:
        b = np.frombuffer(datos, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        if orden == "<":
            v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        else:
            v = b[:, 2] | (b[:, 1] << 8) | (b[:, 0] << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float32) / float(1 << 23)
    elif ancho == 4:
        x = np.frombuffer(datos, dtype=orden + "i4").astype(np.float32) / float(1 << 31)
    else:
        raise ValueError("muestras de {} bytes".format(ancho))
    if canales > 1:
        x = x[: len(x) // canales * canales].reshape(-1, canales).mean(axis=1)
    return x


def _extendido(b):
    """Un número de 80 bits (IEEE extendido) de un AIFF."""
    exp, mant = struct.unpack(">HQ", b)
    signo = -1.0 if exp & 0x8000 else 1.0
    exp &= 0x7FFF
    if exp == 0 and mant == 0:
        return 0.0
    return signo * mant * 2.0 ** (exp - 16383 - 63)


def _leer_aiff(ruta):
    with open(ruta, "rb") as f:
        todo = f.read()
    if todo[:4] != b"FORM" or todo[8:12] not in (b"AIFF", b"AIFC"):
        raise ValueError("no es un AIFF")
    i, canales, ancho, sr, datos, orden = 12, 1, 2, 44100, b"", ">"
    while i + 8 <= len(todo):
        trozo, tam = todo[i:i + 4], struct.unpack(">I", todo[i + 4:i + 8])[0]
        cuerpo = todo[i + 8:i + 8 + tam]
        if trozo == b"COMM":
            canales, _, bits = struct.unpack(">hIh", cuerpo[:8])
            ancho = (bits + 7) // 8
            sr = int(_extendido(cuerpo[8:18]))
            if len(cuerpo) >= 22 and cuerpo[18:22] == b"sowt":
                orden = "<"
        elif trozo == b"SSND":
            desplazado = struct.unpack(">I", cuerpo[:4])[0]
            datos = cuerpo[8 + desplazado:]
        i += 8 + tam + (tam & 1)
    return _a_mono(datos, canales, ancho, orden), sr


# --- cuentas sin numpy ---------------------------------------------------------------------------------------

def _percentil(valores, p):
    """Como ``numpy.percentile`` (interpolación lineal)."""
    v = sorted(float(x) for x in valores)
    if not v:
        return 0.0
    pos = (len(v) - 1) * p / 100.0
    a = int(math.floor(pos))
    b = min(a + 1, len(v) - 1)
    return v[a] + (v[b] - v[a]) * (pos - a)


_FFT_CACHE = {}


def _preparar_fft(n):
    """Orden de bits invertido y giros de cada etapa para una FFT de ``n`` (se guardan: se repiten mucho)."""
    if n not in _FFT_CACHE:
        bits = n.bit_length() - 1
        orden = [int(format(i, "0{}b".format(bits))[::-1], 2) if bits else 0 for i in range(n)]
        etapas = []
        largo = 2
        while largo <= n:
            mitad = largo // 2
            etapas.append((largo, mitad, [cmath.exp(-2j * math.pi * k / largo) for k in range(mitad)]))
            largo *= 2
        _FFT_CACHE[n] = (orden, etapas)
    return _FFT_CACHE[n]


def _fft(x):
    """FFT (radix 2) de una lista de longitud potencia de 2: lista de complejos."""
    orden, etapas = _preparar_fft(len(x))
    salida = [x[k] for k in orden]
    for largo, mitad, giros in etapas:
        for inicio in range(0, len(salida), largo):
            for k in range(mitad):
                a = salida[inicio + k]
                b = salida[inicio + k + mitad] * giros[k]
                salida[inicio + k] = a + b
                salida[inicio + k + mitad] = a - b
    return salida


def _potencia_real(x):
    """``|rfft(x)|²`` (los ``n/2 + 1`` primeros) de una lista real de longitud potencia de 2, con una FFT compleja
    de la mitad de largo (pares como parte real, impares como imaginaria)."""
    n = len(x)
    if n < 4:
        return [abs(z) ** 2 for z in _fft([complex(v) for v in x])[:n // 2 + 1]]
    m = n // 2
    z = _fft([complex(x[2 * k], x[2 * k + 1]) for k in range(m)])
    clave = ("real", n)
    if clave not in _FFT_CACHE:
        _FFT_CACHE[clave] = [cmath.exp(-2j * math.pi * k / n) for k in range(m + 1)]
    w = _FFT_CACHE[clave]
    salida = []
    for k in range(m + 1):
        a = z[k % m]
        b = z[(m - k) % m].conjugate()
        par = (a + b) * 0.5
        impar = (a - b) * -0.5j
        salida.append(abs(par + w[k] * impar) ** 2)
    return salida


def _hann(n):
    if n < 2:
        return [1.0] * n
    return [0.5 - 0.5 * math.cos(2.0 * math.pi * k / (n - 1)) for k in range(n)]


# --- analizar ------------------------------------------------------------------------------------------------

def analizar(muestras, sr, fps):
    """Por fotograma: ``energia`` (0-1, normalizada al percentil 95), ``bandas`` (fracción de la energía en cada
    banda de ``BANDAS``) y ``cruces`` (cruces por cero por muestra, alto en las eses). Todo en listas."""
    np = _np()
    if np is not None:
        rms, bandas, cruces, n = _analizar_numpy(np, muestras, sr, fps)
    else:
        rms, bandas, cruces, n = _analizar_python(list(muestras), sr, fps)
    tope = _percentil(rms, 95) if any(r > 0 for r in rms) else 1.0
    energia = [min(max(r / (tope or 1.0), 0.0), 1.5) for r in rms]
    return {"energia": energia, "bandas": bandas, "cruces": cruces, "fps": float(fps), "n": n}


def _analizar_numpy(np, muestras, sr, fps):
    x = np.asarray(muestras, dtype=np.float32)
    # para el timbre se realzan los agudos (como en el análisis de voz habitual): si no, el grave lo tapa todo
    realzada = np.append(x[:1], x[1:] - 0.97 * x[:-1])
    salto = sr / float(fps)
    n = max(int(np.ceil(len(x) / salto)), 1)
    ventana = max(int(2 * salto), 64)
    tam = 1 << int(np.ceil(np.log2(ventana)))
    hann = np.hanning(ventana).astype(np.float32)
    freqs = np.fft.rfftfreq(tam, 1.0 / sr)
    mascaras = [(freqs >= a) & (freqs < z) for a, z in BANDAS]
    rms = np.zeros(n, dtype=np.float32)
    bandas = np.zeros((n, len(BANDAS)), dtype=np.float32)
    cruces = np.zeros(n, dtype=np.float32)
    for i in range(n):
        c = int(i * salto)
        trozo = x[max(c - ventana // 2, 0):c + ventana // 2]
        if len(trozo) < 8:
            continue
        rms[i] = float(np.sqrt(np.mean(trozo * trozo)))
        cruces[i] = float(np.mean(np.abs(np.diff(np.signbit(trozo).astype(np.int8)))))
        v = np.zeros(ventana, dtype=np.float32)
        r = realzada[max(c - ventana // 2, 0):c + ventana // 2]
        v[:len(r)] = r
        espectro = np.abs(np.fft.rfft(v * hann, tam)) ** 2
        total = float(sum(espectro[m].sum() for m in mascaras)) or 1.0
        bandas[i] = [espectro[m].sum() / total for m in mascaras]
    return ([float(v) for v in rms], [[float(v) for v in fila] for fila in bandas], [float(v) for v in cruces], n)


def _analizar_python(x, sr, fps):
    """Lo mismo sin numpy. El timbre se mira con el sonido rebajado (media de cada ``paso`` muestras) para que la FFT
    sea corta: las bandas acaban en 7 kHz, así que con 16 kHz basta."""
    salto = sr / float(fps)
    n = max(int(math.ceil(len(x) / salto)), 1)
    ventana = max(int(2 * salto), 64)
    paso = max(int(sr // FRECUENCIA_TIMBRE), 1)
    sr_t = sr / float(paso)
    realzada = [x[0]] + [x[k] - 0.97 * x[k - 1] for k in range(1, len(x))] if x else []
    if paso > 1:
        realzada = [sum(t) / paso for t in zip(*(realzada[j::paso] for j in range(paso)))]
    ventana_t = max(ventana // paso, 16)
    tam = 1 << int(math.ceil(math.log2(ventana_t)))
    hann = _hann(ventana_t)
    cajones = [[k for k in range(tam // 2 + 1) if a <= k * sr_t / tam < z] for a, z in BANDAS]
    # sumas acumuladas: la energía y los cruces de cada ventana salen de restar dos números
    cuadrados, suma = [0.0], 0.0
    for v in x:
        suma += v * v
        cuadrados.append(suma)
    signos = [v < 0 or (v == 0 and math.copysign(1.0, v) < 0) for v in x]
    cambios, suma = [0, 0], 0
    for a, b in zip(signos, signos[1:]):
        suma += a != b
        cambios.append(suma)  # cambios[k]: cambios de signo entre las muestras 0..k-1
    rms, bandas, cruces = [0.0] * n, [[0.0] * len(BANDAS) for _ in range(n)], [0.0] * n
    for i in range(n):
        c = int(i * salto)
        a, z = max(c - ventana // 2, 0), min(c + ventana // 2, len(x))
        if z - a < 8:
            continue
        rms[i] = math.sqrt(max(cuadrados[z] - cuadrados[a], 0.0) / (z - a))
        cruces[i] = (cambios[z] - cambios[a + 1]) / float(z - a - 1)
        ct = int(c / paso)
        r = realzada[max(ct - ventana_t // 2, 0):ct + ventana_t // 2]
        v = [r[k] * hann[k] for k in range(len(r))] + [0.0] * (tam - len(r))
        espectro = _potencia_real(v[:tam])
        sumas = [sum(espectro[k] for k in caj) for caj in cajones]
        total = sum(sumas) or 1.0
        bandas[i] = [s / total for s in sumas]
    return rms, bandas, cruces, n


def _suavizar(v, k=3):
    """Media móvil de ``k`` (impar) centrada, con ceros fuera (como ``numpy.convolve(..., "same")``)."""
    v = list(v)
    if len(v) < k:
        return v
    mitad = k // 2
    return [sum(v[j] for j in range(i - mitad, i + mitad + 1) if 0 <= j < len(v)) / k for i in range(len(v))]


def tramos(analisis, umbral=SILENCIO):
    """``[(inicio, final)]`` (fotogramas) en los que se habla."""
    e = _suavizar(analisis["energia"])
    habla = [v > umbral for v in e]
    salida, a = [], None
    for i, h in enumerate(habla):
        if h and a is None:
            a = i
        elif not h and a is not None:
            if i - a >= 2:
                salida.append((a, i))
            a = None
    if a is not None and len(habla) - a >= 2:
        salida.append((a, len(habla)))
    # se juntan los tramos separados por huecos muy cortos (una consonante sorda)
    juntos = []
    for t in salida:
        if juntos and t[0] - juntos[-1][1] <= 2:
            juntos[-1] = (juntos[-1][0], t[1])
        else:
            juntos.append(t)
    return juntos


def silabas(analisis):
    """Los picos de energía de los tramos con voz (un fotograma por sílaba)."""
    e = _suavizar(analisis["energia"])
    fps = analisis["fps"]
    separacion = max(3, int(round(0.11 * fps)))
    picos = []
    for a, z in tramos(analisis):
        candidatos = [i for i in range(a, z) if e[i] >= e[max(i - 1, a)] and e[i] >= e[min(i + 1, z - 1)]]
        candidatos.sort(key=lambda i: -e[i])
        elegidos = []
        for i in candidatos:
            if e[i] < SILENCIO * 1.5:
                continue
            if all(abs(i - j) >= separacion for j in elegidos):
                elegidos.append(i)
        if not elegidos:
            elegidos = [max(range(a, z), key=e.__getitem__)]
        picos.extend(sorted(elegidos))
    return picos


def vocal(analisis, i):
    """La vocal que más se parece al timbre del fotograma ``i`` (A, E, O o U): la A tiene la energía en los
    medios (600-1700 Hz), la E y la I en los agudos (1700-3200 Hz) y la O y la U en los graves (la U, más)."""
    b = analisis["bandas"][i]
    notas = {"A": 0.7 * b[2] + b[3], "E": b[4] + 0.5 * b[5], "O": b[0] + b[1] + 0.3 * b[2]}
    mejor = max(notas, key=notas.get)
    if mejor == "O" and b[0] > 0.8:
        return "U"
    return mejor


# Tiempos de la boca (como en JALI, Edwards et al. 2016): cada boca empieza unos 120 ms antes de su pico (150 ms las
# redondas, O y U: los labios tardan más en adelantarse) y se va en otros 120 ms
LLEGA, LLEGA_REDONDA, SE_VA = 0.12, 0.15, 0.12


def _evento(analisis, i, vis, previo, siguiente):
    """Un evento de boca en el fotograma ``i``: tarda en llegar la mitad del hueco con el anterior, como mucho
    ``LLEGA`` segundos (``LLEGA_REDONDA`` la O y la U; o poco, si viene del silencio), y en irse igual con el
    siguiente, como mucho ``SE_VA``."""
    fps = analisis["fps"]
    corto = 0.06 * fps
    llega = (LLEGA_REDONDA if vis in "OU" else LLEGA) * fps
    se_va = SE_VA * fps
    antes = min(max((i - previo) * 0.6, 1.5), llega) if previo is not None else corto * 1.5
    despues = min(max((siguiente - i) * 0.6, 1.5), se_va) if siguiente is not None else se_va
    e = float(analisis["energia"][min(i, analisis["n"] - 1)])
    intensidad = float(min(max(0.55 + 0.6 * e, 0.4), 1.2)) if vis in "AEOU" else 0.95
    return {"t": float(i), "vis": vis, "intensidad": intensidad, "antes": antes, "despues": despues}


def _encadenar(analisis, puntos):
    """``puntos``: ``[(fotograma, boca)]`` ordenados → eventos, con el hueco con los vecinos de su mismo tramo."""
    eventos = []
    tram = tramos(analisis)

    def tramo_de(i):
        return next((k for k, (a, z) in enumerate(tram) if a - 2 <= i <= z + 2), None)
    for k, (i, vis) in enumerate(puntos):
        previo = puntos[k - 1][0] if k and tramo_de(puntos[k - 1][0]) == tramo_de(i) else None
        siguiente = puntos[k + 1][0] if k + 1 < len(puntos) and tramo_de(puntos[k + 1][0]) == tramo_de(i) else None
        eventos.append(_evento(analisis, i, vis, previo, siguiente))
    return eventos


def visemas_audio(analisis):
    """Eventos de boca sacados solo del sonido: una vocal por sílaba y los labios cerrados en las caídas hondas
    entre sílabas."""
    e = _suavizar(analisis["energia"])
    picos = silabas(analisis)
    puntos = [(i, vocal(analisis, i)) for i in picos]
    cierres = []
    for (i, _), (j, _) in zip(puntos, puntos[1:]):
        if j - i < 4:
            continue
        k = min(range(i, j), key=e.__getitem__)
        if e[k] < 0.35 * min(e[i], e[j]) and e[k] < 0.25:
            cierres.append((k, "M"))
    return _encadenar(analisis, sorted(puntos + cierres))


def _letras(texto):
    sin = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin if unicodedata.category(c) != "Mn")


def fonemas(texto):
    """``[(boca, es_vocal)]`` del texto (en español): una por núcleo de sílaba (los diptongos cuentan una, con la
    vocal fuerte) y las de los labios (M para m, b, p, v; F para f)."""
    s = _letras(texto)
    salida = []
    i = 0
    while i < len(s):
        c = s[i]
        if c in "qg" and s[i + 1:i + 2] == "u" and s[i + 2:i + 3] in ("e", "i"):
            i += 2  # que, qui, gue, gui: la u no suena
            continue
        if c == "y" and (i + 1 >= len(s) or not s[i + 1].isalpha()):
            # «y» sola o al final de palabra es vocal (una i; con la vocal de antes, diptongo)
            if not (salida and salida[-1][1] and i and s[i - 1] in VOCALES):
                salida.append(("E", True))
            i += 1
            continue
        if c in VOCALES:
            j = i
            while j < len(s) and s[j] in VOCALES:
                j += 1
            grupo = s[i:j]
            fuerte = next((x for x in grupo if x in FUERTES), grupo[-1])
            salida.append((VOCALES[fuerte], True))
            i = j
            continue
        if c in LABIOS and not (c == "m" and s[i + 1:i + 2] in ("b", "p")):
            salida.append((LABIOS[c], False))
        i += 1
    return salida


def visemas_texto(analisis, texto):
    """Eventos de boca del texto, puestos sobre el sonido: las vocales se reparten por los tramos con voz según la
    energía acumulada y se ajustan al pico más cercano; las consonantes de los labios van justo antes de su vocal."""
    unidades = fonemas(texto)
    vocales = [u for u in unidades if u[1]]
    if not vocales:
        return visemas_audio(analisis)
    e = _suavizar(analisis["energia"])
    fps = analisis["fps"]
    con_voz = [i for a, z in tramos(analisis) for i in range(a, z)]
    if not con_voz:
        con_voz = list(range(analisis["n"]))
    pesos = [max(e[i], 1e-3) for i in con_voz]
    total = sum(pesos)
    acumulado, suma = [], 0.0
    for p in pesos:
        suma += p
        acumulado.append(suma / total)
    picos = silabas(analisis)
    sitios = []
    for k in range(len(vocales)):
        i = con_voz[min(bisect.bisect_left(acumulado, (k + 0.5) / len(vocales)), len(con_voz) - 1)]
        cerca = [p for p in picos if abs(p - i) <= max(2, int(0.08 * fps))]
        sitios.append(min(cerca, key=lambda p: abs(p - i)) if cerca else i)
    # ningún sitio repetido ni hacia atrás
    for k in range(1, len(sitios)):
        sitios[k] = max(sitios[k], sitios[k - 1] + 1)
    puntos = []
    k = 0
    pendientes = []
    for vis, es_vocal in unidades:
        if not es_vocal:
            pendientes.append(vis)
            continue
        t = sitios[k]
        previo = sitios[k - 1] if k else None
        for n, labio in enumerate(reversed(pendientes)):
            tc = t - (n + 1) * max(2, int(round(0.08 * fps)))
            if previo is None or tc > previo:
                puntos.append((tc, labio))
        pendientes = []
        puntos.append((t, vis))
        k += 1
    puntos = sorted({p[0]: p for p in puntos}.values())
    return _encadenar(analisis, puntos)


def acentos(analisis, separacion=1.2, maximo_por_segundo=0.6):
    """Los golpes de voz: subidas fuertes de energía hasta un pico alto, separados al menos ``separacion``
    segundos. ``[{"t", "intensidad"}]``."""
    e = _suavizar(analisis["energia"])
    fps = analisis["fps"]
    n = len(e)
    if n < 4:
        return []
    voz = [v for v in e if v > SILENCIO]
    alto = _percentil(voz, 75) if voz else 1.0
    candidatos = []
    for i in range(3, n - 1):
        subida = e[i] - e[i - 3]
        if e[i] >= e[i - 1] and e[i] >= e[i + 1] and e[i] >= alto and subida > 0.25:
            candidatos.append((subida + e[i], i))
    candidatos.sort(reverse=True)
    elegidos = []
    tope = max(int(n / fps * maximo_por_segundo), 1)
    for fuerza, i in candidatos:
        if len(elegidos) >= tope:
            break
        if all(abs(i - j) >= separacion * fps for j, _ in elegidos):
            elegidos.append((i, fuerza))
    if not elegidos:
        return []
    mayor = max(f for _, f in elegidos)
    return [{"t": float(i), "intensidad": round(float(0.6 + 0.6 * f / mayor), 3)} for i, f in sorted(elegidos)]


def desplazar(eventos, inicio):
    """Los eventos movidos ``inicio`` fotogramas (donde empieza el bloque de audio)."""
    salida = []
    for ev in eventos:
        e = dict(ev)
        e["t"] = ev["t"] + inicio
        salida.append(e)
    return salida
