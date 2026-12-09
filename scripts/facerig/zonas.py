"""Zonas de la cara medidas sobre la propia piel. No depende de Maya.

Para que los pesos y las formas sirvan en cualquier cabeza, la boca y los ojos no se parten por la
altura (una línea horizontal falla en cuanto la boca se curva o el labio de arriba cuelga), sino por la
piel: el borde de los labios se parte en las comisuras en un arco de arriba y otro de abajo, y cada
vértice sabe a qué distancia está de cada arco **andando por la piel**. Por la piel, el labio de arriba
solo toca al de abajo en las comisuras, así que nunca queda «del lado de abajo», tenga la forma que
tenga. Con los párpados igual, con el borde de cada ojo partido en sus dos esquinas.

Lo que FaceRig añade por dentro (el saco de la boca, las cuencas de los ojos) se mide aparte, por sus
propias caras: si no, el saco uniría por dentro el labio de arriba con el de abajo.

Si la malla no tiene el borde de la boca (por ejemplo, porque trae la boca por dentro modelada), las
preguntas devuelven None y quien llama usa la línea curva de la boca sacada de las guías
(``linea_boca``).
"""

import heapq
import math

from facerig import reparar


def suave(e0, e1, x):
    """Paso suave de 0 (en e0) a 1 (en e1); también con e0 > e1 y con x infinito."""
    if e0 == e1:
        return 1.0 if x >= e1 else 0.0
    t = (x - e0) / (e1 - e0)
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return t * t * (3.0 - 2.0 * t)

INF = float("inf")


def grafo(m, valida):
    """``{v: [(vecino, largo), ...]}`` por las aristas de las caras para las que ``valida(i)``."""
    vecinos = {}
    for f, c in enumerate(m.caras):
        if not valida(f):
            continue
        n = len(c)
        for k in range(n):
            a, b = c[k], c[(k + 1) % n]
            vecinos.setdefault(a, set()).add(b)
            vecinos.setdefault(b, set()).add(a)
    P = m.puntos
    return {v: [(w, math.dist(P[v], P[w])) for w in ws] for v, ws in vecinos.items()}


def distancias(g, fuentes, n, limite=INF):
    """Distancia por las aristas de ``g`` desde el vértice más cercano de ``fuentes`` (Dijkstra). Lista de
    ``n`` valores; ``INF`` donde no se llega (o más allá de ``limite``)."""
    d = [INF] * n
    cola = []
    for s in fuentes:
        if d[s] > 0.0:
            d[s] = 0.0
            cola.append((0.0, s))
    heapq.heapify(cola)
    while cola:
        dv, v = heapq.heappop(cola)
        if dv > d[v]:
            continue
        for w, largo in g.get(v, ()):
            nd = dv + largo
            if nd < d[w] and nd <= limite:
                d[w] = nd
                heapq.heappush(cola, (nd, w))
    return d


def partir(ciclo, puntos):
    """Parte un borde (boca, párpado) en sus dos esquinas (lo más a la izquierda y a la derecha).
    Devuelve ``(arriba, abajo, (esquina_izq, esquina_der))`` sin las esquinas en los arcos, o None."""
    n = len(ciclo)
    if n < 4:
        return None
    i0 = min(range(n), key=lambda k: puntos[ciclo[k]][0])
    i1 = max(range(n), key=lambda k: puntos[ciclo[k]][0])
    a = [ciclo[(i0 + k) % n] for k in range(1, (i1 - i0) % n)]
    b = [ciclo[(i1 + k) % n] for k in range(1, (i0 - i1) % n)]
    if not a or not b:
        return None

    def alto(arco):
        return sum(puntos[v][1] for v in arco) / len(arco)

    arriba, abajo = (a, b) if alto(a) >= alto(b) else (b, a)
    return arriba, abajo, (ciclo[i0], ciclo[i1])


def _tramo(arco, puntos):
    """El arco como [(x, y)] ordenado por x."""
    return sorted((puntos[v][0], puntos[v][1]) for v in arco)


def _interpolar(tramo, x):
    if x <= tramo[0][0]:
        return tramo[0][1]
    if x >= tramo[-1][0]:
        return tramo[-1][1]
    lo, hi = 0, len(tramo) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if tramo[mid][0] <= x:
            lo = mid
        else:
            hi = mid
    (x0, y0), (x1, y1) = tramo[lo], tramo[hi]
    t = (x - x0) / (x1 - x0) if x1 > x0 else 0.0
    return y0 + t * (y1 - y0)


def linea_boca(pos):
    """La línea de la boca sacada de las guías: una parábola que pasa por el centro (entre las guías de los
    labios) y por las comisuras. ``x -> y``. Sirve cuando la malla no tiene el borde de la boca."""
    y_c = (pos["C_labio_sup"][1] + pos["C_labio_inf"][1]) / 2.0
    com = pos.get("L_comisura")
    if com is None or abs(com[0]) < 1e-6:
        return lambda x: y_c
    cx, y_e = abs(com[0]), com[1]
    k = (y_e - y_c) / (cx * cx)
    return lambda x: y_c + k * min(x * x, cx * cx)


class Mapa(object):
    """Zonas de la boca y los ojos de una cabeza (``reparar.Malla`` con las etiquetas de lo de dentro).

    ``ojos``: ``{"L": (centro, radio), ...}`` para reconocer los bordes de los párpados. ``y_dientes``: la altura
    del hueco entre los incisivos (``malla_maya.y_dientes``), si se sabe: la boca es el borde que está a su altura,
    no un agujero más ancho en otro sitio (como al revisar la cabeza, ``reparar.reconocer``). ``caras_piel``: las
    caras de la piel (sin lo que FaceRig añade por dentro).
    """

    def __init__(self, m, ojos=None, y_dientes=None):
        self.puntos = m.puntos
        n = self.n = len(m.puntos)
        # la piel como grafo ({v: [(vecino, largo)]}): para medir y suavizar los pesos por ella
        piel = self.piel = grafo(m, m.piel)
        # y sus caras: para saber qué se ve de frente (``tapados``) y por dónde se cierra el ojo (``pesos``)
        self.caras_piel = [c for f, c in enumerate(m.caras) if m.piel(f)]
        _, ciclos, indices = reparar.reconocer(m, ojos, y_dientes)
        dentro = {}
        for i, e in enumerate(m.etiquetas):
            if e is not None:
                dentro.setdefault(e, set()).add(i)
        self.boca = None
        self.ojos = {}
        if "boca" in indices:
            self.boca = partir(ciclos[indices["boca"]], m.puntos)
        if self.boca:
            arriba, abajo, _ = self.boca
            self._b_sup = distancias(piel, arriba, n)
            self._b_inf = distancias(piel, abajo, n)
            caras = dentro.get(reparar.BOCA)
            if caras:  # el saco, por sus propias caras
                g = grafo(m, lambda i: i in caras)
                self._completar(self._b_sup, distancias(g, arriba, n), g)
                self._completar(self._b_inf, distancias(g, abajo, n), g)
            self._arriba = _tramo(arriba + list(self.boca[2]), m.puntos)
            self._abajo = _tramo(abajo + list(self.boca[2]), m.puntos)
        self._o = {}
        caras_cuenca = dentro.get(reparar.CUENCA)
        g_cuenca = grafo(m, lambda i: i in caras_cuenca) if caras_cuenca else None
        for lado in ("L", "R"):
            if lado not in indices:
                continue
            partes = partir(ciclos[indices[lado]], m.puntos)
            if not partes:
                continue
            self.ojos[lado] = partes
            sup = distancias(piel, partes[0], n)
            inf = distancias(piel, partes[1], n)
            if g_cuenca:
                self._completar(sup, distancias(g_cuenca, partes[0], n), g_cuenca)
                self._completar(inf, distancias(g_cuenca, partes[1], n), g_cuenca)
            self._o[lado] = (sup, inf)
        self._dentro = set()
        piel_v = set(piel)
        for caras in dentro.values():
            for f in caras:
                self._dentro.update(v for v in m.caras[f] if v not in piel_v)
        self._rejilla = None

    @staticmethod
    def _completar(d, d_dentro, g):
        """Los vértices que solo son de dentro toman la distancia medida por dentro."""
        for v in g:
            if d_dentro[v] < INF and (d[v] == INF):
                d[v] = d_dentro[v]

    # --- boca --------------------------------------------------------------------------------------

    def lado_boca(self, i):
        """Distancia con signo a la línea de la boca, por la piel: positiva del lado del labio de abajo,
        negativa del de arriba. None si no se sabe."""
        if not self.boca:
            return None
        a, b = self._b_sup[i], self._b_inf[i]
        if a == INF and b == INF:
            return None
        if a == INF:
            return INF
        if b == INF:
            return -INF
        return (a - b) / 2.0

    def de_abajo(self, i):
        """El vértice va con el labio de abajo (True), con el de arriba (False) o no se sabe (None)."""
        s = self.lado_boca(i)
        return None if s is None else s > 0.0

    def t_boca(self, i):
        """0 en el borde del labio de arriba, 1 en el de abajo, 0,5 a medio camino (por la piel)."""
        a, b = (self._b_sup[i], self._b_inf[i]) if self.boca else (INF, INF)
        if a == INF and b == INF:
            return None
        if a == INF:
            return 1.0
        if b == INF:
            return 0.0
        return a / (a + b) if a + b > 0.0 else 0.5

    def borde_boca(self, i):
        """Distancia por la piel al borde de los labios (INF si no se llega, None sin borde)."""
        if not self.boca:
            return None
        return min(self._b_sup[i], self._b_inf[i])

    def media_boca(self):
        """Media anchura de la boca medida en el borde (de comisura a comisura), o None."""
        if not self.boca:
            return None
        a, b = self.boca[2]
        return abs(self.puntos[a][0] - self.puntos[b][0]) / 2.0

    def hueco(self, x):
        """Separación entre el borde de arriba y el de abajo en ``x`` (0 en las comisuras), o None."""
        if not self.boca:
            return None
        return max(_interpolar(self._arriba, x) - _interpolar(self._abajo, x), 0.0)

    def dentro(self, i):
        """El vértice es solo de lo que FaceRig añadió por dentro (saco de la boca, cuencas)."""
        return i in self._dentro

    def tapados(self, caja, margen, celdas=48):
        """Vértices de la piel dentro de ``caja`` (``(x0, x1, y0, y1)``) con piel delante, hacia +z, a más de
        ``margen``: lo que no se ve de frente (el saco de la boca cuando es de la propia malla, por ejemplo)."""
        x0, x1, y0, y1 = caja
        P = self.puntos
        candidatos = [v for v in self.piel if x0 <= P[v][0] <= x1 and y0 <= P[v][1] <= y1]
        if not candidatos:
            return set()
        cw, ch = max((x1 - x0) / celdas, 1e-9), max((y1 - y0) / celdas, 1e-9)

        def celda(x, y):
            return min(max(int((x - x0) / cw), 0), celdas - 1), min(max(int((y - y0) / ch), 0), celdas - 1)

        rejilla = {}
        for c in self.caras_piel:
            for k in range(1, len(c) - 1):  # en abanico, por triángulos
                t = (c[0], c[k], c[k + 1])
                xs, ys = [P[v][0] for v in t], [P[v][1] for v in t]
                if max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1:
                    continue
                (a0, b0), (a1, b1) = celda(min(xs), min(ys)), celda(max(xs), max(ys))
                for a in range(a0, a1 + 1):
                    for b in range(b0, b1 + 1):
                        rejilla.setdefault((a, b), []).append(t)
        salida = set()
        for v in candidatos:
            x, y, z = P[v]
            for t in rejilla.get(celda(x, y), ()):
                if v in t:
                    continue
                (ax, ay, az), (bx, by, bz), (cx, cy, cz) = P[t[0]], P[t[1]], P[t[2]]
                det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
                if abs(det) < 1e-12:
                    continue
                l1 = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / det
                l2 = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / det
                l3 = 1.0 - l1 - l2
                if min(l1, l2, l3) >= -1e-6 and l1 * az + l2 * bz + l3 * cz > z + margen:
                    salida.add(v)
                    break
        return salida

    def y_linea(self, x):
        """Altura de la línea de la boca en ``x``: a medio camino entre el borde de arriba y el de abajo
        (más allá de las comisuras, la de la comisura). None sin borde de la boca."""
        if not self.boca:
            return None
        return (_interpolar(self._arriba, x) + _interpolar(self._abajo, x)) / 2.0

    def pareja_labio(self, i):
        """El vértice del otro labio enfrente de ``i`` (el más cercano a su reflejo por la línea de la
        boca, del otro lado). None si no se sabe."""
        s = self.lado_boca(i)
        if s is None:
            return None
        p = self.puntos[i]
        y = 2.0 * self.y_linea(p[0]) - p[1]
        mejor, dm = None, INF
        for j in self._cerca((p[0], y, p[2])):
            sj = self.lado_boca(j)
            if sj is None or (sj > 0.0) == (s > 0.0) or j in self._dentro:
                continue
            q = self.puntos[j]
            d = (q[0] - p[0]) ** 2 + (q[1] - y) ** 2 + (q[2] - p[2]) ** 2
            if d < dm:
                mejor, dm = j, d
        return mejor

    def _cerca(self, p):
        if self._rejilla is None:
            xs = [q[0] for q in self.puntos]
            lado = (max(xs) - min(xs)) / 40.0 or 1.0
            self._celda = lado
            self._rejilla = {}
            for j, q in enumerate(self.puntos):
                self._rejilla.setdefault(self._clave(q), []).append(j)
        cx, cy, cz = self._clave(p)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in self._rejilla.get((cx + dx, cy + dy, cz + dz), ()):
                        yield j

    def _clave(self, p):
        return tuple(int(math.floor(c / self._celda)) for c in p)

    # --- ojos --------------------------------------------------------------------------------------

    def lado_ojo(self, lado, i):
        """Distancia con signo al corte entre los párpados, por la piel: positiva del lado del párpado de
        arriba. None si no se sabe."""
        if lado not in self._o:
            return None
        sup, inf = self._o[lado]
        a, b = sup[i], inf[i]
        if a == INF and b == INF:
            return None
        if a == INF:
            return -INF
        if b == INF:
            return INF
        return (b - a) / 2.0

    def borde_ojo(self, lado, i):
        """Distancia por la piel al borde de los párpados de ese ojo (INF si no se llega, None sin ojo)."""
        if lado not in self._o:
            return None
        sup, inf = self._o[lado]
        return min(sup[i], inf[i])


class Lados(object):
    """Para cada vértice, de qué lado de la boca y de cada ojo queda (0 a 1), con una transición suave.

    Lejos de la boca y de los ojos manda la altura respecto a la línea de la boca (curva: por las
    comisuras) o al corte entre los párpados. Junto a los labios y los párpados, si la malla tiene esos
    bordes (``mapa``), manda la distancia por la piel: así el labio de arriba no se cuela del lado de abajo
    aunque cuelgue por debajo de la línea, y al revés.
    """

    def __init__(self, puntos, pos, med, mapa=None):
        self.puntos = puntos
        self.pos = pos
        self.D = med["D"]
        self.mapa = mapa
        con_boca = mapa is not None and mapa.boca
        self.linea = mapa.y_linea if con_boca else linea_boca(pos)
        cx = (mapa.media_boca() if con_boca else None) or med["ancho_boca"] / 2.0
        self.cx = max(cx, 1e-3)

    def con_boca(self):
        return self.mapa is not None and bool(self.mapa.boca)

    def cerca_boca(self, i):
        """Cuánto manda la piel (y no la altura) en la boca: 1 en los labios, 0 lejos o más allá de las
        comisuras."""
        if not self.con_boca():
            return 0.0
        d = self.mapa.borde_boca(i)
        if d is None or d == INF:
            return 0.0
        x = abs(self.puntos[i][0])
        return (1.0 - suave(0.15 * self.D, 0.35 * self.D, d)) * (1.0 - suave(0.75 * self.cx, 1.0 * self.cx, x))

    def abajo(self, i, banda, arriba=0.25):
        """Cuánto va el vértice con el labio de abajo, de 0 a 1. La transición ocupa ``banda`` por debajo
        de la línea de la boca y ``arriba`` · ``banda`` por encima (en la piel: de distancia al borde)."""
        p = self.puntos[i]
        y_l = self.linea(p[0])
        fh = suave(y_l + arriba * banda, y_l - banda, p[1])
        if not self.con_boca():
            return fh
        mapa = self.mapa
        if mapa.dentro(i):
            t = mapa.t_boca(i)
            return fh if t is None else suave(0.35, 0.65, t)
        k = self.cerca_boca(i)
        if k <= 0.0:
            return fh
        s = mapa.lado_boca(i)
        if s is None:
            return fh
        ft = suave(-arriba * banda, banda, s)
        return fh + k * (ft - fh)

    def arriba_ojo(self, lado, i, banda):
        """Cuánto va el vértice con el párpado de arriba de ese ojo, de 0 a 1 (``banda``: media anchura de
        la transición)."""
        p = self.puntos[i]
        sup, inf = self.pos[lado + "_parpado_sup"], self.pos[lado + "_parpado_inf"]
        corte = (sup[1] + inf[1]) / 2.0
        fh = suave(corte - banda, corte + banda, p[1])
        mapa = self.mapa
        if mapa is None or lado not in mapa.ojos:
            return fh
        d = mapa.borde_ojo(lado, i)
        if d is None or d == INF:
            return fh
        ojo = self.pos[lado + "_ojo"]
        r = max(math.dist(sup, ojo), math.dist(inf, ojo), 1e-3)
        k = 1.0 - suave(0.35 * r, 0.7 * r, d)
        if k <= 0.0:
            return fh
        s = mapa.lado_ojo(lado, i)
        if s is None:
            return fh
        return fh + k * (suave(-banda, banda, s) - fh)

    def pareja(self, i):
        """El vértice del otro labio enfrente, o None (entonces se usa el punto reflejado)."""
        return self.mapa.pareja_labio(i) if self.con_boca() else None
