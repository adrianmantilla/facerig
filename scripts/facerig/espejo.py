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

    def _clave(self, p):
        c = self.celda
        return (int(math.floor(p[0] / c)), int(math.floor(p[1] / c)), int(math.floor(p[2] / c)))

    def cercano(self, p, max_anillos=6):
        """(índice, distancia) del vértice más cercano a ``p``, o (-1, inf) si no hay ninguno cerca."""
        cx, cy, cz = self._clave(p)
        mejor, dmejor = -1, float("inf")
        for anillo in range(max_anillos + 1):
            for dx in range(-anillo, anillo + 1):
                for dy in range(-anillo, anillo + 1):
                    for dz in range(-anillo, anillo + 1):
                        if max(abs(dx), abs(dy), abs(dz)) != anillo:
                            continue
                        for i in self.celdas.get((cx + dx, cy + dy, cz + dz), ()):
                            q = self.puntos[i]
                            d = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2
                            if d < dmejor:
                                mejor, dmejor = i, d
            # ya no puede haber nada más cerca que lo encontrado fuera de este anillo
            if mejor >= 0 and math.sqrt(dmejor) <= anillo * self.celda:
                break
        return mejor, math.sqrt(dmejor)


def _tamano_celda(puntos):
    xs = [p[0] for p in puntos]
    ys = [p[1] for p in puntos]
    zs = [p[2] for p in puntos]
    volumen = max(max(xs) - min(xs), 1e-6) * max(max(ys) - min(ys), 1e-6) * max(max(zs) - min(zs), 1e-6)
    return max((volumen / max(len(puntos), 1)) ** (1.0 / 3.0) * 1.5, 1e-6)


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
        xs = [abs(p[0]) for p in puntos]
        tolerancia = max(max(xs), 1e-6) * 2e-3
    rejilla = Rejilla(puntos, celda)
    parejas = []
    exactos = 0
    for p in puntos:
        i, d = rejilla.cercano((-p[0], p[1], p[2]), max_anillos=40)
        parejas.append(i)
        if d <= tolerancia:
            exactos += 1
    return parejas, exactos / float(len(puntos))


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
