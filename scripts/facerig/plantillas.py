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
    Guia("oreja", "L", "orejas", False),        # raíz de la oreja (donde se une a la cabeza)
    Guia("oreja_punta", "L", "orejas", False),  # punta de arriba de la oreja
)

ZONAS = ("ojos", "cejas", "nariz", "boca", "mejillas", "mandibula", "lengua", "orejas")

PLANTILLAS = {
    # proporciones respecto a D (distancia vertical ojo-boca) y r (radio del ojo)
    "realista": {"D_cabeza": 0.21, "ceja_alto": 0.13, "comisura": 0.36, "labio": 0.09, "menton": 0.62,
                 "mejilla": 0.48, "nariz": 0.42, "aleta": 0.17},
    "cartoon": {"D_cabeza": 0.20, "ceja_alto": 0.09, "comisura": 0.42, "labio": 0.10, "menton": 0.55,
                "mejilla": 0.5, "nariz": 0.45, "aleta": 0.2},
}


def todas(con_lengua=True, con_orejas=True):
    """Nombres de todas las guías (los dos lados), en orden."""
    salida = []
    for g in GUIAS:
        if (g.zona == "lengua" and not con_lengua) or (g.zona == "orejas" and not con_orejas):
            continue
        if g.lado == "C":
            salida.append(nombres.con_lado("C", g.base))
        else:
            salida.extend(nombres.con_lado(lado, g.base) for lado in nombres.LADOS)
    return salida


def editables(con_lengua=True, con_orejas=True):
    """Las guías que mueve el usuario: centro e izquierda (la derecha va en espejo)."""
    return [n for n in todas(con_lengua, con_orejas) if not n.startswith("R_")]


def definicion(nombre):
    base = nombre[2:]
    for g in GUIAS:
        if g.base == base:
            return g
    raise KeyError(nombre)


def por_zona(con_lengua=True, con_orejas=True):
    salida = {z: [] for z in ZONAS}
    for n in todas(con_lengua, con_orejas):
        salida[definicion(n).zona].append(n)
    if not con_lengua:
        salida.pop("lengua")
    if not con_orejas:
        salida.pop("orejas")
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
        oreja: {"raiz": p, "punta": p} — oreja izquierda (ver ``buscar_oreja``)
        menton: p — punto del mentón en el perfil (ver ``buscar_menton``)
        y_boca: altura de la línea entre los labios si no hay ``boca`` (labios unidos)
    ``caja`` debe ser la de la cabeza: si la malla trae cuello largo u hombros, mejor recortada por
    debajo del mentón (ver ``caja_cabeza``).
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
    else:  # sin borde de los labios: donde se encontró la línea entre ellos (o por proporciones)
        y_boca = rasgos["y_boca"] if rasgos.get("y_boca") is not None else ojo[1] - prop["D_cabeza"] * alto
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
    x_pivote = min(0.36 * ancho, x1 * 0.85)
    oreja = rasgos.get("oreja")
    if oreja:  # delante de la oreja y por dentro de la piel
        x_pivote = min(x_pivote, 0.85 * abs(oreja["raiz"][0]))
    pivote = (x_pivote, ojo[1] - 0.35 * D, zc + 0.05 * fondo)
    pos["L_mandibula"] = pivote
    menton = rasgos.get("menton")
    if menton:
        pos["C_menton"] = (0.0, menton[1], menton[2])
        exactas.add("C_menton")
    else:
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

    if oreja:
        pos["L_oreja"], pos["L_oreja_punta"] = tuple(oreja["raiz"]), tuple(oreja["punta"])
    else:  # a los lados de la cabeza, entre el ojo y la boca, algo por detrás del centro
        raiz = (0.97 * x1, ojo[1] - 0.45 * D, zc - 0.08 * fondo)
        pos["L_oreja"] = raiz
        pos["L_oreja_punta"] = (raiz[0] + 0.12 * D, raiz[1] + 0.75 * D, raiz[2] - 0.15 * D)
    exactas.update(("L_oreja", "L_oreja_punta"))  # van fuera de la cara: no se proyectan desde delante

    pos = completar_espejo(pos)
    exactas.update(nombres.espejo(n) for n in list(exactas))
    return pos, exactas


def buscar_menton(puntos, y_boca, D):
    """Mentón en el perfil central de la malla: ``(0, y, z)`` o None.

    Recorre de la boca hacia abajo lo más adelantado de cada franja cerca de X = 0 (franjas que se
    solapan, para que en una malla poco densa ninguna se quede sin piel de delante). La barbilla es
    lo más adelantado entre 0,3 y 0,7 D por debajo de la boca; su borde de abajo, lo último que sigue
    delante (a menos de 0,12 D de ella) antes de que la piel se vaya hacia atrás, al cuello, en dos
    franjas seguidas. La guía va en la piel de delante, 0,075 D por encima de ese borde.
    """
    paso, medio = 0.025, 0.03
    franjas, vertice = {}, {}
    for p in puntos:
        if abs(p[0]) > 0.06 * D:
            continue
        k = (y_boca - p[1]) / D
        if not 0.2 - medio <= k <= 1.3 + medio:
            continue
        for b in range(int((k - medio) / paso) + 1, int((k + medio) / paso) + 1):
            if p[2] > franjas.get(b, -1e30):
                franjas[b] = p[2]
                vertice[b] = p
    barbilla = [(z, b) for b, z in franjas.items() if 0.3 <= b * paso <= 0.7]
    if not barbilla:
        return None
    z_b, b_b = max(barbilla)
    ultimo, detras = None, 0
    for b in range(b_b, int(1.3 / paso) + 1):
        z = franjas.get(b)
        if z is None:
            continue
        if z < z_b - 0.25 * D:
            detras += 1
            if detras == 2:
                break
            continue
        detras = 0
        if z >= z_b - 0.12 * D:
            ultimo = b
    else:
        return None  # la piel no se va hacia atrás: no se ve dónde acaba la barbilla
    # la guía va en la cara de delante de la barbilla, algo por encima de donde se dobla hacia el cuello
    p = vertice.get(ultimo - 3) or vertice[ultimo]
    return (0.0, p[1], p[2])


def caja_cabeza(puntos, y_corte):
    """Caja de los puntos por encima de ``y_corte`` (la cabeza sin el cuello largo ni los hombros)."""
    sel = [p for p in puntos if p[1] >= y_corte]
    if len(sel) < 10:
        return None
    return (tuple(min(p[k] for p in sel) for k in range(3)), tuple(max(p[k] for p in sel) for k in range(3)))


def buscar_oreja(puntos, caja, y_ojo, y_boca):
    """Oreja izquierda en la malla: ``{"raiz": p, "punta": p}`` o None si no sobresale nada.

    Busca, entre la boca y algo por encima de los ojos y en la mitad de atrás de la cabeza, el punto
    más hacia fuera (+X). En el corte horizontal de esa altura, el contorno de la cabeza delante y detrás
    de ese punto dice por dónde iría la piel sin oreja (se ajusta una parábola); si el punto sobresale
    claramente de ella, es la oreja. La punta es lo más alto de lo que sobresale; la raíz, el punto de
    la piel de la cabeza a media altura de la oreja.
    """
    (x0, y0, z0), (x1, y1, z1) = caja
    D = max(y_ojo - y_boca, 1e-3)
    zc = (z0 + z1) / 2.0
    fondo = z1 - z0
    zona = [p for p in puntos if p[0] > 0 and y_boca - 0.3 * D <= p[1] <= y_ojo + 0.9 * D
            and zc - 0.4 * fondo <= p[2] <= zc + 0.15 * fondo]
    if not zona:
        return None
    fuera = max(zona, key=lambda p: p[0])
    cabeza_x = _contorno_sin_oreja(puntos, fuera, D)
    if cabeza_x is None or fuera[0] - cabeza_x < 0.08 * D:
        return None  # no sobresale: sin oreja que animar
    oreja = [p for p in zona if p[0] > cabeza_x + 0.02 * D and abs(p[2] - fuera[2]) < 0.8 * D
             and abs(p[1] - fuera[1]) < 1.0 * D]
    punta = max(oreja, key=lambda p: p[1] + 0.5 * p[0])  # arriba y hacia fuera
    baja = min(oreja, key=lambda p: p[1])
    raiz = (cabeza_x, (punta[1] + baja[1]) / 2.0, sum(p[2] for p in oreja) / len(oreja))
    return {"raiz": raiz, "punta": punta}


def _contorno_sin_oreja(puntos, fuera, D):
    """X de la piel de la cabeza en el sitio de ``fuera`` si no hubiera oreja: parábola x(z) ajustada al
    contorno del corte horizontal delante y detrás (entre 0,6 y 1,3 D de distancia en Z)."""
    franjas = {}
    for p in puntos:
        if p[0] <= 0 or abs(p[1] - fuera[1]) > 0.12 * D:
            continue
        dz = p[2] - fuera[2]
        if 0.6 * D <= abs(dz) <= 1.3 * D:
            b = int(round(dz / (0.1 * D)))
            if p[0] > franjas.get(b, (-1e9, 0))[0]:
                franjas[b] = (p[0], dz)
    if len([1 for _, dz in franjas.values() if dz > 0]) < 2 or len([1 for _, dz in franjas.values() if dz < 0]) < 2:
        return None
    # mínimos cuadrados de x = a + b·z + c·z² (z en D)
    s = [[0.0] * 3 for _ in range(3)]
    t = [0.0] * 3
    for x, dz in franjas.values():
        z = dz / D
        fila = (1.0, z, z * z)
        for i in range(3):
            t[i] += fila[i] * x
            for j in range(3):
                s[i][j] += fila[i] * fila[j]
    try:
        a = _resolver3(s, t)[0]
    except ZeroDivisionError:
        return None
    return a


def _resolver3(m, v):
    """Sistema 3×3 por Gauss con pivote."""
    m = [list(f) + [v[i]] for i, f in enumerate(m)]
    for c in range(3):
        piv = max(range(c, 3), key=lambda f: abs(m[f][c]))
        if abs(m[piv][c]) < 1e-12:
            raise ZeroDivisionError
        m[c], m[piv] = m[piv], m[c]
        for f in range(3):
            if f != c:
                k = m[f][c] / m[c][c]
                m[f] = [m[f][j] - k * m[c][j] for j in range(4)]
    return [m[i][3] / m[i][i] for i in range(3)]


def medidas(pos):
    """Distancias de referencia sacadas de las guías: D (ojo-boca), centro de la boca, ancho de boca."""
    y_boca = (pos["C_labio_sup"][1] + pos["C_labio_inf"][1]) / 2.0
    ojo = pos["L_ojo"]
    D = max(ojo[1] - y_boca, 1e-3)
    return {"D": D, "y_boca": y_boca, "z_boca": max(pos["C_labio_sup"][2], pos["C_labio_inf"][2]),
            "ancho_boca": abs(pos["L_comisura"][0]) * 2.0, "radio_ojo": max(
                abs(pos["L_parpado_sup"][1] - ojo[1]), abs(pos["L_parpado_inf"][1] - ojo[1]), 1e-3)}
