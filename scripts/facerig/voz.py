"""La voz para el editor de pistas: leer un WAV o AIFF, sacar de él la energía y el timbre de cada fotograma, y con
eso el lip sync (qué boca va en cada sílaba) y los acentos (los golpes de voz). No depende de Maya; usa numpy.

Sin texto, cada sílaba es un pico de energía y su vocal se adivina por dónde está la energía en el espectro (la A
abre mucho, en la E y la I sube el agudo, la O y la U se quedan en el grave). Con el texto de la frase (en español,
que se lee como se escribe), las vocales salen del texto y se reparten por la voz según su energía; las m, b, p y v
cierran los labios y la f los muerde.
"""

import struct
import unicodedata
import wave

import numpy as np

# energía (0-1) por debajo de la cual no se habla
SILENCIO = 0.08
# bandas del espectro (Hz)
BANDAS = ((150, 350), (350, 600), (600, 1000), (1000, 1700), (1700, 3200), (3200, 7000))
VOCALES = {"a": "A", "e": "E", "i": "E", "o": "O", "u": "U"}
LABIOS = {"m": "M", "b": "M", "p": "M", "v": "M", "f": "F"}
FUERTES = "aeo"


# --- leer el sonido ------------------------------------------------------------------------------------------

def leer(ruta):
    """``(muestras, frecuencia)``: el sonido en mono, de -1 a 1."""
    if ruta.lower().endswith((".aif", ".aiff", ".aifc")):
        return _leer_aiff(ruta)
    with wave.open(ruta, "rb") as w:
        canales, ancho, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        datos = w.readframes(n)
    return _a_mono(datos, canales, ancho, "<"), sr


def _a_mono(datos, canales, ancho, orden):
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


# --- analizar ------------------------------------------------------------------------------------------------

def analizar(muestras, sr, fps):
    """Por fotograma: ``energia`` (0-1, normalizada al percentil 95), ``bandas`` (fracción de la energía en cada
    banda de ``BANDAS``) y ``cruces`` (cruces por cero por muestra, alto en las eses)."""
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
    tope = float(np.percentile(rms, 95)) if np.any(rms > 0) else 1.0
    energia = np.clip(rms / (tope or 1.0), 0.0, 1.5)
    return {"energia": energia, "bandas": bandas, "cruces": cruces, "fps": float(fps), "n": n}


def _suavizar(v, k=3):
    if len(v) < k:
        return v.copy()
    nucleo = np.ones(k, dtype=np.float32) / k
    return np.convolve(v, nucleo, mode="same")


def tramos(analisis, umbral=SILENCIO):
    """``[(inicio, final)]`` (fotogramas) en los que se habla."""
    e = _suavizar(analisis["energia"])
    habla = e > umbral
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
            elegidos = [int(np.argmax(e[a:z])) + a]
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


def _evento(analisis, i, vis, previo, siguiente):
    """Un evento de boca en el fotograma ``i``: tarda en llegar la mitad del hueco con el anterior (o poco, si viene
    del silencio) y en irse igual con el siguiente."""
    fps = analisis["fps"]
    corto, largo = 0.06 * fps, 0.16 * fps
    antes = min(max((i - previo) * 0.6, 1.5), largo) if previo is not None else corto * 1.5
    despues = min(max((siguiente - i) * 0.6, 1.5), largo) if siguiente is not None else largo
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
        k = int(np.argmin(e[i:j])) + i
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
    pesos = np.array([max(e[i], 1e-3) for i in con_voz])
    acumulado = np.cumsum(pesos) / pesos.sum()
    picos = silabas(analisis)
    sitios = []
    for k in range(len(vocales)):
        i = con_voz[int(np.searchsorted(acumulado, (k + 0.5) / len(vocales)))]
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
    voz = e[e > SILENCIO]
    alto = float(np.percentile(voz, 75)) if len(voz) else 1.0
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
