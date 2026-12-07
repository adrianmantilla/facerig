"""Pesos iniciales del skin por regiones. No depende de Maya.

La cara se reparte entre cuatro tipos de influencia:

* ``C_cabeza_jnt``: todo lo que no se mueve con nada más (frente, nariz, labio superior, cuello).
* ``C_mandibula_jnt``: por debajo de la línea de la boca y por encima de la línea mandíbula-mentón,
  delante del pivote. Junto a los labios el corte es seco (el labio de abajo va con la mandíbula,
  el de arriba no); hacia las mejillas la transición se abre.
* ``L/R_parpadoSup_jnt`` y ``L/R_parpadoInf_jnt``: el anillo de piel alrededor del hueco de cada ojo,
  partido en mitad de arriba y mitad de abajo.
* ``L/R_oreja01_jnt`` y ``L/R_oreja02_jnt`` (si hay orejas): lo que sobresale de la cabeza alrededor de
  la línea raíz-punta de la oreja, repartido entre la base y la mitad de arriba.
* Capa de retoque (si la hay): un joint por punto, que se queda con la piel de su alrededor
  (quitándosela a los demás en proporción).

El resultado es un punto de partida razonable: se afina después pintando pesos en Maya.
"""

import math

from facerig import controles, nombres, plantillas

CABEZA = "C_cabeza_jnt"
MANDIBULA = "C_mandibula_jnt"


def parpado(lado, cual):
    return "{}_parpado{}_jnt".format(lado, "Sup" if cual == "sup" else "Inf")


def oreja(lado, i):
    """Joints de la oreja: 1 base, 2 mitad de arriba, 3 punta (sin pesos)."""
    return "{}_oreja{:02d}_jnt".format(lado, i)


def influencias(con_parpados=True, con_mandibula=True, con_orejas=False, retoque=()):
    """``retoque``: lista de ``controles.puntos_retoque`` que lleva el rig."""
    salida = [CABEZA]
    if con_mandibula:
        salida.append(MANDIBULA)
    if con_parpados:
        for lado in ("L", "R"):
            salida.extend((parpado(lado, "sup"), parpado(lado, "inf")))
    if con_orejas:
        for lado in ("L", "R"):
            salida.extend((oreja(lado, 1), oreja(lado, 2)))
    salida.extend(controles.joint_retoque(r[0], r[1]) for r in retoque)
    return salida


def suave(e0, e1, x):
    """Paso suave de 0 (en e0) a 1 (en e1). Sirve también con e0 > e1."""
    if e0 == e1:
        return 1.0 if x >= e1 else 0.0
    t = (x - e0) / (e1 - e0)
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return t * t * (3.0 - 2.0 * t)


def _distancia(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def peso_mandibula(p, pos, med):
    D = med["D"]
    x, y, z = p
    ax = abs(x)
    cx = max(med["ancho_boca"] / 2.0, 1e-3)
    y_boca = med["y_boca"]
    # corte seco junto a los labios, más abierto hacia las mejillas
    lateral = suave(0.6 * cx, 1.4 * cx, ax)
    banda = 0.03 * D + lateral * 0.35 * D
    fy = suave(y_boca + 0.25 * banda, y_boca - banda, y)
    # línea mandíbula-mentón: por debajo es cuello y va con la cabeza
    pivote = pos["L_mandibula"]
    xp, zp = abs(pivote[0]), pivote[2]
    ym, zm = pos["C_menton"][1] - 0.1 * D, pos["C_menton"][2]
    # ángulo de la mandíbula: un poco por encima del mentón y algo por delante del pivote
    yg, zg = ym + 0.35 * (y_boca - ym), zp + 0.15 * D
    t = min(max((z - zg) / max(zm - zg, 1e-6), 0.0), 1.0)  # 0 en el ángulo de la mandíbula, 1 en el mentón
    y_linea = yg + (ym - yg) * t
    # por debajo de la línea el peso baja despacio bajo el mentón (la piel se estira sin doblarse)
    # y deprisa hacia atrás (el cuello no se mete hacia dentro al abrir)
    caida = (0.15 + 0.35 * t) * D
    fl = suave(y_linea - caida, y_linea + 0.05 * D, y)
    fz = suave(zp - 0.3 * D, zp + 0.2 * D, z)
    fx = suave(xp * 1.3, xp * 1.05, ax)
    return fy * fl * fz * fx


def pesos_parpado(p, pos, med, lado):
    ojo = pos[lado + "_ojo"]
    sup, inf = pos[lado + "_parpado_sup"], pos[lado + "_parpado_inf"]
    r = max(_distancia(sup, ojo), _distancia(inf, ojo), 1e-3)
    if p[2] < ojo[2] - 0.2 * r:
        return 0.0, 0.0
    fr = suave(1.75 * r, 1.05 * r, _distancia(p, ojo))
    if fr <= 0.0:
        return 0.0, 0.0
    fh = suave(1.5 * r, 1.1 * r, abs(p[0] - ojo[0]))
    corte = (sup[1] + inf[1]) / 2.0
    arriba = suave(corte - 0.2 * r, corte + 0.2 * r, p[1])
    return fr * fh * arriba, fr * fh * (1.0 - arriba) * 0.85


def pesos_oreja(p, pos, med, lado):
    """(peso de la base, peso de la mitad de arriba) de la oreja de ese lado."""
    D = med["D"]
    raiz, punta = pos[lado + "_oreja"], pos[lado + "_oreja_punta"]
    eje = [punta[k] - raiz[k] for k in range(3)]
    largo2 = sum(c * c for c in eje)
    if largo2 < 1e-12:
        return 0.0, 0.0
    largo = math.sqrt(largo2)
    t = sum((p[k] - raiz[k]) * eje[k] for k in range(3)) / largo2
    tc = min(max(t, 0.0), 1.0)
    q = [raiz[k] + tc * eje[k] for k in range(3)]
    radio = 0.55 * largo
    cerca = suave(1.3 * radio, 0.9 * radio, _distancia(p, q))
    fuera = suave(-0.06 * D, 0.04 * D, nombres.SIGNO[lado] * (p[0] - raiz[0]))
    w = cerca * fuera * suave(-0.35, -0.1, t)
    if w <= 0.0:
        return 0.0, 0.0
    arriba = suave(0.25, 0.75, t)
    return w * (1.0 - arriba), w * arriba


def pesos_retoque(p, pos, med, retoque):
    """``{joint: peso}`` de la capa de retoque en un punto (suma ≤ 1)."""
    D = med["D"]
    y_boca = med["y_boca"]
    salida = {}
    for lado, sitio, c, _, _ in retoque:
        r = controles.RADIO_RETOQUE[sitio] * D
        d = _distancia(p, c)
        if d >= r:
            continue
        w = (1.0 - (d / r) ** 2) ** 2
        if sitio == "labio_sup":
            w *= suave(y_boca - 0.02 * D, y_boca + 0.02 * D, p[1])
        elif sitio == "labio_inf":
            w *= 1.0 - suave(y_boca - 0.02 * D, y_boca + 0.02 * D, p[1])
        if w > 0.0:
            salida[controles.joint_retoque(lado, sitio)] = w
    total = sum(salida.values())
    if total > 1.0:
        salida = {k: v / total for k, v in salida.items()}
    return salida


def calcular(puntos, pos, con_parpados=True, con_mandibula=True, con_orejas=False, retoque=()):
    """Pesos de la cabeza: ``{influencia: [peso por vértice]}``, normalizados a 1 por vértice."""
    med = plantillas.medidas(pos)
    lista = influencias(con_parpados, con_mandibula, con_orejas, retoque)
    salida = {n: [0.0] * len(puntos) for n in lista}
    for i, p in enumerate(puntos):
        valores = {}
        if con_mandibula:
            valores[MANDIBULA] = peso_mandibula(p, pos, med)
        if con_parpados:
            for lado in ("L", "R"):
                s, f = pesos_parpado(p, pos, med, lado)
                valores[parpado(lado, "sup")] = s
                valores[parpado(lado, "inf")] = f
        if con_orejas:
            for lado in ("L", "R"):
                b, a = pesos_oreja(p, pos, med, lado)
                valores[oreja(lado, 1)] = b
                valores[oreja(lado, 2)] = a
        total = sum(valores.values())
        if total > 1.0:
            valores = {k: v / total for k, v in valores.items()}
            total = 1.0
        valores[CABEZA] = 1.0 - total
        if retoque:  # el retoque se queda con su parte y el resto baja en proporción
            extra = pesos_retoque(p, pos, med, retoque)
            quita = sum(extra.values())
            if quita > 0.0:
                valores = {k: v * (1.0 - quita) for k, v in valores.items()}
                valores.update(extra)
        for k, v in valores.items():
            salida[k][i] = v
    return salida


def pesos_cadena(puntos, posiciones):
    """Reparte cada vértice entre los dos joints de la cadena más cercanos a lo largo de ella (lengua)."""
    n = len(posiciones)
    salida = [[0.0] * len(puntos) for _ in range(n)]
    if n == 1:
        salida[0] = [1.0] * len(puntos)
        return salida
    a, b = posiciones[0], posiciones[-1]
    eje = [b[i] - a[i] for i in range(3)]
    largo2 = sum(c * c for c in eje) or 1.0
    for i, p in enumerate(puntos):
        t = sum((p[k] - a[k]) * eje[k] for k in range(3)) / largo2
        t = min(max(t, 0.0), 1.0) * (n - 1)
        j = min(int(t), n - 2)
        f = t - j
        salida[j][i] = 1.0 - f
        salida[j + 1][i] = f
    return salida
