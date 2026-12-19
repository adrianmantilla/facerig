"""Autocomprobación del rig: la cara en unas poses de prueba y qué sale mal. No depende de Maya.

Después de construir, FaceRig pone la cara con la boca abierta del todo y con los ojos cerrados, mira dónde
acaba cada vértice y lo compara con lo que tendría que pasar:

* Boca abierta: el labio de arriba no baja (si baja, es que algo suyo va con la mandíbula) y el de abajo
  sigue a la mandíbula (si se queda atrás, la piel se estira).
* Parpadeo: el párpado de arriba llega al de abajo, ni se queda corto ni se pasa.

Lo que se puede corregir solo se corrige (``correcciones``): los vértices del labio que van con quien no
deben cambian de joint (también los de la capa de retoque: ``corregir_pesos``), y el giro de cada párpado se
ajusta a lo que le falta o le sobra. El de cada párpado por su cuenta, con el ojo cerrado solo con él (la
altura del cierre a 0 y a 1, ``recorridos_parpado``): el filo del de abajo no lleva el peso entero de su joint
y, con un solo giro para los dos, se juntarían a la altura de siempre pero, cerrando más abajo, el de arriba se
pasaría y, cerrando más arriba, quedaría una rendija. Después se vuelve a medir; si no ha cambiado nada, no se
insiste. Si al final queda una rendija en algún tramo del ojo cerrado, la cierran dos formas que van con el
parpadeo (``formas_rendija``). Los labios y los párpados salen de ``zonas.Mapa`` (por la piel); sin ese borde
no se comprueban.
"""

import math

from facerig import comprobaciones, controles, pesos

POSES = (
    ("abrir", {"C_mandibula_CTRL.translateY": -1.0}),
    ("parpadeo", {"L_parpado_CTRL.parpadeo": 1.0, "R_parpado_CTRL.parpadeo": 1.0}),
    # el ojo cerrado solo con el párpado de arriba (la altura del cierre a 0) y solo con el de abajo (a 1)
    ("parpadeo_sup", {"L_parpado_CTRL.parpadeo": 1.0, "R_parpado_CTRL.parpadeo": 1.0,
                      "L_parpado_CTRL.altura_cierre": 0.0, "R_parpado_CTRL.altura_cierre": 0.0}),
    ("parpadeo_inf", {"L_parpado_CTRL.parpadeo": 1.0, "R_parpado_CTRL.parpadeo": 1.0,
                      "L_parpado_CTRL.altura_cierre": 1.0, "R_parpado_CTRL.altura_cierre": 1.0}),
)

# lo más que puede bajar el labio de arriba con la boca abierta del todo (en D)
BAJA_SUP = 0.03
# lo menos que tiene que seguir el labio de abajo a la mandíbula (1 = del todo)
SIGUE_INF = 0.8
# lo más que puede quedar abierto un ojo cerrado o pasarse el párpado de arriba (en grados)
GRADOS_PARPADO = 3.0
# un ojo cerrado con una rendija se ve enseguida: se corrige a partir de esto (en grados), aunque esté «bien»
GRADOS_RENDIJA = 1.0
# más que esto no se corrige solo: seguramente las guías del párpado están mal puestas
MAX_CORREGIR_PARPADO = 25.0
# El filo que se ve de cada párpado: lo más bajo del de arriba y lo más alto del de abajo a menos de esto del
# borde por la piel, en r (la distancia de las guías de los párpados al centro del ojo). No siempre es el
# borde del agujero del ojo: hay párpados que siguen por dentro hacia arriba y atrás (el borde queda escondido
# detrás del filo) y párpados gruesos cuyo filo de delante queda más abajo que el borde.
FILO_PARPADO = 0.5


# textos de los resultados (clave_estado)
TEXTOS = ("rig_boca_bien", "rig_boca_corregida_bien", "rig_boca_aviso", "rig_sin_boca_aviso", "rig_parpado_bien",
          "rig_parpado_corregido_bien", "rig_parpado_aviso", "rig_sin_parpado_aviso")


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


def filo_parpado(mapa, lado, radio):
    """``(arriba, abajo)``: vértices de la piel de cada párpado de ese ojo a menos de ``FILO_PARPADO`` ·
    ``radio`` del borde por la piel (los del borde, también), o None sin borde."""
    if lado not in mapa.ojos:
        return None
    arriba, abajo, _ = mapa.ojos[lado]
    sup, inf = set(arriba), set(abajo)
    limite = FILO_PARPADO * radio
    for i in range(len(mapa.puntos)):
        d = mapa.borde_ojo(lado, i)
        if d is None or d > limite or mapa.dentro(i):
            continue
        s = mapa.lado_ojo(lado, i)
        if s:
            (sup if s > 0 else inf).add(i)
    return sorted(sup), sorted(inf)


def _u_ojo(mapa, lado):
    """Función que da la ``u`` de un punto: 0 en la esquina de dentro del ojo, 1 en la de fuera (por la x)."""
    _, _, (e0, e1) = mapa.ojos[lado]
    xa, xb = mapa.puntos[e0][0], mapa.puntos[e1][0]
    x_dentro, x_fuera = (xa, xb) if abs(xa) < abs(xb) else (xb, xa)
    if abs(x_fuera - x_dentro) < 1e-9:
        return None
    return lambda p: (p[0] - x_dentro) / (x_fuera - x_dentro)


def _faltas(cerrado, mapa, lado, centro, radio=None, solo_medio=True):
    """``[(u, grados)]``, uno por vértice del borde de arriba: lo que le falta para llegar al de abajo con el ojo
    cerrado (negativo: se pasa); ``u`` (en reposo) de 0 en la esquina de dentro a 1 en la de fuera. Con
    ``solo_medio``, solo el tramo del medio del ojo. None sin borde del párpado. Con ``radio`` (la distancia de
    las guías de los párpados al centro del ojo), entre los filos que se ven (``filo_parpado``); sin él, entre
    los vértices del borde."""
    if lado not in mapa.ojos:
        return None
    arriba, abajo, (e0, e1) = mapa.ojos[lado]
    reposo = mapa.puntos
    medio, ancho = (reposo[e0][0] + reposo[e1][0]) / 2.0, abs(reposo[e1][0] - reposo[e0][0]) / 2.0
    u_de = _u_ojo(mapa, lado)
    if u_de is None:
        return None
    filo = filo_parpado(mapa, lado, radio) if radio else None
    de_abajo = sorted((cerrado[v][0], v) for v in abajo)
    faltas = []
    for v in arriba:
        x = cerrado[v][0]
        if solo_medio and abs(x - medio) > 0.5 * ancho:
            continue
        w = min(de_abajo, key=lambda par: abs(par[0] - x))[1]
        a_sup, a_inf = _angulo(cerrado[v], centro), _angulo(cerrado[w], centro)
        if filo:  # el tramo del ojo a la x de v (en reposo), una décima del medio ancho a cada lado
            xv, tramo = reposo[v][0], 0.1 * ancho
            a_sup = min([a_sup] + [_angulo(cerrado[i], centro) for i in filo[0] if abs(reposo[i][0] - xv) <= tramo])
            a_inf = max([a_inf] + [_angulo(cerrado[i], centro) for i in filo[1] if abs(reposo[i][0] - xv) <= tramo])
        faltas.append((u_de(reposo[v]), a_sup - a_inf))
    return faltas


def medir_parpado(cerrado, mapa, lado, centro, radio=None):
    """Grados que le faltan al párpado de arriba para llegar al de abajo con el ojo cerrado (negativo: se
    pasa), en el tramo del medio del ojo (la mediana). None sin borde del párpado.

    Con ``radio`` (la distancia de las guías de los párpados al centro del ojo) se mide entre los filos que
    se ven (``filo_parpado``) en cada tramo del ojo; sin él, entre los vértices del borde."""
    faltas = _faltas(cerrado, mapa, lado, centro, radio)
    if not faltas:
        return None
    valores = sorted(f for _, f in faltas)
    return valores[len(valores) // 2]


# La rendija: los párpados giran lo mismo en todo el ojo y el giro se ajusta para que se junten en el medio,
# pero un ojo que en reposo se abre más en un tramo que en el medio (o una piel junto al borde que no lleva el
# peso entero del párpado) deja ahí una rendija al cerrar. La cierran dos formas, una por párpado, que lleva el
# parpadeo: ``perfil_rendija`` mide lo que falta en cada tramo y ``forma_rendija`` hace la forma.
def perfil_rendija(cerrado, mapa, lado, centro, radio):
    """``(us, grados)``: la rendija a lo largo del ojo cerrado, en cada vértice del borde de arriba (como
    ``medir_parpado``, entre los filos que se ven, pero en todo el ojo): solo lo que queda abierto (0 donde los
    filos se tocan o se cruzan; de dos vértices a la misma ``u``, lo más abierto). Cada valor sube, si es menos,
    a la media de él (el doble) y sus dos vecinos: así no se queda abierto nada y lo que está al lado de un tramo
    muy abierto se cierra un poco de más (que el de arriba monte un poco sobre el de abajo no se ve; una rendija,
    sí). Hasta ``MAX_CORREGIR_PARPADO`` y 0 en las esquinas. ``us`` en orden, de 0 (esquina de dentro) a 1 (la de
    fuera). None sin borde del párpado."""
    faltas = _faltas(cerrado, mapa, lado, centro, radio, solo_medio=False)
    if not faltas:
        return None
    abierto = {}
    for u, f in faltas:
        if 0.0 < u < 1.0:
            k = round(u, 6)
            abierto[k] = max(abierto.get(k, 0.0), f)
    us = [0.0] + sorted(abierto) + [1.0]
    gs = [0.0] + [abierto[u] for u in us[1:-1]] + [0.0]
    suaves = [0.0] + [max(gs[k], (gs[k - 1] + 2.0 * gs[k] + gs[k + 1]) / 4.0) for k in range(1, len(gs) - 1)] + [0.0]
    return us, [min(g, MAX_CORREGIR_PARPADO) for g in suaves]


def _girar(p, centro, grados):
    """``p`` girado alrededor del eje X que pasa por ``centro`` (positivo: hacia abajo por delante)."""
    a = math.radians(grados)
    y, z = p[1] - centro[1], p[2] - centro[2]
    return (p[0], centro[1] + y * math.cos(a) - z * math.sin(a), centro[2] + y * math.sin(a) + z * math.cos(a))


def forma_rendija(mapa, lado, centro, radio, perfil, cual):
    """``(indices, deltas)`` de la forma que cierra la rendija de ``perfil`` (``perfil_rendija``) con el
    párpado ``cual`` ("sup" baja, "inf" sube): la piel de ese párpado gira alrededor del eje X que pasa por el
    centro del ojo lo que falta en su tramo, entera junto al borde y menos cuanto más lejos por la piel, como
    los pesos del párpado (``pesos.ALCANCE_PARPADO``). Sobre los puntos en reposo de ``mapa``."""
    u_de = _u_ojo(mapa, lado) if lado in mapa.ojos else None
    if u_de is None:
        return [], []
    us, gs = perfil
    cerca, lejos = (k * radio for k in pesos.ALCANCE_PARPADO)
    signo = 1.0 if cual == "sup" else -1.0
    indices, deltas = [], []
    for i, p in enumerate(mapa.puntos):
        d = mapa.borde_ojo(lado, i)
        if d is None or d >= lejos or mapa.dentro(i):
            continue
        s = mapa.lado_ojo(lado, i)
        if not s or (s > 0) != (cual == "sup"):
            continue
        u = u_de(p)
        g = pesos.interpolar(us, gs, u) if 0.0 < u < 1.0 else 0.0
        if g < 1e-3:  # una milésima de grado no se ve
            continue
        q = _girar(p, centro, signo * g * (1.0 - pesos.suave(cerca, lejos, d)))
        indices.append(i)
        deltas.append((q[0] - p[0], q[1] - p[1], q[2] - p[2]))
    return indices, deltas


def formas_rendija(cerrado, mapa, pos):
    """``{(lado, cual): (indices, deltas)}``: las formas que cierran la rendija de cada ojo, la del párpado de
    arriba ("sup") y la del de abajo ("inf"), cada una entera (el rig las reparte como la altura del cierre).
    ``cerrado``: los puntos de la cara con los ojos cerrados, sin estas formas: los mismos para las dos o
    ``{"sup": [puntos, ...], "inf": [puntos, ...]}``: cada una cierra en cada tramo lo más abierto de sus
    poses. Con el ojo cerrado a la altura de siempre y solo con su párpado (la altura del cierre a 0 la de
    arriba y a 1 la de abajo), repartidas como la altura cierran la rendija de siempre y la de cualquier altura
    (la de en medio es más o menos la mezcla de las dos). Un ojo sin borde del párpado o sin ningún tramo
    abierto más de ``GRADOS_RENDIJA`` no lleva."""
    cerrados = cerrado if isinstance(cerrado, dict) else {"sup": [cerrado], "inf": [cerrado]}
    salida = {}
    for lado in ("L", "R"):
        centro = pos.get(lado + "_ojo")
        if centro is None or lado not in mapa.ojos:
            continue
        radio = pesos.radio_parpado(pos, lado)
        for cual in ("sup", "inf"):
            perfiles = [perfil_rendija(c, mapa, lado, centro, radio) for c in cerrados[cual]]
            if not perfiles or None in perfiles:
                continue
            us = perfiles[0][0]
            perfil = (us, [max(pesos.interpolar(p[0], p[1], u) for p in perfiles) for u in us])
            if max(perfil[1]) <= GRADOS_RENDIJA:
                continue
            salida[(lado, cual)] = forma_rendija(mapa, lado, centro, radio, perfil, cual)
    return salida


# formas que mueven los filos de los párpados (suben o bajan el de abajo o el de arriba): el tope del cierre del
# rig cuenta lo que cierra el ojo cada una para que, al juntarlas con el parpadeo, los párpados no se crucen, y lo
# que lo abre para que el ojo cerrado no se abra. Las de la ceja casi no los mueven (``formas._mascara_parpado``),
# pero esculpidas pueden
FORMAS_CIERRE = ("entrecerrar", "ojo_apretar", "mejilla_arriba", "arrugar_nariz", "ceja_bajar", "ceja_juntar",
                 "ceja_int_bajar", "ceja_med_bajar", "ceja_ext_bajar", "ceja_int_subir", "ceja_med_subir",
                 "ceja_ext_subir", "sonrisa_reac", "arrugar_nariz_reac", "ceja_subir_reac", "ceja_bajar_reac",
                 "arrugas_frente", "arrugas_entrecejo", "ojo_abrir", "ojo_mira_arriba", "ojo_mira_abajo")


def cierre_forma(reposo, indices, deltas, mapa, lado, centro, radio):
    """Grados que una forma a peso 1 cierra el ojo de ese lado en el tramo del medio, entre los filos que se
    ven, como ``medir_parpado`` (positivo: lo cierra; negativo: lo abre). ``reposo``: los puntos sin formas,
    en el mismo espacio que ``mapa``; ``(indices, deltas)``: la forma. None sin borde del párpado."""
    abierto = medir_parpado(reposo, mapa, lado, centro, radio)
    if abierto is None:
        return None
    movido = list(reposo)
    for i, d in zip(indices, deltas):
        p = movido[i]
        movido[i] = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
    con_forma = medir_parpado(movido, mapa, lado, centro, radio)
    return None if con_forma is None else abierto - con_forma


# tramos del ojo (u) donde el tope del cierre mira que una forma no deje rendija y donde mira que no cruce los
# párpados: junto a las esquinas los filos se juntan y lo que se cruzan no se mide bien
U_TOPE_RENDIJA = (0.05, 0.95)
U_TOPE_CRUCE = (0.15, 0.85)


def cierre_tope(base, con, con_tope, medio):
    """Lo que el tope del cierre le quita al parpadeo por una forma a peso 1 (en grados; negativo: lo que le añade,
    la forma abre el ojo): lo que cierra en el medio del ojo (``medio``), pero sin dejar en ningún tramo del ojo
    cerrado una rendija de más de ``GRADOS_RENDIJA`` (o más de la que ya había) ni cruzar los párpados
    ``GRADOS_PARPADO`` más que sin la forma; si no se puede todo, sin rendija. El tope gira los párpados lo mismo en
    todo el ojo y una forma que cierra un tramo menos que el medio dejaba ahí una rendija (entrecerrar en N3: 2,2°
    junto al lagrimal; ojo_apretar en O4: 1,6°).

    ``base``, ``con`` y ``con_tope``: ``[(u, grados)]`` de ``_faltas`` (``solo_medio=False``, los mismos vértices)
    del ojo cerrado sin la forma, con ella y con ella y el tope quitándole ``medio``: de los dos últimos sale lo que
    el tope abre cada tramo (junto al lagrimal los párpados giran menos: ``pesos.factor_lagrimal``)."""
    if not medio:
        return medio
    hi, lo = math.inf, -math.inf
    for (u, b), (_, c), (_, t) in zip(base, con, con_tope):
        r = (t - c) / medio  # lo que se abre ese tramo por cada grado que el tope le quita
        if r < 0.05:  # el tope casi no lo mueve: nada que hacer ahí
            continue
        if U_TOPE_RENDIJA[0] <= u <= U_TOPE_RENDIJA[1]:
            hi = min(hi, (max(GRADOS_RENDIJA, b) - c) / r)
        if U_TOPE_CRUCE[0] <= u <= U_TOPE_CRUCE[1]:
            lo = max(lo, (b - GRADOS_PARPADO - c) / r)
    return min(max(medio, lo), hi)


def medir(reposo, poses, mapa, pos, med):
    """Todo lo que se comprueba, con las poses de ``POSES`` ya leídas (``{nombre: puntos}``)."""
    salida = {"boca": None, "parpados": {}}
    if "abrir" in poses:
        salida["boca"] = medir_boca(reposo, poses["abrir"], mapa, pos, med)
    if "parpadeo" in poses:
        for lado in ("L", "R"):
            falta = medir_parpado(poses["parpadeo"], mapa, lado, pos[lado + "_ojo"], pesos.radio_parpado(pos, lado))
            if falta is not None:
                salida["parpados"][lado] = falta
    if "parpadeo_sup" in poses and "parpadeo_inf" in poses:
        salida["cierres"] = {}
        for lado in ("L", "R"):
            faltas = [medir_parpado(poses[nombre], mapa, lado, pos[lado + "_ojo"], pesos.radio_parpado(pos, lado))
                      for nombre in ("parpadeo_sup", "parpadeo_inf")]
            if None not in faltas:
                salida["cierres"][lado] = tuple(faltas)
    return salida


def correcciones(medidas):
    """Qué se puede corregir solo: ``{"a_cabeza": [vértices], "a_mandibula": [...], "parpados": {lado:
    grados de más}, "reparto": {lado: (grados de más, del de arriba solo, del de abajo solo)}}``. ``reparto``,
    también con el ojo cerrado solo con cada párpado (``medir``, "cierres"), para un rig que gira cada uno por
    su cuenta (``recorridos_parpado``); ``parpados``, para uno que no: el cierre a la altura de siempre."""
    boca = medidas.get("boca") or {}
    return {"a_cabeza": list(boca.get("sup_malos", [])), "a_mandibula": list(boca.get("inf_flojos", [])),
            "parpados": {lado: falta for lado, falta in medidas.get("parpados", {}).items()
                         if (falta > GRADOS_RENDIJA or falta < -GRADOS_PARPADO) and abs(falta) <= MAX_CORREGIR_PARPADO},
            "reparto": {lado: (medidas["parpados"][lado],) + tuple(faltas)
                        for lado, faltas in medidas.get("cierres", {}).items()
                        if lado in medidas.get("parpados", {}) and _repartir(medidas["parpados"][lado], *faltas)}}


def _repartir(falta, falta_sup, falta_inf):
    """Si hay que corregir el giro de los párpados de un rig que gira cada uno por su cuenta: el ojo cerrado a la
    altura de siempre se queda abierto o se pasa, o cada párpado solo no llega igual que el otro."""
    if max(abs(falta), abs(falta_sup), abs(falta_inf)) > MAX_CORREGIR_PARPADO:
        return False
    return falta > GRADOS_RENDIJA or falta < -GRADOS_PARPADO or abs(falta_inf - falta_sup) > GRADOS_RENDIJA


def hay_que_corregir(c):
    return bool(c["a_cabeza"] or c["a_mandibula"] or c["parpados"] or c.get("reparto"))


def recorridos_parpado(sup, inf, falta, falta_sup, falta_inf, altura):
    """Los giros nuevos de los párpados al cerrar (``(arriba, abajo)``, grados, cada uno lo que gira su joint
    con el ojo cerrado solo con él). ``falta``: lo que le falta al ojo cerrado a la altura de siempre
    (``altura``, la del cierre) para cerrarse justo; ``falta_sup`` y ``falta_inf``: lo que le falta a cada
    párpado solo (``medir``, "cierres"; negativo: se pasa). Lo primero es que se cierre justo a la altura de
    siempre y, sin cambiar eso, que los dos lleguen igual: si los párpados giraran el ojo cerrado como una
    bisagra, sería que cada uno llegue justo solo, pero no siempre es así (párpados gruesos de cartoon) y una
    rendija con el ojo cerrado normal se ve; que se pasen un poco cerrando muy arriba o muy abajo, no. Grado
    por grado: el filo del de abajo gira algo menos que su joint, así que se queda un poco corto y la vuelta
    siguiente lo acerca más. Nunca menos de 5 grados."""
    d = falta_inf - falta_sup
    return max(sup + falta - altura * d, 5.0), max(inf + falta + (1.0 - altura) * d, 5.0)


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


def resultados(medidas, corregido=None, tiene=None):
    """Lista de ``comprobaciones.Resultado`` para enseñar (como las de Preparar). ``corregido``: lo que se
    corrigió por el camino (``correcciones``). ``tiene``: lo que tiene el rig, ``{"boca": si tiene mandíbula,
    "parpados": [lados con párpados]}``. De lo que no tiene no se dice nada: sin mandíbula, abrir la boca no mueve
    nada y saldría que el labio de abajo se queda atrás; sin párpados, que no cierran. De lo que tiene y no se ha
    podido medir (sin el borde de los labios o del ojo), se avisa. Sin ``tiene``, como si lo tuviera todo y sin
    avisar de los párpados que no se han podido medir."""
    corregido = corregido or {"a_cabeza": [], "a_mandibula": [], "parpados": {}}
    res = []
    boca = medidas.get("boca")
    if tiene is not None and not tiene.get("boca"):
        pass
    elif boca is None:
        res.append(comprobaciones.Resultado("rig_sin_boca", comprobaciones.AVISO, {}, None))
    else:
        n = len(corregido["a_cabeza"]) + len(corregido["a_mandibula"])
        bien = not boca["sup_malos"] and not boca["inf_flojos"]
        valores = {"baja": round(100 * boca["baja_sup"], 1), "sigue": int(round(100 * boca["sigue_inf"])), "n": n}
        res.append(comprobaciones.Resultado("rig_boca" + ("_corregida" if n and bien else ""),
                                            comprobaciones.BIEN if bien else comprobaciones.AVISO, valores, None))
    for lado in ("L", "R"):
        if tiene is not None and lado not in tiene.get("parpados", ()):
            continue
        falta = medidas.get("parpados", {}).get(lado)
        if falta is None:
            if tiene is not None:
                res.append(comprobaciones.Resultado("rig_sin_parpado", comprobaciones.AVISO, {"lado": lado}, None))
            continue
        bien = abs(falta) <= GRADOS_PARPADO
        clave = "rig_parpado" + ("_corregido" if bien and lado in corregido["parpados"] else "")
        res.append(comprobaciones.Resultado(clave, comprobaciones.BIEN if bien else comprobaciones.AVISO,
                                            {"lado": lado, "grados": round(falta, 1)}, None))
    return res
