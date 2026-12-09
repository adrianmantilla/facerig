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

Junto a los labios y los párpados no se corta por la altura: con ``zonas.Lados`` (y su ``zonas.Mapa``)
cada vértice sabe, por la piel, si es del labio de arriba o del de abajo, del párpado de arriba o del de
abajo. Así sirve igual para una boca recta, una que se curva o un labio de arriba que cuelga.

El resultado es un punto de partida razonable: se afina después pintando pesos en Maya.
"""

import bisect
import math

from facerig import controles, nombres, plantillas, zonas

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


suave = zonas.suave


def banda_mandibula(x, D, cx):
    """Ancho de la transición labio de arriba / de abajo: seca junto a los labios y más abierta hacia las
    mejillas."""
    lateral = suave(0.6 * cx, 1.4 * cx, abs(x))
    return 0.03 * D + lateral * 0.35 * D


def _distancia(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def peso_mandibula(p, pos, med, fy=None):
    """Peso de la mandíbula en un punto. ``fy``: cuánto va del lado del labio de abajo (de
    ``zonas.Lados.abajo``); sin él, se corta por la altura de la boca."""
    D = med["D"]
    x, y, z = p
    ax = abs(x)
    y_boca = med["y_boca"]
    if fy is None:
        banda = banda_mandibula(x, D, max(med["ancho_boca"] / 2.0, 1e-3))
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


def radio_parpado(pos, lado):
    ojo = pos[lado + "_ojo"]
    return max(_distancia(pos[lado + "_parpado_sup"], ojo), _distancia(pos[lado + "_parpado_inf"], ojo), 1e-3)


# Por la piel (en r, la distancia de las guías de los párpados al centro del ojo): de ALCANCE_PARPADO[0] a
# ALCANCE_PARPADO[1] del borde la piel deja de ir con el párpado (más lejos se movería la piel de la ceja y la
# mejilla; con un corte más corto la piel se dobla al cerrar).
ALCANCE_PARPADO = (0.5, 1.3)
# junto al lagrimal: lo que se queda de más de la apertura del medio para que los bordes se sigan tocando
LAGRIMAL_DE_MAS = 1.1
# el factor de los párpados (lagrimal por alcance) se alisa por la malla cerca del ojo: tantas veces (cada vez,
# la mitad hacia la media de los vecinos); solo baja, salvo el lagrimal donde salta más de SALTO_LAGRIMAL dentro
# de una cara: ahí sube entero hasta ANILLOS_SALTO vecinos más allá y, de ahí, cada vez menos hasta nada en
# RAMPA_SALTO vecinos más
ALISAR_PARPADO = 20
SALTO_LAGRIMAL = 0.4
ANILLOS_SALTO = 3
RAMPA_SALTO = 6


def pesos_parpado(p, pos, med, lado, arriba=None):
    """(peso del párpado de arriba, del de abajo). ``arriba``: cuánto va con el de arriba (de
    ``zonas.Lados.arriba_ojo``); sin él, se corta a media altura entre las guías de los párpados. Con el
    mapa de la malla, ``calcular`` los multiplica por ``factor_parpado``."""
    ojo = pos[lado + "_ojo"]
    r = radio_parpado(pos, lado)
    if p[2] < ojo[2] - 0.2 * r:
        return 0.0, 0.0
    fr = suave(1.75 * r, 1.05 * r, _distancia(p, ojo))
    if fr <= 0.0:
        return 0.0, 0.0
    fh = suave(1.5 * r, 1.1 * r, abs(p[0] - ojo[0]))
    if arriba is None:
        corte = (pos[lado + "_parpado_sup"][1] + pos[lado + "_parpado_inf"][1]) / 2.0
        arriba = suave(corte - 0.2 * r, corte + 0.2 * r, p[1])
    return fr * fh * arriba, fr * fh * (1.0 - arriba) * 0.85


def _angulo_ojo(p, ojo):
    """Ángulo del punto alrededor del centro del ojo, visto de lado (0 delante, positivo hacia arriba)."""
    return math.degrees(math.atan2(p[1] - ojo[1], p[2] - ojo[2]))


def interpolar(us, fs, u):
    """Interpolación lineal de la tabla ``(us, fs)`` (``us`` ordenadas) en ``u``, recortada a sus extremos."""
    if u <= us[0]:
        return fs[0]
    if u >= us[-1]:
        return fs[-1]
    k = bisect.bisect_right(us, u)
    u0, u1 = us[k - 1], us[k]
    t = (u - u0) / (u1 - u0) if u1 > u0 else 1.0
    return fs[k - 1] + t * (fs[k] - fs[k - 1])


def perfil_lagrimal(puntos, mapa, lado, ojo):
    """``(x_dentro, x_fuera, us, fs)``: cuánto puede girar el párpado (0 a 1) a lo largo del ojo, o None
    sin el borde de ese ojo en ``mapa`` (un ``zonas.Mapa``).

    El rig cierra el ojo girando los párpados alrededor del centro del ojo lo que hace falta en el medio.
    Junto al lagrimal los bordes se abren mucho menos: con el mismo giro el de arriba se pasaría del de
    abajo y la piel se daría la vuelta. Para cada vértice del borde de arriba se mide el ángulo (visto de
    lado) hasta el vértice del borde de abajo a la misma x y se divide por el del tramo del medio; desde el
    tramo que más se abre hacia la esquina de dentro nunca sube, y hacia fuera se queda en 1 (``de_mas``
    se aplica después, en ``factor_lagrimal``). ``us``: 0 en la esquina de dentro (la más cerca del medio de
    la cara) y 1 en la de fuera."""
    if lado not in mapa.ojos:
        return None
    arriba, abajo, (e0, e1) = mapa.ojos[lado]
    xa, xb = puntos[e0][0], puntos[e1][0]
    x_dentro, x_fuera = (xa, xb) if abs(xa) < abs(xb) else (xb, xa)
    if abs(x_fuera - x_dentro) < 1e-9 or not arriba or not abajo:
        return None
    tabla = [(0.0, 0.0), (1.0, 0.0)]
    for v in arriba:
        x = puntos[v][0]
        w = min(abajo, key=lambda k: abs(puntos[k][0] - x))
        g = (_angulo_ojo(puntos[v], ojo) - _angulo_ojo(puntos[w], ojo) + 180.0) % 360.0 - 180.0
        tabla.append(((x - x_dentro) / (x_fuera - x_dentro), max(g, 0.0)))
    tabla.sort()
    us = [u for u, _ in tabla]
    gs = [g for _, g in tabla]
    medio = sorted(g for u, g in tabla if 0.3 < u < 0.7)
    n = len(medio)
    g_medio = (medio[(n - 1) // 2] + medio[n // 2]) / 2.0 if medio else max(gs)
    if g_medio <= 1e-6:
        return None
    fs = [min(g / g_medio, 1.0) for g in gs]
    k = fs.index(max(fs))
    for j in range(k - 1, -1, -1):
        fs[j] = min(fs[j], fs[j + 1])
    return x_dentro, x_fuera, us, fs[:k] + [1.0] * (len(fs) - k)


def factor_lagrimal(puntos, mapa, lado, ojo, de_mas=LAGRIMAL_DE_MAS):
    """Factor (0 a 1) de los pesos de los dos párpados de ese ojo en cada vértice de ``puntos``, o None sin
    borde (entonces no se toca nada). Cada vértice toma el de ``perfil_lagrimal`` a su x; del lagrimal
    hacia la nariz, 0 (esa piel no gira con los párpados)."""
    perfil = perfil_lagrimal(puntos, mapa, lado, ojo)
    if perfil is None:
        return None
    x_dentro, x_fuera, us, fs = perfil
    salida = []
    for p in puntos:
        u = (p[0] - x_dentro) / (x_fuera - x_dentro)
        salida.append(0.0 if u < 0.0 else min(de_mas * interpolar(us, fs, u), 1.0))
    return salida


def _alisar(valores, vecinos, libres, veces):
    """``valores`` alisados ``veces`` por las aristas (``vecinos``: ``{vértice: vecinos}``) en los vértices
    ``libres``: cada vez, cada uno va la mitad hacia la media de sus vecinos. Los demás no cambian."""
    salida = list(valores)
    libres = [i for i in libres if vecinos.get(i)]
    for _ in range(veces):
        nuevos = [0.5 * salida[i] + 0.5 * sum(salida[j] for j in vecinos[i]) / len(vecinos[i]) for i in libres]
        for i, v in zip(libres, nuevos):
            salida[i] = v
    return salida


def _anillos(semilla, vecinos, llenos, rampa):
    """``{vértice: peso}`` de los vértices a menos de ``llenos`` + ``rampa`` aristas (``vecinos``) de ``semilla``:
    1 hasta ``llenos`` aristas y de ahí baja en línea recta (sería 0 a ``llenos`` + ``rampa`` + 1)."""
    anillo = dict.fromkeys(semilla, 0)
    frente = set(semilla)
    for k in range(1, llenos + rampa + 1):
        frente = set(j for i in frente for j in vecinos.get(i, ()) if j not in anillo)
        for j in frente:
            anillo[j] = k
    return {v: 1.0 if k <= llenos else 1.0 - float(k - llenos) / (rampa + 1) for v, k in anillo.items()}


def factor_parpado(puntos, mapa, lado, ojo, r):
    """Factor (0 a 1) de los pesos de los dos párpados de ese ojo en cada vértice de ``puntos``, o None sin
    el borde de ese ojo en ``mapa`` (un ``zonas.Mapa``; entonces no se toca nada). ``r``: ``radio_parpado``.

    Es el del lagrimal (``factor_lagrimal``) por el del alcance por la piel (la piel deja de ir con el
    párpado de ``ALCANCE_PARPADO[0]`` a ``ALCANCE_PARPADO[1]`` r del borde, por la piel), los dos alisados
    por la malla cerca del ojo (``ALISAR_PARPADO``): un peso que cambia de golpe de un vértice a su vecino
    dobla o pellizca la piel entre ellos, y en una malla con caras largas (el forro del párpado de alguna
    cabeza realista va en abanico del lagrimal al medio del párpado) una cara con un vértice que gira entero
    y otro que no gira se da la vuelta. Alisados solo bajan: si subieran, junto al lagrimal los párpados se
    volverían a cruzar y la piel lejana iría otra vez con ellos. Solo sube el lagrimal donde salta más de
    ``SALTO_LAGRIMAL`` dentro de una cara, que es donde la malla no tiene vértices para repartir el salto:
    entero hasta ``ANILLOS_SALTO`` vecinos más allá y cada vez menos en ``RAMPA_SALTO`` vecinos más (si se
    cortara de golpe, el salto pasaría al borde de lo que sube). El borde del ojo guarda el suyo: los bordes
    se siguen juntando donde deben."""
    if lado not in mapa.ojos:
        return None
    n = len(puntos)
    lagrimal = factor_lagrimal(puntos, mapa, lado, ojo) or [1.0] * n
    cerca, lejos = ALCANCE_PARPADO[0] * r, ALCANCE_PARPADO[1] * r
    alcance = []
    for i in range(n):
        d = mapa.borde_ojo(lado, i)
        alcance.append(1.0 if d is None or d == zonas.INF else 1.0 - suave(cerca, lejos, d))
    arriba, abajo, esquinas = mapa.ojos[lado]
    fijos = set(arriba) | set(abajo) | set(esquinas)
    zona = set(i for i, p in enumerate(puntos) if _distancia(p, ojo) < 2.0 * r)
    caras = [c for c in mapa.caras_piel if any(v in zona for v in c)]
    vecinos = {}
    salto = set()
    for c in caras:
        for k in range(len(c)):
            a, b = c[k], c[(k + 1) % len(c)]
            vecinos.setdefault(a, set()).add(b)
            vecinos.setdefault(b, set()).add(a)
        valores = [lagrimal[v] for v in c]
        if max(valores) - min(valores) > SALTO_LAGRIMAL:
            salto.update(c)
    sube = _anillos(salto, vecinos, ANILLOS_SALTO, RAMPA_SALTO)
    libres = sorted(zona - fijos)
    vecinos = {i: sorted(vs) for i, vs in vecinos.items()}
    lagrimal_liso = _alisar(lagrimal, vecinos, libres, ALISAR_PARPADO)
    alcance_liso = _alisar(alcance, vecinos, libres, ALISAR_PARPADO)
    salida = []
    for i in range(n):
        bajo = min(lagrimal_liso[i], lagrimal[i])
        lg = bajo + sube.get(i, 0.0) * (lagrimal_liso[i] - bajo)
        salida.append(lg * min(alcance_liso[i], alcance[i]))
    return salida


# tamaño del ojo (cartoon): la piel de alrededor deja de crecer con el ojo entre estas distancias a su
# centro (en r)
TAMANO_OJO_ALCANCE = (2.0, 3.0)


def peso_tamano_ojo(p, pos, lado):
    """Cuánto crece con el ojo (alrededor de su centro) la piel en ``p`` cuando el ojo cambia de tamaño: 1
    dentro de r (la distancia de las guías de los párpados al centro) y r²/d² más lejos (d: distancia al
    centro), apagándose en ``TAMANO_OJO_ALCANCE``. Con el desplazamiento (s - 1) · peso · (p - centro) la
    piel no se dobla mientras el ojo no pase del doble (s < 2): de dentro afuera, nada adelanta a nada."""
    ojo = pos[lado + "_ojo"]
    r = radio_parpado(pos, lado)
    d = _distancia(p, ojo)
    if d <= r:
        return 1.0
    return (r / d) ** 2 * (1.0 - suave(TAMANO_OJO_ALCANCE[0] * r, TAMANO_OJO_ALCANCE[1] * r, d))


def tamano_ojo(puntos, pos, lado):
    """``(indices, deltas)`` de la piel con el ojo de ese lado al doble de tamaño (alrededor de su centro).
    El rig la pone con peso ``tamano_ojo`` - 1 (negativo si el ojo encoge)."""
    ojo = pos[lado + "_ojo"]
    indices, deltas = [], []
    for i, p in enumerate(puntos):
        w = peso_tamano_ojo(p, pos, lado)
        if w > 1e-6:
            indices.append(i)
            deltas.append(tuple(w * (p[k] - ojo[k]) for k in range(3)))
    return indices, deltas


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


def pesos_retoque(p, pos, med, retoque, abajo=None):
    """``{joint: peso}`` de la capa de retoque en un punto (suma ≤ 1). ``abajo``: cuánto es del labio de
    abajo (sin él, por la altura de la boca)."""
    D = med["D"]
    y_boca = med["y_boca"]
    if abajo is None:
        abajo = 1.0 - suave(y_boca - 0.02 * D, y_boca + 0.02 * D, p[1])
    salida = {}
    for lado, sitio, c, _, _ in retoque:
        r = controles.RADIO_RETOQUE[sitio] * D
        d = _distancia(p, c)
        if d >= r:
            continue
        w = (1.0 - (d / r) ** 2) ** 2
        if sitio == "labio_sup":
            w *= 1.0 - abajo
        elif sitio == "labio_inf":
            w *= abajo
        if w > 0.0:
            salida[controles.joint_retoque(lado, sitio)] = w
    total = sum(salida.values())
    if total > 1.0:
        salida = {k: v / total for k, v in salida.items()}
    return salida


def calcular(puntos, pos, con_parpados=True, con_mandibula=True, con_orejas=False, retoque=(), lados=None):
    """Pesos de la cabeza: ``{influencia: [peso por vértice]}``, normalizados a 1 por vértice.

    ``lados``: un ``zonas.Lados`` de esa malla (con su ``zonas.Mapa``, si se tiene la malla entera); sin él
    se usa la línea curva de la boca sacada de las guías."""
    med = plantillas.medidas(pos)
    D = med["D"]
    if lados is None:
        lados = zonas.Lados(puntos, pos, med)
    radios = {lado: radio_parpado(pos, lado) for lado in ("L", "R")} if con_parpados else {}
    factores = {}
    if con_parpados and lados.mapa is not None:
        factores = {lado: factor_parpado(puntos, lados.mapa, lado, pos[lado + "_ojo"], radios[lado])
                    for lado in ("L", "R")}
    lista = influencias(con_parpados, con_mandibula, con_orejas, retoque)
    salida = {n: [0.0] * len(puntos) for n in lista}
    for i, p in enumerate(puntos):
        valores = {}
        if con_mandibula:
            fy = lados.abajo(i, banda_mandibula(p[0], D, lados.cx))
            valores[MANDIBULA] = peso_mandibula(p, pos, med, fy)
        if con_parpados:
            for lado in ("L", "R"):
                arriba = lados.arriba_ojo(lado, i, 0.2 * radios[lado])
                s, f = pesos_parpado(p, pos, med, lado, arriba)
                k = factores[lado][i] if factores.get(lado) else 1.0
                valores[parpado(lado, "sup")] = s * k
                valores[parpado(lado, "inf")] = f * k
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
            extra = pesos_retoque(p, pos, med, retoque, lados.abajo(i, 0.02 * D, arriba=1.0))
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
