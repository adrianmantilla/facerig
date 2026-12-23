"""Arreglos de la malla de la cabeza que cambian su topología. No depende de Maya.

Pensado para cabezas generadas (imagen → 3D) o escaneadas, que suelen traer caras sobrantes
(aristas con tres caras), agujeros pequeños, topología asimétrica, ojos que atraviesan los
párpados y una boca sin interior.

Todo trabaja sobre ``Malla``: puntos, caras (listas de índices de vértice), coordenadas UV
(``uvs`` y ``caras_uv``, o ``None`` si no tiene), material y etiqueta de cada cara. Las etiquetas
marcan las caras que añade FaceRig por dentro: ``"boca"`` (interior de la boca) y ``"cuenca"``
(el párpado por dentro, hasta el ojo). Esas caras no cuentan al buscar los bordes de la boca y
los párpados, que siguen siendo los mismos.

La parte de Maya (``reparar_maya``) lee la malla, llama a estas funciones y la vuelve a escribir.
"""

import math
from collections import deque

from facerig import comprobaciones

BOCA, CUENCA = "boca", "cuenca"
MATERIAL_BOCA = "boca_interior"

# párpado: distancia mínima de la piel al centro del ojo, en radios del ojo (con holgura para que el
# párpado, al girar alrededor del ojo, no se meta dentro de él)
HOLGURA_OJO = 1.02
# la cuenca cierra el hueco entre el párpado y el ojo un poco por dentro de la superficie del ojo
RADIO_CUENCA = 0.95


class Malla(object):
    def __init__(self, puntos, caras, uvs=None, caras_uv=None, materiales=None, etiquetas=None):
        self.puntos = [tuple(float(c) for c in p) for p in puntos]
        self.caras = [list(c) for c in caras]
        self.uvs = [tuple(float(c) for c in u) for u in (uvs or [])]
        self.caras_uv = [list(c) if c is not None else None for c in caras_uv] if caras_uv is not None else None
        n = len(self.caras)
        self.materiales = list(materiales) if materiales is not None else [None] * n
        self.etiquetas = list(etiquetas) if etiquetas is not None else [None] * n

    def copiar(self):
        return Malla(self.puntos, self.caras, self.uvs, self.caras_uv, self.materiales, self.etiquetas)

    @property
    def con_uv(self):
        return self.caras_uv is not None

    def anadir_punto(self, p):
        self.puntos.append(tuple(float(c) for c in p))
        return len(self.puntos) - 1

    def anadir_uv(self, uv):
        self.uvs.append(tuple(float(c) for c in uv))
        return len(self.uvs) - 1

    def anadir_cara(self, vertices, uvs=None, material=None, etiqueta=None):
        self.caras.append(list(vertices))
        if self.con_uv:
            self.caras_uv.append(list(uvs) if uvs is not None and None not in uvs else None)
        self.materiales.append(material)
        self.etiquetas.append(etiqueta)
        return len(self.caras) - 1

    def quitar_caras(self, quitar):
        quitar = set(quitar)
        quedan = [i for i in range(len(self.caras)) if i not in quitar]
        self.caras = [self.caras[i] for i in quedan]
        if self.con_uv:
            self.caras_uv = [self.caras_uv[i] for i in quedan]
        self.materiales = [self.materiales[i] for i in quedan]
        self.etiquetas = [self.etiquetas[i] for i in quedan]
        self.compactar()

    def compactar(self):
        """Quita los vértices y las UV que no usa ninguna cara (y renumera)."""
        usados = sorted({v for c in self.caras for v in c})
        if len(usados) != len(self.puntos):
            nuevo = {v: i for i, v in enumerate(usados)}
            self.puntos = [self.puntos[v] for v in usados]
            self.caras = [[nuevo[v] for v in c] for c in self.caras]
        if self.con_uv:
            usados = sorted({u for c in self.caras_uv if c for u in c})
            if len(usados) != len(self.uvs):
                nuevo = {u: i for i, u in enumerate(usados)}
                self.uvs = [self.uvs[u] for u in usados]
                self.caras_uv = [[nuevo[u] for u in c] if c else None for c in self.caras_uv]

    def piel(self, i):
        """La cara ``i`` es de la piel (no es de lo que FaceRig añade por dentro)."""
        return self.etiquetas[i] is None

    def caja(self):
        xs, ys, zs = zip(*self.puntos)
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


# --- aristas y bordes ------------------------------------------------------------------------------

def _clave(a, b):
    return (a, b) if a < b else (b, a)


def aristas(m, valida=None):
    """``{(a, b): [caras]}`` con a < b, solo de las caras para las que ``valida(i)`` es cierto."""
    salida = {}
    for fi, c in enumerate(m.caras):
        if valida is not None and not valida(fi):
            continue
        n = len(c)
        for k in range(n):
            salida.setdefault(_clave(c[k], c[(k + 1) % n]), []).append(fi)
    return salida


def _area(m, c):
    p0 = m.puntos[c[0]]
    sx = sy = sz = 0.0
    for k in range(1, len(c) - 1):
        a, b = m.puntos[c[k]], m.puntos[c[k + 1]]
        u = (a[0] - p0[0], a[1] - p0[1], a[2] - p0[2])
        v = (b[0] - p0[0], b[1] - p0[1], b[2] - p0[2])
        sx += u[1] * v[2] - u[2] * v[1]
        sy += u[2] * v[0] - u[0] * v[2]
        sz += u[0] * v[1] - u[1] * v[0]
    return 0.5 * math.sqrt(sx * sx + sy * sy + sz * sz)


def _normal_cara(m, c):
    """Normal unitaria de una cara (Newell), o None si no tiene área."""
    nx = ny = nz = 0.0
    n = len(c)
    for k in range(n):
        a, b = m.puntos[c[k]], m.puntos[c[(k + 1) % n]]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    largo = math.sqrt(nx * nx + ny * ny + nz * nz)
    return (nx / largo, ny / largo, nz / largo) if largo > 1e-12 else None


def pliegues(m, limite=-0.95):
    """Aristas de la piel entre dos caras dobladas una sobre otra (sus normales casi opuestas). En las
    mallas generadas son arrugas diminutas; Maya no puede suavizarlas y se quedan como aristas duras."""
    normales = [_normal_cara(m, c) for c in m.caras]
    salida = []
    for e, fs in aristas(m, m.piel).items():
        if len(fs) != 2:
            continue
        a, b = normales[fs[0]], normales[fs[1]]
        if a is None or b is None or a[0] * b[0] + a[1] * b[1] + a[2] * b[2] < limite:
            salida.append(e)
    return salida


def desplegar(m, limite=-0.95, vueltas=10, rondas=3):
    """Quita las arrugas de caras dobladas una sobre otra. Primero alisa sus vértices (cada uno a la media
    de sus vecinos); si alguna sigue doblada, quita sus dos caras, tapa el hueco y vuelve a alisar. No toca
    los bordes. Devuelve cuántas arrugas había."""
    al_principio = len(pliegues(m, limite))
    for _ in range(rondas):
        if not pliegues(m, limite):
            break
        vecinos = {}
        for c in m.caras:
            n = len(c)
            for k in range(n):
                vecinos.setdefault(c[k], set()).update((c[k - 1], c[(k + 1) % n]))
        # quietos: los bordes y lo que toca el interior de la boca o las cuencas (bordes de labios y párpados)
        borde = {v for e, fs in aristas(m).items() if len(fs) == 1 for v in e}
        borde |= {v for i, c in enumerate(m.caras) if not m.piel(i) for v in c}
        for _ in range(vueltas):
            malas = pliegues(m, limite)
            if not malas:
                return al_principio
            ec = aristas(m, m.piel)
            mover = {v for e in malas for f in ec[e] for v in m.caras[f] if v not in borde}
            nuevos = {v: tuple(sum(m.puntos[w][k] for w in vecinos[v]) / len(vecinos[v]) for k in range(3))
                      for v in mover}
            for v, p in nuevos.items():
                m.puntos[v] = p
        # las que no se despliegan: fuera sus caras y se tapa el hueco (si no tocan un borde)
        ec = aristas(m, m.piel)
        quitar = set()
        for e in pliegues(m, limite):
            fs = ec[e]
            if not any(v in borde for f in fs for v in m.caras[f]):
                quitar.update(fs)
        if not quitar:
            break
        tocadas = {tuple(m.puntos[v]) for f in quitar for v in m.caras[f]}  # quitar_caras renumera
        m.quitar_caras(sorted(quitar))
        ec = aristas(m, m.piel)
        for ciclo in ciclos_borde(m, m.piel):
            if len(ciclo) <= 16 and any(tuple(m.puntos[v]) in tocadas for v in ciclo) and cerrado(ec, ciclo):
                tapar(m, ciclo)
        quitar_solapas(m)  # tapar junto a una cara que se queda puede doblar una sobre otra
    return al_principio


def vertices_solapa(m):
    """Vértices de dentro de la malla con solo dos caras: una se dobla sobre la otra (comparten las dos
    aristas del vértice). Salen al tapar un hueco junto a una cara que se queda. Maya no los ve raros, pero
    Unfold sí: al triangular, la diagonal de una cae sobre una arista de la otra («non-manifold UVs»)."""
    caras_v, borde = {}, set()
    for f, c in enumerate(m.caras):
        for v in c:
            caras_v.setdefault(v, []).append(f)
    for e, fs in aristas(m).items():
        if len(fs) == 1:
            borde.update(e)
    return sorted(v for v, fs in caras_v.items() if len(fs) == 2 and v not in borde)


def quitar_solapas(m):
    """Quita los vértices de ``vertices_solapa``: la cara doblada desaparece y la otra pierde ese vértice
    (con su UV). No mueve nada más. Devuelve cuántos quitó."""
    total = 0
    for _ in range(5):  # al quitar uno puede quedar otro igual al lado
        solapas = set(vertices_solapa(m))
        if not solapas:
            break
        quitar = []
        for f, c in enumerate(m.caras):
            if solapas.isdisjoint(c):
                continue
            quedan = [k for k, v in enumerate(c) if v not in solapas]
            if len(quedan) < 3:
                quitar.append(f)
                continue
            m.caras[f] = [c[k] for k in quedan]
            if m.con_uv and m.caras_uv[f]:
                m.caras_uv[f] = [m.caras_uv[f][k] for k in quedan]
        m.quitar_caras(quitar)
        total += len(solapas)
    return total


def no_manifold(m, valida=None):
    """Aristas con más de dos caras."""
    return [e for e, fs in aristas(m, valida).items() if len(fs) > 2]


# una hoja colgada es como mucho esta parte de las caras de la malla (o HOJA_MIN_CARAS, si es más)
HOJA_MAX = 0.01
HOJA_MIN_CARAS = 20


def hojas_colgadas(m, maximo=HOJA_MAX):
    """Caras de las «hojas» que cuelgan de una línea de la piel: trozos unidos por aristas de dos caras que solo se
    tocan con el resto por aristas con más de dos caras (y bordes). En las mallas generadas el filo del párpado puede
    venir hecho aparte y pegado así, con las caras al revés que la piel. Solo cuentan los trozos pequeños (como mucho
    ``maximo`` de las caras) que, quitados enteros, dejan cada una de esas aristas con dos caras bien orientadas (una
    en cada sentido). Quitar solo las caras sueltas de la línea (lo que haría ``caras_sobrantes`` cara a cara) dejaría
    la hoja colgando, con agujeritos en la línea y unas caras al revés que ningún ciclo de borde rodea."""
    sentido = {}
    for f, c in enumerate(m.caras):
        n = len(c)
        for k in range(n):
            a, b = c[k], c[(k + 1) % n]
            sentido.setdefault(_clave(a, b), []).append((f, a < b))
    exceso = {e: l for e, l in sentido.items() if len(l) > 2}
    if not exceso:
        return []
    padre = list(range(len(m.caras)))

    def raiz(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    for l in sentido.values():
        if len(l) == 2:
            a, b = raiz(l[0][0]), raiz(l[1][0])
            if a != b:
                padre[a] = b
    trozos = {}
    for f in range(len(m.caras)):
        trozos.setdefault(raiz(f), []).append(f)
    toca = {}
    for e, l in exceso.items():
        for f, _ in l:
            toca.setdefault(raiz(f), set()).add(e)
    tope = max(HOJA_MIN_CARAS, maximo * len(m.caras))
    quitadas = set()
    for r in sorted(toca, key=lambda r: (len(trozos[r]), r)):
        caras = trozos[r]
        if len(caras) > tope or len(caras) * 2 > len(m.caras):
            continue
        dentro = set(caras)
        bien = True
        for e in toca[r]:
            quedan = [s for f, s in exceso[e] if f not in dentro and f not in quitadas]
            if len(quedan) != 2 or quedan[0] == quedan[1]:
                bien = False
                break
        if bien:
            quitadas |= dentro
    return sorted(quitadas)


def caras_sobrantes(m):
    """Caras que sobran para que ninguna arista tenga más de dos (las «aletas» de las mallas generadas).

    Primero las hojas colgadas enteras (``hojas_colgadas``); después va quitando la cara que toca más aristas con
    exceso; a igualdad, la de menos lados y menos área.
    """
    quitar = hojas_colgadas(m)
    vivas = set(range(len(m.caras))) - set(quitar)
    while True:
        ec = aristas(m, lambda i: i in vivas)
        malas = [e for e, fs in ec.items() if len(fs) > 2]
        if not malas:
            return quitar
        cuenta = {}
        for e in malas:
            for f in ec[e]:
                cuenta[f] = cuenta.get(f, 0) + 1
        f = max(sorted(cuenta), key=lambda f: (cuenta[f], -len(m.caras[f]), -_area(m, m.caras[f])))
        vivas.discard(f)
        quitar.append(f)


def ciclos_borde(m, valida=None):
    """Bucles de borde, cada uno como lista ordenada de vértices.

    El orden es el contrario al de las caras vecinas: una cara con los vértices en ese orden tapa el
    hueco con la misma orientación que la piel. Donde dos bucles se tocan en un vértice (en «pajarita»)
    se separan, empezando por el más corto.
    """
    ec = aristas(m, valida)
    sale = {}
    for fi, c in enumerate(m.caras):
        if valida is not None and not valida(fi):
            continue
        n = len(c)
        for k in range(n):
            a, b = c[k], c[(k + 1) % n]
            if len(ec[_clave(a, b)]) == 1:
                sale.setdefault(b, []).append(a)
    usadas = set()

    def libres(v):
        return [w for w in sale.get(v, ()) if (v, w) not in usadas]

    def volver(desde, hasta):
        """Camino más corto por aristas libres de ``desde`` a ``hasta`` (lista que acaba en ``hasta``)."""
        previo = {desde: None}
        cola = deque([desde])
        while cola:
            x = cola.popleft()
            for y in libres(x):
                if y == hasta:
                    camino = [x]
                    while previo[camino[-1]] is not None:
                        camino.append(previo[camino[-1]])
                    return camino[::-1] + [hasta]
                if y not in previo:
                    previo[y] = x
                    cola.append(y)
        return None

    ciclos = []
    while True:
        dobles = [v for v in sorted(sale) if len(libres(v)) > 1]
        if not dobles:
            break
        v = dobles[0]
        mejor = None
        for w in libres(v):
            usadas.add((v, w))
            camino = volver(w, v)
            usadas.discard((v, w))
            if camino is not None and (mejor is None or len(camino) < len(mejor)):
                mejor = [v] + camino[:-1]
        if mejor is None:  # no debería pasar: se descarta una arista para no quedarse en bucle
            usadas.add((v, libres(v)[0]))
            continue
        for k in range(len(mejor)):
            usadas.add((mejor[k], mejor[(k + 1) % len(mejor)]))
        ciclos.append(mejor)
    for v in sorted(sale):
        while libres(v):
            ciclo, x = [v], v
            while True:
                siguientes = libres(x)
                if not siguientes:
                    break
                y = siguientes[0]
                usadas.add((x, y))
                if y == v:
                    break
                ciclo.append(y)
                x = y
            if len(ciclo) >= 3:
                ciclos.append(ciclo)
    return ciclos


def reconocer(m, ojos=None, y_dientes=None):
    """Bordes de la piel reconocidos: ``(rasgos, ciclos, indices)``.

    ``rasgos`` es lo que da ``comprobaciones.reconocer_bordes`` (``y_dientes``: altura del hueco entre los
    incisivos, si se sabe); ``indices`` dice qué ciclo es cada cosa:
    ``{"boca": i, "cuello": i, "L": i, "R": i, "agujeros": [i, ...]}``.
    """
    ciclos = ciclos_borde(m, m.piel)
    listas = [[m.puntos[v] for v in c] for c in ciclos]
    rasgos = comprobaciones.reconocer_bordes(listas, m.caja(), ojos, m.puntos, y_dientes)
    return rasgos, ciclos, rasgos.pop("indices")


def vertices_pajarita(m, valida=None):
    """Vértices de borde por los que pasa más de un bucle (cuatro o más aristas de borde)."""
    ec = aristas(m, valida)
    cuenta = {}
    for (a, b), fs in ec.items():
        if len(fs) == 1:
            cuenta[a] = cuenta.get(a, 0) + 1
            cuenta[b] = cuenta.get(b, 0) + 1
    return [v for v, n in cuenta.items() if n > 2]


def _abanicos(m, v, caras_v, ec):
    """Grupos de caras alrededor de ``v`` unidas por aristas que salen de ``v``."""
    vecinas = {f: set() for f in caras_v}
    for f in caras_v:
        c = m.caras[f]
        k = c.index(v)
        for w in (c[k - 1], c[(k + 1) % len(c)]):
            for g in ec.get(_clave(v, w), ()):
                if g != f and g in vecinas:
                    vecinas[f].add(g)
    grupos, vistas = [], set()
    for f in caras_v:
        if f in vistas:
            continue
        grupo, pila = [], [f]
        vistas.add(f)
        while pila:
            g = pila.pop()
            grupo.append(g)
            for h in vecinas[g]:
                if h not in vistas:
                    vistas.add(h)
                    pila.append(h)
        grupos.append(grupo)
    return grupos


def vertices_pellizco(m):
    """Vértices en los que se tocan dos trozos de superficie (dos abanicos de caras que solo comparten
    ese vértice), también en un borde: un trozo cerrado pegado al borde del párpado, o dos agujeros que se
    tocan en un punto. Maya los marca como no-manifold y no puede suavizar sus normales."""
    ec = aristas(m)
    por_vertice = {}
    for fi, c in enumerate(m.caras):
        for v in c:
            por_vertice.setdefault(v, []).append(fi)
    return {v: grupos for v, fs in por_vertice.items()
            for grupos in [_abanicos(m, v, fs, ec)] if len(grupos) > 1}


def separar_pellizcos(m):
    """Da a cada abanico de un vértice pellizcado su propio vértice, un poco metido hacia su abanico para
    que no queden dos puntos en el mismo sitio. Devuelve cuántos vértices se separaron."""
    pellizcos = vertices_pellizco(m)
    for v, grupos in sorted(pellizcos.items()):
        p = m.puntos[v]
        grupos = sorted(grupos, key=len, reverse=True)
        for n, grupo in enumerate(grupos):
            vecinos = {w for f in grupo for w in m.caras[f] if w != v}
            centro = [sum(m.puntos[w][k] for w in vecinos) / len(vecinos) for k in range(3)]
            nuevo = tuple(p[k] + 0.05 * (centro[k] - p[k]) for k in range(3))
            if n == 0:
                m.puntos[v] = nuevo
                continue
            iv = m.anadir_punto(nuevo)
            for f in grupo:
                m.caras[f] = [iv if w == v else w for w in m.caras[f]]
    return len(pellizcos)


# --- UV ------------------------------------------------------------------------------------------

def _grupos_uv(m):
    """Esquinas (cara, k) agrupadas como Maya entiende una UV: de un solo vértice y de un abanico unido
    por aristas cuyas dos caras tienen las mismas UV en los dos extremos. ``{uv: [grupo, ...]}``."""
    padre = {}

    def raiz(a):
        while padre[a] != a:
            padre[a] = padre[padre[a]]
            a = padre[a]
        return a

    lado = {}
    for f, (c, cu) in enumerate(zip(m.caras, m.caras_uv)):
        if not cu:
            continue
        n = len(c)
        for k in range(n):
            padre[(f, k)] = (f, k)
        for k in range(n):
            j = (k + 1) % n
            a, b, ua, ub = c[k], c[j], cu[k], cu[j]
            clave = (a, ua, b, ub) if a < b else (b, ub, a, ua)
            lado.setdefault(clave, []).append((f, k, j))
    for caras in lado.values():
        if len(caras) != 2:
            continue
        (f, k, j), (g, i, h) = caras
        # se unen las esquinas del mismo vértice de las dos caras de la arista
        en_g = {m.caras[g][i]: (g, i), m.caras[g][h]: (g, h)}
        for x in ((f, k), (f, j)):
            rx, ry = raiz(x), raiz(en_g[m.caras[f][x[1]]])
            if rx != ry:
                padre[rx] = ry
    grupos = {}
    for (f, k) in padre:
        grupos.setdefault((m.caras_uv[f][k], m.caras[f][k], raiz((f, k))), []).append((f, k))
    salida = {}
    for (u, _, _), esquinas in sorted(grupos.items()):
        salida.setdefault(u, []).append(esquinas)
    return salida


def caras_uv_diagonal(m):
    """Caras de 4 o más lados con una diagonal que ya es una arista de UV de otra cara (pasa junto a una
    solapa, ver ``vertices_solapa``). Unfold triangula la malla y ahí le salen aristas con tres caras."""
    if not m.con_uv:
        return []
    lados = set()
    for cu in m.caras_uv:
        if cu:
            for k in range(len(cu)):
                lados.add(_clave(cu[k], cu[(k + 1) % len(cu)]))
    salida = []
    for f, cu in enumerate(m.caras_uv):
        n = len(cu) if cu else 0
        if n >= 4 and any(_clave(cu[i], cu[j]) in lados
                          for i in range(n) for j in range(i + 2, n) if not (i == 0 and j == n - 1)):
            salida.append(f)
    return salida


def uv_no_manifold(m):
    """Cuántas UV son de más de un vértice o de más de un abanico, más las caras de ``caras_uv_diagonal``
    (Maya: «non-manifold UVs», y Unfold no funciona)."""
    if not m.con_uv:
        return 0
    return sum(1 for grupos in _grupos_uv(m).values() if len(grupos) > 1) + len(caras_uv_diagonal(m))


def separar_uv(m):
    """Da una UV propia (en el mismo sitio) a cada grupo de esquinas que compartía una UV con otro vértice o
    con otro abanico, y suelta en el mapa (UV propias) las caras de ``caras_uv_diagonal``. No mueve
    ninguna UV ni cambia la malla. Devuelve cuántas UV nuevas hizo."""
    if not m.con_uv:
        return 0
    nuevas = 0
    # primero las caras sueltas: al quitarlas de un abanico de UV abierto, puede partirse en dos
    for f in caras_uv_diagonal(m):
        m.caras_uv[f] = [m.anadir_uv(m.uvs[u]) for u in m.caras_uv[f]]
        nuevas += len(m.caras_uv[f])
    for u, grupos in _grupos_uv(m).items():
        for esquinas in grupos[1:]:
            nueva = m.anadir_uv(m.uvs[u])
            for f, k in esquinas:
                m.caras_uv[f][k] = nueva
            nuevas += 1
    return nuevas


# --- tapar agujeros --------------------------------------------------------------------------------

def _uv_y_material_del_borde(m, ciclo, valida=None):
    """Para cada vértice del ciclo, su UV en la cara vecina (la de la arista que sale de él), y el
    material de la primera cara vecina."""
    ec = aristas(m, valida)
    uvs, material = [], None
    n = len(ciclo)
    for k in range(n):
        a, b = ciclo[k], ciclo[(k + 1) % n]
        fs = ec.get(_clave(a, b)) or []
        uv = None
        if fs:
            f = fs[0]
            if material is None:
                material = m.materiales[f]
            if m.con_uv and m.caras_uv[f]:
                uv = m.caras_uv[f][m.caras[f].index(a)]
        uvs.append(uv)
    return uvs, material


def cerrado(ec, ciclo):
    """El ciclo da la vuelta entera por aristas de borde de ``ec`` (lo que da ``aristas``), también del último
    vértice al primero. Con caras al revés junto a un borde, ``ciclos_borde`` puede dar un trozo de camino que no
    vuelve al principio: taparlo haría un abanico por encima de la piel y un agujero en la arista que se inventa."""
    n = len(ciclo)
    return n >= 3 and all(len(ec.get(_clave(ciclo[k], ciclo[(k + 1) % n]), ())) == 1 for k in range(n))


def tapar(m, ciclo, etiqueta=None):
    """Tapa un agujero: una cara si tiene 3 o 4 lados; si no, un abanico de triángulos desde el centro."""
    uvs, material = _uv_y_material_del_borde(m, ciclo, m.piel)
    n = len(ciclo)
    if n <= 4:
        return [m.anadir_cara(ciclo, uvs, material, etiqueta)]
    c = [sum(m.puntos[v][k] for v in ciclo) / n for k in range(3)]
    ic = m.anadir_punto(c)
    uc = None
    if m.con_uv and None not in uvs:
        uc = m.anadir_uv([sum(m.uvs[u][k] for u in uvs) / n for k in range(2)])
    caras = []
    for k in range(n):
        j = (k + 1) % n
        caras.append(m.anadir_cara([ciclo[k], ciclo[j], ic], [uvs[k], uvs[j], uc], material, etiqueta))
    return caras


def arreglar_agujeros(m, ojos=None, max_puntos=comprobaciones.MAX_PUNTOS_AGUJERO, y_dientes=None):
    """Quita las caras sobrantes, tapa los agujeros pequeños (y los que tocan otro borde en un vértice) y
    separa los vértices pellizcados.

    Al final quita las arrugas (caras dobladas una sobre otra) y los vértices con solo dos caras (solapas).
    No toca la boca, los párpados ni el cuello (ni, con ``y_dientes``, un borde del centro de la cara a la altura
    de los dientes: puede ser la boca).
    Devuelve ``(caras quitadas, agujeros tapados, vértices separados, arrugas, solapas)``.
    """
    sobrantes = caras_sobrantes(m)
    if sobrantes:
        m.quitar_caras(sobrantes)
    tapados = separados = 0
    # al tapar se pueden separar pajaritas nuevas, y al separar un pellizco junto al párpado puede quedar un
    # agujerito suelto: unas pocas vueltas de las dos cosas bastan
    for _ in range(6):
        _, ciclos, indices = reconocer(m, ojos, y_dientes)
        guardar = {indices.get(k) for k in ("boca", "cuello", "L", "R")} | set(indices.get("protegidos", ()))
        ec = aristas(m, m.piel)
        hechos = 0
        for i, ciclo in enumerate(ciclos):
            if i in guardar or len(ciclo) > max_puntos or not cerrado(ec, ciclo):
                continue
            tapar(m, ciclo)
            hechos += 1
        tapados += hechos
        nuevos = separar_pellizcos(m)
        separados += nuevos
        if not hechos and not nuevos:
            break
    arrugas = desplegar(m)
    return len(sobrantes), tapados, separados, arrugas, quitar_solapas(m)


# --- simetría --------------------------------------------------------------------------------------

def simetrizar(m, lado=1.0, tol=None):
    """Malla nueva: la mitad del lado ``lado`` (1 = +X, la izquierda del personaje) y su reflejo.

    Las caras que cruzan X = 0 se cortan; las UV del corte se interpolan y la mitad reflejada usa las
    mismas UV (la textura queda en espejo). Los polígonos de más de cuatro lados que deja el corte se
    pasan a triángulos.
    """
    (x0, y0, z0), (x1, y1, z1) = m.caja()
    if tol is None:
        tol = 1e-5 * max(x1 - x0, y1 - y0, z1 - z0)
    s = 1.0 if lado >= 0 else -1.0
    puntos = list(m.puntos)
    uvs = list(m.uvs)
    corte_v, corte_uv = {}, {}

    def punto_corte(a, b):
        clave = _clave(a, b)
        if clave not in corte_v:
            pa, pb = puntos[clave[0]], puntos[clave[1]]
            t = pa[0] / (pa[0] - pb[0])
            puntos.append((0.0, pa[1] + t * (pb[1] - pa[1]), pa[2] + t * (pb[2] - pa[2])))
            corte_v[clave] = len(puntos) - 1
        return corte_v[clave]

    def uv_corte(a, b, ua, ub):
        clave = (_clave(a, b), _clave(ua, ub))
        if clave not in corte_uv:
            pa, pb = puntos[a], puntos[b]
            t = pa[0] / (pa[0] - pb[0])
            uvs.append((uvs[ua][0] + t * (uvs[ub][0] - uvs[ua][0]), uvs[ua][1] + t * (uvs[ub][1] - uvs[ua][1])))
            corte_uv[clave] = len(uvs) - 1
        return corte_uv[clave]

    caras, caras_uv, materiales, etiquetas = [], [], [], []
    for fi, c in enumerate(m.caras):
        cu = m.caras_uv[fi] if m.con_uv else None
        xs = [s * m.puntos[v][0] for v in c]
        if all(x <= tol for x in xs) and not all(abs(x) <= tol for x in xs):
            continue
        if all(x >= -tol for x in xs):
            nueva, nueva_uv = list(c), list(cu) if cu else None
        else:
            nueva, nueva_uv = [], [] if cu else None
            n = len(c)
            for k in range(n):
                j = (k + 1) % n
                a, b, xa, xb = c[k], c[j], xs[k], xs[j]
                if xa >= -tol:
                    nueva.append(a)
                    if cu:
                        nueva_uv.append(cu[k])
                if (xa > tol and xb < -tol) or (xa < -tol and xb > tol):
                    nueva.append(punto_corte(a, b))
                    if cu:
                        nueva_uv.append(uv_corte(a, b, cu[k], cu[j]))
            if len(nueva) < 3:
                continue
        caras.append(nueva)
        caras_uv.append(nueva_uv)
        materiales.append(m.materiales[fi])
        etiquetas.append(m.etiquetas[fi])
    # vértices del corte exactamente en X = 0
    for i, p in enumerate(puntos):
        if abs(p[0]) <= tol:
            puntos[i] = (0.0, p[1], p[2])
    mitad = Malla(puntos, caras, uvs, caras_uv if m.con_uv else None, materiales, etiquetas)
    mitad.compactar()
    # reflejo
    n_p = len(mitad.puntos)
    espejo = {}
    for i in range(n_p):
        p = mitad.puntos[i]
        if p[0] == 0.0:
            espejo[i] = i
        else:
            espejo[i] = mitad.anadir_punto((-p[0], p[1], p[2]))
    for fi in range(len(mitad.caras)):
        c = mitad.caras[fi]
        if all(mitad.puntos[v][0] == 0.0 for v in c):
            continue  # cara sobre el propio plano: no se duplica
        cu = mitad.caras_uv[fi] if mitad.con_uv else None
        mitad.anadir_cara([espejo[v] for v in reversed(c)], list(reversed(cu)) if cu else None,
                          mitad.materiales[fi], mitad.etiquetas[fi])
    quitar_solapas(mitad)  # una cara con dos aristas en X = 0 y su reflejo quedarían una sobre otra
    _triangular_ngons(mitad)
    return mitad


def _triangular_ngons(m):
    """Pasa a triángulos (en abanico) los polígonos de más de cuatro lados: se quitan y sus triángulos van al final.
    Sin renumerar entre medias (``Malla.quitar_caras`` compacta): si un vértice o una UV solo los usaba el polígono
    (en un borde, o un punto del corte), los triángulos se quedarían con los números de antes: vértices equivocados y,
    los últimos, fuera de la malla (con CABEZA_3D_DEMO girada -4° en Y, Maya se caía al escribirla)."""
    nuevas = []
    for fi, c in enumerate(m.caras):
        if len(c) <= 4:
            continue
        cu = m.caras_uv[fi] if m.con_uv else None
        for k in range(1, len(c) - 1):
            nuevas.append(([c[0], c[k], c[k + 1]], [cu[0], cu[k], cu[k + 1]] if cu else None,
                           m.materiales[fi], m.etiquetas[fi]))
    if nuevas:
        quedan = [i for i, c in enumerate(m.caras) if len(c) <= 4]
        m.caras = [m.caras[i] for i in quedan]
        if m.con_uv:
            m.caras_uv = [m.caras_uv[i] for i in quedan]
        m.materiales = [m.materiales[i] for i in quedan]
        m.etiquetas = [m.etiquetas[i] for i in quedan]
        for c, cu, mat, et in nuevas:
            m.anadir_cara(c, cu, mat, et)
        m.compactar()


def simetria(m, tol=None):
    """Fracción de vértices con pareja exacta en espejo."""
    (x0, y0, z0), (x1, y1, z1) = m.caja()
    if tol is None:
        tol = 1e-4 * max(x1 - x0, y1 - y0, z1 - z0)
    conj = set()
    for p in m.puntos:
        conj.add((round(p[0] / tol), round(p[1] / tol), round(p[2] / tol)))
    pareja = sum(1 for p in m.puntos if (round(-p[0] / tol), round(p[1] / tol), round(p[2] / tol)) in conj)
    return pareja / float(max(len(m.puntos), 1))


# --- centrar: el plano de simetría de la propia cabeza ---------------------------------------------

# (lo que se hace según el plano, centrar o parar, lo decide ``comprobaciones``)
# para ajustar el plano basta una muestra de los vértices
MUESTRA_PLANO = 1500


def _norma(v):
    largo = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / largo, v[1] / largo, v[2] / largo) if largo > 1e-12 else None


def _punto_plano(p, n):
    return p[0] * n[0] + p[1] * n[1] + p[2] * n[2]


def _cruz(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def reflejar(p, plano):
    """El reflejo de ``p`` en ``plano`` (``(normal, d)``: los puntos con normal·p = d)."""
    n, d = plano
    k = 2.0 * (_punto_plano(p, n) - d)
    return (p[0] - k * n[0], p[1] - k * n[1], p[2] - k * n[2])


def _rejilla(puntos):
    from facerig import espejo
    return espejo.Rejilla(puntos, espejo._tamano_celda(puntos))


def _rejilla_fina(puntos, tolerancia):
    from facerig import espejo
    return espejo.rejilla_fina(puntos, tolerancia)


def normales_vertices(puntos, caras):
    """La normal de cada vértice: la suma de las de sus caras (la de cada cara por Newell, que ya pesa su área), o
    (0, 0, 0) si no está en ninguna."""
    suma = [[0.0, 0.0, 0.0] for _ in puntos]
    for cara in caras:
        nx = ny = nz = 0.0
        for k in range(len(cara)):
            a, b = puntos[cara[k]], puntos[cara[(k + 1) % len(cara)]]
            nx += (a[1] - b[1]) * (a[2] + b[2])
            ny += (a[2] - b[2]) * (a[0] + b[0])
            nz += (a[0] - b[0]) * (a[1] + b[1])
        for v in cara:
            acum = suma[v]
            acum[0] += nx
            acum[1] += ny
            acum[2] += nz
    return [_norma(n) or (0.0, 0.0, 0.0) for n in suma]


class _NormalesLocales(object):
    """Sin caras: la normal de un vértice por los que tiene alrededor (la dirección en que menos se reparten), a
    medida que se pide."""

    def __init__(self, puntos, rejilla, radio):
        self.puntos, self.rejilla, self.radio = puntos, rejilla, radio
        self.hechas = {}

    def __getitem__(self, i):
        if i not in self.hechas:
            self.hechas[i] = self._calcular(i)
        return self.hechas[i]

    def _calcular(self, i):
        p, r2 = self.puntos[i], self.radio * self.radio
        cerca = []
        anillos = int(math.ceil(self.radio / self.rejilla.celda))
        cx, cy, cz = self.rejilla._clave(p)
        for dx in range(-anillos, anillos + 1):
            for dy in range(-anillos, anillos + 1):
                for dz in range(-anillos, anillos + 1):
                    for j in self.rejilla.celdas.get((cx + dx, cy + dy, cz + dz), ()):
                        q = self.puntos[j]
                        if (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2 <= r2:
                            cerca.append(q)
        if len(cerca) < 3:
            return (0.0, 0.0, 0.0)
        m = [sum(q[k] for q in cerca) / len(cerca) for k in range(3)]
        c = [[sum((q[a] - m[a]) * (q[b] - m[b]) for q in cerca) for b in range(3)] for a in range(3)]
        e1 = _eje_mayor(c, (1.0, 0.0, 0.0) if c[0][0] >= max(c[1][1], c[2][2]) else
                        ((0.0, 1.0, 0.0) if c[1][1] >= c[2][2] else (0.0, 0.0, 1.0)))
        traza = c[0][0] + c[1][1] + c[2][2]
        l1 = sum(e1[a] * c[a][b] * e1[b] for a in range(3) for b in range(3))
        c2 = [[c[a][b] - l1 * e1[a] * e1[b] for b in range(3)] for a in range(3)]
        prueba = _norma(_cruz(e1, (0.0, 0.0, 1.0) if abs(e1[2]) < 0.9 else (1.0, 0.0, 0.0)))
        e2 = _eje_mayor(c2, prueba)
        n = _norma(_cruz(e1, e2))
        return n if n is not None and traza > 0 else (0.0, 0.0, 0.0)


def _eje_mayor(m, inicial):
    """El vector propio de la matriz simétrica ``m`` (3×3) de valor mayor, empezando por ``inicial`` (y con su
    sentido)."""
    v = inicial
    for _ in range(100):
        w = _norma([m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2] for i in range(3)])
        if w is None:
            return inicial
        if _punto_plano(w, v) < 0:
            w = (-w[0], -w[1], -w[2])
        if _punto_plano(w, v) > 1.0 - 1e-15:
            return w
        v = w
    return v


def _a_la_superficie(r, q, m, hueco):
    """Lo que se aparta ``r`` de la superficie junto al vértice ``q`` (normal ``m``): lo que queda por encima o por
    debajo de su plano tangente y, si cae más lejos que ``hueco`` a lo largo de la superficie, lo que pasa."""
    dx, dy, dz = r[0] - q[0], r[1] - q[1], r[2] - q[2]
    normal = dx * m[0] + dy * m[1] + dz * m[2]
    lejos = max(math.sqrt(max(dx * dx + dy * dy + dz * dz - normal * normal, 0.0)) - hueco, 0.0)
    return math.sqrt(normal * normal + lejos * lejos)


class _Superficie(object):
    """Los vértices de la cabeza como superficie: el más cercano a un punto (``rejilla``; ``fina`` cerca) y lo que
    se aparta el punto de la superficie allí (``distancia``), por la normal del vértice."""

    def __init__(self, puntos, caras=None, tolerancia=None):
        self.puntos = puntos
        self.rejilla = _rejilla(puntos)
        self.fina = _rejilla_fina(puntos, tolerancia) if tolerancia else None
        self.hueco = espaciado(puntos, self.rejilla)
        self.normales = normales_vertices(puntos, caras) if caras else \
            _NormalesLocales(puntos, self.rejilla, 2.5 * max(self.hueco, 1e-9))

    def cercano(self, p, hasta):
        buscar = self.fina if self.fina is not None and hasta <= 4.0 * self.fina.celda else self.rejilla
        return buscar.cercano(p, max_anillos=40, hasta=hasta)

    def distancia(self, r, hasta):
        """(vértice, distancia a la superficie) del punto ``r``, o (-1, ``hasta``) si no hay ninguno a menos de
        ``hasta``."""
        i, _ = self.cercano(r, hasta)
        if i < 0:
            return -1, hasta
        return i, min(_a_la_superficie(r, self.puntos[i], self.normales[i], self.hueco), hasta)


def ajustar_plano(puntos, plano, superficie=None, muestra=MUESTRA_PLANO, vueltas=40):
    """Lleva ``plano`` (``(normal, d)``, cerca del plano de simetría de ``puntos``) al plano de simetría: cada vuelta
    refleja una muestra de los puntos, busca el vértice más cercano a cada reflejo y gira y mueve el plano lo que
    mejor deja los reflejos sobre la superficie (en el plano tangente de esos vértices: así no importa que los vértices
    de un lado no tengan pareja exacta en el otro), sin las parejas que peor casan (de lo que no es simétrico).
    Devuelve ``(normal, d)``; la normal va hacia el mismo lado que la de partida."""
    sup = superficie or _Superficie(puntos)
    paso = max(1, len(puntos) // max(muestra, 1))
    elegidos = puntos[::paso]
    n, d = _norma(plano[0]), plano[1]
    proy = [_punto_plano(p, n) for p in elegidos]
    tam = max(max(proy) - min(proy), 1e-9)
    radio = max(0.1 * tam, 4.0 * sup.hueco)
    # el plano pasa por el punto del plano más cercano al centro de la muestra (gira alrededor de él)
    m_ = [sum(p[k] for p in elegidos) / len(elegidos) for k in range(3)]
    for _ in range(vueltas):
        dist = _punto_plano(m_, n) - d
        c = (m_[0] - dist * n[0], m_[1] - dist * n[1], m_[2] - dist * n[2])
        u = _norma(_cruz(n, (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (0.0, 0.0, 1.0)))
        v = _cruz(n, u)
        filas = []
        for p in elegidos:
            pt = (p[0] - c[0], p[1] - c[1], p[2] - c[2])
            s = _punto_plano(pt, n)
            r = (p[0] - 2.0 * s * n[0], p[1] - 2.0 * s * n[1], p[2] - 2.0 * s * n[2])
            i, _ = sup.cercano(r, radio)
            if i < 0:
                continue
            q, m = puntos[i], sup.normales[i]
            mn = _punto_plano(m, n)
            resto = (r[0] - q[0]) * m[0] + (r[1] - q[1]) * m[1] + (r[2] - q[2]) * m[2]
            filas.append((abs(resto) + max(math.dist(r, q) - sup.hueco, 0.0), resto,
                          (-2.0 * _punto_plano(pt, u) * mn - 2.0 * s * _punto_plano(m, u),
                           -2.0 * _punto_plano(pt, v) * mn - 2.0 * s * _punto_plano(m, v), 2.0 * mn)))
        if len(filas) < 10:
            break
        filas.sort(key=lambda f: f[0])
        filas = filas[:max(10, int(0.8 * len(filas)))]  # las peores, fuera: son de lo que no es simétrico
        A = [[sum(f[2][a] * f[2][b] for f in filas) for b in range(3)] for a in range(3)]
        B = [-sum(f[2][a] * f[1] for f in filas) for a in range(3)]
        x = _resolver3(A, B)
        if x is None:
            break
        a, b, e = x
        n2 = _norma((n[0] + a * u[0] + b * v[0], n[1] + a * u[1] + b * v[1], n[2] + a * u[2] + b * v[2]))
        c2 = (c[0] + e * n[0], c[1] + e * n[1], c[2] + e * n[2])
        d2 = _punto_plano(c2, n2)
        cambio = math.acos(max(-1.0, min(1.0, _punto_plano(n, n2)))) * tam + abs(e)
        n, d = n2, d2
        radio = max(min(radio, 6.0 * filas[len(filas) // 2][0]), 4.0 * sup.hueco)
        if cambio <= 1e-9 * tam:
            break
    return n, d


def _resolver3(A, B):
    """La solución de A·x = B (3×3) o None si A no tiene inversa."""
    det = (A[0][0] * (A[1][1] * A[2][2] - A[1][2] * A[2][1]) - A[0][1] * (A[1][0] * A[2][2] - A[1][2] * A[2][0])
           + A[0][2] * (A[1][0] * A[2][1] - A[1][1] * A[2][0]))
    escala = max(abs(A[i][j]) for i in range(3) for j in range(3))
    if escala <= 0 or abs(det) <= 1e-14 * escala ** 3:
        return None
    salida = []
    for k in range(3):
        M = [[B[i] if j == k else A[i][j] for j in range(3)] for i in range(3)]
        salida.append((M[0][0] * (M[1][1] * M[2][2] - M[1][2] * M[2][1]) - M[0][1] * (M[1][0] * M[2][2] - M[1][2] *
                       M[2][0]) + M[0][2] * (M[1][0] * M[2][1] - M[1][1] * M[2][0])) / det)
    return salida


def simetria_plano(puntos, plano, tolerancia, rejilla=None, todos=None):
    """Fracción de ``puntos`` con un vértice (de ``todos``, si se dan; si no, de ``puntos``) a menos de ``tolerancia``
    de su reflejo en ``plano``. ``rejilla``: una de ``espejo.rejilla_fina`` con ``todos``."""
    if not puntos:
        return 1.0
    rejilla = rejilla or _rejilla_fina(todos or puntos, tolerancia)
    return sum(1 for p in puntos
               if rejilla.cercano(reflejar(p, plano), max_anillos=40, hasta=tolerancia)[0] >= 0) / float(len(puntos))


def _giro(n, eje, grados):
    """``n`` girado ``grados`` alrededor del eje del mundo ``eje`` (0 = X, 1 = Y, 2 = Z)."""
    c, s = math.cos(math.radians(grados)), math.sin(math.radians(grados))
    a, b = [k for k in range(3) if k != eje]
    salida = list(n)
    salida[a], salida[b] = c * n[a] - s * n[b], s * n[a] + c * n[b]
    return tuple(salida)


def espaciado(puntos, rejilla=None, muestra=300):
    """Distancia típica (la mediana) de un vértice al más cercano de los demás."""
    rejilla = rejilla or _rejilla(puntos)
    ds = []
    for i in range(0, len(puntos), max(1, len(puntos) // muestra)):
        p = puntos[i]
        mejor = float("inf")
        for clave in rejilla._cascara(rejilla._clave(p), 1):
            for j in rejilla.celdas.get(clave, ()):
                if j != i:
                    q = puntos[j]
                    mejor = min(mejor, (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2)
        for j in rejilla.celdas.get(rejilla._clave(p), ()):
            if j != i:
                q = puntos[j]
                mejor = min(mejor, (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2)
        if mejor < float("inf"):
            ds.append(math.sqrt(mejor))
    ds.sort()
    return ds[len(ds) // 2] if ds else 0.0


def asimetria(puntos, plano, ancho, superficie=None, muestra=300):
    """Lo que no casa la forma con su reflejo en ``plano``: la mediana de lo que se aparta de la superficie el
    reflejo de cada vértice (de una muestra), en anchos. No depende de que los vértices tengan pareja exacta en
    espejo: en una cabeza simétrica sale casi 0 con cualquier topología."""
    sup = superficie or _Superficie(puntos)
    tope = 0.1 * ancho
    ds = sorted(sup.distancia(reflejar(p, plano), tope)[1] for p in puntos[::max(1, len(puntos) // muestra)])
    return ds[len(ds) // 2] / max(ancho, 1e-9)


# sin ojos, cuántos de los mejores giros de la búsqueda gruesa se afinan (el plano de verdad casa mucho mejor que
# los de al lado, pero a 5° de él puede casar peor que otro plano que no es: el de delante a atrás de la cabeza)
CANDIDATOS_PLANO = 5


def _buscar_plano(puntos, superficie, ancho):
    """Sin ojos: el plano de simetría entre los giros de X (de lado hasta 90° e inclinado hasta 40°, y también
    tumbada del todo: Y) que pasan por el centro de los vértices, por lo que no casa la forma con su reflejo
    (``asimetria``): de 10 en 10° y, los ``CANDIDATOS_PLANO`` mejores (de hondonadas distintas), de 4 en 4, de 2 en 2
    y de 1 en 1."""
    n_ = float(len(puntos))
    centro = (sum(p[0] for p in puntos) / n_, sum(p[1] for p in puntos) / n_, sum(p[2] for p in puntos) / n_)
    valores = {}

    def plano(giros):
        n = _giro(_giro((1.0, 0.0, 0.0), 2, giros[1]), 1, giros[0])
        return n, _punto_plano(centro, n)

    def valor(giros):
        if giros not in valores:
            valores[giros] = asimetria(puntos, plano(giros), ancho, superficie, muestra=120)
        return valores[giros]

    rejilla = [(y, z) for y in range(-80, 91, 10) for z in range(-40, 41, 10)]
    # de cada hondonada, solo lo más hondo: los giros de alrededor de un plano que casa (aunque no sea el bueno) casan
    # todos algo y no dejarían sitio a los demás
    hondos = [g for g in rejilla if all(valor(g) <= valor((g[0] + a, g[1] + b)) for a in (-10, 0, 10)
                                        for b in (-10, 0, 10) if (g[0] + a, g[1] + b) in rejilla)]
    gruesos = sorted(hondos + [(0, 90)], key=valor)
    afinados = []
    for mejor in gruesos[:CANDIDATOS_PLANO]:
        for paso in (4, 2, 1):
            mejor = min(((mejor[0] + a * paso, mejor[1] + b * paso) for a in (-1, 0, 1) for b in (-1, 0, 1)),
                        key=valor)
        afinados.append(mejor)
    return plano(min(afinados, key=valor))


# lo que no casa la forma de una cabeza con su reflejo en su plano de simetría (``asimetria``, en anchos) para fiarse
# de ese plano: en las 8 de prueba, como mucho 0,0002; con el plano girado 1°, ya 0,0025-0,0046 (y 0,011-0,017 si se
# inclina 1°)
ASIMETRIA_PLANO = 0.002

_ULTIMO = {}


def plano_propio(puntos, ojos=None, tolerancia=None, caras=None):
    """El plano de simetría de la propia cabeza: ``{"normal", "d", "simetria", "asimetria", "fiable", "giro", "x",
    "centro", "ancho"}``. ``normal`` va hacia la izquierda del personaje (+X si está recta), ``simetria`` es la
    fracción de vértices con pareja exacta en él, ``asimetria`` lo que no casa su forma con su reflejo (en anchos) y
    ``fiable`` si es poco (``ASIMETRIA_PLANO``), ``giro`` lo que se aparta su normal de X (grados) y ``x`` dónde corta
    X a la altura del centro de la caja. ``caras`` (las de la malla) dan la normal de cada vértice; sin ellas, se
    calcula por los vértices de alrededor.

    Con los dos ojos (``{lado: (centro, radio)}``) se parte del plano entre ellos; sin ojos, de X = 0 si ya refleja
    la forma y, si no, del giro de X que mejor la refleja (``_buscar_plano``). La última respuesta se guarda: revisar
    varias veces la misma malla no la vuelve a calcular."""
    if not puntos:
        return None
    clave = (len(puntos), tuple(puntos[::max(1, len(puntos) // 64)]), repr(sorted((ojos or {}).items())), tolerancia,
             len(caras) if caras else None)
    if _ULTIMO.get("clave") == clave:
        return dict(_ULTIMO["valor"])
    if tolerancia is None:
        tolerancia = max(max(abs(p[0]) for p in puntos), 1e-6) * 2e-3
    sup = _Superficie(puntos, caras, tolerancia)
    xs, ys, zs = [p[0] for p in puntos], [p[1] for p in puntos], [p[2] for p in puntos]
    centro = ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0, (min(zs) + max(zs)) / 2.0)
    ancho = max(max(xs) - min(xs), 1e-9)
    inicial = None
    con_ojos = bool(ojos and "L" in ojos and "R" in ojos)
    if con_ojos:
        (cl, _), (cr, _) = ojos["L"], ojos["R"]
        n = _norma((cl[0] - cr[0], cl[1] - cr[1], cl[2] - cr[2]))
        if n is not None:
            inicial = (n, _punto_plano(((cl[0] + cr[0]) / 2.0, (cl[1] + cr[1]) / 2.0, (cl[2] + cr[2]) / 2.0), n))
    if inicial is None:
        con_ojos = False
        inicial = ((1.0, 0.0, 0.0), centro[0])
        if asimetria(puntos, ((1.0, 0.0, 0.0), 0.0), ancho, sup) <= ASIMETRIA_PLANO:
            inicial = ((1.0, 0.0, 0.0), 0.0)
        elif asimetria(puntos, inicial, ancho, sup) > ASIMETRIA_PLANO:
            inicial = _buscar_plano(puntos, sup, ancho)
    n, d = ajustar_plano(puntos, inicial, sup)
    # hacia la izquierda del personaje: con los ojos, del derecho al izquierdo; si no, hacia +X
    if not con_ojos and n[0] < 0:
        n, d = (-n[0], -n[1], -n[2]), -d
    giro = math.degrees(math.acos(max(-1.0, min(1.0, abs(n[0])))))
    # dónde corta el plano la recta horizontal (X) que pasa por el centro de la caja
    x = (d - n[1] * centro[1] - n[2] * centro[2]) / n[0] if abs(n[0]) > 1e-9 else float("inf")
    asim = asimetria(puntos, (n, d), ancho, sup)
    valor = {"normal": n, "d": d, "simetria": simetria_plano(puntos, (n, d), tolerancia, sup.fina),
             "asimetria": asim, "fiable": asim <= ASIMETRIA_PLANO, "giro": giro, "x": x, "centro": centro,
             "ancho": ancho}
    _ULTIMO.update(clave=clave, valor=valor)
    return dict(valor)


# --- lo que dice el resto de la escena -------------------------------------------------------------

# unos ojos sin reconocer: lado menor / lado mayor de su caja como poco, radio (en lados mayores de la caja de la
# cabeza; con el cuerpo unido, la caja es mucho mayor que la cabeza) y radio del menor / radio del mayor
REDONDEZ_SUELTO = 0.7
RADIOS_SUELTO = (0.005, 0.15)
PAREJA_SUELTO = 0.6


def _centro_caja(caja):
    (x0, y0, z0), (x1, y1, z1) = caja
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0)


def _dentro(p, caja):
    return all(caja[0][k] <= p[k] <= caja[1][k] for k in range(3))


def ojos_sueltos(caja, cajas, sin=()):
    """La pareja de mallas de ``cajas`` (``{nombre: caja}``: las que se ven y no son piezas) que más parece los dos ojos
    de la cabeza de ``caja`` aunque esté girada (y por eso no se hayan reconocido): redondas, de tamaño parecido,
    dentro de la cabeza, sin tocarse y con el plano entre ellas pasando cerca del centro de la cabeza (en una cabeza
    simétrica, su plano de simetría). Gana la de más volumen. ``{"L": (centro, radio), "R": (centro, radio)}`` (L, la
    de más X) o None. Sin las mallas de ``sin``."""
    tam = max(caja[1][k] - caja[0][k] for k in range(3))
    centro = _centro_caja(caja)
    candidatas = []
    for nombre in sorted(cajas):
        if nombre in sin:
            continue
        c = cajas[nombre]
        lados = sorted(c[1][k] - c[0][k] for k in range(3))
        if lados[2] <= 0 or lados[0] < REDONDEZ_SUELTO * lados[2]:
            continue
        r = lados[2] / 2.0
        p = _centro_caja(c)
        if RADIOS_SUELTO[0] * tam <= r <= RADIOS_SUELTO[1] * tam and _dentro(p, caja):
            candidatas.append((r, p, nombre))
    mejor = None
    for i, (ra, pa, na) in enumerate(candidatas):
        for rb, pb, nb in candidatas[i + 1:]:
            if min(ra, rb) < PAREJA_SUELTO * max(ra, rb):
                continue
            d = (pa[0] - pb[0], pa[1] - pb[1], pa[2] - pb[2])
            sep = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
            if sep < 2.0 * max(ra, rb) or sep > 0.6 * tam:
                continue
            u = (d[0] / sep, d[1] / sep, d[2] / sep)
            medio = ((pa[0] + pb[0]) / 2.0, (pa[1] + pb[1]) / 2.0, (pa[2] + pb[2]) / 2.0)
            if abs(_punto_plano((centro[0] - medio[0], centro[1] - medio[1], centro[2] - medio[2]), u)) > 0.1 * tam:
                continue
            volumen = ra ** 3 + rb ** 3
            if mejor is None or volumen > mejor[0]:
                mejor = (volumen, (pa, ra), (pb, rb))
    if mejor is None:
        return None
    a, b = mejor[1], mejor[2]
    return {"L": a, "R": b} if a[0][0] >= b[0][0] else {"L": b, "R": a}


def otras_cabezas(caja, vertices, mallas, ojos=()):
    """Las mallas de ``mallas`` (``{nombre: (caja, vértices)}``, las que se ven sin las piezas) que parecen otra
    cabeza completa además de la de ``caja`` (con ``vertices``): una copia encima, en su sitio (una LOD: los mismos
    vértices, o casi, y la misma caja, o casi), o una cabeza aparte de su tamaño, con al menos la mitad de sus vértices
    y con sus propios ojos dentro (una pareja de mallas redondas, ``ojos_sueltos``, que no son los de la cabeza:
    ``ojos``, sus nombres). De cada cabeza aparte, una malla: su pelo o un gorro también llevan sus ojos dentro, y de
    las que van unas sobre otras se dice la de un número de vértices más parecido al de esta. Por nombre."""
    tam = [max(caja[1][k] - caja[0][k], 1e-9) for k in range(3)]
    centro = _centro_caja(caja)
    cajas = {n: c for n, (c, _) in mallas.items()}
    encima, aparte = [], []
    for nombre in sorted(mallas):
        c, n = mallas[nombre]
        lados = [c[1][k] - c[0][k] for k in range(3)]
        p = _centro_caja(c)
        if all(abs(lados[k] / tam[k] - 1.0) <= 0.05 and abs(p[k] - centro[k]) <= 0.05 * tam[k] for k in range(3)):
            if abs(n - vertices) <= 0.1 * vertices:  # encima, en su sitio
                encima.append(nombre)
            continue
        if n < 0.5 * vertices or not all(0.7 <= lados[k] / tam[k] <= 1.45 for k in range(3)):
            continue
        if _dentro(p, caja):  # el pelo, un gorro: van sobre la cabeza
            continue
        dentro = {o: cc for o, cc in cajas.items() if o != nombre and o not in ojos and _dentro(_centro_caja(cc), c)}
        if ojos_sueltos(c, dentro):
            aparte.append(nombre)
    elegidas = []
    for nombre in sorted(aparte, key=lambda o: (abs(mallas[o][1] - vertices), o)):
        c = cajas[nombre]
        if not any(_dentro(_centro_caja(c), cajas[e]) or _dentro(_centro_caja(cajas[e]), c) for e in elegidas):
            elegidas.append(nombre)
    return sorted(encima + elegidas)


# --- cabeza unida al cuerpo ------------------------------------------------------------------------

# por debajo del cuello, algo más ancho que la cabeza tanto (hombros, brazos) y más alto que tanto lo que queda por
# encima del cuello: es un cuerpo. En las cabezas de prueba, lo de debajo del cuello mide como mucho 1,5 veces el
# ancho de la cabeza (los hombros de CABEZA_3D_C) y 0,45 veces su alto (el pecho de CHICO_REALISTA); con un busto de
# hasta media altura de cabeza por debajo de la barbilla, 1,15 veces; con un torso, 3,8 veces o más
ANCHO_CUERPO = 1.25
ALTO_CUERPO = 1.5
# la cabeza acaba (empieza el cuello) donde se estrecha por debajo de tanto su parte más ancha, y el cuello donde,
# más abajo, vuelve a ensancharse tanto
CUELLO = 0.8
ENSANCHA = 1.15


def parece_cuerpo(puntos, rodajas=120):
    """¿Es una cabeza unida a un cuerpo? Se corta en rodajas a lo alto y se baja desde arriba: la cabeza crece hasta su
    parte más ancha, se estrecha (``CUELLO``) y el cuello es lo más estrecho antes de que vuelva a ensancharse
    (``ENSANCHA``). Es un cuerpo si lo que queda por debajo del cuello es más ancho que la cabeza ``ANCHO_CUERPO``
    veces (hombros, brazos) y más alto que ``ALTO_CUERPO`` veces lo que queda por encima. Una cabeza con cuello,
    aunque sea largo, o un busto con los hombros, no lo es."""
    if len(puntos) < 10:
        return False
    ys = [p[1] for p in puntos]
    y0, y1 = min(ys), max(ys)
    paso = max((y1 - y0) / rodajas, 1e-9)
    minimo, maximo = [None] * rodajas, [None] * rodajas
    for x, y, _ in puntos:
        k = min(int((y - y0) / paso), rodajas - 1)
        if minimo[k] is None or x < minimo[k]:
            minimo[k] = x
        if maximo[k] is None or x > maximo[k]:
            maximo[k] = x
    brutos = [(maximo[k] - minimo[k]) if minimo[k] is not None else None for k in range(rodajas)]
    # en una rodaja más fina que lo que hay entre vértices puede no caer el de más fuera: lo más ancho de las de
    # alrededor, hasta esa distancia
    s = max(1, int(math.ceil(2.0 * espaciado(puntos, muestra=100) / paso)))
    anchos = []
    for k in range(rodajas):
        cerca = [a for a in brutos[max(0, k - s):k + s + 1] if a is not None]
        anchos.append(max(cerca) if cerca else None)
    cabeza, cuello = 0.0, None
    for k in range(rodajas - 1, -1, -1):  # de arriba abajo
        a = anchos[k]
        if a is None:
            continue
        if cuello is None:
            if a > cabeza:
                cabeza = a
            elif a < CUELLO * cabeza:
                cuello = k
        elif a < anchos[cuello]:
            cuello = k
        elif a > ENSANCHA * anchos[cuello]:
            break
    if cuello is None:
        return False
    debajo = [a for a in anchos[:cuello] if a is not None]
    alto_debajo, alto_encima = cuello * paso, y1 - y0 - cuello * paso
    return bool(debajo) and max(debajo) > ANCHO_CUERPO * cabeza and alto_debajo > ALTO_CUERPO * alto_encima


# lo que toca la caja de la cabeza ampliada tanto y es más grande que ella tantas veces (su lado mayor) no va pegado
# a ella: es un cuerpo aparte o un decorado (lo mismo que deja fuera ``deteccion_maya.cerca_de``)
JUNTO_A_LA_CABEZA = 1.2
MUCHO_MAYOR = 4.0


def grandes_junto_a(caja, cajas, ampliar=JUNTO_A_LA_CABEZA, veces=MUCHO_MAYOR):
    """Las mallas de ``cajas`` (``{nombre: caja}``) cuya caja toca la de la cabeza (``caja``) ampliada ``ampliar``
    veces y que son mucho más grandes que ella (su lado mayor, más de ``veces`` el de la cabeza): un cuerpo aparte o
    un decorado. «centrar» no puede moverlas con la cabeza (un cuerpo se quedaría atrás, separado de ella). Por
    nombre."""
    (x0, y0, z0), (x1, y1, z1) = caja
    c = ((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0)
    m = (ampliar * (x1 - x0) / 2.0, ampliar * (y1 - y0) / 2.0, ampliar * (z1 - z0) / 2.0)
    tope = veces * max(x1 - x0, y1 - y0, z1 - z0)
    salida = []
    for nombre in sorted(cajas):
        a, b = cajas[nombre]
        if max(b[k] - a[k] for k in range(3)) > tope and \
                all(a[k] <= c[k] + m[k] and b[k] >= c[k] - m[k] for k in range(3)):
            salida.append(nombre)
    return salida


# si la cabeza se mueve menos que esto al centrarla (en anchos de la cabeza, la esquina de su caja que más se mueve),
# no se nota que lo que se queda (un cuerpo aparte) ya no está pegado a ella: 0,07 cm en CHICO_REALISTA
SEPARACION_MAXIMA = 0.005


def lo_que_se_mueve(caja, transformacion):
    """Lo más que se mueve una esquina de ``caja`` con ``transformacion`` (``(R, t)``: ``p' = R·p + t``, la de
    ``transformacion_centrar``): ningún punto de dentro se mueve más."""
    R, t = transformacion
    (x0, y0, z0), (x1, y1, z1) = caja
    peor = 0.0
    for p in [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]:
        q = [sum(R[i][j] * p[j] for j in range(3)) + t[i] for i in range(3)]
        peor = max(peor, math.sqrt(sum((q[i] - p[i]) ** 2 for i in range(3))))
    return peor


def transformacion_centrar(plano, centro):
    """La transformación rígida que deja ``plano`` (``(normal, d)``, normal hacia +X) en X = 0: el giro más pequeño
    que lleva la normal a X, alrededor del punto del plano más cercano a ``centro`` (la cabeza se endereza donde está),
    y luego el paso en X. Devuelve ``(R, t)`` (``p' = R·p + t``, R por filas)."""
    n, d = plano
    if n[0] < 0:
        n, d = (-n[0], -n[1], -n[2]), -d
    eje = (0.0, n[2], -n[1])  # n × X
    s = math.sqrt(eje[1] ** 2 + eje[2] ** 2)
    c = n[0]
    if s < 1e-12:
        R = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    else:
        k = (0.0, eje[1] / s, eje[2] / s)
        # Rodrigues: R = I + sin K + (1 - cos) K²
        K = ((0.0, -k[2], k[1]), (k[2], 0.0, -k[0]), (-k[1], k[0], 0.0))
        K2 = [[sum(K[i][m] * K[m][j] for m in range(3)) for j in range(3)] for i in range(3)]
        R = tuple(tuple((1.0 if i == j else 0.0) + s * K[i][j] + (1.0 - c) * K2[i][j] for j in range(3))
                  for i in range(3))
    distancia = _punto_plano(centro, n) - d
    p0 = (centro[0] - distancia * n[0], centro[1] - distancia * n[1], centro[2] - distancia * n[2])
    rp0 = tuple(sum(R[i][j] * p0[j] for j in range(3)) for i in range(3))
    t = (p0[0] - rp0[0] - p0[0], p0[1] - rp0[1], p0[2] - rp0[2])  # tras girar, el plano pasa por p0: X = p0.x -> 0
    return R, t


def aplicar_transformacion(puntos, transformacion):
    R, t = transformacion
    return [tuple(R[i][0] * p[0] + R[i][1] * p[1] + R[i][2] * p[2] + t[i] for i in range(3)) for p in puntos]


# --- ojos ------------------------------------------------------------------------------------------

# lo que se aleja de la esfera del ojo la piel que lo tapa (en veces la distancia al centro de donde lo tapa)
MARGEN_TAPA = 1.04


def _delante_del_centro(m, f, centro):
    """Altura (z) a la que la cara ``f`` pasa por delante del centro del ojo visto de frente, o None."""
    cx, cy, _ = centro
    c = m.caras[f]
    for k in range(1, len(c) - 1):
        a, b, d = m.puntos[c[0]], m.puntos[c[k]], m.puntos[c[k + 1]]
        det = (b[1] - d[1]) * (a[0] - d[0]) + (d[0] - b[0]) * (a[1] - d[1])
        if abs(det) < 1e-12:
            continue
        l1 = ((b[1] - d[1]) * (cx - d[0]) + (d[0] - b[0]) * (cy - d[1])) / det
        l2 = ((d[1] - a[1]) * (cx - d[0]) + (a[0] - d[0]) * (cy - d[1])) / det
        l3 = 1.0 - l1 - l2
        if min(l1, l2, l3) >= -1e-9:  # también justo en un vértice o una arista (el polo de una tapa)
            return l1 * a[2] + l2 * b[2] + l3 * d[2]
    return None


def tapa_ojo(m, centro, radio, margen=MARGEN_TAPA):
    """Caras de la piel que tapan el ojo (mallas generadas: la piel sigue por encima del globo del ojo en vez
    de abrirse entre los párpados). Se reconoce porque, vista de frente, la piel pasa por delante del centro
    del ojo; la tapa es lo que sigue pegado a la esfera del ojo desde ahí. Vacío si el ojo se ve."""
    cz = centro[2]
    mejor = None
    for f in range(len(m.caras)):
        if not m.piel(f):
            continue
        z = _delante_del_centro(m, f, centro)
        if z is None or z <= cz or z > cz + 1.6 * radio:
            continue
        if mejor is None or z > mejor[1]:
            mejor = (f, z)
    if mejor is None:
        return set()
    f0, z0 = mejor
    lim = (margen * max(z0 - cz, radio)) ** 2  # el ojo puede estar ya metido: la tapa queda más lejos

    def pegada(f):
        return m.piel(f) and all(sum((m.puntos[v][k] - centro[k]) ** 2 for k in range(3)) <= lim
                                 for v in m.caras[f])

    if not pegada(f0):
        return set()
    vecinas = {}
    for fs in aristas(m).values():
        for f in fs:
            vecinas.setdefault(f, set()).update(g for g in fs if g != f)
    tapa, pila = {f0}, [f0]
    while pila:
        f = pila.pop()
        for g in vecinas.get(f, ()):
            if g not in tapa and pegada(g):
                tapa.add(g)
                pila.append(g)
    return tapa


def abrir_ojos(m, ojos):
    """Quita la piel que tapa cada ojo (``tapa_ojo``): queda el hueco entre los párpados. Devuelve
    ``{lado: caras quitadas}``."""
    quitar, hechas = set(), {}
    for lado, (centro, radio) in sorted(ojos.items()):
        tapa = tapa_ojo(m, centro, radio)
        if tapa:
            quitar |= tapa
            hechas[lado] = len(tapa)
    if quitar:
        m.quitar_caras(sorted(quitar))
    return hechas


def _cerca_del_ojo(puntos, centro, radio, alcance=1.9, atras=0.7):
    cx, cy, cz = centro
    salida = []
    lim = (alcance * radio) ** 2
    for p in puntos:
        if p[2] < cz - atras * radio:
            continue
        if (p[0] - cx) ** 2 + (p[1] - cy) ** 2 + (p[2] - cz) ** 2 < lim:
            salida.append(p)
    return salida


def holgura_ojo(puntos, centro, radio, alcance=1.6, atras=0.3):
    """Distancia de la piel más cercana por delante del ojo a su centro, en radios del ojo.

    Menos de 1: la piel está dentro del ojo (el ojo atraviesa el párpado). Sin piel cerca, ``inf``.
    """
    mejor = float("inf")
    for p in _cerca_del_ojo(puntos, centro, radio, alcance, atras):
        d = math.sqrt(sum((p[k] - centro[k]) ** 2 for k in range(3)))
        if d < mejor:
            mejor = d
    return mejor / radio


def _dz_necesario(cerca, centro, radio_min):
    """Lo mínimo que hay que llevar el ojo hacia atrás (-Z) para que toda la piel de ``cerca`` quede a
    ``radio_min`` o más de su centro (negativo si puede ir hacia delante)."""
    cx, cy, cz = centro
    necesario = -float("inf")
    r2 = radio_min * radio_min
    for p in cerca:
        h2 = (p[0] - cx) ** 2 + (p[1] - cy) ** 2
        if h2 >= r2:
            continue
        q = math.sqrt(r2 - h2)
        necesario = max(necesario, q - (p[2] - cz))
    return necesario


def ajuste_ojos(puntos, ojos, holgura=HOLGURA_OJO, max_dentro=0.25, max_atras=0.4, min_escala=0.85):
    """El menor cambio que deja los ojos en espejo y sin atravesar los párpados.

    ``ojos`` es ``{lado: (centro, radio)}`` (uno o los dos). Con los dos, primero los iguala: la media de
    sus posiciones (reflejadas) y de sus radios. Después busca cuánto meterlos hacia la nariz, llevarlos
    hacia atrás y encogerlos (en ese orden de preferencia) para que la piel quede a ``holgura`` radios o
    más de su centro. Devuelve ``{lado: (centro, radio)}`` con lo nuevo.
    """
    if not ojos:
        return {}
    lados = sorted(ojos)
    if len(lados) == 2:
        (cl, rl), (cr, rr) = ojos["L"], ojos["R"]
        base = ((abs(cl[0]) + abs(cr[0])) / 2.0, (cl[1] + cr[1]) / 2.0, (cl[2] + cr[2]) / 2.0)
        r = (rl + rr) / 2.0
    else:
        (c, r) = ojos[lados[0]]
        base = (abs(c[0]), c[1], c[2])
    signo = {"L": 1.0, "R": -1.0}
    cerca = {}
    for lado in lados:
        c = (signo[lado] * base[0], base[1], base[2])
        cerca[lado] = _cerca_del_ojo(puntos, c, r, alcance=1.6 + max_dentro + max_atras,
                                     atras=0.3 + max_atras)
    mejor = None
    pasos_x = int(round(max_dentro / 0.01))
    pasos_s = int(round((1.0 - min_escala) / 0.01))
    for i in range(pasos_x + 1):
        dx = i * 0.01 * r
        for j in range(pasos_s + 1):
            s = 1.0 - j * 0.01
            dz = -0.1 * r
            for lado in lados:
                c = (signo[lado] * (base[0] - dx), base[1], base[2])
                # solo cuenta la piel que queda por delante del ojo (no la de detrás de la cuenca)
                delante = [p for p in cerca[lado] if p[2] > c[2] - 0.3 * r - max_atras * r]
                dz = max(dz, _dz_necesario(delante, c, holgura * s * r))
            if dz > max_atras * r:
                continue
            coste = dx / r + 1.5 * dz / r + 3.0 * (1.0 - s)
            if mejor is None or coste < mejor[0] - 1e-9:
                mejor = (coste, dx, dz, s)
    if mejor is None:  # no hay ajuste dentro de los límites: el más atrás y más pequeño posible
        mejor = (None, max_dentro * r, max_atras * r, min_escala)
    _, dx, dz, s = mejor
    return {lado: ((signo[lado] * (base[0] - dx), base[1], base[2] - dz), r * s) for lado in lados}


PERFIL_PASO = 3.0  # grados por franja del perfil del ojo


def perfil_ojo(puntos, centro):
    """El tamaño del ojo según hacia dónde se mire desde ``centro``: ``[radio de la franja]`` por franjas de
    ``PERFIL_PASO`` grados desde +Z (delante) hasta -Z. Con córnea, delante sale más que por los lados; una esfera
    da lo mismo en todas. Las franjas sin puntos toman la vecina más cercana. None con pocos puntos."""
    n = int(round(180.0 / PERFIL_PASO))
    franjas = [None] * n
    for p in puntos:
        d = [p[k] - centro[k] for k in range(3)]
        largo = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
        if largo < 1e-9:
            continue
        i = min(n - 1, int(math.degrees(math.acos(max(-1.0, min(1.0, d[2] / largo)))) / PERFIL_PASO))
        franjas[i] = largo if franjas[i] is None else max(franjas[i], largo)
    llenas = [i for i, v in enumerate(franjas) if v is not None]
    if len(llenas) < n // 3:
        return None
    return [franjas[min(llenas, key=lambda j: abs(j - i))] if v is None else v for i, v in enumerate(franjas)]


def radio_perfil(perfil, d):
    """``(radio del ojo hacia d, largo de d)``: ``d`` desde el centro del perfil."""
    largo = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
    if largo < 1e-9:
        return perfil[0], largo
    cos = max(-1.0, min(1.0, d[2] / largo))
    return perfil[min(len(perfil) - 1, int(math.degrees(math.acos(cos)) / PERFIL_PASO))], largo


# Al pegar el borde del párpado al ojo (``pegar_parpado``): cuánto siguen a ese borde los anillos de piel de detrás.
PEGAR_ANILLOS = (0.6, 0.25)


def pegar_parpado(m, ciclo, centro, radio, holgura=HOLGURA_OJO, anillos=PEGAR_ANILLOS, perfil=None):
    """Lleva hacia atrás (-Z) el borde del párpado (``ciclo``) hasta ``holgura`` veces el ojo (su ``perfil`` desde
    ``centro``, o una esfera de ``radio``), y un poco los anillos de piel de detrás (``anillos``: la parte de lo que se
    ha movido el borde, uno por anillo). Si el ojo se ha hundido para no atravesar el párpado, el borde queda separado
    del ojo y se ve un hueco oscuro; así se cierra sin acercar el ojo. De frente el borde se queda donde estaba: solo
    cambia su Z. Nada entra en el ojo y nada va hacia delante. Devuelve cuántos vértices se han movido."""
    cx, cy, cz = centro

    def tope(p):  # la Z más atrás a la que puede ir ``p`` sin entrar en el ojo (None: por fuera de su silueta)
        h2 = (p[0] - cx) ** 2 + (p[1] - cy) ** 2
        r = holgura * radio
        z = p[2]
        for _ in range(6 if perfil else 1):
            if perfil:
                r = holgura * radio_perfil(perfil, (p[0] - cx, p[1] - cy, z - cz))[0]
            if h2 >= r * r:
                return None
            z = cz + math.sqrt(r * r - h2)
        return z

    vecinos = {}
    for i, c in enumerate(m.caras):
        if not m.piel(i):
            continue
        for k, v in enumerate(c):
            vecinos.setdefault(v, set()).update((c[k - 1], c[(k + 1) % len(c)]))
    atras = {}  # cuánto va hacia atrás cada vértice movido
    for v in ciclo:
        z = tope(m.puntos[v])
        if z is not None and m.puntos[v][2] > z:
            atras[v] = m.puntos[v][2] - z
    hechos, frente = set(ciclo), {v: atras.get(v, 0.0) for v in ciclo}
    for parte in anillos:
        siguiente = {}
        for v, dz in frente.items():
            for w in vecinos.get(v, ()):
                if w in hechos or m.puntos[w][2] < cz:
                    continue
                siguiente.setdefault(w, []).append(dz)
        frente = {}
        for w, dzs in siguiente.items():
            hechos.add(w)
            dz = parte * sum(dzs) / len(dzs)
            z = tope(m.puntos[w])
            if z is not None:
                dz = min(dz, max(0.0, m.puntos[w][2] - z))
            frente[w] = dz
            if dz > 0.0:
                atras[w] = dz
    for v, dz in atras.items():
        p = m.puntos[v]
        m.puntos[v] = (p[0], p[1], p[2] - dz)
    return len(atras)


def _girar_x(d, grados):
    a = math.radians(grados)
    ca, sa = math.cos(a), math.sin(a)
    return (d[0], d[1] * ca - d[2] * sa, d[1] * sa + d[2] * ca)


def empuje_cornea(puntos, pesos_j, centro, perfil, grados, holgura=HOLGURA_OJO, minimo=0.01):
    """El correctivo de un párpado al cerrarse: el párpado gira ``grados`` alrededor del eje X del ``centro`` del ojo
    (con el skin: cada vértice, con su peso en ``pesos_j``, va a ``w·giro + (1 - w)·reposo``), siempre a la misma
    distancia del centro; el ojo de verdad (``perfil``) abulta más delante, por la córnea. Devuelve ``(índices,
    deltas)``: lo que hay que sacar cada vértice hacia fuera (desde el centro, en reposo) para que, cerrado, quede a
    ``holgura`` veces el ojo. Sin esto el párpado tendría que estar siempre a la distancia de la córnea y por los lados
    se vería un hueco entre el párpado y el ojo."""
    indices, deltas = [], []
    for i, (p, w) in enumerate(zip(puntos, pesos_j)):
        if w < minimo:
            continue
        d = tuple(p[k] - centro[k] for k in range(3))
        largo = math.sqrt(sum(c * c for c in d))
        if largo < 1e-9 or d[2] < 0.0:
            continue
        g = _girar_x(d, grados)
        cerrado = tuple(w * g[k] + (1.0 - w) * d[k] for k in range(3))
        r, lc = radio_perfil(perfil, cerrado)
        falta = holgura * r - lc
        if falta <= 0.0 or lc < 1e-9:
            continue
        u = tuple(c / largo for c in d)  # hacia fuera en reposo; el skin lo lleva como al punto
        gu = _girar_x(u, grados)
        q = tuple(w * gu[k] + (1.0 - w) * u[k] for k in range(3))
        avance = sum(q[k] * cerrado[k] for k in range(3)) / lc
        if avance < 0.2:
            continue
        k = falta / avance
        indices.append(i)
        deltas.append(tuple(k * c for c in u))
    return indices, deltas


def hueco_parpado(m, ciclo, centro, radio):
    """Distancia máxima del borde del párpado al centro del ojo, en radios (más de 1: se ve un hueco)."""
    return max(math.sqrt(sum((m.puntos[v][k] - centro[k]) ** 2 for k in range(3))) for v in ciclo) / radio


def cuenca(m, ciclo, centro, radio, factor=RADIO_CUENCA):
    """Cierra el hueco entre el borde del párpado y el ojo: un anillo de caras desde el borde hasta un
    poco por dentro de la superficie del ojo (lo tapa el propio ojo). Usa las UV del borde."""
    uvs, material = _uv_y_material_del_borde(m, ciclo, m.piel)
    medio = None
    if m.con_uv and None not in uvs:
        medio = [sum(m.uvs[u][k] for u in uvs) / len(uvs) for k in range(2)]
    anillo, anillo_uv = [], []
    for v, uv in zip(ciclo, uvs):
        p = m.puntos[v]
        d = [p[k] - centro[k] for k in range(3)]
        largo = math.sqrt(sum(c * c for c in d)) or 1.0
        anillo.append(m.anadir_punto([centro[k] + d[k] / largo * factor * radio for k in range(3)]))
        # UV propia, un poco hacia dentro (si no, las caras quedan sin área en el mapa de UV)
        anillo_uv.append(None if medio is None else
                         m.anadir_uv([m.uvs[uv][k] + 0.15 * (medio[k] - m.uvs[uv][k]) for k in range(2)]))
    n = len(ciclo)
    for k in range(n):
        j = (k + 1) % n
        m.anadir_cara([ciclo[k], ciclo[j], anillo[j], anillo[k]],
                      [uvs[k], uvs[j], anillo_uv[j], anillo_uv[k]], material, CUENCA)
    return anillo


# --- interior de la boca ---------------------------------------------------------------------------

# anillos del saco (después del borde de los labios): hondo (D), ancho (× media boca), alto (D),
# cuánto conserva la curva de los labios (1 = toda) y si tiene que abarcar dientes y lengua
ANILLOS_BOCA = (
    (0.05, 1.0, 0.12, 1.0, False),
    (0.25, 1.2, 0.28, 0.8, True),
    (0.70, 1.15, 0.28, 0.4, True),
    (1.05, 0.7, 0.20, 0.1, False),
)
FONDO_BOCA = 1.2


def saco_boca(m, ciclo, D, dentro=None):
    """Interior de la boca: un saco cosido al borde de los labios que se cierra por detrás.

    ``D`` es la distancia vertical ojo-boca; ``dentro`` la caja (min, max) de dientes y lengua, que el
    saco abarca con holgura. Las caras nuevas llevan la etiqueta ``BOCA`` y su propio material.
    """
    pts = [m.puntos[v] for v in ciclo]
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    cz = sum(p[2] for p in pts) / n
    mw = max((max(p[0] for p in pts) - min(p[0] for p in pts)) / 2.0, 1e-6)
    mh = max((max(p[1] for p in pts) - min(p[1] for p in pts)) / 2.0, 0.02 * D)
    margen = 0.05 * D
    if dentro:
        (kx0, ky0, kz0), (kx1, ky1, kz1) = dentro
        k_ancho = max(kx1 - cx, cx - kx0) + margen
        k_alto = max(ky1 - cy, cy - ky0) + margen
        fondo = max(FONDO_BOCA * D, cz - kz0 + 2 * margen)
    else:
        k_ancho = k_alto = 0.0
        fondo = FONDO_BOCA * D
    escala_fondo = fondo / (FONDO_BOCA * D)
    angulos = []
    for p in pts:
        u, v = (p[0] - cx) / mw, (p[1] - cy) / mh
        largo = math.sqrt(u * u + v * v) or 1.0
        angulos.append((u / largo, v / largo))
    material = MATERIAL_BOCA
    previo = list(ciclo)
    # UV: una tira a la derecha del mapa (U de 1 a 2) abierta por la costura: n + 1 columnas
    tramos = [math.sqrt(sum((pts[(k + 1) % n][i] - pts[k][i]) ** 2 for i in range(3))) for k in range(n)]
    total_largo = sum(tramos) or 1.0
    columnas = [0.0]
    for t in tramos:
        columnas.append(columnas[-1] + t / total_largo)
    total = len(ANILLOS_BOCA) + 1

    def fila_uv(v):
        return [m.anadir_uv((1.0 + c, v)) for c in columnas] if m.con_uv else [None] * (n + 1)

    previo_uv = fila_uv(0.0)
    for paso, (hondo, ancho, alto, curva, abarca) in enumerate(ANILLOS_BOCA, 1):
        w = ancho * mw
        h = max(alto * D, mh * 1.2)
        if abarca and dentro:
            w, h = max(w, k_ancho), max(h, k_alto)
        z_base = hondo * D * escala_fondo
        anillo = []
        for (c, s), p in zip(angulos, pts):
            z = cz + curva * (p[2] - cz) - z_base
            anillo.append(m.anadir_punto((cx + c * w, cy + s * h, z)))
        anillo_uv = fila_uv(paso / float(total))
        for k in range(n):
            j = (k + 1) % n
            m.anadir_cara([previo[k], previo[j], anillo[j], anillo[k]],
                          [previo_uv[k], previo_uv[k + 1], anillo_uv[k + 1], anillo_uv[k]], material, BOCA)
        previo, previo_uv = anillo, anillo_uv
    fondo_p = m.anadir_punto((cx, cy, cz - fondo))
    for k in range(n):
        j = (k + 1) % n
        fondo_uv = m.anadir_uv((1.0 + (columnas[k] + columnas[k + 1]) / 2.0, 1.0)) if m.con_uv else None
        m.anadir_cara([previo[k], previo[j], fondo_p], [previo_uv[k], previo_uv[k + 1], fondo_uv], material, BOCA)
    return fondo_p


# --- interior sin etiquetas ------------------------------------------------------------------------
#
# Al duplicar o exportar la cabeza se pierden los conjuntos de las caras de dentro: el saco de la boca y las
# cuencas pasan a ser piel, la boca se queda sin borde (el saco la cierra) y «Separar labios» cortaría por otro
# pliegue. Se reconocen por su forma: el saco y las cuencas que hace FaceRig tal cual; un interior de la boca
# modelado a mano, como la cavidad que hay detrás de los labios.

# el interior modelado: zona en la que se busca (en D, alrededor del hueco entre los dientes) y hasta dónde mira
# cada cara por su normal para ver si tiene otra piel delante (si la tiene, está dentro de una cavidad)
ZONA_INTERIOR = (0.75, 0.7, 0.5)    # media anchura, por debajo, por encima
MIRA_INTERIOR = 1.2
# la cavidad empieza tan por detrás de los labios (en D)
HONDO_INTERIOR = 0.15


# celdas por lado de la rejilla de Rayos, como mucho
MAX_CELDAS = 256


class Rayos(object):
    """Rayos contra las caras de una malla (las que ``valida`` deja), en una rejilla de triángulos."""

    def __init__(self, m, valida=None, celda=None):
        self.P = m.puntos
        self.tris = []
        for f, c in enumerate(m.caras):
            if valida is not None and not valida(f):
                continue
            for k in range(1, len(c) - 1):
                self.tris.append((c[0], c[k], c[k + 1], f))
        usados = {v for t in self.tris for v in t[:3]} or set(range(len(self.P)))
        self.lo = tuple(min(self.P[v][i] for v in usados) for i in range(3))
        self.hi = tuple(max(self.P[v][i] for v in usados) for i in range(3))
        if celda is None:  # unas pocas aristas medias
            vol = max((self.hi[0] - self.lo[0]) * (self.hi[1] - self.lo[1]) * (self.hi[2] - self.lo[2]), 1e-12)
            celda = 2.0 * (vol / max(len(self.tris), 1)) ** (1.0 / 3.0)
        # como mucho MAX_CELDAS por lado: una malla plana (sin volumen) daría celdas diminutas y una rejilla enorme
        self.celda = max(celda, max(self.hi[i] - self.lo[i] for i in range(3)) / MAX_CELDAS, 1e-9)
        self.n = tuple(max(int(math.ceil((self.hi[i] - self.lo[i]) / self.celda)), 1) for i in range(3))
        self.rejilla = {}
        P = self.P
        for t, (a, b, c, _) in enumerate(self.tris):
            k0 = [self._k(min(P[a][i], P[b][i], P[c][i]), i) for i in range(3)]
            k1 = [self._k(max(P[a][i], P[b][i], P[c][i]), i) for i in range(3)]
            for i in range(k0[0], k1[0] + 1):
                for j in range(k0[1], k1[1] + 1):
                    for k in range(k0[2], k1[2] + 1):
                        self.rejilla.setdefault((i, j, k), []).append(t)

    def _k(self, v, i):
        return min(max(int((v - self.lo[i]) / self.celda), 0), self.n[i] - 1)

    def _celdas(self, o, d, largo):
        """Celdas de la rejilla que cruza el segmento ``o + t·d`` (0 <= t <= largo), en orden."""
        t0, t1 = 0.0, largo
        for i in range(3):
            if abs(d[i]) < 1e-12:
                if o[i] < self.lo[i] or o[i] > self.hi[i]:
                    return
                continue
            a, b = (self.lo[i] - o[i]) / d[i], (self.hi[i] - o[i]) / d[i]
            t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
            if t0 > t1:
                return
        p = [o[i] + d[i] * t0 for i in range(3)]
        idx = [self._k(p[i], i) for i in range(3)]
        paso, tmax, tdelta = [0, 0, 0], [math.inf] * 3, [math.inf] * 3
        for i in range(3):
            if d[i] > 1e-12:
                paso[i], tdelta[i] = 1, self.celda / d[i]
                tmax[i] = t0 + (self.lo[i] + (idx[i] + 1) * self.celda - p[i]) / d[i]
            elif d[i] < -1e-12:
                paso[i], tdelta[i] = -1, -self.celda / d[i]
                tmax[i] = t0 + (self.lo[i] + idx[i] * self.celda - p[i]) / d[i]
        while True:
            yield tuple(idx)
            i = min(range(3), key=lambda k: tmax[k])
            if tmax[i] > t1:
                return
            idx[i] += paso[i]
            if not 0 <= idx[i] < self.n[i]:
                return
            tmax[i] += tdelta[i]

    def _largo(self, o, largo):
        if largo is not None:
            return largo
        return 2.0 * max(self.hi[i] - self.lo[i] for i in range(3)) + sum(abs(o[i] - self.lo[i]) for i in range(3))

    def cortes(self, o, d, largo=None, excluir=()):
        """``[(t, cara)]`` de lo que corta el rayo ``o + t·d`` (``d`` unitario; 0 < t <= largo), en orden."""
        largo = self._largo(o, largo)
        vistos, salida = set(), []
        for celda in self._celdas(o, d, largo):
            for t in self.rejilla.get(celda, ()):
                if t in vistos:
                    continue
                vistos.add(t)
                a, b, c, f = self.tris[t]
                if f in excluir:
                    continue
                r = _corte_triangulo(o, d, self.P[a], self.P[b], self.P[c])
                if r is not None and 1e-9 < r <= largo:
                    salida.append((r, f))
        salida.sort()
        return salida

    def primero(self, o, d, largo=None, excluir=()):
        """El primer corte ``(t, cara)`` del rayo, o None."""
        largo = self._largo(o, largo)
        vistos, mejor = set(), None
        for celda in self._celdas(o, d, largo):
            for t in self.rejilla.get(celda, ()):
                if t in vistos:
                    continue
                vistos.add(t)
                a, b, c, f = self.tris[t]
                if f in excluir:
                    continue
                r = _corte_triangulo(o, d, self.P[a], self.P[b], self.P[c])
                if r is not None and 1e-9 < r <= largo and (mejor is None or r < mejor[0]):
                    mejor = (r, f)
            if mejor is not None:  # si el corte cae en esta celda, nada de las siguientes puede ir antes
                q = [o[i] + d[i] * mejor[0] for i in range(3)]
                if tuple(self._k(q[i], i) for i in range(3)) == celda:
                    return mejor
        return mejor


def _corte_triangulo(o, d, a, b, c):
    """t del corte del rayo ``o + t·d`` con el triángulo abc (Möller-Trumbore), o None."""
    e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    h = (d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0])
    det = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2]
    if abs(det) < 1e-14:
        return None
    inv = 1.0 / det
    s = (o[0] - a[0], o[1] - a[1], o[2] - a[2])
    u = (s[0] * h[0] + s[1] * h[1] + s[2] * h[2]) * inv
    if u < -1e-9 or u > 1.0 + 1e-9:
        return None
    q = (s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0])
    v = (d[0] * q[0] + d[1] * q[1] + d[2] * q[2]) * inv
    if v < -1e-9 or u + v > 1.0 + 1e-9:
        return None
    return (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) * inv


def rangos(indices):
    """[3, 4, 5, 9] -> [[3, 5], [9, 9]] (para guardar muchos índices en poco sitio)."""
    salida = []
    for i in sorted(set(indices)):
        if salida and i == salida[-1][1] + 1:
            salida[-1][1] = i
        else:
            salida.append([i, i])
    return salida


def de_rangos(lista):
    return [i for a, b in (lista or ()) for i in range(int(a), int(b) + 1)]


def _caras_de_vertice(m):
    salida = {}
    for f, c in enumerate(m.caras):
        for v in c:
            salida.setdefault(v, []).append(f)
    return salida


def saco_de_facerig(m, anillos=len(ANILLOS_BOCA), minimo=8):
    """Sacos de la boca hechos por FaceRig (``saco_boca``) entre las caras de piel: un abanico de n triángulos
    (el fondo) y ``anillos`` anillos de n caras alrededor. Si después se juntó algún vértice, un anillo puede
    tener algún triángulo y algún vértice menos. Devuelve ``[(caras, vértices del borde, vértice del fondo)]``."""
    cv = _caras_de_vertice(m)
    salida = []
    for fondo, fs in cv.items():
        if len(fs) < minimo or any(len(m.caras[f]) != 3 or not m.piel(f) for f in fs):
            continue
        vuelta = {}
        for f in fs:
            otros = [v for v in m.caras[f] if v != fondo]
            if len(otros) != 2:
                break
            a, b = otros
            vuelta.setdefault(a, []).append(b)
            vuelta.setdefault(b, []).append(a)
        else:
            if len(vuelta) != len(fs) or any(len(x) != 2 for x in vuelta.values()):
                continue
            n = len(fs)
            caras, anillo, dentro = set(fs), set(vuelta), {fondo}
            for _ in range(anillos):
                nuevas = {f for v in anillo for f in cv[v] if f not in caras}
                if len(nuevas) != n or any(len(m.caras[f]) not in (3, 4) or not m.piel(f) for f in nuevas):
                    break
                siguiente = set()
                for f in nuevas:
                    fuera = [v for v in m.caras[f] if v not in anillo]
                    if not fuera or len(fuera) == len(m.caras[f]) or any(v in dentro for v in fuera):
                        break
                    siguiente.update(fuera)
                else:
                    if not n - max(2, n // 8) <= len(siguiente) <= n:
                        break
                    caras |= nuevas
                    dentro |= anillo
                    anillo = siguiente
                    continue
                break
            else:
                salida.append((caras, anillo, fondo))
    return salida


def cuencas_de_facerig(m, ojos, tol=0.02, factor=RADIO_CUENCA):
    """Cuencas hechas por FaceRig (``cuenca``) entre las caras de piel: un borde que está entero a ``factor``
    radios del centro de un ojo y un anillo de cuadriláteros que lo une al párpado. ``{lado: caras}``."""
    salida = {}
    ciclos = ciclos_borde(m, m.piel)
    cv = _caras_de_vertice(m)
    for lado, (c, r) in sorted((ojos or {}).items()):
        for ciclo in ciclos:
            if len(ciclo) < comprobaciones.MIN_PUNTOS_BORDE:
                continue
            if max(abs(math.dist(m.puntos[v], c) / r - factor) for v in ciclo) > tol:
                continue
            en = set(ciclo)
            caras = {f for v in ciclo for f in cv[v] if m.piel(f)}
            if len(caras) == len(ciclo) and all(len(m.caras[f]) == 4 and sum(1 for v in m.caras[f] if v in en) == 2
                                                for f in caras):
                salida[lado] = caras
                break
    return salida


def _vecinas(m, valida):
    """``{cara: [caras que comparten una arista con ella]}`` (entre las que ``valida`` deja)."""
    salida = {}
    for fs in aristas(m, valida).values():
        if len(fs) == 2:
            salida.setdefault(fs[0], []).append(fs[1])
            salida.setdefault(fs[1], []).append(fs[0])
    return salida


def _trozos(caras, vecinas):
    resto, salida = set(caras), []
    while resto:
        f = resto.pop()
        trozo, pila = {f}, [f]
        while pila:
            for g in vecinas.get(pila.pop(), ()):
                if g in resto:
                    resto.discard(g)
                    trozo.add(g)
                    pila.append(g)
        salida.append(trozo)
    return salida


def _limpiar(m, sel, semilla, vecinas):
    """Lo que se queda del relleno: el trozo de la semilla, sin islas de piel dentro ni picos sueltos."""
    for _ in range(3):
        sel = next((t for t in _trozos(sel, vecinas) if semilla in t), set())
        piel = _trozos([f for f in range(len(m.caras)) if m.piel(f) and f not in sel], vecinas)
        if piel:
            mayor = max(piel, key=len)
            for t in piel:  # un trozo de piel rodeado por el relleno (no uno suelto en otro sitio)
                alrededor = {g for f in t for g in vecinas.get(f, ()) if g not in t}
                if t is not mayor and alrededor and alrededor <= sel:
                    sel |= t
        cambio = False
        for f in list(sel):
            if f != semilla and sum(1 for g in vecinas.get(f, ()) if g in sel) <= 1:
                sel.discard(f)
                cambio = True
        for f in range(len(m.caras)):
            n = len(vecinas.get(f, ()))
            if f not in sel and m.piel(f) and n >= 3 and sum(1 for g in vecinas[f] if g in sel) >= n - 1:
                sel.add(f)
                cambio = True
        if not cambio:
            break
    return sel


def bordes_nuevos(m, caras, etiqueta=BOCA):
    """Bucles de borde de la piel que aparecen al etiquetar ``caras`` como ``etiqueta``."""
    viejos = {frozenset(c) for c in ciclos_borde(m, m.piel)}
    etiquetas = [etiqueta if f in caras else e for f, e in enumerate(m.etiquetas)]
    otra = Malla(m.puntos, m.caras, etiquetas=etiquetas)
    return [c for c in ciclos_borde(otra, otra.piel) if frozenset(c) not in viejos]


def _boca_creible(m, borde, y_boca, D):
    """El borde que dejaría el saco es una boca: delante, en el centro y a la altura de ``y_boca``."""
    (x0, _, z0), (x1, _, z1) = m.caja()
    pts = [m.puntos[v] for v in borde]
    if len(pts) < comprobaciones.MIN_PUNTOS_BORDE:
        return False
    cx = sum(p[0] for p in pts) / len(pts)
    cz = sum(p[2] for p in pts) / len(pts)
    ancho = max(p[0] for p in pts) - min(p[0] for p in pts)
    ys = [p[1] for p in pts]
    return (abs(cx) < 0.06 * (x1 - x0) and cz > (z0 + z1) / 2.0 and ancho > 0.2 * D
            and (y_boca is None or min(ys) - 0.15 * D <= y_boca <= max(ys) + 0.15 * D))


def saco_existente(m, y_boca, D, rayos=None):
    """Interior de la boca modelado (sin etiqueta): las caras de la cavidad que hay detrás de los labios. None si
    no la hay.

    La semilla es la primera cara mirando hacia delante que se ve de frente, por el centro y a la altura
    ``y_boca`` (la del hueco entre los dientes), más de ``HONDO_INTERIOR`` D por detrás de los labios. Desde ella se
    extiende por las caras que, mirando por su normal, tienen otra piel delante a menos de ``MIRA_INTERIOR`` D (las
    de dentro de la cavidad; la piel de fuera mira al aire). Lo que queda tiene que dejar un solo borde nuevo: el de
    los labios."""
    if D <= 0.0:
        return None
    rayos = rayos or Rayos(m, m.piel)
    z_alto = rayos.hi[2] + D
    abajo = (0.0, 0.0, -1.0)
    labios = []
    for k in range(-15, 16):
        h = rayos.primero((0.0, y_boca + 0.01 * k * D, z_alto), abajo)
        if h is not None:
            labios.append(z_alto - h[0])
    if not labios:
        return None
    z_labios = max(labios)
    semilla = None
    for dy in (0.0, 0.01, -0.01, 0.02, -0.02, 0.03, -0.03):
        for t, f in rayos.cortes((0.0, y_boca + dy * D, z_alto), abajo):
            n = _normal_cara(m, m.caras[f])
            if z_alto - t < z_labios - HONDO_INTERIOR * D and n is not None and n[2] > 0.2:
                semilla = f
                break
        if semilla is not None:
            break
    if semilla is None:
        return None
    media, bajo, alto = ZONA_INTERIOR
    P = m.puntos
    vecinas = _vecinas(m, m.piel)
    cavidad = {}

    def dentro(f):
        if f not in cavidad:
            c = m.caras[f]
            cen = [sum(P[v][i] for v in c) / len(c) for i in range(3)]
            n = _normal_cara(m, c)
            cavidad[f] = (n is not None and abs(cen[0]) < media * D and y_boca - bajo * D < cen[1] < y_boca + alto * D
                          and rayos.primero([cen[i] + n[i] * 1e-4 * D for i in range(3)], n, MIRA_INTERIOR * D,
                                            excluir=(f,)) is not None)
        return cavidad[f]

    sel, pila = {semilla}, [semilla]
    while pila:
        for g in vecinas.get(pila.pop(), ()):
            if g not in sel and dentro(g):
                sel.add(g)
                pila.append(g)
    sel = _limpiar(m, sel, semilla, vecinas)
    nuevos = bordes_nuevos(m, sel)
    if len(nuevos) != 1 or not _boca_creible(m, nuevos[0], y_boca, D):
        return None
    return sel


def reconocer_interior(m, ojos=None, y_boca=None):
    """Etiqueta las caras de dentro que han perdido su etiqueta: el saco de la boca y las cuencas de FaceRig, o
    la cavidad de la boca modelada (con ``y_boca``, la altura del hueco entre los dientes). Si la malla ya tiene
    caras de la boca o de las cuencas, eso no se toca. Devuelve ``{etiqueta: caras}`` de lo que ha etiquetado."""
    hechas = {}
    y_ojos = sum(c[1] for c, _ in ojos.values()) / len(ojos) if ojos else None
    if BOCA not in m.etiquetas:
        if y_ojos is not None and y_boca is not None:
            D = y_ojos - y_boca
        else:
            (_, y0, _), (_, y1, _) = m.caja()
            D = 0.21 * (y1 - y0)
        caras = None
        for saco, borde, fondo in saco_de_facerig(m):
            pts = [m.puntos[v] for v in borde]
            cz = sum(p[2] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            if (_boca_creible(m, borde, y_boca, D) and m.puntos[fondo][2] < cz - 0.2 * D
                    and (y_ojos is None or cy < y_ojos)):
                caras = saco
                break
        if caras is None and y_boca is not None and (y_ojos is None or y_boca < y_ojos):
            caras = saco_existente(m, y_boca, D)
        if caras:
            for f in caras:
                m.etiquetas[f] = BOCA
            hechas[BOCA] = set(caras)
    if CUENCA not in m.etiquetas and ojos:
        cuencas = cuencas_de_facerig(m, ojos)
        if cuencas:
            todas = set().union(*cuencas.values())
            for f in todas:
                m.etiquetas[f] = CUENCA
            hechas[CUENCA] = todas
    return hechas
