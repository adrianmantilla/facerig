"""Reconocer qué malla es cada pieza de la cara (cabeza, ojos, dientes, lengua). No depende de Maya.

Primero por el nombre (en español o en inglés); lo que quede, por su tamaño y su sitio.
"""

import re
import unicodedata

PIEZAS = ("cabeza", "ojo_L", "ojo_R", "dientes_sup", "dientes_inf", "lengua")

_NOMBRES = {
    "cabeza": ("cabeza", "cara", "rostro", "head", "face"),
    "ojo": ("ojo", "eye", "globo", "eyeball"),
    "dientes": ("diente", "dentadura", "dental", "teeth", "tooth", "encia", "gum"),
    "lengua": ("lengua", "tongue"),
}
_NO_OJO = ("ceja", "pestana", "brow", "lash", "parpado", "lid")
_ARRIBA = ("sup", "upper", "top", "arriba", "up")
_ABAJO = ("inf", "lower", "bottom", "abajo", "low", "down")


def _limpio(nombre):
    corto = nombre.split("|")[-1].split(":")[-1]
    sin_tildes = unicodedata.normalize("NFKD", corto).encode("ascii", "ignore").decode("ascii")
    return sin_tildes.lower()


def _palabras(nombre):
    return [p for p in re.split(r"[^a-z]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", nombre).lower()) if p]


def _empieza(palabras, opciones):
    return any(p.startswith(o) for p in palabras for o in opciones)


def _centro(caja):
    (x0, y0, z0), (x1, y1, z1) = caja
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0)


def _tam(caja):
    (x0, y0, z0), (x1, y1, z1) = caja
    return (x1 - x0, y1 - y0, z1 - z0)


def _redondez(caja):
    t = sorted(_tam(caja))
    return t[0] / t[2] if t[2] > 1e-9 else 0.0


def clasificar(mallas):
    """``mallas`` es ``{nombre: (caja, vertices)}``. Devuelve ``{pieza: nombre}`` con lo reconocido."""
    salida = {}
    libres = dict(mallas)

    def tomar(pieza, nombre):
        salida[pieza] = nombre
        libres.pop(nombre, None)

    # por el nombre (palabras del nombre: «L_ojo_geo», «upperTeeth», «DENTADURA_SUP»...)
    for nombre in sorted(mallas):
        corto = nombre.split("|")[-1].split(":")[-1]
        palabras = _palabras(unicodedata.normalize("NFKD", corto).encode("ascii", "ignore").decode("ascii"))
        c = _centro(mallas[nombre][0])
        if any(n in _limpio(nombre) for n in _NO_OJO):
            continue
        if _empieza(palabras, _NOMBRES["lengua"]):
            if "lengua" not in salida:
                tomar("lengua", nombre)
        elif _empieza(palabras, _NOMBRES["dientes"]):
            if _empieza(palabras, _ABAJO):
                if "dientes_inf" not in salida:
                    tomar("dientes_inf", nombre)
            elif _empieza(palabras, _ARRIBA):
                if "dientes_sup" not in salida:
                    tomar("dientes_sup", nombre)
        elif _empieza(palabras, _NOMBRES["ojo"]):
            pieza = "ojo_L" if c[0] >= 0 else "ojo_R"
            if pieza not in salida:
                tomar(pieza, nombre)
        elif _empieza(palabras, _NOMBRES["cabeza"]) and "cabeza" not in salida:
            tomar("cabeza", nombre)

    # por tamaño y sitio
    if "cabeza" not in salida and libres:
        tomar("cabeza", max(libres, key=lambda n: (libres[n][1], max(_tam(libres[n][0])))))
    if "cabeza" not in salida:
        return salida
    caja_c = mallas[salida["cabeza"]][0]
    (x0, y0, z0), (x1, y1, z1) = caja_c
    alto = max(y1 - y0, 1e-6)
    ancho = max(x1 - x0, 1e-6)
    zc = (z0 + z1) / 2.0

    dentro = {n: v for n, v in libres.items() if _dentro(v[0], caja_c)}
    # ojos: dos piezas redondas, una a cada lado, en la mitad de arriba
    if "ojo_L" not in salida or "ojo_R" not in salida:
        redondas = [n for n, (caja, _) in dentro.items() if _redondez(caja) > 0.7 and max(_tam(caja)) < 0.3 * ancho
                    and _centro(caja)[1] > y0 + 0.45 * alto and _centro(caja)[2] > zc
                    and abs(_centro(caja)[0]) > 0.05 * ancho]
        for n in redondas:
            pieza = "ojo_L" if _centro(mallas[n][0])[0] > 0 else "ojo_R"
            if pieza not in salida:
                tomar(pieza, n)
    # dientes y lengua: centradas, en la mitad de abajo
    bajas = [n for n, (caja, _) in libres.items() if _dentro(caja, caja_c)
             and abs(_centro(caja)[0]) < 0.05 * ancho and _centro(caja)[1] < y0 + 0.55 * alto]
    if "lengua" not in salida:
        # la lengua es más estrecha que ancha de largo (se extiende hacia atrás)
        largas = [n for n in bajas if _tam(mallas[n][0])[2] > 1.1 * _tam(mallas[n][0])[0]]
        if largas:
            tomar("lengua", min(largas, key=lambda n: _centro(mallas[n][0])[1]))
            bajas = [n for n in bajas if n != salida["lengua"]]
    dientes = sorted(bajas, key=lambda n: _centro(mallas[n][0])[1], reverse=True)
    for pieza in ("dientes_sup", "dientes_inf"):
        if pieza not in salida and dientes:
            tomar(pieza, dientes.pop(0))
    return salida


def _dentro(caja, contenedora, holgura=0.05):
    (a0, b0, c0), (a1, b1, c1) = contenedora
    h = holgura * max(a1 - a0, b1 - b0, c1 - c0)
    c = _centro(caja)
    return a0 - h <= c[0] <= a1 + h and b0 - h <= c[1] <= b1 + h and c0 - h <= c[2] <= c1 + h
