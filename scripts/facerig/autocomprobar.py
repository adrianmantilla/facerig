"""Autocomprobación del rig: la cara en unas poses de prueba y qué sale mal. No depende de Maya.

Después de construir, FaceRig pone la cara con la boca abierta del todo y con los ojos cerrados, mira dónde
acaba cada vértice y lo compara con lo que tendría que pasar:

* Boca abierta: el labio de arriba no baja (si baja, es que algo suyo va con la mandíbula) y el de abajo
  sigue a la mandíbula (si se queda atrás, la piel se estira).
* Parpadeo: el párpado de arriba llega al de abajo, ni se queda corto ni se pasa.

Lo que se puede corregir solo se corrige (``correcciones``): los vértices del labio que van con quien no
deben cambian de joint (también los de la capa de retoque: ``corregir_pesos``), y el giro de cada párpado se
ajusta a lo que le falta o le sobra. Después se vuelve a medir; si no ha cambiado nada, no se insiste. Los labios y los párpados salen de ``zonas.Mapa`` (por la piel); sin ese borde no se comprueban.
"""

import math

from facerig import comprobaciones, controles, pesos

POSES = (
    ("abrir", {"C_mandibula_CTRL.translateY": -1.0}),
    ("parpadeo", {"L_parpado_CTRL.parpadeo": 1.0, "R_parpado_CTRL.parpadeo": 1.0}),
)

# lo más que puede bajar el labio de arriba con la boca abierta del todo (en D)
BAJA_SUP = 0.03
# lo menos que tiene que seguir el labio de abajo a la mandíbula (1 = del todo)
SIGUE_INF = 0.8
# lo más que puede quedar abierto un ojo cerrado o pasarse el párpado de arriba (en grados)
GRADOS_PARPADO = 3.0
# más que esto no se corrige solo: seguramente las guías del párpado están mal puestas
MAX_CORREGIR_PARPADO = 25.0


# textos de los resultados (clave_estado)
TEXTOS = ("rig_boca_bien", "rig_boca_corregida_bien", "rig_boca_aviso", "rig_sin_boca_aviso", "rig_parpado_bien",
          "rig_parpado_corregido_bien", "rig_parpado_aviso")


def regiones_boca(mapa, puntos, D):
    """(labio de arriba, labio de abajo): vértices de la piel junto al borde de los labios, sin las
    comisuras."""
    if not mapa.boca:
        return [], []
    cx = mapa.media_boca() or 1.0
    sup, inf = [], []
    for i, p in enumerate(puntos):
        if mapa.dentro(i):
            continue
        d = mapa.borde_boca(i)
        if d is None or d >= 0.12 * D:
            continue
        s = mapa.lado_boca(i)
        if s is None:
            continue
        # hacia las comisuras el labio de abajo va a medias con la mandíbula (a propósito)
        if s > 0 and abs(p[0]) < 0.7 * cx:
            inf.append(i)
        elif s < 0 and abs(p[0]) < 0.8 * cx:
            sup.append(i)
    return sup, inf


def mandibula_rigida(p, pos, med, t=1.0):
    """Dónde acabaría ``p`` si fuera del todo con la mandíbula abierta ``t`` (como el control a -t)."""
    piv = pos["L_mandibula"]
    a = math.radians(controles.ANGULO_MANDIBULA * t)
    y, z = p[1] - piv[1], p[2] - piv[2]
    return (p[0], y * math.cos(a) - z * math.sin(a) + piv[1],
            y * math.sin(a) + z * math.cos(a) + piv[2] + controles.AVANCE_APERTURA * med["D"] * t)


def medir_boca(reposo, abierta, mapa, pos, med):
    """``{"baja_sup": D, "sigue_inf": 0..1, "sup_malos": [...], "inf_flojos": [...]}`` o None sin borde."""
    D = med["D"]
    sup, inf = regiones_boca(mapa, reposo, D)
    if not sup or not inf:
        return None
    baja = {i: max(reposo[i][1] - abierta[i][1], 0.0) / D for i in sup}
    sigue = {}
    for i in inf:
        rigido = mandibula_rigida(reposo[i], pos, med)
        ideal = math.dist(reposo[i], rigido)
        if ideal > 1e-9:
            sigue[i] = min(math.dist(reposo[i], abierta[i]) / ideal, 1.5)
    return {"baja_sup": max(baja.values()), "sigue_inf": sum(sigue.values()) / max(len(sigue), 1),
            "sup_malos": sorted(i for i, b in baja.items() if b > BAJA_SUP),
            "inf_flojos": sorted(i for i, s in sigue.items() if s < SIGUE_INF)}


def _angulo(p, centro):
    """Ángulo del punto alrededor del ojo, visto de lado (0 delante, positivo hacia arriba), en grados."""
    return math.degrees(math.atan2(p[1] - centro[1], p[2] - centro[2]))


def medir_parpado(cerrado, mapa, lado, centro):
    """Grados que le faltan al párpado de arriba para llegar al de abajo con el ojo cerrado (negativo: se
    pasa), en el tramo del medio del ojo. None sin borde del párpado."""
    if lado not in mapa.ojos:
        return None
    arriba, abajo, (e0, e1) = mapa.ojos[lado]
    x0, x1 = sorted((mapa.puntos[e0][0], mapa.puntos[e1][0]))
    medio, ancho = (x0 + x1) / 2.0, (x1 - x0) / 2.0
    if ancho <= 0.0:
        return None
    de_abajo = sorted((cerrado[v][0], v) for v in abajo)
    faltas = []
    for v in arriba:
        x = cerrado[v][0]
        if abs(x - medio) > 0.5 * ancho:
            continue
        w = min(de_abajo, key=lambda par: abs(par[0] - x))[1]
        faltas.append(_angulo(cerrado[v], centro) - _angulo(cerrado[w], centro))
    if not faltas:
        return None
    faltas.sort()
    return faltas[len(faltas) // 2]


def medir(reposo, poses, mapa, pos, med):
    """Todo lo que se comprueba, con las poses de ``POSES`` ya leídas (``{nombre: puntos}``)."""
    salida = {"boca": None, "parpados": {}}
    if "abrir" in poses:
        salida["boca"] = medir_boca(reposo, poses["abrir"], mapa, pos, med)
    if "parpadeo" in poses:
        for lado in ("L", "R"):
            falta = medir_parpado(poses["parpadeo"], mapa, lado, pos[lado + "_ojo"])
            if falta is not None:
                salida["parpados"][lado] = falta
    return salida


def correcciones(medidas):
    """Qué se puede corregir solo: ``{"a_cabeza": [vértices], "a_mandibula": [...], "parpados": {lado:
    grados de más}}``."""
    boca = medidas.get("boca") or {}
    return {"a_cabeza": list(boca.get("sup_malos", [])), "a_mandibula": list(boca.get("inf_flojos", [])),
            "parpados": {lado: falta for lado, falta in medidas.get("parpados", {}).items()
                         if GRADOS_PARPADO < abs(falta) <= MAX_CORREGIR_PARPADO}}


def hay_que_corregir(c):
    return bool(c["a_cabeza"] or c["a_mandibula"] or c["parpados"])


def pasar_pesos(tabla, vertices, a, desde):
    """Pasa a ``a`` el peso que tienen los vértices en ``desde`` (las demás influencias no cambian). Devuelve
    los vértices que han cambiado de verdad (los que tenían algo en ``desde``)."""
    if a not in tabla or desde not in tabla:
        return []
    cambiados = []
    for i in vertices:
        if tabla[desde][i] > 1e-6:
            tabla[a][i] += tabla[desde][i]
            tabla[desde][i] = 0.0
            cambiados.append(i)
    return cambiados


def corregir_pesos(tabla, a_cabeza, a_mandibula):
    """Corrige los pesos de los labios: a los vértices de ``a_cabeza`` (el labio de arriba que baja) les pasa a
    la cabeza todo lo que sigue a la mandíbula, aunque sea a medias (la mandíbula y los retoques del labio de
    abajo y de la comisura); a los de ``a_mandibula`` (el labio de abajo que se queda atrás), a la mandíbula todo
    lo que sigue a la cabeza (la cabeza y los retoques del labio de arriba, de las cejas y de la comisura). Los
    párpados y las orejas no se tocan. Devuelve ``(a_cabeza, a_mandibula)`` con solo los vértices que han
    cambiado."""
    salida = []
    for vertices, a, sigue in ((a_cabeza, pesos.CABEZA, ("mandibula", "medio")),
                               (a_mandibula, pesos.MANDIBULA, ("cabeza", "medio"))):
        cambiados = set()
        if a in tabla:
            for desde in [k for k in tabla if k != a and pesos.sigue_a(k) in sigue]:
                cambiados.update(pasar_pesos(tabla, vertices, a, desde))
        salida.append(sorted(cambiados))
    return tuple(salida)


def resultados(medidas, corregido=None):
    """Lista de ``comprobaciones.Resultado`` para enseñar (como las de Preparar). ``corregido``: lo que se
    corrigió por el camino (``correcciones``)."""
    corregido = corregido or {"a_cabeza": [], "a_mandibula": [], "parpados": {}}
    res = []
    boca = medidas.get("boca")
    if boca is None:
        res.append(comprobaciones.Resultado("rig_sin_boca", comprobaciones.AVISO, {}, None))
    else:
        n = len(corregido["a_cabeza"]) + len(corregido["a_mandibula"])
        bien = not boca["sup_malos"] and not boca["inf_flojos"]
        valores = {"baja": round(100 * boca["baja_sup"], 1), "sigue": int(round(100 * boca["sigue_inf"])), "n": n}
        res.append(comprobaciones.Resultado("rig_boca" + ("_corregida" if n and bien else ""),
                                            comprobaciones.BIEN if bien else comprobaciones.AVISO, valores, None))
    for lado in ("L", "R"):
        falta = medidas.get("parpados", {}).get(lado)
        if falta is None:
            continue
        bien = abs(falta) <= GRADOS_PARPADO
        clave = "rig_parpado" + ("_corregido" if bien and lado in corregido["parpados"] else "")
        res.append(comprobaciones.Resultado(clave, comprobaciones.BIEN if bien else comprobaciones.AVISO,
                                            {"lado": lado, "grados": round(falta, 1)}, None))
    return res
