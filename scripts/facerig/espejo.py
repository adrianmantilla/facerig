"""Parejas de vértices en espejo (plano X = 0) y espejo de formas. No depende de Maya.

Con topología simétrica cada vértice tiene una pareja exacta. Si no la tiene, se usa el
vértice más cercano al punto reflejado (espejo «por proximidad»): funciona, pero es menos
preciso donde la malla no casa.
"""

import math


class Rejilla(object):
    """Búsqueda rápida del vértice más cercano con una rejilla de celdas cúbicas."""

    def __init__(self, puntos, celda):
        self.puntos = puntos
        self.celda = celda
        self.celdas = {}
        for i, p in enumerate(puntos):
            self.celdas.setdefault(self._clave(p), []).append(i)
        # las celdas con algún punto caben entre estos índices: fuera de ellos no hace falta mirar
        claves = list(self.celdas) or [(0, 0, 0)]
        self.minimo = tuple(min(k[e] for k in claves) for e in range(3))
        self.maximo = tuple(max(k[e] for k in claves) for e in range(3))

    def _clave(self, p):
        c = self.celda
        return (int(math.floor(p[0] / c)), int(math.floor(p[1] / c)), int(math.floor(p[2] / c)))

    def _cascara(self, centro, anillo):
        """Las celdas a distancia ``anillo`` (en celdas, la mayor de las tres) de ``centro`` que caen entre las que
        tienen puntos, en orden (dx, dy, dz) creciente: las mismas y en el mismo orden que recorriendo el cubo entero
        y saltando lo de dentro, pero sin pasar por lo de dentro ni por lo que queda fuera de la rejilla."""
        tramos = [(max(-anillo, self.minimo[e] - centro[e]), min(anillo, self.maximo[e] - centro[e])) for e in range(3)]
        if any(a > b for a, b in tramos):
            return
        (x0, x1), (y0, y1), (z0, z1) = tramos
        cx, cy, cz = centro
        for dx in range(x0, x1 + 1):
            borde_x = abs(dx) == anillo
            for dy in range(y0, y1 + 1):
                if borde_x or abs(dy) == anillo:
                    for dz in range(z0, z1 + 1):
                        yield (cx + dx, cy + dy, cz + dz)
                else:
                    for dz in ((-anillo, anillo) if anillo else (0,)):
                        if z0 <= dz <= z1:
                            yield (cx + dx, cy + dy, cz + dz)

    def cercano(self, p, max_anillos=6, hasta=None):
        """(índice, distancia) del vértice más cercano a ``p``, o (-1, inf) si no hay ninguno cerca.

        Con ``hasta`` (una distancia), solo se busca hasta ahí: lo que quede más lejos no se encuentra (sale
        (-1, inf)); lo que haya más cerca sale igual que sin ``hasta``."""
        centro = cx, cy, cz = self._clave(p)
        if hasta is not None:  # un punto a menos de ``hasta`` cae como mucho a tantas celdas
            max_anillos = min(max_anillos, int(math.floor(hasta / self.celda)) + 1)
        (ax, ay, az), (bx, by, bz) = self.minimo, self.maximo
        # los anillos que no llegan a ninguna celda con puntos (el punto cae lejos de la malla) no se miran
        primero = max(ax - cx, cx - bx, ay - cy, cy - by, az - cz, cz - bz, 0)
        ultimo = max(abs(ax - cx), abs(bx - cx), abs(ay - cy), abs(by - cy), abs(az - cz), abs(bz - cz))
        # hasta dónde el anillo cae entero dentro de la rejilla (y se puede recorrer con la lista hecha)
        dentro = min(cx - ax, bx - cx, cy - ay, by - cy, cz - az, bz - cz)
        celdas, puntos = self.celdas, self.puntos
        px, py, pz = p
        mejor, dmejor = -1, float("inf")
        for anillo in range(primero, min(max_anillos, ultimo) + 1):
            if anillo <= dentro and anillo < len(_CASCARAS):
                claves = [(cx + dx, cy + dy, cz + dz) for dx, dy, dz in _CASCARAS[anillo]]
            else:
                claves = self._cascara(centro, anillo)
            for clave in claves:
                lista = celdas.get(clave)
                if not lista:
                    continue
                for i in lista:
                    q = puntos[i]
                    d = (q[0] - px) ** 2 + (q[1] - py) ** 2 + (q[2] - pz) ** 2
                    if d < dmejor:
                        mejor, dmejor = i, d
            # ya no puede haber nada más cerca que lo encontrado fuera de este anillo
            if mejor >= 0 and math.sqrt(dmejor) <= anillo * self.celda:
                break
        if hasta is not None and mejor >= 0 and math.sqrt(dmejor) > hasta:
            return -1, float("inf")
        return mejor, math.sqrt(dmejor)


def _cascaras(n):
    """Las celdas de los primeros ``n`` anillos alrededor de (0, 0, 0), cada anillo en orden (dx, dy, dz) creciente."""
    salida = []
    for anillo in range(n):
        r = range(-anillo, anillo + 1)
        salida.append([(dx, dy, dz) for dx in r for dy in r for dz in r if max(abs(dx), abs(dy), abs(dz)) == anillo])
    return salida


_CASCARAS = _cascaras(5)


def _tamano_celda(puntos):
    xs = [p[0] for p in puntos]
    ys = [p[1] for p in puntos]
    zs = [p[2] for p in puntos]
    volumen = max(max(xs) - min(xs), 1e-6) * max(max(ys) - min(ys), 1e-6) * max(max(zs) - min(zs), 1e-6)
    return max((volumen / max(len(puntos), 1)) ** (1.0 / 3.0) * 1.5, 1e-6)


def _tolerancia(puntos):
    return max(max(abs(p[0]) for p in puntos), 1e-6) * 2e-3


def mapa(puntos, tolerancia=None):
    """Pareja de cada vértice: ``(parejas, exactos)``.

    ``parejas[i]`` es el índice del vértice en espejo de ``i`` (siempre hay uno: si no es
    exacto, el más cercano). ``exactos`` es la fracción de vértices con pareja a menos de
    ``tolerancia`` (por defecto, una milésima del tamaño de la malla).
    """
    if not puntos:
        return [], 1.0
    celda = _tamano_celda(puntos)
    if tolerancia is None:
        tolerancia = _tolerancia(puntos)
    rejilla = Rejilla(puntos, celda)
    parejas = []
    exactos = 0
    for p in puntos:
        i, d = rejilla.cercano((-p[0], p[1], p[2]), max_anillos=40)
        parejas.append(i)
        if d <= tolerancia:
            exactos += 1
    return parejas, exactos / float(len(puntos))


def rejilla_fina(puntos, tolerancia):
    """Una rejilla con celdas del tamaño de ``tolerancia`` (el doble): para saber si hay un vértice a menos de ella
    basta mirar las celdas de al lado."""
    xs = [p[0] for p in puntos]
    ys = [p[1] for p in puntos]
    zs = [p[2] for p in puntos]
    lado = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), 1e-6)
    return Rejilla(puntos, max(2.0 * tolerancia, lado / 4000.0, 1e-9))


def simetria(puntos, tolerancia=None):
    """La ``exactos`` de ``mapa`` (la fracción de vértices con pareja en espejo a menos de ``tolerancia``), sin buscar
    las parejas que no lo son: con la cabeza lejos de X = 0, los reflejos caen lejos de la malla y buscar su vértice
    más cercano es lento (y no cuenta para la fracción). Sale lo mismo que en ``mapa``."""
    if not puntos:
        return 1.0
    if tolerancia is None:
        tolerancia = _tolerancia(puntos)
    rejilla = rejilla_fina(puntos, tolerancia)
    exactos = sum(1 for p in puntos if rejilla.cercano((-p[0], p[1], p[2]), max_anillos=40, hasta=tolerancia)[0] >= 0)
    return exactos / float(len(puntos))


def espejar_forma(indices, deltas, parejas, puntos, hacia="R"):
    """Copia al otro lado lo que una forma hace en un lado.

    Devuelve la forma reflejada entera (la del lado ``hacia``): cada vértice toma el delta de
    su pareja con la X cambiada de signo. También los del otro lado de X = 0, porque una forma
    de lado puede pasar un poco del centro (la sonrisa de una boca estrecha, el interior de la
    boca) y esa parte también tiene que reflejarse.
    """
    origen = dict(zip(indices, deltas))
    salida = {}
    for i in range(len(puntos)):
        d = origen.get(parejas[i])
        if d is not None:
            salida[i] = (-d[0], d[1], d[2])
    orden = sorted(salida)
    return orden, [salida[i] for i in orden]


def simetrizar(indices, deltas, parejas, puntos, desde="L"):
    """Una forma de centro esculpida en un lado: copia ese lado al otro y deja el centro."""
    origen = dict(zip(indices, deltas))
    salida = {}
    for i, p in enumerate(puntos):
        lado_origen = (p[0] >= 0) if desde == "L" else (p[0] <= 0)
        if lado_origen:
            if i in origen:
                salida[i] = origen[i]
        else:
            d = origen.get(parejas[i])
            if d is not None:
                salida[i] = (-d[0], d[1], d[2])
    orden = sorted(salida)
    return orden, [salida[i] for i in orden]
