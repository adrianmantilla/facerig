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
        for ciclo in ciclos_borde(m, m.piel):
            if len(ciclo) <= 16 and any(tuple(m.puntos[v]) in tocadas for v in ciclo):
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


def caras_sobrantes(m):
    """Caras que sobran para que ninguna arista tenga más de dos (las «aletas» de las mallas generadas).

    Va quitando la cara que toca más aristas con exceso; a igualdad, la de menos lados y menos área.
    """
    vivas = set(range(len(m.caras)))
    quitar = []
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
        hechos = 0
        for i, ciclo in enumerate(ciclos):
            if i in guardar or len(ciclo) > max_puntos:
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
    nuevas = []
    for fi, c in enumerate(m.caras):
        if len(c) <= 4:
            continue
        cu = m.caras_uv[fi] if m.con_uv else None
        for k in range(1, len(c) - 1):
            nuevas.append(([c[0], c[k], c[k + 1]], [cu[0], cu[k], cu[k + 1]] if cu else None,
                           m.materiales[fi], m.etiquetas[fi]))
    if nuevas:
        m.quitar_caras([i for i, c in enumerate(m.caras) if len(c) > 4])
        for c, cu, mat, et in nuevas:
            m.anadir_cara(c, cu, mat, et)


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

