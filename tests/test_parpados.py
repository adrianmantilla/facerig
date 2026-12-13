"""Párpados y ojos sin Maya: el factor del lagrimal, el alcance por la piel, el factor alisado por la malla,
el filo que se ve en la autocomprobación, lo que cierran el ojo las formas (para el tope del cierre), las formas
que cierran la rendija del ojo cerrado, lo que gira cada párpado al cerrar y la piel que crece con el ojo
(tamano_ojo)."""

import math
import unittest

import cara_malla
from facerig import autocomprobar, pesos, plantillas, zonas


def _cara():
    m = cara_malla.cara()
    pos = cara_malla.guias()
    med = plantillas.medidas(pos)
    mapa = zonas.Mapa(m, cara_malla.ojos())
    return m, pos, med, mapa


def _cerca(m, x, y):
    return min(range(len(m.puntos)), key=lambda i: math.dist(m.puntos[i][:2], (x, y)))


def _girar(p, centro, grados):
    """Gira ``p`` alrededor del eje X que pasa por ``centro`` (positivo: hacia abajo por delante)."""
    a = math.radians(grados)
    y, z = p[1] - centro[1], p[2] - centro[2]
    return (p[0], y * math.cos(a) - z * math.sin(a) + centro[1], y * math.sin(a) + z * math.cos(a) + centro[2])


class Lagrimal(unittest.TestCase):
    def test_perfil_sube_del_lagrimal_al_medio(self):
        m, pos, _, mapa = _cara()
        x_dentro, x_fuera, us, fs = pesos.perfil_lagrimal(m.puntos, mapa, "L", pos["L_ojo"])
        self.assertLess(abs(x_dentro), abs(x_fuera))
        self.assertEqual((us[0], fs[0]), (0.0, 0.0))
        self.assertEqual(us, sorted(us))
        self.assertTrue(all(b >= a - 1e-12 for a, b in zip(fs, fs[1:])))  # nunca baja hacia fuera
        self.assertTrue(all(f == 1.0 for u, f in zip(us, fs) if u >= 0.5))

    def test_factor_por_vertice(self):
        m, pos, _, mapa = _cara()
        f = pesos.factor_lagrimal(m.puntos, mapa, "L", pos["L_ojo"])
        self.assertEqual(len(f), len(m.puntos))
        self.assertTrue(all(0.0 <= v <= 1.0 for v in f))
        # de la esquina de dentro hacia la nariz no gira nada; del medio hacia fuera, todo
        self.assertEqual(f[_cerca(m, 1.0, 13.5)], 0.0)
        self.assertEqual(f[_cerca(m, 1.5, 14.0)], 0.0)
        self.assertEqual(f[_cerca(m, 2.8, 13.5)], 1.0)
        self.assertEqual(f[_cerca(m, 4.5, 13.0)], 1.0)
        # en medio, a medias y subiendo hacia fuera
        a, b = f[_cerca(m, 2.0, 13.5)], f[_cerca(m, 2.25, 13.5)]
        self.assertTrue(0.0 < a < b < 1.0)
        # el ojo de la derecha es el espejo
        g = pesos.factor_lagrimal(m.puntos, mapa, "R", pos["R_ojo"])
        self.assertAlmostEqual(g[_cerca(m, -2.0, 13.5)], a, places=6)

    def test_sin_borde_no_cambia_nada(self):
        m = cara_malla.cara(ojos_tapados=True)
        pos = cara_malla.guias()
        med = plantillas.medidas(pos)
        mapa = zonas.Mapa(m, cara_malla.ojos())
        self.assertIsNone(pesos.factor_lagrimal(m.puntos, mapa, "L", pos["L_ojo"]))
        con = pesos.calcular(m.puntos, pos, lados=zonas.Lados(m.puntos, pos, med, mapa))
        sin = pesos.calcular(m.puntos, pos, lados=zonas.Lados(m.puntos, pos, med))
        for k in (pesos.parpado("L", "sup"), pesos.parpado("L", "inf")):
            self.assertEqual(con[k], sin[k])


class AlcancePorLaPiel(unittest.TestCase):
    def test_pesos_de_los_parpados(self):
        m, pos, med, mapa = _cara()
        tabla = pesos.calcular(m.puntos, pos, lados=zonas.Lados(m.puntos, pos, med, mapa))
        r = pesos.radio_parpado(pos, "L")
        sup, inf = tabla[pesos.parpado("L", "sup")], tabla[pesos.parpado("L", "inf")]
        for i in range(len(m.puntos)):
            d = mapa.borde_ojo("L", i)
            if d is not None and pesos.ALCANCE_PARPADO[1] * r <= d < zonas.INF:
                self.assertEqual(sup[i] + inf[i], 0.0)  # la piel lejos del borde no va con el párpado
            if 0.0 < m.puntos[i][0] < 1.7 and abs(m.puntos[i][1] - 13.5) < 1.5:
                self.assertLess(sup[i] + inf[i], 0.01)  # entre el lagrimal y la nariz, casi nada
            self.assertAlmostEqual(sum(t[i] for t in tabla.values()), 1.0, places=6)
        arriba, _, _ = mapa.ojos["L"]
        self.assertGreater(min(sup[v] for v in arriba if abs(m.puntos[v][0] - 2.8) < 0.5), 0.95)

    def test_el_alcance_solo_quita_lejos_del_borde(self):
        m, pos, _, mapa = _cara()
        r = pesos.radio_parpado(pos, "L")
        f = pesos.factor_parpado(m.puntos, mapa, "L", pos["L_ojo"], r)
        lagrimal = pesos.factor_lagrimal(m.puntos, mapa, "L", pos["L_ojo"])
        a, b = pesos.ALCANCE_PARPADO
        arriba, abajo, esquinas = mapa.ojos["L"]
        x_dentro = min((m.puntos[k][0] for k in esquinas), key=abs)
        hay = {"junto": 0, "medio": 0}
        for i in range(len(m.puntos)):
            d = mapa.borde_ojo("L", i)
            self.assertTrue(0.0 <= f[i] <= 1.0)
            if d is None or d == zonas.INF:
                continue
            alcance = 1.0 - pesos.suave(a * r, b * r, d)
            self.assertLessEqual(f[i], alcance + 1e-9)  # el alcance alisado solo baja
            if f[i] > lagrimal[i] * alcance + 1e-9:
                # sube solo junto al lagrimal, donde la malla (de 0,25 en 0,25) no tiene vértices para el salto
                self.assertLess(abs(m.puntos[i][0] - x_dentro), 0.5 * r)
            if d >= b * r:
                self.assertEqual(f[i], 0.0)  # desde ALCANCE_PARPADO[1], nada
            elif d < 0.2 * r and lagrimal[i] == 1.0 and f[i] > 0.9:
                hay["junto"] += 1  # junto al borde y lejos del lagrimal, casi entero
            elif a * r < d < b * r and 0.0 < f[i] < lagrimal[i]:
                hay["medio"] += 1  # entre medias, a medias
        self.assertTrue(hay["junto"] and hay["medio"])
        for v in list(arriba) + list(abajo) + list(esquinas):
            self.assertAlmostEqual(f[v], lagrimal[v], places=12)  # el borde guarda el suyo


class _MapaDeTira(object):
    """Lo de ``zonas.Mapa`` que usa ``factor_parpado``, sobre una tira de vértices (``_tira``)."""

    def __init__(self, puntos, caras, bordes, distancias):
        self.puntos = puntos
        self.caras_piel = caras
        self._d = distancias
        self.ojos = {"L": bordes}

    def borde_ojo(self, lado, i):
        return self._d[i]


def _tira(n=21, abanico=False):
    """Dos filas de ``n`` vértices de x = 0 a 2 (el ojo, de x = 0,5 a 1,5) a la altura del ojo, unidas por
    cuadrados: la de arriba es el borde y la de abajo la piel de junto. Con ``abanico``, un vértice más, en medio
    del ojo y por detrás, unido por triángulos a toda la fila de abajo (como el forro del párpado de algunas
    cabezas realistas)."""
    puntos = [(2.0 * k / (n - 1), 0.1 * fila, 0.95) for fila in range(2) for k in range(n)]
    caras = [[k, k + 1, n + k + 1, n + k] for k in range(n - 1)]
    d = [0.0] * n + [0.1] * n
    if abanico:
        puntos.append((1.0, 0.05, 0.9))
        caras += [[2 * n, n + k + 1, n + k] for k in range(n - 1)]
        d.append(0.1)
    ojo = n // 4, 3 * n // 4  # esquinas: x = 0,5 y 1,5
    arriba = list(range(ojo[0] + 1, ojo[1]))
    return puntos, caras, (arriba, [], ojo), d


class AlisadoDelFactor(unittest.TestCase):
    """``factor_parpado`` alisa por la malla y solo baja, salvo el lagrimal donde salta dentro de una cara (ver
    ``pesos.SALTO_LAGRIMAL``)."""

    def _factores(self, abanico, lagrimal):
        puntos, caras, bordes, d = _tira(abanico=abanico)
        mapa = _MapaDeTira(puntos, caras, bordes, d)
        ojo = (1.0, 0.0, 0.0)
        original = pesos.factor_lagrimal
        pesos.factor_lagrimal = lambda puntos_, mapa_, lado, ojo_, de_mas=None: [lagrimal(p) for p in puntos_]
        try:
            return puntos, bordes, pesos.factor_parpado(puntos, mapa, "L", ojo, 1.0)
        finally:
            pesos.factor_lagrimal = original

    def test_en_una_malla_normal_solo_baja(self):
        def lagrimal(p):  # sube del lagrimal (x = 0,5) al medio en 0,4 de x: menos que el salto entre vecinos
            return min(max((p[0] - 0.5) / 0.4, 0.0), 1.0)
        puntos, (arriba, _, esquinas), f = self._factores(False, lagrimal)
        for i, p in enumerate(puntos):
            self.assertLessEqual(f[i], lagrimal(p) + 1e-12)
        for v in list(arriba) + list(esquinas):
            self.assertEqual(f[v], lagrimal(puntos[v]))  # el borde, igual
        bajan = [i for i, p in enumerate(puntos) if f[i] < lagrimal(p) - 1e-6]
        self.assertTrue(bajan)  # donde la rampa se dobla (llega a 1), baja un poco
        self.assertTrue(all(lagrimal(puntos[i]) - f[i] < 0.25 for i in bajan))

    def test_anillos(self):
        cadena = {k: {k - 1, k + 1} - {-1, 8} for k in range(8)}  # 0 - 1 - 2 - ... - 7
        pesos_ = pesos._anillos({0}, cadena, 1, 2)
        self.assertEqual(sorted(pesos_), [0, 1, 2, 3])
        for v, esperado in ((0, 1.0), (1, 1.0), (2, 2.0 / 3.0), (3, 1.0 / 3.0)):
            self.assertAlmostEqual(pesos_[v], esperado, places=12)
        self.assertEqual(pesos._anillos(set(), cadena, 1, 2), {})

    def test_en_un_abanico_sube_junto_al_lagrimal(self):
        def lagrimal(p):
            return min(max((p[0] - 0.5) / 0.4, 0.0), 1.0)
        puntos, _, sin = self._factores(False, lagrimal)
        _, _, con = self._factores(True, lagrimal)
        hub = len(puntos)
        self.assertLess(con[hub], 1.0)  # el vértice del abanico baja hacia lo que tiene alrededor
        n = len(puntos) // 2
        junto = [n + k for k in range(n) if puntos[n + k][0] <= 0.5]  # fila de abajo, del lagrimal a la nariz
        self.assertTrue(junto)
        self.assertTrue(all(con[i] > sin[i] + 1e-6 for i in junto))  # y lo de junto al lagrimal sube
        self.assertTrue(all(0.0 <= v <= 1.0 for v in con))


class FiloDelParpado(unittest.TestCase):
    def test_borde_escondido_detras_del_filo(self):
        """Si la piel de junto al borde de arriba queda más abajo que el propio borde (el borde va por dentro,
        detrás del filo), lo que cuenta es el filo: con el radio se ve que el párpado se pasa."""
        m, pos, _, mapa = _cara()
        centro = pos["L_ojo"]
        r = pesos.radio_parpado(pos, "L")
        arriba, _, _ = mapa.ojos["L"]
        filo = autocomprobar.filo_parpado(mapa, "L", r)
        self.assertTrue(set(arriba) <= set(filo[0]))
        borde = autocomprobar.medir_parpado(m.puntos, mapa, "L", centro)
        abierto = autocomprobar.medir_parpado(m.puntos, mapa, "L", centro, r)
        self.assertGreater(abierto, 5.0)
        self.assertLessEqual(abierto, borde + 1e-9)  # el filo nunca está más abierto que el borde
        # el párpado de arriba entero gira lo que mide abierto: los filos se tocan
        cerrado = list(m.puntos)
        for i in filo[0]:
            cerrado[i] = _girar(m.puntos[i], centro, abierto)
        self.assertAlmostEqual(autocomprobar.medir_parpado(cerrado, mapa, "L", centro, r), 0.0, delta=1e-6)
        # la piel de junto al borde (no el borde) baja 50° más: el borde no se entera, el filo sí
        bordes = set(arriba)
        for i in filo[0]:
            if i not in bordes:
                cerrado[i] = _girar(m.puntos[i], centro, abierto + 50.0)
        self.assertAlmostEqual(autocomprobar.medir_parpado(cerrado, mapa, "L", centro), borde - abierto, delta=1e-6)
        self.assertLess(autocomprobar.medir_parpado(cerrado, mapa, "L", centro, r), -10.0)


class CierreDeLasFormas(unittest.TestCase):
    def test_grados_que_cierra_una_forma(self):
        m, pos, _, mapa = _cara()
        centro = pos["L_ojo"]
        r = pesos.radio_parpado(pos, "L")
        arriba, abajo, _ = mapa.ojos["L"]
        filo = autocomprobar.filo_parpado(mapa, "L", r)

        def forma(vertices, grados):
            indices = sorted(set(vertices))
            girados = [_girar(m.puntos[i], centro, grados) for i in indices]
            return indices, [tuple(b - a for a, b in zip(m.puntos[i], q)) for i, q in zip(indices, girados)]

        def cierre(indices, deltas, lado="L"):
            return autocomprobar.cierre_forma(m.puntos, indices, deltas, mapa, lado, pos[lado + "_ojo"],
                                              pesos.radio_parpado(pos, lado))

        self.assertAlmostEqual(cierre(*forma(filo[1] + abajo, -10.0)), 10.0, places=6)  # sube el de abajo
        self.assertAlmostEqual(cierre(*forma(filo[0] + arriba, 5.0)), 5.0, places=6)  # baja el de arriba
        self.assertAlmostEqual(cierre(*forma(filo[0] + arriba, -5.0)), -5.0, places=6)  # lo abre
        self.assertAlmostEqual(cierre([], []), 0.0, places=9)
        # una forma del ojo L no cierra el R
        self.assertAlmostEqual(cierre(*forma(filo[1] + abajo, -10.0), lado="R"), 0.0, places=9)
        tapada = cara_malla.cara(ojos_tapados=True)  # sin borde del párpado
        sin_borde = zonas.Mapa(tapada, cara_malla.ojos())
        self.assertIsNone(autocomprobar.cierre_forma(tapada.puntos, [], [], sin_borde, "L", centro, r))


def _cerrar(m, mapa, pos, rendija=0.0, abierto=0.0):
    """Los dos ojos cerrados justo: cada tramo del filo de arriba (el de cada vértice del borde, como lo mide
    ``autocomprobar``) gira lo que le falta para llegar al de abajo; en el ojo L, ``rendija`` grados menos en
    el tramo de fuera (0.5 < u < 0.95) y ``abierto`` grados menos en todo el ojo. Devuelve los puntos y
    ``{vértice: (centro, grados)}``."""
    giros = {}
    for lado in ("L", "R"):
        centro, r = pos[lado + "_ojo"], pesos.radio_parpado(pos, lado)
        arriba, _, (e0, e1) = mapa.ojos[lado]
        tramo = 0.1 * abs(m.puntos[e1][0] - m.puntos[e0][0]) / 2.0
        filo = autocomprobar.filo_parpado(mapa, lado, r)
        faltas = autocomprobar._faltas(m.puntos, mapa, lado, centro, r, solo_medio=False)
        for v, (u, g) in zip(arriba, faltas):
            for i in filo[0]:
                if abs(m.puntos[i][0] - m.puntos[v][0]) <= tramo:
                    giros[i] = (centro, g - (rendija if lado == "L" and 0.5 < u < 0.95 else 0.0)
                                - (abierto if lado == "L" else 0.0))
    return _posar(m.puntos, giros), giros


def _posar(puntos, giros):
    return [_girar(p, *giros[i]) if i in giros else p for i, p in enumerate(puntos)]


class Rendija(unittest.TestCase):
    """La rendija que queda en un tramo del ojo cerrado y las dos formas que la cierran."""

    def _abierto(self, puntos, mapa, pos, lado="L"):
        """``{u: grados}`` que les faltan a los filos para tocarse, en cada vértice del borde de arriba."""
        f = autocomprobar._faltas(puntos, mapa, lado, pos[lado + "_ojo"], pesos.radio_parpado(pos, lado),
                                  solo_medio=False)
        return dict(f)

    def test_perfil(self):
        m, pos, _, mapa = _cara()
        c, r = pos["L_ojo"], pesos.radio_parpado(pos, "L")
        cerrado, _ = _cerrar(m, mapa, pos)
        self.assertTrue(all(abs(g) < 1e-6 for g in self._abierto(cerrado, mapa, pos).values()))
        us, gs = autocomprobar.perfil_rendija(cerrado, mapa, "L", c, r)
        self.assertEqual((us[0], us[-1], gs[0], gs[-1]), (0.0, 1.0, 0.0, 0.0))
        self.assertTrue(all(abs(g) < 1e-6 for g in gs))
        con, _ = _cerrar(m, mapa, pos, rendija=8.0)
        us, gs = autocomprobar.perfil_rendija(con, mapa, "L", c, r)
        self.assertEqual(us, sorted(set(us)))  # una u por tramo, en orden
        for u, g in zip(us, gs):
            if u < 0.4:
                self.assertAlmostEqual(g, 0.0, places=6)
            if 0.55 < u < 0.95:  # toda la rendija, entera; al lado, un poco
                self.assertAlmostEqual(g, 8.0, places=6)
            self.assertTrue(0.0 <= g <= 8.0 + 1e-6)
        self.assertTrue(0.0 < dict(zip(us, gs))[0.5] < 8.0)
        self.assertIsNone(autocomprobar.perfil_rendija(con, zonas.Mapa(cara_malla.cara(ojos_tapados=True),
                                                                        cara_malla.ojos()), "L", c, r))

    def test_las_formas_cierran_la_rendija(self):
        m, pos, _, mapa = _cara()
        cerrado, giros = _cerrar(m, mapa, pos, rendija=8.0)
        formas = autocomprobar.formas_rendija(cerrado, mapa, pos)
        self.assertEqual(sorted(formas), [("L", "inf"), ("L", "sup")])  # el R está cerrado justo
        antes = self._abierto(cerrado, mapa, pos)
        self.assertAlmostEqual(max(antes.values()), 8.0, places=6)
        altura = 0.3  # como en el rig: la de arriba con lo que cierra el de arriba y la de abajo con el de abajo
        movido = list(m.puntos)
        for (_, cual), (indices, deltas) in formas.items():
            k = 1.0 - altura if cual == "sup" else altura
            for i, d in zip(indices, deltas):
                movido[i] = tuple(movido[i][j] + k * d[j] for j in range(3))
        despues = self._abierto(_posar(movido, giros), mapa, pos)
        self.assertLess(max(despues.values()), 1e-6)  # no queda nada abierto
        self.assertGreater(min(despues.values()), -2.5)  # y al lado de la rendija se cruzan poco
        for u, g in despues.items():
            if 0.55 < u < 0.95:
                self.assertAlmostEqual(g, 0.0, delta=1e-6)

    def test_cada_forma_mueve_su_parpado_cerca_del_borde(self):
        m, pos, _, mapa = _cara()
        c, r = pos["L_ojo"], pesos.radio_parpado(pos, "L")
        cerrado, _ = _cerrar(m, mapa, pos, rendija=8.0)
        us, gs = autocomprobar.perfil_rendija(cerrado, mapa, "L", c, r)
        u_de = autocomprobar._u_ojo(mapa, "L")
        for cual, signo in (("sup", 1.0), ("inf", -1.0)):
            indices, deltas = autocomprobar.forma_rendija(mapa, "L", c, r, (us, gs), cual)
            self.assertTrue(indices)
            for i, d in zip(indices, deltas):
                self.assertGreater(signo * mapa.lado_ojo("L", i), 0.0)
                self.assertLess(mapa.borde_ojo("L", i), pesos.ALCANCE_PARPADO[1] * r)
                self.assertGreater(u_de(m.puntos[i]), 0.38)
                q = tuple(m.puntos[i][j] + d[j] for j in range(3))
                giro = autocomprobar._angulo(m.puntos[i], c) - autocomprobar._angulo(q, c)
                cerca = 1.0 - pesos.suave(pesos.ALCANCE_PARPADO[0] * r, pesos.ALCANCE_PARPADO[1] * r,
                                          mapa.borde_ojo("L", i))
                g = pesos.interpolar(us, gs, u_de(m.puntos[i]))
                self.assertAlmostEqual(giro, signo * g * cerca, places=6)  # baja el de arriba, sube el de abajo

    def test_cada_forma_con_sus_poses(self):
        """Cada forma con lo más abierto de sus poses (en el rig, el ojo cerrado a la altura de siempre y solo con
        su párpado): si solo deja rendija la pose del de abajo, solo hay la de abajo, la misma que con esa pose
        para las dos."""
        m, pos, _, mapa = _cara()
        justo, _ = _cerrar(m, mapa, pos)
        con, _ = _cerrar(m, mapa, pos, rendija=8.0)
        formas = autocomprobar.formas_rendija({"sup": [justo], "inf": [justo, con]}, mapa, pos)
        self.assertEqual(sorted(formas), [("L", "inf")])
        self.assertEqual(formas[("L", "inf")], autocomprobar.formas_rendija(con, mapa, pos)[("L", "inf")])
        formas = autocomprobar.formas_rendija({"sup": [con, justo], "inf": [justo]}, mapa, pos)
        self.assertEqual(sorted(formas), [("L", "sup")])
        self.assertEqual(formas[("L", "sup")], autocomprobar.formas_rendija(con, mapa, pos)[("L", "sup")])

    def test_sin_rendija_no_hay_formas(self):
        m, pos, _, mapa = _cara()
        cerrado, _ = _cerrar(m, mapa, pos)
        self.assertEqual(autocomprobar.formas_rendija(cerrado, mapa, pos), {})
        tapada = cara_malla.cara(ojos_tapados=True)
        self.assertEqual(autocomprobar.formas_rendija(tapada.puntos, zonas.Mapa(tapada, cara_malla.ojos()), pos), {})


class RepartoDelCierre(unittest.TestCase):
    """Cada párpado gira por su cuenta al cerrar: lo que le falta a cada uno con el ojo cerrado solo con él."""

    def test_lo_que_falta_a_cada_parpado(self):
        m, pos, med, mapa = _cara()
        justo, _ = _cerrar(m, mapa, pos)
        corto, _ = _cerrar(m, mapa, pos, abierto=3.0)  # el de abajo, que no llega: 3 grados en todo el ojo L
        salida = autocomprobar.medir(m.puntos, {"parpadeo_sup": justo, "parpadeo_inf": corto}, mapa, pos, med)
        self.assertEqual(sorted(salida["cierres"]), ["L", "R"])
        for valor, esperado in zip(salida["cierres"]["L"] + salida["cierres"]["R"], (0.0, 3.0, 0.0, 0.0)):
            self.assertAlmostEqual(valor, esperado, places=6)
        self.assertNotIn("cierres", autocomprobar.medir(m.puntos, {"parpadeo_sup": justo}, mapa, pos, med))

    def test_correcciones(self):
        medidas = {"parpados": {"L": 0.5, "R": 0.2}, "cierres": {"L": (-2.3, 3.0), "R": (0.4, -0.6)}}
        c = autocomprobar.correcciones(medidas)
        self.assertEqual(c["reparto"], {"L": (0.5, -2.3, 3.0)})  # el R, ya bien
        self.assertEqual(c["parpados"], {})
        self.assertTrue(autocomprobar.hay_que_corregir(c))
        # abierto a la altura de siempre aunque cada uno solo llegue igual que el otro
        self.assertEqual(autocomprobar.correcciones({"parpados": {"L": 2.0}, "cierres": {"L": (0.5, 0.2)}})["reparto"],
                         {"L": (2.0, 0.5, 0.2)})
        lejos = autocomprobar.correcciones({"parpados": {"L": 0.0},
                                            "cierres": {"L": (0.0, autocomprobar.MAX_CORREGIR_PARPADO + 1.0)}})
        self.assertEqual(lejos["reparto"], {})  # tanto no se corrige solo: las guías estarán mal
        self.assertFalse(autocomprobar.hay_que_corregir(lejos))
        # pero lo que falta a la altura de siempre sí, como antes (el rig lo corrige sin repartir)
        mitad = autocomprobar.correcciones({"parpados": {"L": 9.0},
                                            "cierres": {"L": (0.0, autocomprobar.MAX_CORREGIR_PARPADO + 5.0)}})
        self.assertEqual((mitad["reparto"], mitad["parpados"]), ({}, {"L": 9.0}))
        self.assertTrue(autocomprobar.hay_que_corregir(mitad))
        self.assertEqual(autocomprobar.correcciones({"parpados": {"L": 2.0}})["reparto"], {})

    def test_recorridos(self):
        r = autocomprobar.recorridos_parpado
        self.assertEqual(r(50.0, 50.0, 1.0, 0.0, 0.0, 0.3), (51.0, 51.0))  # los dos igual: lo que falta, a los dos
        sup, inf = r(50.0, 50.0, 0.0, -1.0, 2.0, 0.3)  # el de arriba se pasa y el de abajo no llega
        self.assertAlmostEqual(sup, 49.1, places=9)
        self.assertAlmostEqual(inf, 52.1, places=9)
        self.assertAlmostEqual(0.7 * (sup - 50.0) + 0.3 * (inf - 50.0), 0.0, places=9)  # a la altura de siempre, igual
        self.assertEqual(r(50.0, 50.0, -60.0, 0.0, 0.0, 0.3), (5.0, 5.0))
        # como una bisagra, con el filo del de abajo al 85 % de su joint: en pocas vueltas cada uno llega solo
        sup, inf, hueco = 50.0, 50.0, 50.0
        for _ in range(3):
            falta = hueco - 0.7 * sup - 0.3 * 0.85 * inf
            sup, inf = r(sup, inf, falta, hueco - sup, hueco - 0.85 * inf, 0.3)
        self.assertAlmostEqual(sup, hueco, delta=0.05)
        self.assertAlmostEqual(0.85 * inf, hueco, delta=0.05)


class TamanoOjo(unittest.TestCase):
    def test_la_piel_crece_sin_doblarse(self):
        _, pos, _, _ = _cara()
        e = pos["L_ojo"]
        r = pesos.radio_parpado(pos, "L")
        self.assertEqual(pesos.peso_tamano_ojo((e[0], e[1] + 0.9 * r, e[2]), pos, "L"), 1.0)
        self.assertEqual(pesos.peso_tamano_ojo((e[0], e[1], e[2] + pesos.TAMANO_OJO_ALCANCE[1] * r), pos, "L"), 0.0)
        for s in (0.5, 1.8, 1.99):
            for direccion in ((0, 1, 0), (0.6, 0.0, 0.8), (-0.6, -0.48, 0.64)):
                antes = 0.0
                for k in range(1, 400):
                    d = 0.01 * k * r
                    p = tuple(e[j] + d * direccion[j] for j in range(3))
                    nuevo = d * (1.0 + (s - 1.0) * pesos.peso_tamano_ojo(p, pos, "L"))
                    self.assertGreater(nuevo, antes)  # de dentro afuera, nada adelanta a nada
                    antes = nuevo

    def test_forma_al_doble(self):
        m, pos, _, _ = _cara()
        e = pos["L_ojo"]
        indices, deltas = pesos.tamano_ojo(m.puntos, pos, "L")
        self.assertTrue(indices)
        for i, d in zip(indices, deltas):
            w = pesos.peso_tamano_ojo(m.puntos[i], pos, "L")
            for k in range(3):
                self.assertAlmostEqual(d[k], w * (m.puntos[i][k] - e[k]), places=9)
        self.assertNotIn(_cerca(m, -2.8, 13.5), indices)  # el otro ojo no se mueve

    def test_la_rendija_crece_con_el_ojo(self):
        """El rig multiplica el peso de las formas de la rendija por ``tamano_ojo``: con la piel del párpado más
        lejos del centro (la forma del tamaño), así gira lo mismo que con el ojo a tamaño 1."""
        m, pos, _, mapa = _cara()
        c, r = pos["L_ojo"], pesos.radio_parpado(pos, "L")
        cerrado, _ = _cerrar(m, mapa, pos, rendija=8.0)
        perfil = autocomprobar.perfil_rendija(cerrado, mapa, "L", c, r)
        tamano = dict(zip(*pesos.tamano_ojo(m.puntos, pos, "L")))
        probados = 0
        for cual in ("sup", "inf"):
            for i, d in zip(*autocomprobar.forma_rendija(mapa, "L", c, r, perfil, cual)):
                p = m.puntos[i]
                if pesos.peso_tamano_ojo(p, pos, "L") < 1.0:
                    continue  # la piel del filo (cerca del centro) crece entera con el ojo
                giro = autocomprobar._angulo(p, c) - autocomprobar._angulo(tuple(p[j] + d[j] for j in range(3)), c)
                for s in (0.5, 1.8):
                    grande = tuple(p[j] + (s - 1.0) * tamano[i][j] for j in range(3))
                    con = tuple(grande[j] + s * d[j] for j in range(3))
                    self.assertAlmostEqual(autocomprobar._angulo(grande, c) - autocomprobar._angulo(con, c), giro,
                                           places=6)
                    self.assertAlmostEqual(math.dist(con, c), s * math.dist(p, c), places=6)
                    if abs(giro) > 1.0:  # con el peso de siempre giraría de menos (ojo grande) o de más (pequeño)
                        sin = tuple(grande[j] + d[j] for j in range(3))
                        de_mas = autocomprobar._angulo(grande, c) - autocomprobar._angulo(sin, c) - giro
                        self.assertLess(math.copysign(1.0, giro) * de_mas * (s - 1.0), 0.0)
                probados += 1
        self.assertGreater(probados, 3)


if __name__ == "__main__":
    unittest.main()
