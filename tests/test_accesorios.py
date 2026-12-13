"""Accesorios (``deteccion``): lo que va pegado a la cabeza sin ser una pieza (pelo, cejas, pestañas, barba...) y los
pesos que copia de la piel más cercana a la raíz de cada trozo. Sin Maya: mallas hechas de puntos y pesos de prueba."""

import math
import unittest

from facerig import deteccion

# la cabeza de prueba: 20 de ancho, 30 de alto (con el cuello) y 22 de fondo, apoyada en el origen
CABEZA = ((-10.0, 0.0, -11.0), (10.0, 30.0, 11.0))


def _caja(puntos):
    return (tuple(min(p[k] for p in puntos) for k in range(3)), tuple(max(p[k] for p in puntos) for k in range(3)))


def _malla(puntos):
    return (_caja(puntos), puntos)


def _casquete(radio=(11.5, 10.0, 12.5), centro=(0.0, 21.0, -0.5), y_min=10.0, n=24):
    """Una melena: media esfera algo mayor que el cráneo que cae por los lados y por detrás hasta ``y_min``."""
    puntos = []
    for i in range(n + 1):
        polar = math.pi * i / n
        for j in range(n):
            az = 2.0 * math.pi * j / n
            p = (centro[0] + radio[0] * math.sin(polar) * math.cos(az), centro[1] + radio[1] * math.cos(polar),
                 centro[2] + radio[2] * math.sin(polar) * math.sin(az))
            if p[1] >= y_min and not (p[2] > 4.0 and p[1] < 24.0):  # la cara, al aire
                puntos.append(p)
    return puntos


def _pestanas(x=3.5, y=21.0, z=6.0):
    """Unas pestañas: un arco pequeño delante del ojo."""
    return [(x + 1.5 * math.cos(a), y + 0.6 * math.sin(a), z + 0.3 * math.sin(a))
            for a in (math.pi * k / 10 for k in range(11))]


def _cuerpo():
    """Un torso con cuello que se mete en la cabeza: casi todo queda debajo."""
    puntos = []
    for k in range(40):
        y = -60.0 + 64.0 * k / 39.0  # del suelo de la cadera hasta dentro del cuello
        ancho = 6.0 if y > -2.0 else 20.0
        for a in range(12):
            ang = 2.0 * math.pi * a / 12
            puntos.append((ancho * math.cos(ang), y, 0.6 * ancho * math.sin(ang)))
    return puntos


class Reconocer(unittest.TestCase):
    def test_melena_que_se_sale_un_poco(self):
        pelo = _casquete()
        caja = _caja(pelo)
        self.assertGreater(caja[1][1], CABEZA[1][1])  # se sale por arriba, por los lados y por detrás
        self.assertLess(caja[0][2], CABEZA[0][2])
        self.assertTrue(deteccion.es_accesorio(CABEZA, caja, pelo))

    def test_pestanas_cejas_y_resto_pequeno(self):
        self.assertTrue(deteccion.es_accesorio(CABEZA, *_malla(_pestanas())))
        cuero = [(5.1, 26.9, 1.9), (5.4, 26.9, 2.6), (5.5, 27.4, 2.6), (5.1, 27.4, 1.9)]  # 4 vértices sueltos
        self.assertTrue(deteccion.es_accesorio(CABEZA, *_malla(cuero)))

    def test_cuerpo_suelo_y_decorado_no(self):
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(_cuerpo())))
        suelo = [(-200.0, -60.0, -200.0), (200.0, -60.0, -200.0), (200.0, -60.0, 200.0), (-200.0, -60.0, 200.0)]
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(suelo)))
        # un pedestal en el que se apoya la cabeza: la toca, pero casi entero queda debajo
        pedestal = [(x, y, z) for x in (-12.0, 12.0) for y in (-40.0, -20.0, 0.5) for z in (-12.0, 12.0)]
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(pedestal)))
        # un bastón que cruza por delante de la cara de arriba abajo
        baston = [(14.0, y, 8.0) for y in range(-80, 60, 2)]
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(baston)))

    def test_lejos_no_toca(self):
        # pequeño, pero apartado de la cabeza (otra cabeza al lado, un objeto de la mesa...)
        lejos = [(p[0] + 40.0, p[1], p[2]) for p in _pestanas()]
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(lejos)))
        # dentro de la caja ampliada 1,3 pero sin tocar la ampliada 1,2: tampoco
        casi = [(12.8, 15.0, 0.0), (12.9, 15.5, 0.2)]
        self.assertFalse(deteccion.toca_cabeza(CABEZA, _caja(casi)))
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(casi)))

    def test_sin_vertices(self):
        self.assertFalse(deteccion.es_accesorio(CABEZA, CABEZA, []))

    def test_casi_todos_dentro(self):
        # el 90 % dentro de la caja ampliada vale; menos, no
        dentro = [(0.0, 15.0, 0.0)] * 9
        fuera = [(0.0, -50.0, 0.0)]
        self.assertTrue(deteccion.es_accesorio(CABEZA, *_malla(dentro + fuera)))
        self.assertFalse(deteccion.es_accesorio(CABEZA, *_malla(dentro[:8] + fuera * 2)))

    def test_lista_por_nombre(self):
        mallas = {"pelo": _malla(_casquete()), "cuerpo": _malla(_cuerpo()), "L_pestanas": _malla(_pestanas()),
                  "R_pestanas": _malla(_pestanas(x=-3.5))}
        self.assertEqual(deteccion.accesorios(CABEZA, mallas), ["L_pestanas", "R_pestanas", "pelo"])
        self.assertEqual(deteccion.accesorios(CABEZA, {}), [])


# pesos de una cabeza de 5 vértices: 0 cráneo, 1 mentón, 2 borde del párpado, 3 oreja, 4 labio con retoque
PESOS = {
    "C_cabeza_jnt": [1.0, 0.2, 0.3, 0.4, 0.3],
    "C_mandibula_jnt": [0.0, 0.8, 0.0, 0.0, 0.2],
    "L_parpadoSup_jnt": [0.0, 0.0, 0.7, 0.0, 0.0],
    "L_oreja01_jnt": [0.0, 0.0, 0.0, 0.6, 0.0],
    "L_retoque_labio_jnt": [0.0, 0.0, 0.0, 0.0, 0.5],
}
VALIDAS = ["C_cabeza_jnt", "C_mandibula_jnt", "L_parpadoSup_jnt", "L_parpadoInf_jnt"]


def _pesos(cercanos, pesos=PESOS):
    return deteccion.pesos_accesorio(cercanos, pesos, VALIDAS, "C_cabeza_jnt")


class Pesos(unittest.TestCase):
    def test_copia_el_vertice(self):
        p = _pesos([((1, 2, 3), (1.0, 0.0, 0.0)), ((2, 0, 1), (1.0, 0.0, 0.0))])
        self.assertAlmostEqual(p["C_mandibula_jnt"][0], 0.8)
        self.assertAlmostEqual(p["C_cabeza_jnt"][0], 0.2)
        self.assertAlmostEqual(p["L_parpadoSup_jnt"][1], 0.7)  # unas pestañas van con su párpado
        self.assertAlmostEqual(p["C_cabeza_jnt"][1], 0.3)

    def test_mezcla_baricentrica(self):
        p = _pesos([((0, 1, 2), (0.5, 0.5, 0.0))])
        self.assertAlmostEqual(p["C_cabeza_jnt"][0], 0.6)
        self.assertAlmostEqual(p["C_mandibula_jnt"][0], 0.4)

    def test_sin_orejas_ni_retoques(self):
        p = _pesos([((3, 3, 3), (0.2, 0.3, 0.5)), ((4, 4, 4), (1.0, 0.0, 0.0))])
        self.assertNotIn("L_oreja01_jnt", p)
        self.assertNotIn("L_retoque_labio_jnt", p)
        self.assertAlmostEqual(p["C_cabeza_jnt"][0], 1.0)  # la oreja: lo que queda es de la cabeza
        self.assertAlmostEqual(p["C_cabeza_jnt"][1], 0.6)  # el labio: 0,3 y 0,2 vuelven a sumar 1
        self.assertAlmostEqual(p["C_mandibula_jnt"][1], 0.4)

    def test_suman_uno(self):
        cercanos = [((i % 5, (i + 1) % 5, (i + 2) % 5), (0.2, 0.3, 0.5)) for i in range(5)]
        p = _pesos(cercanos)
        for v in range(5):
            self.assertAlmostEqual(sum(col[v] for col in p.values()), 1.0)

    def test_sin_peso_valido_va_con_la_cabeza(self):
        solo_oreja = {"L_oreja01_jnt": [1.0], "C_cabeza_jnt": [0.0]}
        p = deteccion.pesos_accesorio([((0, 0, 0), (1.0, 0.0, 0.0))], solo_oreja, VALIDAS, "C_cabeza_jnt")
        self.assertEqual(p, {"C_cabeza_jnt": [1.0]})
        # aunque la cabeza no esté entre las influencias de la tabla
        p = deteccion.pesos_accesorio([((0, 0, 0), (1.0, 0.0, 0.0))], {"L_oreja01_jnt": [1.0]}, VALIDAS,
                                      "C_cabeza_jnt")
        self.assertEqual(p, {"C_cabeza_jnt": [1.0]})

    def test_baricentricas_raras(self):
        # un poco negativas (redondeo) o todas a cero: no dan pesos negativos ni dividen por cero
        p = _pesos([((0, 1, 2), (1.02, -0.01, -0.01)), ((0, 1, 2), (0.0, 0.0, 0.0))])
        for col in p.values():
            self.assertTrue(all(w >= 0.0 for w in col))
        self.assertAlmostEqual(p["C_cabeza_jnt"][0], 1.0)
        self.assertAlmostEqual(sum(col[1] for col in p.values()), 1.0)

    def test_solo_las_que_reciben_peso(self):
        p = _pesos([((0, 0, 0), (1.0, 0.0, 0.0))])
        self.assertEqual(list(p), ["C_cabeza_jnt"])
        p = _pesos([((1, 2, 0), (0.4, 0.4, 0.2))])
        self.assertEqual(list(p), ["C_cabeza_jnt", "C_mandibula_jnt", "L_parpadoSup_jnt"])  # en su orden

    def test_sin_vertices(self):
        self.assertEqual(_pesos([]), {"C_cabeza_jnt": []})


# la piel de la cabeza para los trozos: 0 cráneo, 1 mandíbula, 2 párpado de arriba, 3 párpado de abajo
PIEL = {
    "C_cabeza_jnt": [1.0, 0.1, 0.2, 0.3],
    "C_mandibula_jnt": [0.0, 0.9, 0.0, 0.0],
    "L_parpadoSup_jnt": [0.0, 0.0, 0.8, 0.0],
    "L_parpadoInf_jnt": [0.0, 0.0, 0.0, 0.7],
}


def _en(i):
    """Un vértice del accesorio cuya piel más cercana es el vértice ``i`` de la cabeza."""
    return ((i, i, i), (1.0, 0.0, 0.0))


def _tira(filas):
    """Una tira de quads de ``filas`` filas de dos vértices (la fila f son los vértices 2f y 2f + 1)."""
    return [[2 * f, 2 * f + 1, 2 * f + 3, 2 * f + 2] for f in range(filas - 1)]


def _por_raiz(cercanos, caras, distancias, banda=0.1, suelto=4.0):
    return deteccion.pesos_accesorio(cercanos, PIEL, VALIDAS, "C_cabeza_jnt", caras=caras, distancias=distancias,
                                     banda=banda, suelto=suelto)


class Raiz(unittest.TestCase):
    def test_pelo_que_roza_la_mandibula(self):
        # 20 vértices pegados al cráneo, uno a la mandíbula (el 20) y dos lejos cuya piel más cercana es la mandíbula
        cercanos = [_en(0)] * 20 + [_en(1), _en(1), _en(1)]
        caras = [[i, i + 1, 21] for i in range(20)] + [[20, 21, 22]]
        distancias = [0.0] * 21 + [5.0, 5.0]
        p = _por_raiz(cercanos, caras, distancias)
        self.assertEqual(p, {"C_cabeza_jnt": [1.0] * 23})  # la mandíbula, 0,043 de la raíz: no lo mueve
        # copiando de la piel más cercana vértice a vértice, la punta iría con la mandíbula
        self.assertAlmostEqual(_pesos(cercanos, PIEL)["C_mandibula_jnt"][22], 0.9)

    def test_punta_de_la_pestana_con_su_parpado(self):
        # la raíz en el párpado; la punta, más cerca de la frente que del párpado
        cercanos = [_en(2), _en(2), _en(0), _en(0), _en(0), _en(0)]
        p = _por_raiz(cercanos, _tira(3), [0.0, 0.0, 1.0, 1.0, 2.0, 2.0])
        self.assertEqual(sorted(p), ["C_cabeza_jnt", "L_parpadoSup_jnt"])
        for v in range(6):
            self.assertAlmostEqual(p["L_parpadoSup_jnt"][v], 0.8)
            self.assertAlmostEqual(p["C_cabeza_jnt"][v], 0.2)

    def test_trozo_que_flota(self):
        # sin tocar la piel: la raíz es su parte más cercana
        cercanos = [_en(2), _en(2), _en(0), _en(0), _en(0), _en(0)]
        p = _por_raiz(cercanos, _tira(3), [3.0, 3.05, 4.0, 4.0, 5.0, 5.0])
        self.assertAlmostEqual(min(p["L_parpadoSup_jnt"]), 0.8)

    def test_punta_suelta_del_pelo(self):
        # un trocito de pelo que cuelga lejos de la piel, junto a la barbilla: con la cabeza, no con la mandíbula
        cercanos = [_en(1)] * 4
        p = _por_raiz(cercanos, _tira(2), [6.0, 6.0, 6.5, 6.5])
        self.assertEqual(p, {"C_cabeza_jnt": [1.0] * 4})
        # sin límite, iría con la mandíbula
        p = _por_raiz(cercanos, _tira(2), [6.0, 6.0, 6.5, 6.5], suelto=None)
        self.assertAlmostEqual(p["C_mandibula_jnt"][0], 0.9)

    def test_dos_raices(self):
        # un anillo de pestañas: arriba el párpado de arriba, abajo el de abajo; cada punta con su raíz
        cercanos = [_en(2), _en(2), _en(0), _en(0), _en(0), _en(0), _en(3), _en(3)]
        p = _por_raiz(cercanos, _tira(4), [0.0, 0.0, 2.0, 2.0, 2.0, 2.0, 0.0, 0.0])
        self.assertEqual([round(w, 3) for w in p["L_parpadoSup_jnt"]], [0.8] * 4 + [0.0] * 4)
        self.assertEqual([round(w, 3) for w in p["L_parpadoInf_jnt"]], [0.0] * 4 + [0.7] * 4)

    def test_barba_pegada_copia_cada_vertice(self):
        cercanos = [_en(0), _en(0), _en(1), _en(1), _en(1), _en(1)]
        p = _por_raiz(cercanos, _tira(3), [0.0] * 6)
        self.assertEqual([round(w, 3) for w in p["C_mandibula_jnt"]], [0.0, 0.0, 0.9, 0.9, 0.9, 0.9])

    def test_raiz_casi_de_un_solo_parpado(self):
        # una pestaña de arriba que roza el párpado de abajo en un vértice: el de abajo no la mueve
        cercanos = [_en(2)] * 10 + [_en(3)]
        caras = [[i, i + 1, 10] for i in range(9)]
        p = _por_raiz(cercanos, caras, [0.0] * 11)
        self.assertNotIn("L_parpadoInf_jnt", p)
        self.assertAlmostEqual(p["C_cabeza_jnt"][10], 1.0)  # el que rozaba: le queda la cabeza
        self.assertAlmostEqual(p["L_parpadoSup_jnt"][0], 0.8)

    def test_vertice_suelto_y_suman_uno(self):
        cercanos = [_en(2), _en(2), _en(0), _en(0), _en(1)]  # el 4 no está en ninguna cara
        p = _por_raiz(cercanos, _tira(2), [0.0, 0.0, 1.0, 1.0, 1.0])
        self.assertAlmostEqual(p["C_mandibula_jnt"][4], 0.9)
        for v in range(5):
            self.assertAlmostEqual(sum(col[v] for col in p.values()), 1.0)


def _doblada(n=5, grosor=3.0):
    """Una hoja con grosor doblada por un borde, como una barba maciza cuya cara de fuera solo se une a la de dentro
    por la patilla: una rejilla de n × n vértices pegada a la piel (los primeros n·n, columna c = índice % n) y la
    misma por fuera, a ``grosor`` (el vértice n·n + i encima del i), unidas solo por la columna 0. Devuelve
    (puntos, caras, distancias)."""
    puntos = [(float(i % n), float(i // n), 0.0) for i in range(n * n)]
    puntos += [(x, y, grosor) for x, y, _ in puntos]
    caras, fuera = [], n * n
    for f in range(n - 1):
        for c in range(n - 1):
            a, b, d, e = f * n + c, f * n + c + 1, (f + 1) * n + c + 1, (f + 1) * n + c
            caras.append([a, e, d, b])  # dentro, mirando a la piel
            caras.append([fuera + a, fuera + b, fuera + d, fuera + e])
        a, e = f * n, (f + 1) * n  # el doblez: la columna 0 de dentro con la de fuera
        caras.append([a, fuera + a, fuera + e, e])
    return puntos, caras, [0.0] * (n * n) + [grosor] * (n * n)


class Grosor(unittest.TestCase):
    def _barba(self, con_puntos):
        # por dentro, las dos primeras columnas sobre el cráneo y las demás sobre la mandíbula
        puntos, caras, distancias = _doblada()
        cercanos = [_en(0 if i % 5 < 2 else 1) for i in range(25)] * 2
        return deteccion.pesos_accesorio(cercanos, PIEL, VALIDAS, "C_cabeza_jnt", caras=caras, distancias=distancias,
                                         banda=0.1, suelto=10.0, puntos=puntos if con_puntos else None)

    def test_por_fuera_como_por_dentro(self):
        # la cara de fuera va con el vértice de dentro que tiene debajo: la barba no se cizalla al abrir la boca
        p = self._barba(con_puntos=True)
        for i in range(25):
            for col in p.values():
                self.assertAlmostEqual(col[25 + i], col[i])
        self.assertAlmostEqual(p["C_mandibula_jnt"][25 + 12], 0.9)  # el centro de fuera, con la mandíbula

    def test_por_saltos_da_la_vuelta_por_el_doblez(self):
        # sin los puntos (por saltos de malla) toda la cara de fuera copia la columna del doblez, sobre el cráneo: al
        # abrir la boca, la de dentro baja con la mandíbula y la de fuera no
        p = self._barba(con_puntos=False)
        self.assertAlmostEqual(p["C_mandibula_jnt"][12], 0.9)
        self.assertAlmostEqual(p["C_mandibula_jnt"][25 + 12], 0.0)

    def test_pestana_con_puntos(self):
        # una tira de pestaña que sale del párpado: con los puntos, la punta sigue con su raíz
        puntos = [(float(i % 2), 0.0, float(i // 2)) for i in range(6)]
        cercanos = [_en(2), _en(2), _en(0), _en(0), _en(0), _en(0)]
        p = deteccion.pesos_accesorio(cercanos, PIEL, VALIDAS, "C_cabeza_jnt", caras=_tira(3),
                                      distancias=[0.0, 0.0, 1.0, 1.0, 2.0, 2.0], banda=0.1, suelto=4.0, puntos=puntos)
        for v in range(6):
            self.assertAlmostEqual(p["L_parpadoSup_jnt"][v], 0.8)

    def test_mas_cercano_como_a_la_fuerza(self):
        # puntos sueltos y una rejilla plana (con empates); con y sin pista, y desde lejos
        import random
        azar = random.Random(7)
        puntos = [(azar.uniform(-5, 5), azar.uniform(-5, 5), azar.uniform(-1, 1)) for _ in range(300)]
        puntos += [(float(i % 7), float(i // 7), 0.0) for i in range(49)]
        indices = list(range(0, 349, 2))
        arbol = deteccion._arbol(indices, puntos)

        def d2(i, p):
            return sum((puntos[i][k] - p[k]) ** 2 for k in range(3))

        for _ in range(300):
            p = (azar.uniform(-12, 12), azar.uniform(-12, 12), azar.uniform(-6, 6))
            pista = azar.choice(indices) if azar.random() < 0.5 else None
            fuerza = min(d2(i, p) for i in indices)
            self.assertAlmostEqual(d2(deteccion._mas_cercano(arbol, p, puntos, pista), p), fuerza)


if __name__ == "__main__":
    unittest.main()
