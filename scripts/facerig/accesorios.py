"""Accesorios: lo que va pegado a la cabeza sin ser una pieza ni una parte (pelo, cejas, pestañas, barba, unas gafas,
un sombrero, un cigarro...). Cuáles son lo decide ``deteccion.accesorios``; aquí, cómo siguen a la cara. No depende de
Maya (lo de Maya está en ``rig_maya``, sus skins y sus formas, y en ``deteccion_maya``, buscarlos).

- Rígidos y blandos (``rigido``): unas gafas, un sombrero o un cigarro no se doblan. Van enteros con un solo peso, el
  de la cabeza o el de la mandíbula, el que más pesa donde tocan la piel (``peso_rigido``), y no siguen a las formas.
  El pelo, las cejas, las pestañas o una barba copian los pesos de la piel trozo a trozo
  (``deteccion.pesos_accesorio``) y siguen a las formas de la cabeza (``formas_accesorio``).
- Formas (``formas_accesorio``): lo que mueve cada forma de la cabeza (cejas, párpados, tamaño del ojo, boca...) el
  punto de la piel más cercano a cada vértice de un accesorio blando. Lo sigue entero si está pegado a la piel y nada si
  está lejos (``acercamiento``): las cejas suben con las cejas y el pelo junto al ojo crece con él.
- Lo de dentro de la boca, entre los dientes (``en_la_boca``): un diente o una muela sueltos van enteros con su
  arcada (la de abajo, con la mandíbula), como ella; no se doblan con los labios que tienen delante.
- Lo que toca la piel aunque se salga de la caja de la cabeza (``grande``): un sombrero de ala ancha, un cigarro.
- Trozos sueltos diminutos (``diminuto``), para avisar: pueden ser restos del modelo.

Las distancias van por el alto de la cabeza (``alto``), como las de ``deteccion.pesos_accesorio``.
"""

import math

from facerig import deteccion

# por el nombre (palabras enteras o su plural, como ``deteccion._es_palabra``); si dice las dos cosas, blando
BLANDOS = ("hair", "pelo", "cabello", "peinado", "flequillo", "fringe", "bangs", "coleta", "ponytail", "trenza",
           "braid", "beard", "barba", "bigote", "moustache", "mustache", "perilla", "goatee", "ceja", "brow",
           "eyebrow", "pestana", "lash", "eyelash")
RIGIDOS = ("gafas", "glasses", "eyeglasses", "sunglasses", "spectacles", "lente", "lens", "montura", "sombrero",
           "hat", "gorra", "gorro", "cap", "casco", "helmet", "visera", "visor", "cigarro", "cigarrillo", "cigar",
           "cigarette", "puro", "pipa", "pipe", "palillo", "toothpick", "lapiz", "pencil", "pendiente", "arete",
           "earring", "piercing", "auricular", "headphone", "headset", "corona", "crown", "diadema", "tiara",
           "monoculo", "monocle", "parche", "eyepatch", "collar", "necklace")

CERCA_BLANDO = 0.03         # sin nombre, blando si al menos PEGADO_BLANDO de sus vértices están a menos de esto de la
PEGADO_BLANDO = 0.25        # piel (o si tiene muchos trozos: pelo, pestañas); unas gafas o un cigarro, mucho menos
CRUZA_BOCA = 0.04           # y blando, aunque abulte, si lo que toca la piel llega a más de esto de la línea de la boca
CRUZA_PARTE = 0.1           # por arriba y por abajo, con al menos esta parte de ello a cada lado: una barba gruesa
                            # (de las mejillas al mentón) se dobla al abrir la boca; un cigarro solo toca los labios
                            # (a 0,02)
DELANTE_OJO = (0.3, 4.0)    # y rígido si está delante de un ojo, lejos de él (entre 1 + tanto y tantos radios de su
                            # centro hacia delante: unas lentes de prueba, a 1,68; un brillo, a menos de 1,2, es una
                            # parte del ojo; unas pestañas, a menos de 1,2): si lo tapa (el rayo hacia delante desde su
RODEA_OJO = (0.5, 2.5)      # centro lo cruza) o lo rodea (sus vértices a tantos radios del eje del ojo lo rodean sin
RODEA_HUECO = 45.0          # un hueco de más de tantos grados: una montura); una ceja no tapa la pupila ni lo rodea
EN_LA_BOCA = 0.1            # un trozo está entre los dientes si su caja cabe en la de las arcadas, con tanto de lo que
                            # mide de holgura por los lados, arriba, abajo y detrás...
EN_LA_BOCA_DELANTE = 0.01   # ... y solo tanto por delante: lo que asoma por delante de los dientes está en los labios
                            # (un bigote: en O2, a 0,106 de lo que miden las arcadas; los dientes sueltos, a 0)
PEGADO_PARPADO = 0.02       # un trozo sigue a un párpado solo si se acerca a la piel a menos de esto (las pestañas,
                            # pegadas al borde; unas gafas, a 0,04 o más, no)
FORMAS_CERCA = 0.03         # un vértice a menos de esto de la piel sigue entero a sus formas...
FORMAS_LEJOS = 0.08         # ... y a más de esto, nada (suave en medio; como deteccion.SUELTO_ACCESORIO)
FORMAS_MINIMO = 1e-5        # lo que una forma mueve menos que esto no cuenta (los blendShapes, con la precisión de
                            # los puntos)
FORMAS_EXACTO = 0.01        # lo que está a menos de esto de la piel (su raíz) sigue exacto a sus formas; lo demás, con
FORMAS_PASADAS = 1          # sus vecinos (tantas pasadas): cerca de un pliegue de la piel, dos vértices juntos de un
                            # mechón tienen sus puntos de la piel lejos uno del otro y una cara fina se daría la vuelta
                            # (N3, el pelo de la sien con tamano_ojo 0,5: 2 caras)
TOCA_PIEL = 0.01            # lo que se acerca a la piel a menos de esto la toca (como deteccion.RAIZ_ACCESORIO)
GRANDE = 3.0                # lo que toca la piel y se sale de su caja sigue a la cabeza si no mide más de tantas veces
                            # lo que mide ella (el sombrero de ala ancha de prueba, 2,2 anchos)...
DEBAJO = 0.5                # ... ni queda por debajo de ella más de esta parte de sus vértices (un cuerpo, ropa)
DIMINUTO_VERTICES = 16      # un trozo suelto diminuto tiene pocos vértices...
DIMINUTO = 0.05             # ... y no mide más de esto (O2: tripo_part_9, 4 vértices y 0,025 del alto)
DIMINUTOS_UNO_A_UNO = 3     # con más, un solo aviso para todos (pestañas sueltas, pecas: seguramente queridos)


def rigido(nombre, distancias, alto, n_trozos=1, delante_ojo=False, boca=False, cruza_boca=False):
    """¿Es rígido el accesorio ``nombre``? Por su nombre (BLANDOS o RIGIDOS; si dice las dos cosas, blando) o, sin él,
    por dónde está y cómo se apoya en la piel: lo que está delante de un ojo, lejos de él (``delante_ojo``, de
    ``delante_de_un_ojo``: unas lentes, una montura, una visera) o dentro de la boca, entre los dientes (``boca``, de
    ``en_la_boca``: un diente suelto), es rígido; uno de muchos trozos (más de ``deteccion.MUCHOS_TROZOS``: pelo,
    pestañas) o que toca la piel por encima y por debajo de la boca (``cruza_boca``, de ``cruza_la_boca``: una barba
    gruesa, de las mejillas al mentón) es blando, y si no, lo es si al menos PEGADO_BLANDO de sus vértices están a
    menos de CERCA_BLANDO·``alto`` de la piel (``distancias``, la de cada vértice): unas cejas o una barba van pegadas
    a ella; unas gafas, un sombrero o un cigarro solo la tocan en un sitio."""
    palabras = deteccion.palabras(nombre)
    if deteccion._es_palabra(palabras, BLANDOS):
        return False
    if deteccion._es_palabra(palabras, RIGIDOS) or delante_ojo or boca:
        return True
    if n_trozos > deteccion.MUCHOS_TROZOS or not distancias or cruza_boca:
        return False
    cerca = CERCA_BLANDO * alto
    return sum(1 for d in distancias if d <= cerca) < PEGADO_BLANDO * len(distancias)


def cruza_la_boca(alturas, distancias, alto, y_boca):
    """¿Toca la piel un accesorio por encima y por debajo de la línea de la boca (``y_boca``), lejos de ella? Lo que la
    toca (sus vértices a menos de TOCA_PIEL·``alto``; ``alturas``, la Y del mundo de cada uno, y ``distancias``, la de
    cada uno a la piel) tiene que llegar a más de CRUZA_BOCA·``alto`` de la línea por los dos lados, con al menos
    CRUZA_PARTE de ello a cada uno: una barba gruesa sin nombre toca las mejillas (la cabeza) y el mentón (la
    mandíbula), y con un solo peso, el de una o el de la otra, se despegaría de la piel al abrir la boca; un cigarro
    solo toca los labios y unas gafas o un sombrero, la cabeza. Sin ``y_boca``, no."""
    if y_boca is None:
        return False
    toca = [y for y, d in zip(alturas, distancias) if d <= TOCA_PIEL * alto]
    if not toca:
        return False
    margen = CRUZA_BOCA * alto
    arriba = sum(1 for y in toca if y >= y_boca + margen)
    abajo = sum(1 for y in toca if y <= y_boca - margen)
    return min(arriba, abajo) >= max(CRUZA_PARTE * len(toca), 1)


def _hacia_delante(o, a, b, c):
    """Dónde cruza el rayo hacia delante (+Z) desde ``o`` el triángulo ``a b c``: lo que avanza (puede ser negativo:
    detrás), o None si pasa por fuera."""
    d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
    if abs(d) <= 1e-12:  # el triángulo, de canto
        return None
    u = ((o[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (o[1] - a[1])) / d
    v = ((b[0] - a[0]) * (o[1] - a[1]) - (o[0] - a[0]) * (b[1] - a[1])) / d
    if u < 0.0 or v < 0.0 or u + v > 1.0:
        return None
    return a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2]) - o[2]


def _rodea(puntos, c, r, cerca, lejos):
    """¿Rodean el eje del ojo (centro ``c``, radio ``r``, mirando a +Z) los ``puntos`` que caen delante de él (entre
    ``cerca`` y ``lejos``) a RODEA_OJO radios de su eje, sin un hueco de más de RODEA_HUECO grados?"""
    angulos = []
    dentro, fuera = (RODEA_OJO[0] * r) ** 2, (RODEA_OJO[1] * r) ** 2
    for p in puntos:
        if cerca <= p[2] - c[2] <= lejos:
            dx, dy = p[0] - c[0], p[1] - c[1]
            if dentro <= dx * dx + dy * dy <= fuera:
                angulos.append(math.degrees(math.atan2(dy, dx)) % 360.0)
    if len(angulos) < 3:
        return False
    angulos.sort()
    huecos = [b - a for a, b in zip(angulos, angulos[1:])] + [angulos[0] + 360.0 - angulos[-1]]
    return max(huecos) <= RODEA_HUECO


def delante_de_un_ojo(puntos, caras, ojos):
    """¿Está una malla (``puntos`` del mundo y ``caras``) delante de algún ojo, lejos de él? ``ojos``: ``[(centro,
    radio)]``. Lo tapa (el rayo hacia delante desde su centro cruza alguna de sus caras entre 1 + DELANTE_OJO[0] y
    DELANTE_OJO[1] radios: unas lentes, un monóculo, una visera) o lo rodea a esa distancia (``_rodea``: una montura).
    Lo pegado al ojo (un brillo, una capa de sombra, unas pestañas) queda más cerca, y una ceja no lo tapa ni lo
    rodea."""
    for c, r in ojos:
        cerca, lejos = (1.0 + DELANTE_OJO[0]) * r, DELANTE_OJO[1] * r
        if _rodea(puntos, c, r, cerca, lejos):
            return True
        for cara in caras:
            if len(cara) < 3:
                continue
            xs = [puntos[v][0] for v in cara]
            ys = [puntos[v][1] for v in cara]
            if not (min(xs) <= c[0] <= max(xs) and min(ys) <= c[1] <= max(ys)):
                continue
            for k in range(1, len(cara) - 1):
                t = _hacia_delante(c, puntos[cara[0]], puntos[cara[k]], puntos[cara[k + 1]])
                if t is not None and cerca <= t <= lejos:
                    return True
    return False


def peso_rigido(cercanos, pesos, influencias, distancias, banda, principal):
    """Los pesos de un accesorio rígido: uno solo para toda la malla, la influencia de ``influencias`` (la cabeza y la
    mandíbula) que más pesa en su raíz, lo que toca la piel (sus vértices a menos de ``banda`` más lejos que el más
    pegado). ``cercanos`` y ``pesos`` como en ``deteccion.pesos_accesorio``; si empatan, ``principal``. Unas gafas
    van enteras con la cabeza, aunque pasen junto a los párpados; un cigarro, con la cabeza o con la mandíbula, sin
    partirse al abrir la boca. Devuelve ``{influencia: [peso por vértice]}`` como ``deteccion.pesos_accesorio``
    (``principal`` siempre, aunque sea a 0)."""
    usadas = [inf for inf in influencias if inf in pesos]
    total = {}
    if usadas and distancias:
        tope = min(distancias) + banda
        for (vertices, baricentricas), d in zip(cercanos, distancias):
            if d <= tope:
                for inf, w in deteccion._copiar_pesos(vertices, baricentricas, pesos, usadas, principal).items():
                    total[inf] = total.get(inf, 0.0) + w
    gana = principal
    for inf in usadas:
        if total.get(inf, 0.0) > total.get(gana, 0.0) + 1e-9:
            gana = inf
    return peso_unico(len(cercanos), gana, principal)


def peso_unico(n, influencia, principal):
    """Los pesos de ``n`` vértices que van enteros con ``influencia``, como los de ``peso_rigido`` (``principal``
    siempre, aunque sea a 0)."""
    salida = {principal: [1.0 if influencia == principal else 0.0] * n}
    if influencia != principal:
        salida[influencia] = [1.0] * n
    return salida


def en_la_boca(caja, arcadas, y_boca=None):
    """¿Está un accesorio de caja ``caja`` dentro de la boca, entre los dientes (un diente o una muela sueltos, un
    piercing de la lengua)? ``arcadas``: ``{pieza: caja}`` de ``dientes_sup`` y ``dientes_inf`` (las que haya). Lo
    está si su caja cabe en la de las arcadas juntas, con EN_LA_BOCA de lo que mide de holgura (por delante, hacia +Z,
    solo EN_LA_BOCA_DELANTE: un bigote o un piercing del labio quedan delante de los dientes); si no, None. Un trozo
    que sale de la boca (un cigarro, un lápiz de lado a lado) no cabe. Devuelve la arcada con la que va: la más cercana
    a su centro (si empatan, como cuando las dos son la misma malla, la de arriba si su centro queda por encima de la
    línea de la boca, ``y_boca``, o sin ella, de en medio de ellas). Pero si las arcadas no quedan cada una a su lado
    de la línea de la boca (``_a_su_lado``), se han reconocido mal (en N3 con las arcadas partidas en sus dientes, dos
    dientes de abajo) y va por la línea: con la de arriba si su centro queda por encima. Las muelas de abajo pueden
    quedar por encima de la línea (la mordida sube hacia atrás): con las arcadas bien reconocidas, manda la cercanía."""
    if not arcadas:
        return None
    bajo = [min(c[0][k] for c in arcadas.values()) for k in range(3)]
    alto = [max(c[1][k] for c in arcadas.values()) for k in range(3)]
    for k in range(3):
        mide = alto[k] - bajo[k]
        delante = (EN_LA_BOCA_DELANTE if k == 2 else EN_LA_BOCA) * mide
        if caja[0][k] < bajo[k] - EN_LA_BOCA * mide or caja[1][k] > alto[k] + delante:
            return None
    centro = [(caja[0][k] + caja[1][k]) / 2.0 for k in range(3)]
    if y_boca is not None and not _a_su_lado(arcadas, y_boca):
        return "dientes_sup" if centro[1] >= y_boca else "dientes_inf"
    lejos = {p: sum(max(c[0][k] - centro[k], 0.0, centro[k] - c[1][k]) ** 2 for k in range(3))
             for p, c in arcadas.items()}
    if len(lejos) == 2 and abs(lejos["dientes_sup"] - lejos["dientes_inf"]) <= 1e-12:
        medio = y_boca if y_boca is not None else sum((c[0][1] + c[1][1]) / 2.0 for c in arcadas.values()) / 2.0
        return "dientes_sup" if centro[1] >= medio else "dientes_inf"
    return min(sorted(lejos), key=lambda p: lejos[p])


def _a_su_lado(arcadas, y_boca):
    """¿Queda el centro de la arcada de arriba por encima de ``y_boca`` y el de la de abajo por debajo? (las que haya;
    si las dos son la misma malla, no se mira)."""
    if len(arcadas) == 2 and arcadas["dientes_sup"] == arcadas["dientes_inf"]:
        return True
    for pieza, c in arcadas.items():
        if ((c[0][1] + c[1][1]) / 2.0 >= y_boca) != (pieza == "dientes_sup"):
            return False
    return True


def acercamiento(d, cerca, lejos):
    """Cuánto sigue a la piel un vértice a ``d`` de ella: entero hasta ``cerca``, nada desde ``lejos`` y suave en medio
    (sin esquinas: un mechón que se aleja de la piel se dobla poco a poco)."""
    if d <= cerca:
        return 1.0
    if d >= lejos:
        return 0.0
    t = (lejos - d) / (lejos - cerca)
    return t * t * (3.0 - 2.0 * t)


def formas_accesorio(cercanos, distancias, formas_cabeza, cerca, lejos, matriz=None, minimo=0.0, caras=None,
                     exacto=0.0):
    """Las formas de la cabeza llevadas a un accesorio blando: ``{forma: (indices, deltas)}``. Cada vértice del
    accesorio se mueve como el punto de la piel más cercano en reposo (``cercanos``: los tres vértices de la cabeza de
    su triángulo y sus baricéntricas, como en ``deteccion.pesos_accesorio``), por lo que sigue a la piel según su
    distancia a ella (``distancias``; ``acercamiento`` con ``cerca`` y ``lejos``). Con ``caras`` (las del accesorio),
    lo que está a más de ``exacto`` de la piel se mueve con sus vecinos (``_con_los_vecinos``); su raíz, exacto.
    ``formas_cabeza`` es ``{forma: (indices, deltas)}`` de la cabeza; ``matriz`` (3×3, por filas), si se da, lleva
    cada delta ``d`` del espacio de la cabeza al del accesorio como en Maya, con el delta a la izquierda
    (``d·matriz``). Solo salen las formas que mueven algún vértice del accesorio más de ``minimo`` (en el espacio de la
    cabeza), y en cada una, esos vértices."""
    puntos_piel = {}  # vértice de la cabeza -> vértices del accesorio que lo usan
    de_vertice = []
    for v, ((vertices, baricentricas), d) in enumerate(zip(cercanos, distancias)):
        f = acercamiento(d, cerca, lejos)
        if f <= 0.0:
            de_vertice.append(None)
            continue
        b = [max(0.0, float(x)) for x in baricentricas]
        suma = sum(b)
        b = [x / suma for x in b] if suma > 1e-12 else [1.0 / len(b)] * len(b)
        de_vertice.append((tuple(vertices), b, f))
        for i in vertices:
            puntos_piel.setdefault(i, []).append(v)
    vecinos = _vecinos(caras, len(de_vertice)) if caras else None
    salida = {}
    minimo2 = minimo * minimo
    for nombre in sorted(formas_cabeza):
        indices, deltas = formas_cabeza[nombre]
        delta = {i: dl for i, dl in zip(indices, deltas) if i in puntos_piel}
        if not delta:
            continue
        mueve = {}
        for v in sorted({v for i in delta for v in puntos_piel[i]}):
            vertices, b, f = de_vertice[v]
            x = y = z = 0.0
            for i, w in zip(vertices, b):
                dl = delta.get(i)
                if dl is not None:
                    x += w * dl[0]
                    y += w * dl[1]
                    z += w * dl[2]
            mueve[v] = (f * x, f * y, f * z)
        if vecinos:
            mueve = _con_los_vecinos(mueve, vecinos, [x is not None for x in de_vertice], distancias, exacto,
                                     FORMAS_PASADAS)
        idx, dts = [], []
        for v in sorted(mueve):
            x, y, z = mueve[v]
            if x * x + y * y + z * z <= minimo2:
                continue
            if matriz is not None:
                x, y, z = (x * matriz[0][0] + y * matriz[1][0] + z * matriz[2][0],
                           x * matriz[0][1] + y * matriz[1][1] + z * matriz[2][1],
                           x * matriz[0][2] + y * matriz[1][2] + z * matriz[2][2])
            idx.append(v)
            dts.append((x, y, z))
        if idx:
            salida[nombre] = (idx, dts)
    return salida


def _vecinos(caras, n):
    """Los vecinos de cada uno de los ``n`` vértices de una malla de ``caras`` (por sus aristas)."""
    salida = [set() for _ in range(n)]
    for cara in caras:
        for a, b in zip(cara, list(cara[1:]) + [cara[0]]):
            if a != b and a < n and b < n:
                salida[a].add(b)
                salida[b].add(a)
    return salida


def _con_los_vecinos(mueve, vecinos, siguen, distancias, exacto, pasadas):
    """``mueve`` ({vértice: delta}) con cada vértice que sigue a la piel (``siguen``) a más de ``exacto`` de ella como
    la media del suyo y los de sus vecinos (0 los que no se mueven), ``pasadas`` veces; los de la raíz, como estaban.
    Dos vértices juntos se mueven casi igual aunque sus puntos de la piel más cercanos estén lejos (a los dos lados de
    un pliegue) y una cara fina no se da la vuelta."""
    for _ in range(pasadas):
        candidatos = set(mueve)
        for v in mueve:
            candidatos.update(u for u in vecinos[v] if siguen[u])
        nuevo = {}
        for v in sorted(candidatos):
            if distancias[v] <= exacto:
                if v in mueve:
                    nuevo[v] = mueve[v]
                continue
            x = y = z = 0.0
            grupo = [v] + sorted(vecinos[v])
            for u in grupo:
                dl = mueve.get(u)
                if dl is not None:
                    x += dl[0]
                    y += dl[1]
                    z += dl[2]
            n = float(len(grupo))
            nuevo[v] = (x / n, y / n, z / n)
        mueve = nuevo
    return mueve


def puede_seguir(cabeza, caja, puntos):
    """¿Puede seguir a la cabeza (de caja ``cabeza``) una malla que toca su piel aunque se salga de su caja ampliada
    (``deteccion.es_accesorio``), de caja ``caja`` y vértices ``puntos``? Sí si no mide más de GRANDE veces lo que mide
    la cabeza y no queda por debajo de ella más de DEBAJO de sus vértices: un sombrero de ala ancha o un cigarro que
    sale de la boca, sí; un cuerpo, ropa, un suelo o un decorado, no."""
    if not puntos:
        return False
    tam = max(cabeza[1][k] - cabeza[0][k] for k in range(3))
    if max(caja[1][k] - caja[0][k] for k in range(3)) > GRANDE * tam:
        return False
    return sum(1 for p in puntos if p[1] < cabeza[0][1]) <= DEBAJO * len(puntos)


def diminuto(puntos, alto):
    """¿Es un trozo suelto diminuto: pocos vértices (DIMINUTO_VERTICES como mucho) y no mide más de DIMINUTO·``alto``?
    Sigue a la cabeza, pero puede ser un resto del modelo (el cuadrado suelto del cuero cabelludo de O2)."""
    if not puntos or len(puntos) > DIMINUTO_VERTICES:
        return False
    return max(max(p[k] for p in puntos) - min(p[k] for p in puntos) for k in range(3)) <= DIMINUTO * alto
