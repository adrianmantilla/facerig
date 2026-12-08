"""Labios unidos: separarlos por la línea de la boca. No depende de Maya.

Muchas cabezas generadas o esculpidas traen la boca cerrada con los labios pegados: la piel pasa sin corte
del labio de arriba al de abajo. Así la mandíbula no puede abrir la boca sin arrastrar esa piel (el labio de
arriba parece estirarse hacia abajo). Aquí se busca, por la parte de delante de la cara, el camino de aristas
que sigue la línea entre los labios de comisura a comisura; se corta la malla por él (cada vértice del camino,
salvo las comisuras, se duplica para el labio de abajo) y se separan un poco los labios. Después FaceRig cose
el interior de la boca a ese borde y los cierra en reposo con «Cerrar labios», así que la cara se ve igual.

La línea sale de las guías (centro entre las de los labios, curva hasta las comisuras); por el centro se
afina con el punto más hondo entre los dos labios si la malla lo marca. Sin guías, se busca en la cara vista de
frente el pliegue horizontal más largo que pasa por el centro, entre los ojos y el cuello (``buscar_linea``):
la línea entre los labios es el pliegue más largo de la parte de abajo de la cara (el de debajo de la nariz y
el de encima de la barbilla son más cortos). Si la malla no lo marca, hay que poner las guías.
"""

import heapq
import math

from facerig import reparar

# cuánto se separan los labios al cortar (en D, en el centro; nada en las comisuras)
ABRIR = 0.02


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


def buscar_linea(m, ojos):
    """Sin guías: la línea entre los labios como el pliegue horizontal más largo de la parte de abajo de la
    cara que pasa por el centro. ``ojos``: ``{"L": (centro, radio), "R": ...}``. None si no lo hay claro."""
    if "L" not in ojos or "R" not in ojos:
        return None
    (_, y_suelo, _), _ = m.caja()
    (cl, rl), (cr, rr) = ojos["L"], ojos["R"]
    d = abs(cl[0] - cr[0])
    if d <= 0.0:
        return None
    y_ojo = (cl[1] + cr[1]) / 2.0
    paso = 0.03 * d
    x0, y0, y1 = -0.6 * d, y_suelo + 0.1 * (y_ojo - y_suelo), y_ojo - 0.6 * (rl + rr)
    z, nx, ny = relieve(m, x0, -x0, y0, y1, paso)
    umbral, tope = 0.004 * d, 0.03 * d

    def pliegue(i, j):  # cuánto se hunde (i, j) respecto a lo de arriba y lo de abajo; None en un corte
        a, b, c = z.get((i, j + 1)), z.get((i, j - 1)), z.get((i, j))
        if a is None or b is None or c is None or abs(a - b) > 4.0 * paso:
            return None
        return (a + b) / 2.0 - c

    medio = nx // 2
    mejor = None
    for j in range(1, ny - 1):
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
        fuerza = sum(min(pliegue(i, j), tope) for i in range(a, b + 1))
        if mejor is None or (largo, fuerza) > mejor[:2]:
            mejor = (largo, fuerza, j, a, b)
    if mejor is None or mejor[0] < 0.4 * d:
        return None
    largo, _, j, a, b = mejor
    y = y0 + j * paso
    media = max(abs(x0 + a * paso), abs(x0 + b * paso))
    z_c = z.get((medio, j), 0.0)
    return Linea(y, media, y, z_c)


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


def separar_labios(m, pos=None, ojos=None):
    """Todo junto: la línea (de las guías ``pos`` o, sin ellas, buscada con ``ojos``), afinada; camino;
    corte. Devuelve cuántos vértices se cortaron (0 si no se pudo)."""
    if pos is not None:
        linea = Linea.de_guias(pos)
        D = max(pos["L_ojo"][1] - linea.y_centro, 1e-3)
    else:
        linea = buscar_linea(m, ojos or {})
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
