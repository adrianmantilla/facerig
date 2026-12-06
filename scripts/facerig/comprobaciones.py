"""Comprobaciones de la malla de la cabeza y lectura de sus rasgos. No depende de Maya.

La parte de Maya (``malla_maya.datos``) reúne los números y los bordes abiertos; aquí se
deciden los avisos y se reconocen la boca (borde de los labios) y los párpados.
"""

from collections import namedtuple

Resultado = namedtuple("Resultado", "clave estado valores arreglo")
BIEN, AVISO, ERROR = "bien", "aviso", "error"


def _r(clave, estado, arreglo=None, **valores):
    return Resultado(clave, estado, valores, arreglo)


def reconocer_bordes(bordes, caja, ojos=None):
    """Reconoce entre los bordes abiertos la boca, los párpados y el cuello.

    ``bordes`` es una lista de listas de puntos (un bucle cada una).
    Devuelve ``{"boca": {...} | None, "parpados": {"L": {...}, "R": {...}}, "cuello": puntos | None}``.
    """
    (x0, y0, z0), (x1, y1, z1) = caja
    ancho = max(x1 - x0, 1e-6)
    zc = (z0 + z1) / 2.0
    salida = {"boca": None, "parpados": {}, "cuello": None}
    info = []
    for pts in bordes:
        if len(pts) < 3:
            continue
        n = float(len(pts))
        c = (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n)
        info.append((c, pts))
    centrales = [b for b in info if abs(b[0][0]) < 0.06 * ancho]
    laterales = [b for b in info if abs(b[0][0]) >= 0.06 * ancho]
    # cuello: el central más bajo y que llega hacia atrás
    if centrales:
        cuello = min(centrales, key=lambda b: b[0][1])
        if min(p[2] for p in cuello[1]) < zc:
            salida["cuello"] = cuello[1]
            centrales = [b for b in centrales if b is not cuello]
    y_ojos = None
    if ojos:
        y_ojos = sum(c[1] for c, _ in ojos.values()) / len(ojos)
    candidatas = [b for b in centrales if b[0][2] > zc and (y_ojos is None or b[0][1] < y_ojos)]
    if candidatas:
        c, pts = max(candidatas, key=lambda b: b[0][2])
        izq = max(pts, key=lambda p: p[0])
        der = min(pts, key=lambda p: p[0])
        media = (izq[0] - der[0]) / 2.0
        medio = [p for p in pts if abs(p[0] - c[0]) < 0.2 * media] or pts
        arriba = max(medio, key=lambda p: p[1])
        abajo = min(medio, key=lambda p: p[1])
        salida["boca"] = {"izq": izq, "der": der, "arriba": arriba, "abajo": abajo,
                          "hueco": max(arriba[1] - abajo[1], 0.0)}
    for c, pts in laterales:
        if c[2] < zc or (y_ojos is not None and abs(c[1] - y_ojos) > 0.15 * ancho):
            continue
        lado = "L" if c[0] > 0 else "R"
        ancho_b = (max(p[0] for p in pts) - min(p[0] for p in pts)) / 2.0
        medio = [p for p in pts if abs(p[0] - c[0]) < 0.25 * ancho_b] or pts
        anterior = salida["parpados"].get(lado)
        if anterior is None or c[2] > anterior["centro"][2]:
            salida["parpados"][lado] = {"sup": max(medio, key=lambda p: p[1]),
                                        "inf": min(medio, key=lambda p: p[1]), "centro": c}
    return salida


def revisar(datos):
    """Lista de ``Resultado`` para la malla descrita en ``datos``.

    Claves de ``datos``: es_malla, caras, ngons, historial, congelada, pivote_origen, caja,
    simetria (0..1), bordes (reconocidos), ojos ({lado: (centro, radio)}).
    """
    res = []
    if not datos.get("es_malla"):
        return [_r("chk_malla", ERROR)]
    res.append(_r("chk_historial", AVISO, "historial") if datos.get("historial") else _r("chk_historial", BIEN))
    res.append(_r("chk_congelada", BIEN) if datos.get("congelada") else _r("chk_congelada", AVISO, "congelar"))
    res.append(_r("chk_pivote", BIEN) if datos.get("pivote_origen") else _r("chk_pivote", AVISO, "pivote"))

    (x0, y0, z0), (x1, y1, z1) = datos["caja"]
    alto, ancho = y1 - y0, x1 - x0
    centro_x = (x0 + x1) / 2.0
    res.append(_r("chk_centrada", BIEN) if abs(centro_x) < 0.02 * ancho
               else _r("chk_centrada", AVISO, None, x=round(centro_x, 2)))
    res.append(_r("chk_escala", BIEN, alto=round(alto, 1)) if 8.0 <= alto <= 90.0
               else _r("chk_escala", AVISO, alto=round(alto, 1)))

    ojos = datos.get("ojos") or {}
    if not ojos:
        res.append(_r("chk_ojos", AVISO))
    else:
        zc = (z0 + z1) / 2.0
        delante = all(c[2] > zc for c, _ in ojos.values())
        res.append(_r("chk_orientacion", BIEN) if delante else _r("chk_orientacion", ERROR))
        res.append(_r("chk_ojos", BIEN, n=len(ojos)))

    sim = datos.get("simetria", 0.0)
    res.append(_r("chk_simetria", BIEN, pct=round(sim * 100, 1)) if sim >= 0.98
               else _r("chk_simetria", AVISO, pct=round(sim * 100, 1)))
    caras = datos.get("caras", 0)
    res.append(_r("chk_densidad", BIEN, caras=caras) if 2000 <= caras <= 40000
               else _r("chk_densidad", AVISO, caras=caras))
    ngons = datos.get("ngons", 0)
    res.append(_r("chk_ngons", BIEN) if not ngons else _r("chk_ngons", AVISO, n=ngons))

    bordes = datos.get("bordes") or {}
    boca = bordes.get("boca")
    if boca:
        res.append(_r("chk_boca_entreabierta", BIEN, hueco=round(boca["hueco"], 2)))
        res.append(_r("chk_boca_interior", AVISO))
    else:
        res.append(_r("chk_boca_cerrada", BIEN))
    return res


def bloquea(resultados):
    return any(r.estado == ERROR for r in resultados)
