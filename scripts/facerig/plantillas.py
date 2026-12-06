"""Guías de la cara y su colocación automática. No depende de Maya.

Convención de ejes: Y arriba, la cara mira a +Z y la izquierda del personaje es +X.
Las guías se nombran ``L_ceja_med``, ``C_nariz``... Solo se colocan a mano las del lado
izquierdo y las del centro; las del lado derecho son su espejo.

``estimar(rasgos, plantilla)`` coloca todas las guías a partir de lo que se sabe de la
malla (caja de la cabeza, ojos, bordes de párpados y boca, punta de la nariz, lengua).
Lo que no se sabe se deduce con las proporciones de la plantilla (realista o cartoon).
"""

from collections import namedtuple

from facerig import nombres

# base, lado ("L" = tiene pareja R, "C" = centro), zona, va sobre la piel
Guia = namedtuple("Guia", "base lado zona superficie")

GUIAS = (
    Guia("ojo", "L", "ojos", False),
    Guia("parpado_sup", "L", "ojos", True),
    Guia("parpado_inf", "L", "ojos", True),
    Guia("ceja_int", "L", "cejas", True),
    Guia("ceja_med", "L", "cejas", True),
    Guia("ceja_ext", "L", "cejas", True),
    Guia("nariz", "C", "nariz", True),
    Guia("aleta", "L", "nariz", True),
    Guia("labio_sup", "C", "boca", True),
    Guia("labio_inf", "C", "boca", True),
    Guia("comisura", "L", "boca", True),
    Guia("mejilla", "L", "mejillas", True),
    Guia("mandibula", "L", "mandibula", False),
    Guia("menton", "C", "mandibula", True),
    Guia("cuello", "C", "mandibula", False),
    Guia("lengua_raiz", "C", "lengua", False),
    Guia("lengua_punta", "C", "lengua", False),
)

ZONAS = ("ojos", "cejas", "nariz", "boca", "mejillas", "mandibula", "lengua")

PLANTILLAS = {
    # proporciones respecto a D (distancia vertical ojo-boca) y r (radio del ojo)
    "realista": {"D_cabeza": 0.21, "ceja_alto": 0.13, "comisura": 0.36, "labio": 0.09, "menton": 0.62,
                 "mejilla": 0.48, "nariz": 0.42, "aleta": 0.17},
    "cartoon": {"D_cabeza": 0.20, "ceja_alto": 0.09, "comisura": 0.42, "labio": 0.10, "menton": 0.55,
                "mejilla": 0.5, "nariz": 0.45, "aleta": 0.2},
}


def todas(con_lengua=True):
    """Nombres de todas las guías (los dos lados), en orden."""
    salida = []
    for g in GUIAS:
        if g.zona == "lengua" and not con_lengua:
            continue
        if g.lado == "C":
            salida.append(nombres.con_lado("C", g.base))
        else:
            salida.extend(nombres.con_lado(lado, g.base) for lado in nombres.LADOS)
    return salida


def editables(con_lengua=True):
    """Las guías que mueve el usuario: centro e izquierda (la derecha va en espejo)."""
    return [n for n in todas(con_lengua) if not n.startswith("R_")]


def definicion(nombre):
    base = nombre[2:]
    for g in GUIAS:
        if g.base == base:
            return g
    raise KeyError(nombre)


def por_zona(con_lengua=True):
    salida = {z: [] for z in ZONAS}
    for n in todas(con_lengua):
        salida[definicion(n).zona].append(n)
    if not con_lengua:
        salida.pop("lengua")
    return salida


def espejar(p):
    return (-p[0], p[1], p[2])


def completar_espejo(posiciones):
    """Rellena (o corrige) las guías R con el espejo de las L y pone las C en X = 0."""
    salida = dict(posiciones)
    for n, p in posiciones.items():
        if n.startswith("L_"):
            salida[nombres.espejo(n)] = espejar(p)
        elif n.startswith("C_"):
            salida[n] = (0.0, p[1], p[2])
    return salida


def _mezcla(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def estimar(rasgos, plantilla="realista"):
    """Coloca todas las guías. Devuelve ``(posiciones, exactas)``.

    ``rasgos`` (todo opcional salvo ``caja``):
        caja: ((xmin, ymin, zmin), (xmax, ymax, zmax)) de la cabeza
        ojos: {"L": (centro, radio)} — solo hace falta un lado
        parpados: {"L": {"sup": p, "inf": p}} — puntos del borde del párpado
        boca: {"izq": p, "der": p, "arriba": p, "abajo": p} — borde de los labios (boca entreabierta)
        nariz: p — punta de la nariz
        lengua: caja de la lengua
    ``exactas`` son las guías sacadas de la propia malla: no hace falta pegarlas a la piel.
    """
    prop = PLANTILLAS.get(plantilla, PLANTILLAS["realista"])
    (x0, y0, z0), (x1, y1, z1) = rasgos["caja"]
    ancho, alto, fondo = x1 - x0, y1 - y0, z1 - z0
    zc = (z0 + z1) / 2.0
    exactas = set()

    ojos = rasgos.get("ojos") or {}
    if "L" in ojos:
        ojo, r = ojos["L"]
    elif "R" in ojos:
        ojo, r = espejar(ojos["R"][0]), ojos["R"][1]
    else:
        ojo, r = (0.17 * ancho, y0 + 0.62 * alto, z1 - 0.12 * fondo), 0.07 * ancho
    ojo = (abs(ojo[0]), ojo[1], ojo[2])

    boca = rasgos.get("boca")
    if boca:
        izq = boca["izq"] if boca["izq"][0] >= boca["der"][0] else boca["der"]
        y_boca = (boca["arriba"][1] + boca["abajo"][1]) / 2.0
        z_boca = max(boca["arriba"][2], boca["abajo"][2])
    else:
        y_boca = ojo[1] - prop["D_cabeza"] * alto
        z_boca = z1 - 0.05 * fondo
    D = max(ojo[1] - y_boca, 1e-3)

    pos = {"L_ojo": ojo}
    if ojos:
        exactas.add("L_ojo")

    parpados = (rasgos.get("parpados") or {}).get("L")
    if parpados:
        pos["L_parpado_sup"] = parpados["sup"]
        pos["L_parpado_inf"] = parpados["inf"]
        exactas.update(("L_parpado_sup", "L_parpado_inf"))
        borde_alto = parpados["sup"][1]
    else:
        pos["L_parpado_sup"] = (ojo[0], ojo[1] + 0.9 * r, ojo[2] + 0.45 * r)
        pos["L_parpado_inf"] = (ojo[0], ojo[1] - 0.9 * r, ojo[2] + 0.45 * r)
        borde_alto = ojo[1] + r

    y_ceja = borde_alto + prop["ceja_alto"] * D
    pos["L_ceja_int"] = (ojo[0] - 0.8 * r, y_ceja - 0.05 * D, ojo[2] + r)
    pos["L_ceja_med"] = (ojo[0] + 0.05 * r, y_ceja + 0.03 * D, ojo[2] + r)
    pos["L_ceja_ext"] = (ojo[0] + 0.95 * r, y_ceja - 0.04 * D, ojo[2] + 0.5 * r)

    nariz = rasgos.get("nariz")
    if nariz:
        pos["C_nariz"] = (0.0, nariz[1], nariz[2])
        exactas.add("C_nariz")
    else:
        pos["C_nariz"] = (0.0, y_boca + prop["nariz"] * D, z1)
    pos["L_aleta"] = (prop["aleta"] * D, pos["C_nariz"][1] - 0.1 * D, pos["C_nariz"][2] - 0.15 * D)

    if boca:
        pos["C_labio_sup"] = (0.0, boca["arriba"][1] + prop["labio"] * D * 0.6, z_boca)
        pos["C_labio_inf"] = (0.0, boca["abajo"][1] - prop["labio"] * D * 0.8, z_boca)
        pos["L_comisura"] = izq
        exactas.add("L_comisura")
    else:
        pos["C_labio_sup"] = (0.0, y_boca + prop["labio"] * D, z_boca)
        pos["C_labio_inf"] = (0.0, y_boca - prop["labio"] * D, z_boca)
        pos["L_comisura"] = (prop["comisura"] * D, y_boca, z_boca - 0.1 * D)

    pos["L_mejilla"] = (ojo[0] + 0.15 * r, y_boca + prop["mejilla"] * D, ojo[2])
    pivote = (min(0.36 * ancho, x1 * 0.85), ojo[1] - 0.35 * D, zc + 0.05 * fondo)
    pos["L_mandibula"] = pivote
    pos["C_menton"] = (0.0, y_boca - prop["menton"] * D, z_boca)
    pos["C_cuello"] = (0.0, pivote[1] - 0.6 * D, pivote[2] - 0.1 * D)

    lengua = rasgos.get("lengua")
    if lengua:
        (lx0, ly0, lz0), (lx1, ly1, lz1) = lengua
        largo = lz1 - lz0
        y_l = (ly0 + ly1) / 2.0
        pos["C_lengua_raiz"] = (0.0, y_l, lz0 + 0.12 * largo)
        pos["C_lengua_punta"] = (0.0, y_l, lz1 - 0.06 * largo)
        exactas.update(("C_lengua_raiz", "C_lengua_punta"))
    else:
        pos["C_lengua_raiz"] = (0.0, y_boca - 0.05 * D, z_boca - 0.9 * D)
        pos["C_lengua_punta"] = (0.0, y_boca - 0.05 * D, z_boca - 0.2 * D)

    pos = completar_espejo(pos)
    exactas.update(nombres.espejo(n) for n in list(exactas))
    return pos, exactas


def medidas(pos):
    """Distancias de referencia sacadas de las guías: D (ojo-boca), centro de la boca, ancho de boca."""
    y_boca = (pos["C_labio_sup"][1] + pos["C_labio_inf"][1]) / 2.0
    ojo = pos["L_ojo"]
    D = max(ojo[1] - y_boca, 1e-3)
    return {"D": D, "y_boca": y_boca, "z_boca": max(pos["C_labio_sup"][2], pos["C_labio_inf"][2]),
            "ancho_boca": abs(pos["L_comisura"][0]) * 2.0, "radio_ojo": max(
                abs(pos["L_parpado_sup"][1] - ojo[1]), abs(pos["L_parpado_inf"][1] - ojo[1]), 1e-3)}
