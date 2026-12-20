"""Pesos iniciales del skin por regiones. No depende de Maya.

La cara se reparte entre cuatro tipos de influencia:

* ``C_cabeza_jnt``: todo lo que no se mueve con nada más (frente, nariz, labio superior, cuello).
* ``C_mandibula_jnt``: por debajo de la línea de la boca y por encima de la línea mandíbula-mentón,
  delante del pivote. Junto a los labios el corte es seco (el labio de abajo va con la mandíbula,
  el de arriba no); hacia las mejillas la transición se abre. La línea acaba en el fondo de la barbilla
  aunque la guía del mentón quede en la punta (barbillas cartoon altas), y con la piel entera el peso se
  suaviza por ella (sin saltos de un vértice a otro junto a las comisuras), salvo en el corte de los labios
  (el labio de arriba y el borde del de abajo lejos de las comisuras).
* ``L/R_parpadoSup_jnt`` y ``L/R_parpadoInf_jnt``: el anillo de piel alrededor del hueco de cada ojo,
  partido en mitad de arriba y mitad de abajo.
* ``L/R_oreja01_jnt`` y ``L/R_oreja02_jnt`` (si hay orejas): lo que sobresale de la cabeza alrededor de
  la línea raíz-punta de la oreja, repartido entre la base y la mitad de arriba; con la piel entera, también
  una falda de la piel de alrededor que va con la oreja cada vez menos (al girarla, la unión no se dobla).
* Capa de retoque (si la hay): un joint por punto, que se queda con la piel de su alrededor quitándosela
  solo a la influencia con la que viaja (el labio de arriba y las cejas a la cabeza, el de abajo a la
  mandíbula, la comisura a las dos a medias), así que con sus controles quietos la cara se mueve igual que
  sin ella. No quita peso a los párpados (salvo a los de un ojo sin borde, que llegan a toda la ceja): si
  la guía de una ceja cae dentro del párpado, su peso se estira hasta la piel de al lado que ya no es suya.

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


def fondo_menton(puntos, pos, D, valido=None):
    """Altura (y) del fondo de la barbilla: la piel más baja de la franja del centro (|x| < 0,06 D) entre 0,1 y
    0,6 D por detrás de la guía del mentón, y de 1 D por debajo a 0,1 D por encima de ella. Se toma la más baja
    de cada una de 5 franjas de z y la mediana, para que no mande un vértice suelto (ni el cuello, que empieza
    detrás). ``valido(i)``: solo esos vértices (la piel, sin lo de dentro). None si ahí no hay piel o si no hay
    fondo: la piel sigue bajando hacia el cuello sin barbilla (las franjas del medio a más de
    ``FONDO_PLANO`` D de alto unas de otras)."""
    m = pos["C_menton"]
    z0, z1 = m[2] - 0.6 * D, m[2] - 0.1 * D
    y0, y1 = m[1] - D, m[1] + 0.1 * D
    franjas = [None] * 5
    for i, p in enumerate(puntos):
        if abs(p[0]) >= 0.06 * D or not z0 < p[2] < z1 or not y0 < p[1] < y1:
            continue
        if valido is not None and not valido(i):
            continue
        k = min(int((p[2] - z0) / (z1 - z0) * 5.0), 4)
        if franjas[k] is None or p[1] < franjas[k]:
            franjas[k] = p[1]
    ys = sorted(y for y in franjas if y is not None)
    if not ys:
        return None
    n = len(ys)
    if ys[(3 * n) // 4] - ys[n // 4] > FONDO_PLANO * D:
        return None
    return ys[n // 2] if n % 2 else (ys[n // 2 - 1] + ys[n // 2]) / 2.0


# el fondo de la barbilla manda (y no la guía) si queda más de esto por debajo de la guía del mentón (en D)
FONDO_MENTON = 0.15
# lo más que puede subir y bajar el fondo de la barbilla de una franja a otra (las del medio), en D
FONDO_PLANO = 0.15


def peso_mandibula(p, pos, med, fy=None):
    """Peso de la mandíbula en un punto. ``fy``: cuánto va del lado del labio de abajo (de
    ``zonas.Lados.abajo``); sin él, se corta por la altura de la boca. Con ``med["y_fondo_menton"]`` (de
    ``fondo_menton``), la línea mandíbula-mentón acaba en el fondo de la barbilla si queda más abajo que la
    guía."""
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
    y_fondo = med.get("y_fondo_menton")
    if y_fondo is not None and pos["C_menton"][1] - y_fondo > FONDO_MENTON * D:
        ym = min(ym, y_fondo)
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


# suavizado del peso de la mandíbula por la piel: vueltas del laplaciano y cuánto se acerca cada una a la media
VUELTAS_SUAVE, PASO_SUAVE = 6, 0.5


def suavizar(valores, grafo, fijos=(), vueltas=VUELTAS_SUAVE, paso=PASO_SUAVE):
    """Laplaciano uniforme por las aristas de ``grafo`` (``{v: [(vecino, largo), ...]}``, la piel): en cada
    vuelta, cada vértice que no esté en ``fijos`` se acerca ``paso`` a la media de sus vecinos. Quita los saltos
    de un vértice a otro y deja las transiciones anchas casi como estaban. ``fijos`` puede ser también
    ``{vértice: firmeza}``: con firmeza 1 no cambia; con menos, se acerca esa parte menos (0: como los demás).
    Devuelve una lista nueva."""
    w = list(valores)
    firmeza = fijos if isinstance(fijos, dict) else dict.fromkeys(fijos, 1.0)
    libres = []
    for v, vecinos in grafo.items():
        f = min(max(firmeza.get(v, 0.0), 0.0), 1.0)
        if f < 1.0 and vecinos:
            libres.append((v, [u for u, _ in vecinos], paso * (1.0 - f)))
    for _ in range(vueltas):
        nuevos = [(v, (1.0 - p) * w[v] + p * sum(w[u] for u in vec) / len(vec)) for v, vec, p in libres]
        for v, x in nuevos:
            w[v] = x
    return w


# junto a la boca (hasta TAPADO_X medias bocas de ancho y TAPADO_Y D por encima y por debajo de los labios), lo que
# tiene piel delante a más de TAPADO_MARGEN D no se suaviza (None: se suaviza todo). Solo lo hondo: lo que está
# justo detrás de los labios sí se suaviza (en algunas cabezas el peso de ahí sale a saltos)
TAPADO_X, TAPADO_Y, TAPADO_MARGEN = 1.2, 0.2, 0.2


# el borde del labio de abajo se suaviza poco a poco desde la primera hasta la segunda medida (en medias bocas)
SUELTA_ABAJO = (0.6, 0.9)


def fijos_mandibula(lados, D, hasta=0.9, alcance=0.2, suelta_abajo=SUELTA_ABAJO):
    """Vértices en los que no se suaviza (o se suaviza menos) el peso de la mandíbula, como ``{vértice: firmeza}``
    para ``suavizar``, para que el corte entre los labios siga seco: el borde del labio de arriba y su piel a menos
    de ``alcance`` D del borde (por la piel), salvo junto a las comisuras (más allá de ``hasta`` · media boca), y
    el borde del de abajo, del todo hasta ``suelta_abajo[0]`` medias bocas y cada vez menos hasta
    ``suelta_abajo[1]``. Hacia la comisura el borde de abajo se suaviza con la piel de debajo: allí la altura
    empieza a pesar en ``zonas.Lados.abajo`` y, en bocas pequeñas o con pocos vértices, un vértice del borde se
    quedaba con mucho menos peso que sus vecinos (y la piel se daba la vuelta al mover la mandíbula de lado); poco
    a poco, para que entre lo fijo y lo suavizado no quede un escalón.

    Con los labios unidos (la malla sin el borde de la boca) el corte es la línea de la boca
    (``zonas.Lados.linea``): se queda la piel a menos de ``alcance`` D de ella, por encima como la del labio de
    arriba y por debajo como el borde del de abajo. Si no, el suavizado se llevaría el corte de un labio al otro
    (el de arriba bajaría con la mandíbula y el de abajo se quedaría atrás).

    Tampoco se suaviza lo que queda muy por detrás de la piel junto a la boca (``zonas.Mapa.tapados``): si el saco
    de la boca es de la propia malla, su corte entre lo de arriba y lo de abajo se queda como está (suavizado, el
    paladar bajaría con la mandíbula y lo atravesarían los dientes)."""
    mapa = lados.mapa
    if mapa is None:
        return {}
    if not mapa.boca:
        return _fijos_labios_unidos(lados, D, hasta, alcance, suelta_abajo)
    cx = mapa.media_boca() or lados.cx
    arriba, abajo, _ = mapa.boca
    fijos = dict.fromkeys((v for v in arriba if abs(mapa.puntos[v][0]) < hasta * cx), 1.0)
    for v in abajo:
        f = 1.0 - suave(suelta_abajo[0] * cx, suelta_abajo[1] * cx, abs(mapa.puntos[v][0]))
        if f > 0.0:
            fijos[v] = f
    fijos.update(dict.fromkeys(_hondos(mapa, cx, [mapa.puntos[v][1] for v in list(arriba) + list(abajo)], D), 1.0))
    for i in mapa.piel:
        if abs(mapa.puntos[i][0]) >= hasta * cx:
            continue
        s, d = mapa.lado_boca(i), mapa.borde_boca(i)
        if s is not None and s < 0.0 and d is not None and d < alcance * D:
            fijos[i] = 1.0
    return fijos


def _fijos_labios_unidos(lados, D, hasta, alcance, suelta_abajo):
    """``fijos_mandibula`` sin el borde de la boca: la piel a menos de ``alcance`` D de la línea de la boca."""
    mapa, cx = lados.mapa, lados.cx
    fijos = {}
    for i in mapa.piel:
        x, y = mapa.puntos[i][0], mapa.puntos[i][1]
        dy = y - lados.linea(x)
        if abs(x) >= hasta * cx or abs(dy) >= alcance * D:
            continue
        f = 1.0 if dy >= 0.0 else 1.0 - suave(suelta_abajo[0] * cx, suelta_abajo[1] * cx, abs(x))
        if f > 0.0:
            fijos[i] = f
    fijos.update(dict.fromkeys(_hondos(mapa, cx, [lados.linea(x) for x in (-cx, 0.0, cx)], D), 1.0))
    return fijos


def _hondos(mapa, cx, ys, D):
    """Lo que queda muy por detrás de la piel junto a la boca (``zonas.Mapa.tapados``; ``ys``: alturas de los
    labios)."""
    if TAPADO_MARGEN is None or not hasattr(mapa, "tapados"):
        return set()
    caja = (-TAPADO_X * cx, TAPADO_X * cx, min(ys) - TAPADO_Y * D, max(ys) + TAPADO_Y * D)
    return mapa.tapados(caja, TAPADO_MARGEN * D)


# lo de dentro de la boca (el saco, que no se suaviza con la piel) sigue al borde de su labio hasta esta distancia
# de él por dentro (en D) y de ahí hacia el fondo va con su propio peso (con 0,1 D, en la cabeza de tripo se seguían
# dando la vuelta con la boca abierta del todo la mitad de esas caras)
RAMPA_DENTRO = 0.2


def dentro_sigue_al_borde(w, mapa, D, rampa=RAMPA_DENTRO):
    """Lo de dentro de la boca (``mapa.dentro``, que no se suaviza con la piel) a menos de ``rampa`` D del borde de
    los labios (por dentro, ``mapa.borde_boca``) va como el vértice más cercano del borde de su labio (su arco y las
    comisuras) y, cuanto más hondo, más con su propio peso. Junto a las comisuras el borde se suaviza con la mejilla
    y baja poco con la mandíbula, mientras que el forro del labio de abajo bajaba entero: entre los dos quedaba un
    corte seco a una arista del borde, y esas caras se daban la vuelta al abrir la boca o al mover la mandíbula de
    lado. Lo hondo (el paladar, el fondo del saco) no cambia. Devuelve una lista nueva."""
    salida = list(w)
    if not mapa.boca or not rampa:
        return salida
    arriba, abajo, esquinas = mapa.boca
    borde = {False: list(arriba) + list(esquinas), True: list(abajo) + list(esquinas)}
    P = mapa.puntos
    hasta = rampa * D
    for i in range(len(w)):
        if not mapa.dentro(i):
            continue
        d, s = mapa.borde_boca(i), mapa.lado_boca(i)
        if d is None or s is None or d >= hasta:
            continue
        p = P[i]
        b = min(borde[s > 0.0], key=lambda v: (P[v][0] - p[0]) ** 2 + (P[v][1] - p[1]) ** 2 + (P[v][2] - p[2]) ** 2)
        salida[i] = w[b] + (w[i] - w[b]) * suave(0.0, hasta, d)
    return salida


def pesos_mandibula(puntos, pos, med, lados):
    """Peso de la mandíbula en cada vértice (``peso_mandibula`` con el lado de la boca de ``lados``). Si se tiene
    la piel (``lados.mapa``), la línea mandíbula-mentón acaba en el fondo de la barbilla cuando la guía del mentón
    se queda en la punta, el peso se suaviza por la piel (``suavizar``, sin tocar el corte de los labios) y lo de
    dentro de la boca junto a los labios sigue a su borde (``dentro_sigue_al_borde``)."""
    D = med["D"]
    mapa = lados.mapa
    med = dict(med)
    if mapa is not None:
        med["y_fondo_menton"] = fondo_menton(puntos, pos, D, lambda i: i in mapa.piel and not mapa.dentro(i))
    w = [peso_mandibula(p, pos, med, lados.abajo(i, banda_mandibula(p[0], D, lados.cx))) for i, p in enumerate(puntos)]
    if mapa is not None:
        w = suavizar(w, mapa.piel, fijos_mandibula(lados, D))
        w = dentro_sigue_al_borde(w, mapa, D, RAMPA_DENTRO)
    return w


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


# Por detrás del centro del ojo (en r) los párpados dejan de mover la piel: entera hasta ATRAS_PARPADO[0] y nada
# desde ATRAS_PARPADO[1]. Cortado de golpe (a 0,2), en la esquina de fuera, donde la piel se va hacia atrás, un
# vértice iba a medias con el párpado y el de al lado nada (en O2, la arista más «caliente» de la cabeza): al
# cerrar el ojo con el de abajo la piel se estiraba y hacía un pico (O4: de 5,23 a 4,28 de nota; N1, de 2,32 a 2,02)
ATRAS_PARPADO = (0.2, 0.6)


def pesos_parpado(p, pos, med, lado, arriba=None):
    """(peso del párpado de arriba, del de abajo). ``arriba``: cuánto va con el de arriba (de
    ``zonas.Lados.arriba_ojo``); sin él, se corta a media altura entre las guías de los párpados. Con el
    mapa de la malla, ``calcular`` los multiplica por ``factor_parpado``."""
    ojo = pos[lado + "_ojo"]
    r = radio_parpado(pos, lado)
    fz = suave(ojo[2] - ATRAS_PARPADO[1] * r, ojo[2] - ATRAS_PARPADO[0] * r, p[2])
    if fz <= 0.0:
        return 0.0, 0.0
    fr = suave(1.75 * r, 1.05 * r, _distancia(p, ojo))
    if fr <= 0.0:
        return 0.0, 0.0
    fh = suave(1.5 * r, 1.1 * r, abs(p[0] - ojo[0]))
    if arriba is None:
        corte = (pos[lado + "_parpado_sup"][1] + pos[lado + "_parpado_inf"][1]) / 2.0
        arriba = suave(corte - 0.2 * r, corte + 0.2 * r, p[1])
    f = fr * fh * fz
    return f * arriba, f * (1.0 - arriba) * 0.85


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


# Párpados con grosor: el borde del hueco del ojo puede ser el canto de dentro del párpado de arriba, más alto que
# el filo de delante, que es el que se ve (N1: el ojo R; la malla del L no tiene ese grosor). Alisado, por las caras
# del forro que van en abanico del lagrimal al medio del párpado, el factor de ese filo bajaba hasta un 22 % hacia el
# lagrimal, el canto de dentro giraba más que el de fuera y el ojo cerrado se quedaba abierto, con el forro a la
# vista. La piel del párpado de arriba que queda más baja que el borde a su x, vista de frente (con MARGEN_GROSOR r de
# margen: lo que está a la altura del borde no cuenta), a menos de GROSOR_PARPADO r del borde por la piel, guarda su
# factor como el borde; solo si el párpado tiene grosor de verdad (algún vértice GROSOR_MINIMO r más bajo que el
# borde) y lejos de las esquinas (TRAMO_GROSOR, en fracción del ancho del ojo). Un filo apenas más bajo que el borde
# (O4: 0,06 r en todo el párpado) se alisa como siempre: guardando su factor, O4 cruzaba los párpados 1,7° en el medio
# con el parpadeo (antes 0,9°) y 5,7° en la rabia (antes 2,4°). En las esquinas (el párpado de abajo de O4 y O2 junto
# a la de fuera, el de arriba de N1 R junto al lagrimal) la piel más cerca de la abertura que el borde es la de la
# esquina, no un grosor del párpado: guardando su factor, en N1 R se daba la vuelta una cara más junto al lagrimal.
GROSOR_PARPADO = 0.4
MARGEN_GROSOR = 0.02
GROSOR_MINIMO = 0.1
TRAMO_GROSOR = (0.1, 0.9)


def _por_delante_del_borde(puntos, mapa, lado, ojo, r):
    """Vértices del párpado de arriba de ese ojo más bajos que el borde, vistos de frente, cuando el párpado tiene
    grosor (ver ``GROSOR_PARPADO``). Con un mapa que no sabe de qué párpado es cada vértice, ninguno."""
    if not hasattr(mapa, "lado_ojo"):
        return set()
    arriba, _abajo, (e0, e1) = mapa.ojos[lado]
    x0, x1 = sorted((puntos[e0][0], puntos[e1][0]))
    a, b = (x0 + t * (x1 - x0) for t in TRAMO_GROSOR)
    pares = sorted((puntos[v][0], puntos[v][1]) for v in list(arriba) + [e0, e1])
    xs, ys = [x for x, _ in pares], [y for _, y in pares]
    hondo = {}
    for i, p in enumerate(puntos):
        if not a < p[0] < b or p[2] <= ojo[2] or mapa.dentro(i):
            continue
        d = mapa.borde_ojo(lado, i)
        if d is None or d <= 0.0 or d > GROSOR_PARPADO * r or (mapa.lado_ojo(lado, i) or 0) <= 0:
            continue
        h = interpolar(xs, ys, p[0]) - p[1]
        if h > MARGEN_GROSOR * r:
            hondo[i] = h
    if not hondo or max(hondo.values()) < GROSOR_MINIMO * r:
        return set()
    return set(hondo)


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
    fijos = set(arriba) | set(abajo) | set(esquinas) | _por_delante_del_borde(puntos, mapa, lado, ojo, r)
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


# Caras finas (casi sin área: las mallas hechas por IA tienen muchas, también en los párpados). Un vértice que casi
# toca un lado de su cara que no es suyo (a menos de FINA veces el lado más largo de la cara) va hacia lo que vale
# ese lado en ese punto (en línea recta entre sus dos vértices): si no, con el párpado girando un poco distinto en
# un vértice que en el de al lado, la cara se da la vuelta. En cada vuelta va a medio camino de (lo que vale +
# fuerza x lo del lado) / (1 + fuerza), con fuerza 0 a FINA, 3 a la mitad y 99 a la décima parte (con varios lados
# cerca, se reparten por esa fuerza); se repite VUELTAS_FINAS veces, porque los vértices de esos lados también se
# mueven, y así acaba con lo que vale el lado salvo muy cerca de FINA (con fuerza 0,5, a 0,8 de FINA, el 97 %; con
# 0,1, el 61 %): la fuerza dice lo deprisa que llega. Ni en línea recta sigue del todo al lado si las dos puntas
# pesan muy distinto: en la esquina de fuera de O4, donde se tocan dos capas de la malla con pesos de arriba y de
# abajo muy distintos, una cara así (a 0,011 del lado) se da la vuelta igual (sin esto, no; pero O2 da 60 más).
# Solo las caras casi planas de verdad (las de O2 que se daban la vuelta, a 0,016-0,018 del lado): las alargadas de
# las cabezas realistas (el forro del párpado de N1, a 0,1-0,2) no se tocan, porque ahí el peso baja a propósito
# hacia el lagrimal (``factor_parpado``) y en línea recta los párpados se volvían a cruzar.
FINA = 0.06
VUELTAS_FINAS = 20


def _a_segmento(p, a, b):
    """``(distancia, t)`` de ``p`` al segmento ``a``-``b`` (``t`` de 0 en ``a`` a 1 en ``b``)."""
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    l2 = ab[0] * ab[0] + ab[1] * ab[1] + ab[2] * ab[2]
    t = 0.0 if l2 <= 1e-24 else ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1] + (p[2] - a[2]) * ab[2]) / l2
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    q = (a[0] + t * ab[0], a[1] + t * ab[1], a[2] + t * ab[2])
    return _distancia(p, q), t


def caras_finas(puntos, caras, fina=FINA):
    """``[(vértice, a, b, t, fuerza)]``: cada vértice de una cara fina de ``caras`` y el punto del lado ``a``-``b``
    de esa cara (no suyo) que casi toca, a ``t`` de ``a`` hacia ``b``, con la fuerza con que va hacia él (ver
    ``FINA``)."""
    salida = []
    for c in caras:
        n = len(c)
        if n < 3:
            continue
        largo = max(_distancia(puntos[c[k]], puntos[c[(k + 1) % n]]) for k in range(n))
        if largo <= 1e-12:
            continue
        for k in range(n):
            v = c[k]
            mejor = None
            for j in range(n):
                a, b = c[j], c[(j + 1) % n]
                if v == a or v == b:
                    continue
                d, t = _a_segmento(puntos[v], puntos[a], puntos[b])
                if mejor is None or d < mejor[0]:
                    mejor = (d, a, b, t)
            if mejor is not None and mejor[0] < fina * largo:
                fuerza = min((fina * largo / max(mejor[0], 1e-3 * fina * largo)) ** 2, 1e6) - 1.0
                salida.append((v, mejor[1], mejor[2], mejor[3], fuerza))
    return salida


def lineal_en_caras_finas(valores, finas, vueltas=VUELTAS_FINAS):
    """``valores`` (por vértice) con los vértices de las caras finas (``caras_finas``) hacia lo que vale el lado
    que casi tocan. Devuelve una lista nueva; los demás vértices no cambian."""
    salida = list(valores)
    if not finas:
        return salida
    for _ in range(vueltas):
        suma, fuerza = {}, {}
        for v, a, b, t, f in finas:
            suma[v] = suma.get(v, 0.0) + f * ((1.0 - t) * salida[a] + t * salida[b])
            fuerza[v] = fuerza.get(v, 0.0) + f
        for v, s in suma.items():  # a medio camino: dos vértices que casi se tocan no se cambian el uno por el otro
            salida[v] = 0.5 * salida[v] + 0.5 * (salida[v] + s) / (1.0 + fuerza[v])
    return salida


def mezcla_parpados(tabla, lado):
    """``blendWeights`` del skin para los párpados de ese lado (``rig_maya._parpados_en_arco``): 1 donde pesa
    alguno de sus dos joints (``tabla``: ``{influencia: [peso por vértice]}``) y 0 en el resto; [] sin ellos. En
    toda la piel que mueven, no solo junto al ojo: con el arco solo hasta 1,1-1,6 r del centro, la mezcla a medias
    de los dos skins doblaba más (N3 con el párpado de abajo cerrando el ojo: +0,68 de nota)."""
    columnas = [tabla[j] for j in (parpado(lado, "sup"), parpado(lado, "inf")) if j in tabla]
    if not columnas:
        return []
    return [1.0 if any(c[i] > 0.0 for c in columnas) else 0.0 for i in range(len(columnas[0]))]


def mezcla_ojos(tabla):
    """``mezcla_parpados`` de los dos ojos a la vez, en todos los vértices: 1 donde pesa algún párpado y 0 en el
    resto (también donde ya no pesa ninguno: vuelve a lineal); [] sin párpados. Para volver a ponerla cuando cambian
    los pesos (``rig_maya.arco_con_los_pesos``) y en los accesorios que siguen a los párpados."""
    salida = []
    for lado in ("L", "R"):
        mezcla = mezcla_parpados(tabla, lado)
        if mezcla:  # un ojo sin párpados no quita los del otro
            salida = [max(a, b) for a, b in zip(salida, mezcla)] if salida else mezcla
    return salida


def parpados_de_antes(previo, n):
    """¿Trae ``previo`` (``{influencia: [peso por vértice]}``: los pesos de un rig de antes) pesos de los párpados
    de alguno de los dos ojos para una malla de ``n`` vértices? Para los dos lados a la vez
    (``rig_maya._parpados_en_arco``): si se mirara cada lado por su cuenta, el primero que se conecta escribe el
    atributo del nodo de datos y decide por el otro, que podía quedarse en arco con los pesos pintados de antes."""
    for lado in ("L", "R"):
        for cual in ("sup", "inf"):
            valores = previo.get(parpado(lado, cual)) or []
            if len(valores) == n and any(v > 0.0 for v in valores):
                return True
    return False


# tamaño del ojo (cartoon): la piel de alrededor deja de crecer con el ojo entre estas distancias a su
# centro (en r): hasta la primera crece entera con él y en la segunda ya no se mueve. Entre las dos se aparta
# lo mismo por cada paso hacia fuera (el apartamiento baja en línea recta), así la piel se encoge igual en toda
# la franja: con el ojo a 1,8 a un 60 % de su ancho. Antes bajaba como r/d (peso r²/d²) y se apretaba toda
# junto al borde del ojo (a un 20 % con 1,8): la piel de alrededor se arrugaba (aristas dobladas con el ojo a
# 1,8: O4 42 → 13, N3 23 → 16) y con el parpadeo se daban la vuelta caras del pliegue y del lagrimal (O4 con
# 1,8 y el ojo cerrado: 3 → 1, la que ya da el parpadeo solo). Más lejos se aparta casi lo mismo que antes
TAMANO_OJO_ALCANCE = (1.0, 3.0)


def peso_tamano_ojo(p, pos, lado):
    """Cuánto crece con el ojo (alrededor de su centro) la piel en ``p`` cuando el ojo cambia de tamaño: 1
    hasta ``TAMANO_OJO_ALCANCE[0]`` · r (r: la distancia de las guías de los párpados al centro) y 0 desde
    ``TAMANO_OJO_ALCANCE[1]`` · r; entre las dos, lo justo para que el desplazamiento (s - 1) · peso · (p -
    centro) baje en línea recta con la distancia al centro. Así la piel no se dobla mientras el ojo no pase de
    1 + (A1 - A0) / A0 veces su tamaño (el triple): de dentro afuera, nada adelanta a nada."""
    ojo = pos[lado + "_ojo"]
    dentro, fuera = (k * radio_parpado(pos, lado) for k in TAMANO_OJO_ALCANCE)
    d = _distancia(p, ojo)
    if d <= dentro:
        return 1.0
    if d >= fuera:
        return 0.0
    return dentro / d * (fuera - d) / (fuera - dentro)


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


# falda de piel alrededor de cada oreja: hasta dónde llega por la piel (en largos de oreja, de la raíz a la punta)
# y desde qué peso de oreja se cuenta como oreja (en fracción del más alto)
FALDA_OREJA, NUCLEO_OREJA = 0.8, 0.95


def falda_oreja(tabla, puntos, pos, lado, grafo, alcance=FALDA_OREJA):
    """Alrededor de la oreja, la piel de la cabeza va algo con ella, cada vez menos según se aleja por la piel
    (``grafo``) hasta ``alcance`` largos de oreja: al girarla se estira toda esa piel en lugar de doblarse en la
    unión. Solo quita peso a la cabeza, así que con la oreja quieta todo se mueve igual (sus joints cuelgan de la
    cabeza); la mitad de arriba (por la altura en la oreja) va con el joint de la punta. Cambia ``tabla``."""
    j1, j2 = oreja(lado, 1), oreja(lado, 2)
    if j1 not in tabla or j2 not in tabla or CABEZA not in tabla:
        return
    w1, w2, wc = tabla[j1], tabla[j2], tabla[CABEZA]
    wo = [a + b for a, b in zip(w1, w2)]
    tope = max(wo) if wo else 0.0
    raiz, punta = pos[lado + "_oreja"], pos[lado + "_oreja_punta"]
    eje = [punta[k] - raiz[k] for k in range(3)]
    largo2 = sum(c * c for c in eje)
    if tope < 1e-3 or largo2 < 1e-12:
        return
    largo = alcance * math.sqrt(largo2)
    nucleo = [i for i in grafo if wo[i] >= NUCLEO_OREJA * tope]
    for i, d in enumerate(zonas.distancias(grafo, nucleo, len(puntos), limite=largo)):
        if d >= largo:
            continue
        nuevo = min(max(wo[i], tope * (1.0 - suave(0.0, largo, d))), wo[i] + wc[i])
        if nuevo <= wo[i] + 1e-9:
            continue
        t = sum((puntos[i][k] - raiz[k]) * eje[k] for k in range(3)) / largo2
        arriba = suave(0.25, 0.75, t)
        wc[i] -= nuevo - wo[i]
        w1[i], w2[i] = nuevo * (1.0 - arriba), nuevo * arriba


# lo más que alcanza el retoque de un sitio de la boca, en medias bocas (sin pasar de RADIO_RETOQUE): en una
# boca pequeña 0,16 D es casi media boca; y el de una ceja, en distancias de su guía a la del párpado
RADIO_RETOQUE_BOCA, RADIO_RETOQUE_CEJA = 0.45, 0.8


def radio_retoque(sitio, lado, pos, D, cx):
    """Alcance del retoque de ese sitio: ``controles.RADIO_RETOQUE`` (en D), sin pasar de 0,45 medias bocas
    (``cx``) en la boca ni, en las cejas, de 0,8 veces la distancia de su guía a la del párpado de arriba (para
    que no llegue al borde del párpado)."""
    r = controles.RADIO_RETOQUE[sitio] * D
    if sitio in ("labio_sup", "labio_inf", "comisura"):
        return min(r, RADIO_RETOQUE_BOCA * cx)
    guia, parpado_ = pos.get(nombres.con_lado(lado, sitio)), pos.get(nombres.con_lado(lado, "parpado_sup"))
    if guia is not None and parpado_ is not None:
        r = min(r, RADIO_RETOQUE_CEJA * _distancia(guia, parpado_))
    return max(r, 1e-6)


def radios_retoque(retoque, pos, D, cx):
    """``{(lado, sitio): alcance}`` de los puntos de la capa de retoque (``radio_retoque``)."""
    return {(lado, sitio): radio_retoque(sitio, lado, pos, D, cx) for lado, sitio, _, _, _ in retoque}


# una ceja cuya guía cae dentro del párpado (el vértice de la piel más cercano va con los párpados de su lado más
# de PARPADO_TRAMO) estira su peso hasta la piel más cercana que ya no es del párpado, si la hay a menos de
# TRAMO_CEJA alcances de la guía
PARPADO_TRAMO, TRAMO_CEJA = 0.1, 0.8


def tramos_retoque(retoque, puntos, tabla, alcance, pos, D, cx, piel=None):
    """Tramos de las cejas: ``{(lado, sitio): (fin, alcance_fin)}``.

    El retoque no quita peso a los párpados (el ojo no se cerraría bien), así que una ceja cuya guía cae dentro
    del párpado apenas se movería con su control: si el vértice de ``piel`` (sin ella, de ``puntos``) más cercano
    a su guía va con los párpados de su lado (en ``tabla``, aún sin la capa de retoque) más de ``PARPADO_TRAMO``,
    su peso va por la distancia al tramo que une la guía con el vértice más cercano que ya no va con ellos
    (``fin``, a menos de ``TRAMO_CEJA`` alcances de la guía; si no hay ninguno, la ceja se queda como está), y el
    alcance crece por el tramo hasta el que tendría allí su guía (``alcance_fin``). La guía no pierde nada.
    ``alcance``: el de cada punto (``radios_retoque``)."""
    salida = {}
    candidatos = list(piel) if piel is not None else range(len(puntos))
    for lado, sitio, c, _, _ in retoque:
        sup, inf = tabla.get(parpado(lado, "sup")), tabla.get(parpado(lado, "inf"))
        if not sitio.startswith("ceja") or sup is None or inf is None:
            continue
        r = alcance[(lado, sitio)]
        cerca = []
        for v in candidatos:
            d = _distancia(puntos[v], c)
            if d <= TRAMO_CEJA * r:
                cerca.append((d, v))
        cerca.sort()
        if not cerca or sup[cerca[0][1]] + inf[cerca[0][1]] <= PARPADO_TRAMO:
            continue
        fuera = next((v for _, v in cerca if sup[v] + inf[v] <= PARPADO_TRAMO), None)
        if fuera is None:
            continue
        fin = tuple(puntos[fuera])
        otra = dict(pos)
        otra[nombres.con_lado(lado, sitio)] = fin
        salida[(lado, sitio)] = (fin, max(r, radio_retoque(sitio, lado, otra, D, cx)))
    return salida


def _a_tramo(p, a, b, ra, rb):
    """Distancia de ``p`` al tramo a-b y alcance en su punto más cercano (de ``ra`` en a a ``rb`` en b)."""
    ab = [y - x for x, y in zip(a, b)]
    largo2 = sum(v * v for v in ab)
    u = 0.0
    if largo2 > 0.0:
        u = min(max(sum((q - x) * v for q, x, v in zip(p, a, ab)) / largo2, 0.0), 1.0)
    return _distancia(p, [x + u * v for x, v in zip(a, ab)]), ra + u * (rb - ra)


def pesos_retoque(p, pos, med, retoque, abajo=None, radios=None, tramos=None):
    """``{joint: peso}`` de la capa de retoque en un punto, antes de repartirlo (``repartir_retoque``; suma ≤ 1).
    ``abajo``: cuánto es del labio de abajo (sin él, por la altura de la boca). ``radios``: el alcance de cada
    punto (``radios_retoque``; sin él, el de ``radio_retoque`` con la boca de las guías). ``tramos``: los de las
    cejas (``tramos_retoque``), cuyo peso va por la distancia al tramo."""
    D = med["D"]
    y_boca = med["y_boca"]
    if abajo is None:
        abajo = 1.0 - suave(y_boca - 0.02 * D, y_boca + 0.02 * D, p[1])
    if radios is None:
        radios = radios_retoque(retoque, pos, D, max(med["ancho_boca"] / 2.0, 1e-3))
    salida = {}
    for lado, sitio, c, _, _ in retoque:
        r = radios[(lado, sitio)]
        tramo = tramos.get((lado, sitio)) if tramos else None
        if tramo:
            d, r = _a_tramo(p, c, tramo[0], r, tramo[1])
        else:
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


# con quién va cada sitio de la capa de retoque cuando su control está quieto (controles.RETOQUE)
_SIGUE_RETOQUE = {sitio: con for sitio, _, _, con in controles.RETOQUE}


def sigue_a(influencia):
    """Con qué se mueve la influencia cuando su control está quieto: «cabeza», «mandibula», «medio» (a medias
    entre las dos: el retoque de la comisura) o None (párpados y orejas, que se mueven solos)."""
    if influencia == CABEZA:
        return "cabeza"
    if influencia == MANDIBULA:
        return "mandibula"
    if controles.es_retoque(influencia):
        return _SIGUE_RETOQUE.get(sitio_retoque(influencia)[1])
    return None


def sitio_retoque(influencia):
    """``(lado, sitio)`` de un joint de la capa de retoque (``controles.joint_retoque``)."""
    lado, sitio = influencia.split("_retoque_", 1)
    return lado, sitio[:-4] if sitio.endswith("_jnt") else sitio


# desde dónde (en medias bocas, |x| / cx) la comisura puede quedarse también piel que no va a medias, hasta
# del todo en la propia esquina (el labio de arriba más cerca del centro no baja nada al abrir), y cuánto de lo
# que le falta se queda allí: con todo, la esquina iría a medias pero sus vecinos no, y la piel de alrededor se
# daría la vuelta al mover la mandíbula de lado
ESQUINA_RETOQUE = (0.8, 0.95)
FUERZA_ESQUINA = 0.5


def repartir_retoque(valores, extra, esquina=0.0, parpados=None):
    """Pesos de un vértice con la capa de retoque: cada joint de retoque (``extra``, de ``pesos_retoque``) se
    queda con su parte quitándosela solo a la influencia con la que viaja: el del labio de arriba y los de las
    cejas a la cabeza, el del labio de abajo a la mandíbula y el de la comisura a las dos a medias (sin pasar del
    doble de la menor). Nunca a las orejas ni a los párpados (salvo los de ``parpados``). Así, con los controles
    de retoque quietos, la piel se mueve igual que sin la capa. Sin mandíbula, la comisura va con la cabeza.

    ``esquina`` (0 a 1): junto a la esquina de la boca, la comisura puede quedarse además esa parte de lo que le
    falta, de la cabeza y de la mandíbula en proporción (esa piel pasa a ir a medias al abrir, como la propia
    esquina); si no, su control apenas movería la esquina, que va casi entera con la cabeza o con la mandíbula.

    ``parpados``: ``{lado: (párpado de arriba, párpado de abajo)}`` de los ojos sin borde en el mapa, cuyos
    párpados llegan a toda la ceja (su alcance no se corta por la piel): lo que la cabeza no le da al retoque de
    una ceja de ese lado se lo quitan ellos, en proporción. Si no, ese retoque apenas movería la ceja, que además
    se movería al parpadear. Devuelve un diccionario nuevo."""
    salida = dict(valores)
    con_mandibula = MANDIBULA in salida
    libre = {"cabeza": salida.get(CABEZA, 0.0), "mandibula": salida.get(MANDIBULA, 0.0)}
    grupos = {"cabeza": [], "mandibula": [], "medio": []}
    for j, w in extra.items():
        con = sigue_a(j) or "cabeza"
        if con == "medio" and not con_mandibula:
            con = "cabeza"
        grupos[con].append((j, w))
    medio = sum(w for _, w in grupos["medio"])
    if medio > 0.0:
        k = min(1.0, 2.0 * min(libre["cabeza"], libre["mandibula"]) / medio)
        libre["cabeza"] -= medio * k / 2.0
        libre["mandibula"] -= medio * k / 2.0
        resto = min(medio * (1.0 - k) * min(max(esquina, 0.0), 1.0), libre["cabeza"] + libre["mandibula"])
        if resto > 0.0:
            h = resto * libre["cabeza"] / (libre["cabeza"] + libre["mandibula"])
            libre["cabeza"] -= h
            libre["mandibula"] -= resto - h
            k += resto / medio
        for j, w in grupos["medio"]:
            salida[j] = w * k
    for con in ("cabeza", "mandibula"):
        total = sum(w for _, w in grupos[con])
        if total <= 0.0:
            continue
        k = min(1.0, max(libre[con], 0.0) / total)
        for j, w in grupos[con]:
            salida[j] = w * k
        libre[con] -= total * k
        if con == "cabeza" and k < 1.0 and parpados:
            _de_los_parpados(salida, grupos[con], 1.0 - k, parpados)
    salida[CABEZA] = max(libre["cabeza"], 0.0)
    if con_mandibula:
        salida[MANDIBULA] = max(libre["mandibula"], 0.0)
    return salida


def _de_los_parpados(salida, grupo, falta, parpados):
    """La parte ``falta`` de cada retoque de ceja de ``grupo`` (``[(joint, peso)]``) se la quitan los ``parpados``
    de su lado, en proporción a lo que tiene cada uno (sin pasar de lo que tienen). Cambia ``salida``."""
    for lado, ps in parpados.items():
        cejas = []
        for j, w in grupo:
            suyo, sitio = sitio_retoque(j)
            if suyo == lado and sitio.startswith("ceja"):
                cejas.append((j, w * falta))
        pide = sum(w for _, w in cejas)
        hay = sum(salida.get(q, 0.0) for q in ps)
        toma = min(pide, hay)
        if toma <= 0.0:
            continue
        for q in ps:
            if q in salida:
                salida[q] -= toma * salida[q] / hay
        for j, w in cejas:
            salida[j] += toma * w / pide


# hasta dónde (en medias bocas, |x| / cx) el labio de abajo no se queda más comisura que el de arriba, y desde
# dónde ya no hay tope (la propia esquina y la mejilla de al lado)
TOPE_COMISURA = (0.95, 1.1)


def tope_comisura(tabla, puntos, lados, lado, c, D):
    """El retoque de la comisura de ``lado`` (guía en ``c``) no se queda en la piel del labio de abajo
    (``lados.abajo``) más de lo que tiene el borde del de arriba a la misma distancia del centro de la boca (lo
    más que tiene hasta allí), hasta ``TOPE_COMISURA[0]`` medias bocas; de ahí a ``TOPE_COMISURA[1]`` el tope se
    abre del todo. El labio de arriba va con la cabeza y la comisura apenas puede quedarse nada suyo; el de abajo
    va a medias con la mandíbula junto a la esquina: sin tope, al subir la esquina subiría más que el de arriba y
    lo cruzaría. Lo que suelta vuelve a la cabeza y a la mandíbula a medias, así que lo que sigue a la mandíbula
    no cambia. Sin mandíbula, o sin la boca en ``lados.mapa``, no hace nada. Cambia ``tabla``."""
    j = controles.joint_retoque(lado, "comisura")
    mapa = lados.mapa
    if j not in tabla or MANDIBULA not in tabla or mapa is None or not mapa.boca:
        return
    s = 1.0 if c[0] >= 0.0 else -1.0
    cx = lados.cx
    borde = sorted((s * puntos[v][0] / cx, tabla[j][v]) for v in mapa.boca[0] if s * puntos[v][0] > 0.0)
    if not borde:
        return
    xs, topes, alto = [], [], 0.0
    for x, w in borde:
        alto = max(alto, w)
        xs.append(x)
        topes.append(alto)
    for i, w in enumerate(tabla[j]):
        x = s * puntos[i][0] / cx
        if w <= 0.0 or x <= 0.0:
            continue
        tope = interpolar(xs, topes, x)
        tope += suave(TOPE_COMISURA[0], TOPE_COMISURA[1], x) * (1.0 - tope)
        if w <= tope:
            continue
        quita = (w - tope) * lados.abajo(i, 0.02 * D, arriba=1.0)
        if quita <= 0.0:
            continue
        tabla[j][i] = w - quita
        tabla[CABEZA][i] += quita / 2.0
        tabla[MANDIBULA][i] += quita / 2.0


def mandibula_efectiva(tabla):
    """Cuánto sigue cada vértice a la mandíbula: su peso más el de los retoques que van con ella (el del labio de
    abajo entero y el de la comisura a medias). Con capa de retoque, el peso de la mandíbula solo se queda corto
    (el retoque se lo ha quitado); esto es lo que hace la piel al abrir la boca. None sin mandíbula."""
    if MANDIBULA not in tabla:
        return None
    salida = [float(v) for v in tabla[MANDIBULA]]
    for nombre, valores in tabla.items():
        f = {"mandibula": 1.0, "medio": 0.5}.get(sigue_a(nombre)) if nombre != MANDIBULA else None
        if f:
            for i, v in enumerate(valores):
                salida[i] += f * v
    return [min(max(v, 0.0), 1.0) for v in salida]


def _pesos_parpados(puntos, pos, med, lados):
    """``({joint de párpado: [peso por vértice]}, lados sin borde)`` de los dos ojos: ``pesos_parpado`` por
    ``factor_parpado`` y, con la malla entera, en línea recta en las caras finas de alrededor de cada ojo
    (``lineal_en_caras_finas``). Sin el borde de un ojo en el mapa (o sin mapa) no hay ``factor_parpado`` y sus
    párpados llegan a toda la ceja: esos lados van en la lista (``repartir_retoque``, ``parpados``)."""
    salida, sin_borde = {}, []
    for lado in ("L", "R"):
        r = radio_parpado(pos, lado)
        factor = factor_parpado(puntos, lados.mapa, lado, pos[lado + "_ojo"], r) if lados.mapa is not None else None
        if not factor:
            sin_borde.append(lado)
        sup, inf = [], []
        for i, p in enumerate(puntos):
            s, f = pesos_parpado(p, pos, med, lado, lados.arriba_ojo(lado, i, 0.2 * r))
            k = factor[i] if factor else 1.0
            sup.append(s * k)
            inf.append(f * k)
        if lados.mapa is not None:
            caras = [c for c in lados.mapa.caras_piel if any(sup[v] > 0.0 or inf[v] > 0.0 for v in c)]
            finas = caras_finas(puntos, caras)
            sup, inf = lineal_en_caras_finas(sup, finas), lineal_en_caras_finas(inf, finas)
        salida[parpado(lado, "sup")] = sup
        salida[parpado(lado, "inf")] = inf
    return salida, sin_borde


def calcular(puntos, pos, con_parpados=True, con_mandibula=True, con_orejas=False, retoque=(), lados=None):
    """Pesos de la cabeza: ``{influencia: [peso por vértice]}``, normalizados a 1 por vértice.

    ``lados``: un ``zonas.Lados`` de esa malla (con su ``zonas.Mapa``, si se tiene la malla entera); sin él
    se usa la línea curva de la boca sacada de las guías."""
    med = plantillas.medidas(pos)
    D = med["D"]
    if lados is None:
        lados = zonas.Lados(puntos, pos, med)
    parpados, ojos_sin_borde = _pesos_parpados(puntos, pos, med, lados) if con_parpados else ({}, [])
    lista = influencias(con_parpados, con_mandibula, con_orejas, retoque)
    salida = {n: [0.0] * len(puntos) for n in lista}
    mandibula = pesos_mandibula(puntos, pos, med, lados) if con_mandibula else None
    for i, p in enumerate(puntos):
        valores = {}
        if con_mandibula:
            valores[MANDIBULA] = mandibula[i]
        for nombre, columna in parpados.items():
            valores[nombre] = columna[i]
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
        for k, v in valores.items():
            salida[k][i] = v
    if con_orejas and lados.mapa is not None:
        for lado in ("L", "R"):
            falda_oreja(salida, puntos, pos, lado, lados.mapa.piel)
    if retoque:  # el retoque se queda con su parte de la influencia con la que viaja
        alcance = radios_retoque(retoque, pos, D, lados.cx)
        tramos = tramos_retoque(retoque, puntos, salida, alcance, pos, D, lados.cx,
                                lados.mapa.piel if lados.mapa is not None else None)
        # sin el borde de un ojo, sus párpados llegan a toda la ceja: el retoque de la ceja se queda lo que le falta
        sin_borde = {lado: (parpado(lado, "sup"), parpado(lado, "inf")) for lado in ojos_sin_borde}
        e0, e1 = ESQUINA_RETOQUE[0] * lados.cx, ESQUINA_RETOQUE[1] * lados.cx
        for i, p in enumerate(puntos):
            extra = pesos_retoque(p, pos, med, retoque, lados.abajo(i, 0.02 * D, arriba=1.0), alcance, tramos)
            if extra:
                base = {k: v[i] for k, v in salida.items() if not controles.es_retoque(k)}
                esquina = FUERZA_ESQUINA * suave(e0, e1, abs(p[0]))
                for k, v in repartir_retoque(base, extra, esquina, sin_borde).items():
                    salida[k][i] = v
        for lado, sitio, c, _, _ in retoque:
            if sitio == "comisura":
                tope_comisura(salida, puntos, lados, lado, c, D)
    return salida


def pesos_cadena(puntos, posiciones, punta=None):
    """Reparte cada vértice entre los dos joints de la cadena (lengua) entre los que cae a lo largo de ella, en
    línea (1 en un joint, 0 en el de al lado); lo de antes del primero va con el primero y lo de después del último,
    con el último. ``posiciones``: las de los joints que llevan peso, en orden. ``punta``: el final de la cadena, si
    no lleva peso (el joint de la punta, sin control): el eje va hasta ella y lo que queda entre el último joint y
    la punta va entero con el último (así su control dobla ese tramo). Devuelve los pesos de cada joint."""
    n = len(posiciones)
    salida = [[0.0] * len(puntos) for _ in range(n)]
    if n == 1:
        salida[0] = [1.0] * len(puntos)
        return salida
    a, b = posiciones[0], punta if punta is not None else posiciones[-1]
    eje = [b[i] - a[i] for i in range(3)]
    largo2 = sum(c * c for c in eje) or 1.0

    def en(p):  # dónde cae a lo largo del eje (0 en el primer joint, 1 al final)
        return sum((p[k] - a[k]) * eje[k] for k in range(3)) / largo2

    ts = [en(p) for p in posiciones]
    for i, p in enumerate(puntos):
        t = en(p)
        j = bisect.bisect_right(ts, t) - 1
        if j < 0:
            salida[0][i] = 1.0
        elif j >= n - 1:
            salida[n - 1][i] = 1.0
        else:
            f = (t - ts[j]) / max(ts[j + 1] - ts[j], 1e-12)
            salida[j][i] = 1.0 - f
            salida[j + 1][i] = f
    return salida


# --- carne (rig_maya._carne): dónde suaviza el deltaMush y dónde tiene inercia el jiggle ------------------------
# El deltaMush suaviza también lo que traen las formas: lejos de las arrugas (frente, entrecejo, patas de gallo,
# nariz, surco nasogeniano, barbilla), de los labios y de los ojos; sobre todo en la mandíbula, la papada y el cuello,
# donde pellizca el skin. El jiggle, en los mofletes y la papada (nada en los labios, la nariz ni los ojos).
CARNE_LABIOS = (0.15, 0.35)     # en D desde la línea de la boca: nada hasta lo primero, del todo desde lo segundo
CARNE_MENTON = (0.20, 0.40)     # desde los hoyuelos de la barbilla
CARNE_SURCO = (0.12, 0.28)      # desde la línea de la aleta a la comisura
CARNE_OJOS = 0.30               # por debajo de los ojos: del todo desde esto (en D)
INERCIA_MOFLETE = 0.5           # peso del jiggle en el centro de cada moflete...
INERCIA_PAPADA = 0.7            # ... y en el de la papada


def _al_tramo(p, a, b):
    ab = [b[k] - a[k] for k in range(3)]
    l2 = sum(c * c for c in ab)
    t = 0.0 if l2 <= 0.0 else min(max(sum((p[k] - a[k]) * ab[k] for k in range(3)) / l2, 0.0), 1.0)
    return _distancia(p, [a[k] + t * ab[k] for k in range(3)])


def _elipsoide(p, centro, radios):
    q = sum(((p[k] - centro[k]) / radios[k]) ** 2 for k in range(3))
    return (1.0 - q) ** 2 if q < 1.0 else 0.0


def pesos_carne(puntos, pos, med):
    """``(suave, inercia)``: el peso por vértice del deltaMush y del jiggle de la carne (listas de 0 a 1)."""
    D = med["D"]
    claves = ("C_labio_sup", "C_labio_inf", "L_comisura", "R_comisura", "C_menton", "L_ojo", "R_ojo")
    if any(k not in pos for k in claves):
        return [0.0] * len(puntos), [0.0] * len(puntos)
    boca = [(pos["L_comisura"], pos["C_labio_sup"]), (pos["C_labio_sup"], pos["R_comisura"]),
            (pos["L_comisura"], pos["C_labio_inf"]), (pos["C_labio_inf"], pos["R_comisura"])]
    surcos = [(pos[l + "_aleta"], pos[l + "_comisura"]) for l in ("L", "R") if l + "_aleta" in pos]
    m = pos["C_menton"]
    hoyuelos = (m[0], m[1] + 0.12 * D, m[2])
    y_ojos = min(pos["L_ojo"][1], pos["R_ojo"][1])
    mofletes = [(pos[l + "_mejilla"][0] + 0.1 * D * nombres.SIGNO[l], pos[l + "_mejilla"][1] - 0.35 * D,
                 pos[l + "_mejilla"][2]) for l in ("L", "R") if l + "_mejilla" in pos]
    papada = (m[0], m[1] - 0.25 * D, m[2] - 0.25 * D)
    suave, inercia = [], []
    for p in puntos:
        labios = suave_(CARNE_LABIOS[0] * D, CARNE_LABIOS[1] * D, min(_al_tramo(p, a, b) for a, b in boca))
        lejos = labios * suave_(CARNE_MENTON[0] * D, CARNE_MENTON[1] * D, _distancia(p, hoyuelos))
        if surcos:
            lejos *= suave_(CARNE_SURCO[0] * D, CARNE_SURCO[1] * D, min(_al_tramo(p, a, b) for a, b in surcos))
        lejos *= suave_(0.0, CARNE_OJOS * D, y_ojos - 0.25 * D - p[1])
        suave.append(lejos)
        w = max([INERCIA_MOFLETE * _elipsoide(p, c, (0.40 * D, 0.35 * D, 0.40 * D)) for c in mofletes] +
                [INERCIA_PAPADA * _elipsoide(p, papada, (0.50 * D, 0.30 * D, 0.45 * D))])
        inercia.append(w * labios)
    return suave, inercia


def suave_(e0, e1, x):
    """0 hasta ``e0``, 1 desde ``e1``, en S entre medias."""
    if x <= e0:
        return 0.0
    if x >= e1:
        return 1.0
    t = (x - e0) / (e1 - e0)
    return t * t * (3.0 - 2.0 * t)
