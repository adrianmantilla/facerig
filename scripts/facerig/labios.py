"""Labios unidos: separarlos por la línea de la boca. No depende de Maya.

Muchas cabezas generadas o esculpidas traen la boca cerrada con los labios pegados: la piel pasa sin corte
del labio de arriba al de abajo. Así la mandíbula no puede abrir la boca sin arrastrar esa piel (el labio de
arriba parece estirarse hacia abajo). Aquí se busca, por la parte de delante de la cara, el camino de aristas
que sigue la línea entre los labios de comisura a comisura; se corta la malla por él (cada vértice del camino,
salvo las comisuras, se duplica para el labio de abajo) y se separan un poco los labios. Después FaceRig cose
el interior de la boca a ese borde y los cierra en reposo con «Cerrar labios», así que la cara se ve igual.

La línea sale de las guías (centro entre las de los labios, curva hasta las comisuras); por el centro se
afina con el punto más hondo entre los dos labios si la malla lo marca. Las guías solo valen si su línea cae en
la muesca entre los labios (en el perfil de delante) y, con dientes, a la altura del hueco entre los incisivos:
unas guías mal puestas (o colocadas por proporciones) abrirían una boca falsa en la barbilla o bajo la nariz.

Sin guías (o con guías que no valen), la línea se busca en la cara vista de frente (``buscar_linea``): con
dientes, el pliegue que pasa por el centro más cerca del hueco entre los incisivos (``hueco_incisivos``), y si
no hay pliegue, a la altura de ese hueco; sin dientes, el centro de la boca abierta en el perfil o, si está
cerrada, el pliegue más cerca de donde suele estar la boca (tan por debajo de la nariz como la nariz está por
debajo de los ojos). Si la malla no marca nada, hay que poner las guías.
"""

import heapq
import math

from facerig import reparar

# cuánto se separan los labios al cortar (en D, en el centro; nada en las comisuras)
ABRIR = 0.02

# hueco entre los incisivos: franja del centro de la arcada y lo de delante de ella (en anchos de la arcada; así no
# cuentan las muelas ni la encía de detrás)
FRANJA_INCISIVOS = 0.15
FONDO_INCISIVOS = 0.15
# con dientes, la línea de la boca se busca hasta tan lejos del hueco entre los incisivos (en D)
CERCA_DIENTES = 0.15
# las guías de los labios no valen si su línea queda más lejos que esto del hueco entre los incisivos (en D)
GUIAS_DIENTES = 0.1
# boca abierta: lo que se ve de frente queda tan por detrás de los labios (en D)
HONDO = 0.15
# media anchura de la boca cuando no se ve el pliegue (en D; las comisuras suelen estar a 0,27-0,36 D)
MEDIA_BOCA = 0.33


class Linea(object):
    """La línea entre los labios: parábola por el centro y las comisuras (``x -> y``)."""

    def __init__(self, y_centro, media, y_comisura, z):
        self.y_centro = y_centro
        self.media = max(abs(media), 1e-3)
        self.y_comisura = y_comisura
        self.z = z

    @classmethod
    def de_guias(cls, pos):
        sup, inf, com = pos["C_labio_sup"], pos["C_labio_inf"], pos["L_comisura"]
        return cls((sup[1] + inf[1]) / 2.0, abs(com[0]), com[1], max(sup[2], inf[2]))

    def y(self, x):
        u = min(abs(x) / self.media, 1.0)
        return self.y_centro + (self.y_comisura - self.y_centro) * u * u


def relieve(m, x0, x1, y0, y1, paso, valida=None):
    """La cara vista de frente: ``{(i, j): z}`` de lo más adelantado de la piel en una rejilla de ``paso``
    desde (x0, y0) hasta (x1, y1)."""
    valida = valida or m.piel
    P = m.puntos
    nx, ny = int((x1 - x0) / paso) + 1, int((y1 - y0) / paso) + 1
    z = {}
    for f, c in enumerate(m.caras):
        if not valida(f):
            continue
        for k in range(1, len(c) - 1):
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = P[c[0]], P[c[k]], P[c[k + 1]]
            i0 = max(int(math.ceil((min(ax, bx, cx) - x0) / paso)), 0)
            i1 = min(int(math.floor((max(ax, bx, cx) - x0) / paso)), nx - 1)
            j0 = max(int(math.ceil((min(ay, by, cy) - y0) / paso)), 0)
            j1 = min(int(math.floor((max(ay, by, cy) - y0) / paso)), ny - 1)
            if i1 < i0 or j1 < j0:
                continue
            det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(det) < 1e-12:
                continue
            for j in range(j0, j1 + 1):
                y = y0 + j * paso
                for i in range(i0, i1 + 1):
                    x = x0 + i * paso
                    l1 = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / det
                    l2 = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / det
                    l3 = 1.0 - l1 - l2
                    if l1 < -1e-9 or l2 < -1e-9 or l3 < -1e-9:
                        continue
                    zz = l1 * az + l2 * bz + l3 * cz
                    if zz > z.get((i, j), -1e30):
                        z[(i, j)] = zz
    return z, nx, ny


def hueco_incisivos(sup, inf):
    """Altura del hueco entre los dientes de arriba y los de abajo: a medio camino entre lo más bajo de los
    incisivos de arriba y lo más alto de los de abajo (en la franja del centro de la arcada, solo lo de delante).

    ``sup``, ``inf``: puntos de cada arcada. None si falta alguna o no están una encima de la otra."""
    if not sup or not inf:
        return None
    ancho = max(max(p[0] for p in pts) - min(p[0] for p in pts) for pts in (sup, inf))
    if ancho <= 0.0:
        return None
    bordes = []
    for pts, arriba in ((sup, True), (inf, False)):
        cx = (max(p[0] for p in pts) + min(p[0] for p in pts)) / 2.0
        franja = [p for p in pts if abs(p[0] - cx) < FRANJA_INCISIVOS * ancho]
        if not franja:
            return None
        z_delante = max(p[2] for p in franja)
        delante = [p for p in franja if p[2] >= z_delante - FONDO_INCISIVOS * ancho]
        bordes.append(min(p[1] for p in delante) if arriba else max(p[1] for p in delante))
    y = (bordes[0] + bordes[1]) / 2.0
    medio_sup = sum(p[1] for p in sup) / len(sup)
    medio_inf = sum(p[1] for p in inf) / len(inf)
    if not medio_inf < y < medio_sup:  # arcadas cambiadas o una sola pieza con las dos
        return None
    return y


def _ojos(ojos):
    """``(altura de los ojos, separación)`` o None."""
    if not ojos or "L" not in ojos or "R" not in ojos:
        return None
    (cl, _), (cr, _) = ojos["L"], ojos["R"]
    d = abs(cl[0] - cr[0])
    if d <= 0.0:
        return None
    return (cl[1] + cr[1]) / 2.0, d


def perfil(m, y0, y1, paso, x=0.0, valida=None):
    """La cara vista de frente en la columna ``x``: ``[(y, z)]`` de abajo arriba, con z lo más adelantado de la
    piel (None donde no hay piel)."""
    z, _, ny = relieve(m, x, x, y0, y1, paso, valida)
    return [(y0 + j * paso, z.get((0, j))) for j in range(ny)]


def _hondura(pf, j, alcance):
    """Cuánto queda la fila ``j`` del perfil por detrás de lo más adelantado de encima y de debajo (hasta
    ``alcance`` filas). None si falta un lado; una fila sin piel cuenta como muy honda."""
    arriba = [z for _, z in pf[j + 1:j + 1 + alcance] if z is not None]
    abajo = [z for _, z in pf[max(j - alcance, 0):j] if z is not None]
    if not arriba or not abajo:
        return None
    z = pf[j][1]
    return min(max(arriba), max(abajo)) - (z if z is not None else -1e30)


def nariz_perfil(m, ojos):
    """Altura de la punta de la nariz: lo más adelantado del perfil del centro por debajo de los ojos. None sin
    los dos ojos."""
    ref = _ojos(ojos)
    if ref is None:
        return None
    y_ojo, d = ref
    pf = [(y, z) for y, z in perfil(m, y_ojo - 0.9 * d, y_ojo - 0.2 * d, 0.01 * d) if z is not None]
    return max(pf, key=lambda a: a[1])[0] if pf else None


def boca_abierta(m, ojos):
    """Sin dientes: la altura de la boca abierta en el perfil del centro, entre la nariz y la barbilla (el centro
    del tramo en el que lo que se ve de frente queda muy por detrás de los labios). None si no la hay."""
    ref = _ojos(ojos)
    y_nariz = nariz_perfil(m, ojos)
    if ref is None or y_nariz is None:
        return None
    y_ojo, d = ref
    D = 2.0 * (y_ojo - y_nariz)  # la nariz suele quedar a medio camino entre los ojos y la boca
    if D <= 0.0:
        return None
    paso = 0.01 * D
    pf = perfil(m, y_nariz - 1.2 * D, y_nariz - 0.05 * D, paso)
    alcance = int(round(0.25 * D / paso))
    hondas = [j for j in range(len(pf)) if (_hondura(pf, j, alcance) or 0.0) > HONDO * D]
    tramos = []
    for j in hondas:
        if tramos and j == tramos[-1][1] + 1:
            tramos[-1][1] = j
        else:
            tramos.append([j, j])
    if not tramos:
        return None
    objetivo = y_nariz - 0.5 * D
    a, b = min(tramos, key=lambda t: abs((pf[t[0]][0] + pf[t[1]][0]) / 2.0 - objetivo))
    return (pf[a][0] + pf[b][0]) / 2.0


def buscar_linea(m, ojos, y_dientes=None):
    """Sin guías: la línea entre los labios, un pliegue horizontal de la cara vista de frente que pasa por el
    centro. ``ojos``: ``{"L": (centro, radio), "R": ...}``.

    Con ``y_dientes`` (el hueco entre los incisivos, ``hueco_incisivos``) se busca cerca de él (``CERCA_DIENTES``)
    y gana el pliegue más cercano (el largo solo desempata); si no hay ninguno, la línea va a esa altura. Sin
    dientes vale lo mismo con el centro de la boca abierta (``boca_abierta``); con la boca cerrada, el pliegue
    más cercano a donde suele estar la boca (tan por debajo de la nariz como la nariz por debajo de los ojos).
    None si no lo hay claro."""
    ref = _ojos(ojos)
    if ref is None:
        return None
    y_ojo, d = ref
    (cl, rl), (cr, rr) = ojos["L"], ojos["R"]
    ancla = y_dientes if y_dientes is not None else boca_abierta(m, ojos)
    if ancla is not None and y_ojo - ancla <= 0.0:
        ancla = None
    paso = 0.03 * d
    x0 = -0.6 * d
    if ancla is not None:
        D0 = y_ojo - ancla
        y0, y1 = ancla - CERCA_DIENTES * D0 - paso, ancla + CERCA_DIENTES * D0 + paso
        objetivo, minimo = ancla, 0.2 * d
    else:
        (_, y_suelo, _), _ = m.caja()
        y0, y1 = y_suelo + 0.1 * (y_ojo - y_suelo), y_ojo - 0.6 * (rl + rr)
        y_nariz = nariz_perfil(m, ojos)
        objetivo = 2.0 * y_nariz - y_ojo if y_nariz is not None else None
        minimo = 0.4 * d
    z, nx, ny = relieve(m, x0, -x0, y0, y1, paso)
    umbral, tope = 0.004 * d, 0.03 * d

    def pliegue(i, j):  # cuánto se hunde (i, j) respecto a lo de arriba y lo de abajo; None en un corte
        a, b, c = z.get((i, j + 1)), z.get((i, j - 1)), z.get((i, j))
        if a is None or b is None or c is None or abs(a - b) > 4.0 * paso:
            return None
        return (a + b) / 2.0 - c

    medio = nx // 2
    filas = []  # (j, largo, fuerza, a, b) de cada fila con pliegue por el centro
    for j in range(1, ny - 1):
        if ancla is not None and abs(y0 + j * paso - ancla) > CERCA_DIENTES * D0:
            continue
        hondo = [(pliegue(i, j) or -1.0) > umbral for i in range(nx)]
        inicio = next((i for i in sorted(range(nx), key=lambda i: abs(i - medio)) if abs(i - medio) <= 3 and hondo[i]),
                      None)
        if inicio is None:
            continue
        a = b = inicio
        while a > 0 and hondo[a - 1]:
            a -= 1
        while b < nx - 1 and hondo[b + 1]:
            b += 1
        largo = (b - a + 1) * paso
        if largo >= minimo:
            filas.append((j, largo, sum(min(pliegue(i, j), tope) for i in range(a, b + 1)), a, b))
    if objetivo is None:
        mejor = max(filas, key=lambda f: (f[1], f[2])) if filas else None
    else:
        # filas seguidas son el mismo pliegue: de cada uno, su fila más honda; gana el más cercano
        pliegues = []
        for f in filas:
            if pliegues and f[0] == pliegues[-1][-1][0] + 1:
                pliegues[-1].append(f)
            else:
                pliegues.append([f])
        candidatos = [max(p, key=lambda f: (f[2], f[1])) for p in pliegues]
        mejor = min(candidatos, key=lambda f: (round(abs(y0 + f[0] * paso - objetivo) / paso), -f[1])) \
            if candidatos else None
    if mejor is None:
        if ancla is None:
            return None
        j = int(round((ancla - y0) / paso))
        zs = [z[(i, k)] for i in range(medio - 1, medio + 2) for k in (j - 1, j, j + 1) if (i, k) in z]
        return Linea(ancla, MEDIA_BOCA * D0, ancla, max(zs) if zs else 0.0)
    j, largo, _, a, b = mejor
    y = y0 + j * paso
    media = max(abs(x0 + a * paso), abs(x0 + b * paso))
    z_c = z.get((medio, j), 0.0)
    return Linea(y, media, y, z_c)


def linea_valida(m, linea, D, y_dientes=None):
    """Si se puede cortar por ``linea``: en el centro cae en una muesca del perfil de delante (entre dos labios)
    y, con ``y_dientes``, a menos de ``GUIAS_DIENTES`` del hueco entre los incisivos."""
    if y_dientes is not None and abs(linea.y_centro - y_dientes) > GUIAS_DIENTES * D:
        return False
    paso = 0.01 * D
    pf = perfil(m, linea.y_centro - 0.25 * D, linea.y_centro + 0.25 * D, paso)
    alcance = int(round(0.2 * D / paso))
    for j, (y, z) in enumerate(pf):
        if z is None or abs(y - linea.y_centro) > 0.05 * D:
            continue
        h = _hondura(pf, j, alcance)
        if h is not None and h >= 0.005 * D:
            return True
    return False


def _corte_borde(borde, x):
    """Dónde cruza el bucle ``borde`` la vertical ``x``: ``(y de arriba, y de abajo, z más adelantada)`` o None."""
    ys, zs = [], []
    n = len(borde)
    for k in range(n):
        a, b = borde[k], borde[(k + 1) % n]
        if a[0] == b[0] or (a[0] - x) * (b[0] - x) > 0.0:
            continue
        t = (x - a[0]) / (b[0] - a[0])
        ys.append(a[1] + t * (b[1] - a[1]))
        zs.append(a[2] + t * (b[2] - a[2]))
    if len(ys) < 2:
        return None
    return max(ys), min(ys), max(zs)


def comisura(borde, D, frente, paso=0.01):
    """La comisura izquierda (+X) de una boca con borde: la esquina de la silueta de los labios vista de frente.

    ``borde``: puntos del bucle del borde de la boca; ``frente(x, y)``: z de lo primero de la piel que se ve de
    frente en (x, y) (sin el interior de la boca), o None. Desde el centro hacia fuera, por el medio del hueco
    entre los labios, la comisura está donde lo que se ve deja de quedar hondo (``HONDO``): más allá, el borde
    sigue metido detrás de la piel. Va en esa piel si queda a menos de ``HONDO`` por delante del borde. Si de
    frente no se ve la boca abierta, el extremo del borde (con la misma regla para ponerlo en la piel)."""
    if len(borde) < 3:
        return None
    extremo = max(borde, key=lambda p: p[0])
    if extremo[0] <= 0.0:
        return None

    def en_la_piel(x, y, z_borde):
        z = frente(x, y)
        return (x, y, z if z is not None and 0.0 <= z - z_borde <= HONDO * D else z_borde)

    def hondo(x):
        c = _corte_borde(borde, x)
        if c is None:
            return None
        y = (c[0] + c[1]) / 2.0
        z = frente(x, y)
        return z is None or z < c[2] - HONDO * D, y, c[2]

    centro = hondo(0.0)
    if centro is None or not centro[0]:
        return en_la_piel(extremo[0], extremo[1], extremo[2])
    x = 0.0
    avance = max(paso * D, extremo[0] / 500.0)  # con una D absurda (ojos a la altura de la boca), pocos rayos
    while True:
        x += avance
        if x >= extremo[0]:
            break
        h = hondo(x)
        if h is None:
            break
        if not h[0]:
            return en_la_piel(x, h[1], h[2])
    return en_la_piel(extremo[0], extremo[1], extremo[2])


def _vecinos(m, valida):
    g = {}
    for f, c in enumerate(m.caras):
        if not valida(f):
            continue
        n = len(c)
        for k in range(n):
            a, b = c[k], c[(k + 1) % n]
            g.setdefault(a, set()).add(b)
            g.setdefault(b, set()).add(a)
    return g


def frente(m, D, valida=None):
    """Vértices de la piel que se ven de frente (no los tapa otra piel más adelantada en el mismo sitio)."""
    valida = valida or m.piel
    celda = 0.03 * D
    tabla = {}
    vertices = {v for f, c in enumerate(m.caras) if valida(f) for v in c}
    for v in vertices:
        x, y, z = m.puntos[v]
        k = (int(math.floor(x / celda)), int(math.floor(y / celda)))
        if z > tabla.get(k, -1e30):
            tabla[k] = z
    salida = set()
    for v in vertices:
        x, y, z = m.puntos[v]
        cx, cy = int(math.floor(x / celda)), int(math.floor(y / celda))
        tope = max(tabla.get((cx + i, cy + j), -1e30) for i in (-1, 0, 1) for j in (-1, 0, 1))
        if z >= tope - 0.08 * D:
            salida.add(v)
    return salida


def afinar(m, linea, D, delante=None):
    """Mueve el centro de la línea al punto más hondo entre los labios (en la línea media), si la malla lo
    marca claramente. Devuelve la línea (nueva o la misma)."""
    delante = delante if delante is not None else frente(m, D)
    banda = 0.08 * D
    franja = 0.25 * linea.media
    puntos = [m.puntos[v] for v in delante
              if abs(m.puntos[v][0]) < franja and abs(m.puntos[v][1] - linea.y_centro) < 2.0 * banda]
    if len(puntos) < 6:
        return linea
    paso = banda / 4.0
    perfil = {}
    for x, y, z in puntos:
        k = int(math.floor((y - linea.y_centro) / paso))
        perfil[k] = max(perfil.get(k, -1e30), z)
    ks = sorted(perfil)
    centrales = [k for k in ks if abs(k * paso) <= banda]
    if not centrales:
        return linea
    k_hondo = min(centrales, key=lambda k: perfil[k])
    arriba = [perfil[k] for k in ks if k > k_hondo]
    abajo = [perfil[k] for k in ks if k < k_hondo]
    if not arriba or not abajo:
        return linea
    marca = min(max(arriba), max(abajo)) - perfil[k_hondo]
    if marca < 0.01 * D:  # sin hondonada clara entre los labios: se queda la de las guías
        return linea
    return Linea(linea.y_centro + (k_hondo + 0.5) * paso, linea.media, linea.y_comisura, linea.z)


def camino(m, linea, D, delante=None):
    """Camino de aristas de comisura a comisura por la línea entre los labios (lista de vértices, de la
    comisura derecha a la izquierda), o None si no lo encuentra."""
    delante = delante if delante is not None else frente(m, D)
    g = _vecinos(m, m.piel)
    borde = set()
    for (a, b), fs in reparar.aristas(m, m.piel).items():
        if len(fs) != 2:
            borde.update((a, b))
    banda = 0.15 * D
    P = m.puntos

    def dentro(v):
        x, y, _ = P[v]
        return abs(x) <= 1.15 * linea.media and abs(y - linea.y(x)) <= banda

    validos = {v for v in delante if v in g and dentro(v)}
    if len(validos) < 4:
        return None

    def esquina(signo):
        objetivo = (signo * linea.media, linea.y_comisura)
        return min(validos, key=lambda v: (P[v][0] - objetivo[0]) ** 2 + (P[v][1] - objetivo[1]) ** 2)

    inicio, fin = esquina(-1.0), esquina(1.0)
    if inicio == fin:
        return None
    paso_libre = validos - borde
    paso_libre.update((inicio, fin))

    def coste(a, b):
        largo = math.dist(P[a], P[b])
        mx, my = (P[a][0] + P[b][0]) / 2.0, (P[a][1] + P[b][1]) / 2.0
        dy = (my - linea.y(mx)) / banda
        return largo * (1.0 + 40.0 * dy * dy)

    dist = {inicio: 0.0}
    previo = {}
    cola = [(0.0, inicio)]
    while cola:
        d, v = heapq.heappop(cola)
        if v == fin:
            break
        if d > dist.get(v, float("inf")):
            continue
        for w in g[v]:
            if w not in paso_libre:
                continue
            nd = d + coste(v, w)
            if nd < dist.get(w, float("inf")):
                dist[w] = nd
                previo[w] = v
                heapq.heappush(cola, (nd, w))
    if fin not in previo:
        return None
    salida = [fin]
    while salida[-1] != inicio:
        salida.append(previo[salida[-1]])
    salida.reverse()
    return salida if len(salida) >= 3 else None


def alisar(m, ruta, linea, fuerza=0.75, vueltas=4):
    """Acerca a la línea (en altura) los vértices del camino, que en una malla de triángulos va en zigzag. Si
    al moverlo se daría la vuelta alguna cara vecina, se mueve menos. Devuelve cuántos se movieron."""
    caras_de = {}
    for f, c in enumerate(m.caras):
        for v in c:
            caras_de.setdefault(v, []).append(f)
    movidos = 0
    for v in ruta[1:-1]:
        antes = {f: reparar._normal_cara(m, m.caras[f]) for f in caras_de.get(v, [])}
        p = m.puntos[v]
        dy = fuerza * (linea.y(p[0]) - p[1])
        for _ in range(vueltas):
            m.puntos[v] = (p[0], p[1] + dy, p[2])
            if all(_sigue(reparar._normal_cara(m, m.caras[f]), n) for f, n in antes.items()):
                break
            dy *= 0.5
        else:
            m.puntos[v] = p
            continue
        movidos += 1
    return movidos


def _sigue(ahora, antes):
    """La cara no se ha dado la vuelta ni se ha quedado sin área."""
    if antes is None:
        return True
    return ahora is not None and ahora[0] * antes[0] + ahora[1] * antes[1] + ahora[2] * antes[2] > 0.3


def _abanicos(m, v, prohibidas, caras_v):
    """Grupos de caras alrededor de ``v`` unidas por aristas que salen de ``v`` (sin cruzar las aristas
    hacia ``prohibidas``)."""
    por_arista = {}
    for f in caras_v:
        c = m.caras[f]
        k = c.index(v)
        for w in (c[k - 1], c[(k + 1) % len(c)]):
            if w not in prohibidas:
                por_arista.setdefault(w, []).append(f)
    union = {f: f for f in caras_v}

    def raiz(f):
        while union[f] != f:
            union[f] = union[union[f]]
            f = union[f]
        return f

    for fs in por_arista.values():
        for f in fs[1:]:
            union[raiz(f)] = raiz(fs[0])
    grupos = {}
    for f in caras_v:
        grupos.setdefault(raiz(f), []).append(f)
    return list(grupos.values())


def separar(m, ruta, linea, D, abrir=ABRIR):
    """Corta la malla por ``ruta`` (de ``camino``) y separa los labios. Devuelve ``(arriba, abajo)``: los
    vértices del borde nuevo de cada labio (sin las comisuras), o None si no se pudo cortar."""
    por_vertice = {}
    for f, c in enumerate(m.caras):
        if m.piel(f):
            for v in c:
                por_vertice.setdefault(v, []).append(f)
    P = m.puntos
    planes = []
    for j in range(1, len(ruta) - 1):
        v, a, b = ruta[j], ruta[j - 1], ruta[j + 1]
        grupos = _abanicos(m, v, {a, b}, por_vertice.get(v, []))
        if len(grupos) != 2:
            return None

        def altura(grupo):
            total = 0.0
            for f in grupo:
                c = m.caras[f]
                cx = sum(P[w][0] for w in c) / len(c)
                cy = sum(P[w][1] for w in c) / len(c)
                total += cy - linea.y(cx)
            return total / len(grupo)

        grupos.sort(key=altura)
        planes.append((v, grupos[0]))  # el grupo de abajo se queda con un vértice nuevo
    arriba, abajo = [], []
    for v, grupo in planes:
        nuevo = m.anadir_punto(P[v])
        for f in grupo:
            m.caras[f] = [nuevo if w == v else w for w in m.caras[f]]
        arriba.append(v)
        abajo.append(nuevo)
    if m.con_uv:
        reparar.separar_uv(m)
    if abrir > 0.0:
        _abrir(m, arriba, abajo, linea, D, abrir)
    return arriba, abajo


def _abrir(m, arriba, abajo, linea, D, abrir):
    """Separa los labios: el borde de arriba sube y el de abajo baja (la mitad cada uno), con su piel de
    alrededor (por la piel, ya cortada) un poco menos."""
    g = _vecinos(m, m.piel)
    radio = 0.06 * D
    P = list(m.puntos)
    for borde, signo in ((arriba, 1.0), (abajo, -1.0)):
        cerca = {}
        cola = [(0.0, v, v) for v in borde]
        heapq.heapify(cola)
        while cola:
            d, v, origen = heapq.heappop(cola)
            if v in cerca:
                continue
            cerca[v] = (d, origen)
            for w in g.get(v, ()):
                if w not in cerca:
                    nd = d + math.dist(P[v], P[w])
                    if nd <= radio:
                        heapq.heappush(cola, (nd, w, origen))
        for v, (d, origen) in cerca.items():
            x = P[origen][0]
            u = min(abs(x) / linea.media, 1.0)
            dy = signo * 0.5 * abrir * D * (1.0 - u * u) * (1.0 - d / radio) ** 2
            p = m.puntos[v]
            m.puntos[v] = (p[0], p[1] + dy, p[2])


def separar_labios(m, pos=None, ojos=None, y_dientes=None):
    """Todo junto: la línea (de las guías ``pos``; si no valen, ``linea_valida``, buscada con ``ojos`` y
    ``y_dientes``), afinada; camino; corte. Devuelve cuántos vértices se cortaron (0 si no se pudo).

    Las guías solo se descartan con los dientes: entonces hay una línea buena junto a ellos. Sin dientes, unos
    labios lisos (sin muesca) con las guías bien puestas acabarían cortados por otro pliegue (la barbilla) o sin
    cortar; las guías son lo mejor que hay."""
    linea = None
    if pos is not None:
        linea = Linea.de_guias(pos)
        D = max(pos["L_ojo"][1] - linea.y_centro, 1e-3)
        if y_dientes is not None and not linea_valida(m, linea, D, y_dientes):
            linea = None
    if linea is None:
        linea = buscar_linea(m, ojos or {}, y_dientes)
        if linea is None:
            return 0
        y_ojo = sum(c[1] for c, _ in ojos.values()) / len(ojos)
        D = max(y_ojo - linea.y_centro, 1e-3)
    delante = frente(m, D)
    linea = afinar(m, linea, D, delante)
    ruta = camino(m, linea, D, delante)
    if not ruta:
        return 0
    alisar(m, ruta, linea)
    hecho = separar(m, ruta, linea, D)
    return len(hecho[0]) if hecho else 0
