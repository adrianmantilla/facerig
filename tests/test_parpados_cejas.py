"""Párpados y cejas sin Maya (segunda ronda): las hojas que cuelgan de una línea de la piel (el filo del párpado
de las mallas generadas, pegado con caras sobrantes y al revés), no tapar caminos de borde que no vuelven al
principio, los pesos de los párpados en las caras finas, qué piel va en arco con ellos y los tramos de la ceja."""

import math
import unittest

from facerig import formas, pesos, reparar


def _esfera(n_lat=12, n_lon=16, radio=10.0):
    """Esfera de quads (triángulos en los polos), con las caras hacia fuera."""
    pts = [(0.0, radio, 0.0)]
    for i in range(1, n_lat):
        a = math.pi * i / n_lat
        for j in range(n_lon):
            b = 2 * math.pi * j / n_lon
            pts.append((radio * math.sin(a) * math.sin(b), radio * math.cos(a), radio * math.sin(a) * math.cos(b)))
    pts.append((0.0, -radio, 0.0))
    sur = len(pts) - 1

    def v(i, j):
        return 1 + (i - 1) * n_lon + j % n_lon

    caras = [[0, v(1, j), v(1, j + 1)] for j in range(n_lon)]
    for i in range(1, n_lat - 1):
        for j in range(n_lon):
            caras.append([v(i, j), v(i + 1, j), v(i + 1, j + 1), v(i, j + 1)])
    caras += [[v(n_lat - 1, j), sur, v(n_lat - 1, j + 1)] for j in range(n_lon)]
    return pts, caras, v


def _con_hoja(filas=2, tramo=(2, 7), lejos=6.0):
    """Esfera con una hoja de ``filas`` filas de quads grandes colgada de un tramo del paralelo 6 (como el filo del
    párpado de O2: cada arista de la línea con tres caras, la de la hoja en el mismo sentido que una de la esfera).
    Devuelve la malla, cuántas caras tiene la esfera y las caras de la hoja."""
    pts, caras, v = _esfera()
    n_esfera = len(caras)
    m = reparar.Malla(pts, caras)
    fila = [v(6, j) for j in range(tramo[0], tramo[1] + 1)]
    hoja = []
    for k in range(filas):
        nueva = []
        for w in fila:
            p = m.puntos[w]
            largo = math.sqrt(sum(c * c for c in p))
            nueva.append(m.anadir_punto(tuple(c * (1.0 + lejos * (k + 1) / largo) for c in p)))
        for j in range(len(fila) - 1):
            hoja.append(m.anadir_cara([fila[j], nueva[j], nueva[j + 1], fila[j + 1]]))
        fila = nueva
    return m, n_esfera, hoja


class HojasColgadas(unittest.TestCase):
    def test_encuentra_la_hoja_entera(self):
        m, n_esfera, hoja = _con_hoja()
        self.assertEqual(len(reparar.no_manifold(m)), 5)
        self.assertEqual(reparar.hojas_colgadas(m), hoja)
        self.assertEqual(reparar.caras_sobrantes(m), hoja)

    def test_sin_la_hoja_cara_a_cara_quitaria_la_piel(self):
        # las caras de la hoja son más grandes que las de la esfera: cara a cara (por área) se irían las de la
        # esfera junto a la línea, y quedarían agujeros con la hoja pegada
        m, n_esfera, hoja = _con_hoja()
        areas_hoja = [reparar._area(m, m.caras[f]) for f in hoja[:5]]
        linea = {f for e in reparar.no_manifold(m) for f in reparar.aristas(m)[e] if f < n_esfera}
        self.assertGreater(min(areas_hoja), max(reparar._area(m, m.caras[f]) for f in linea))

    def test_arreglar_deja_la_esfera_cerrada(self):
        m, n_esfera, hoja = _con_hoja()
        quitadas, tapados, separados, arrugas, solapas = reparar.arreglar_agujeros(m)
        self.assertEqual((quitadas, tapados, separados), (len(hoja), 0, 0))
        self.assertEqual(len(m.caras), n_esfera)
        self.assertEqual(reparar.no_manifold(m), [])
        self.assertEqual(reparar.ciclos_borde(m), [])

    def test_una_aleta_suelta_tambien(self):
        # una sola cara pegada a una arista (lo de siempre): es una hoja de una cara
        pts, caras, v = _esfera()
        m = reparar.Malla(pts, caras)
        a, b = m.caras[40][0], m.caras[40][1]
        m.anadir_cara([a, b, m.anadir_punto((0.0, 0.0, 0.0))])
        self.assertEqual(reparar.hojas_colgadas(m), [len(caras)])

    def test_hoja_grande_no(self):
        # la mitad de la malla no es una hoja: la decide caras_sobrantes cara a cara
        m, n_esfera, hoja = _con_hoja(filas=2)
        self.assertEqual(reparar.hojas_colgadas(m, maximo=0.0), hoja)  # HOJA_MIN_CARAS manda
        reparar_min = reparar.HOJA_MIN_CARAS
        try:
            reparar.HOJA_MIN_CARAS = 5
            self.assertEqual(reparar.hojas_colgadas(m, maximo=0.0), [])
        finally:
            reparar.HOJA_MIN_CARAS = reparar_min

    def test_si_al_quitarla_queda_mal_orientada_no(self):
        # la hoja en el sentido contrario: sin ella, las dos caras de la esfera siguen bien, pero si una cara de
        # la esfera estuviera al revés, quitar la hoja no arregla esa arista y no es una hoja
        m, n_esfera, hoja = _con_hoja()
        e = reparar.no_manifold(m)[0]
        f = next(f for f in reparar.aristas(m)[e] if f < n_esfera)
        m.caras[f] = m.caras[f][::-1]
        self.assertEqual(reparar.hojas_colgadas(m), [])


class CaminosAbiertos(unittest.TestCase):
    def _rejilla(self, n=10, al_reves=False):
        """Rejilla de n×n quads con un agujero de 2×2 en el centro; con ``al_reves``, la mitad x < centro tiene las
        caras al revés (el borde del agujero cambia de sentido a mitad de camino)."""
        pts = [(float(x), float(y), 0.0) for y in range(n + 1) for x in range(n + 1)]
        caras = []
        for y in range(n):
            for x in range(n):
                if n // 2 - 1 <= x <= n // 2 and n // 2 - 1 <= y <= n // 2:
                    continue
                c = [y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x]
                caras.append(c[::-1] if al_reves and x < n // 2 else c)
        return reparar.Malla(pts, caras)

    def test_ciclos_cerrados(self):
        m = self._rejilla()
        ec = reparar.aristas(m, m.piel)
        ciclos = reparar.ciclos_borde(m, m.piel)
        self.assertEqual(sorted(len(c) for c in ciclos), [8, 40])
        self.assertTrue(all(reparar.cerrado(ec, c) for c in ciclos))

    def test_caminos_que_no_vuelven(self):
        m = self._rejilla(al_reves=True)
        ec = reparar.aristas(m, m.piel)
        ciclos = reparar.ciclos_borde(m, m.piel)
        self.assertTrue(ciclos)
        self.assertFalse(any(reparar.cerrado(ec, c) for c in ciclos))


def _girar_x(p, grados):
    a = math.radians(grados)
    c, s = math.cos(a), math.sin(a)
    return (p[0], c * p[1] - s * p[2], s * p[1] + c * p[2])


def _lineal(p, w, grados):
    """Skin lineal entre la cabeza (quieta) y un párpado que gira alrededor del eje X por el origen."""
    q = _girar_x(p, grados)
    return tuple((1.0 - w) * p[k] + w * q[k] for k in range(3))


def _normal(a, b, c):
    u = [b[k] - a[k] for k in range(3)]
    v = [c[k] - a[k] for k in range(3)]
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


class CarasFinas(unittest.TestCase):
    # un triángulo casi sin altura en la piel de delante del ojo (centro en el origen, radio 1)
    PUNTOS = [(0.0, 0.0, 1.05), (0.3, 0.0, 1.05), (0.15, 0.002, 1.05), (0.15, 0.3, 1.0)]
    FINA = [0, 1, 2]
    BUENA = [0, 3, 1]

    def test_encuentra_el_vertice_que_casi_toca_el_lado(self):
        finas = pesos.caras_finas(self.PUNTOS, [self.FINA, self.BUENA])
        self.assertEqual([(v, a, b) for v, a, b, _, _ in finas], [(2, 0, 1)])
        self.assertAlmostEqual(finas[0][3], 0.5, places=6)
        self.assertGreater(finas[0][4], 50.0)  # casi en el lado: se queda con lo del lado

    def test_una_cara_normal_no(self):
        self.assertEqual(pesos.caras_finas(self.PUNTOS, [self.BUENA]), [])
        alargada = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.5, 0.12, 0.0)]  # como el forro del párpado de N1
        self.assertEqual(pesos.caras_finas(alargada, [[0, 1, 2]]), [])
        cuadrado = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0)]
        self.assertEqual(pesos.caras_finas(cuadrado, [[0, 1, 2, 3]]), [])

    def test_con_el_peso_en_linea_recta_no_se_da_la_vuelta(self):
        valores = [0.90, 0.94, 0.95, 0.5]  # el del medio, un poco más que lo que le toca (0,92)
        finas = pesos.caras_finas(self.PUNTOS, [self.FINA])
        liso = pesos.lineal_en_caras_finas(valores, finas)
        self.assertAlmostEqual(liso[2], 0.92, delta=0.001)
        self.assertEqual(liso[:2] + liso[3:], valores[:2] + valores[3:])
        a, b, c = self.PUNTOS[:3]
        antes = _normal(a, b, c)
        for w, nombre in ((valores, "sin"), (liso, "con")):
            p = [_lineal(self.PUNTOS[i], w[i], 30.0) for i in range(3)]
            n = _normal(*p)
            girada = _girar_x(antes, 30.0)
            vuelta = sum(n[k] * girada[k] for k in range(3)) < 0.0
            self.assertEqual(vuelta, nombre == "sin", nombre)

    def test_dos_vertices_que_casi_se_tocan_acaban_igual(self):
        # cuadrilátero doblado: dos esquinas opuestas casi en el mismo sitio
        puntos = [(0.0, 0.0, 0.0), (0.2, 0.1, 0.0), (0.4, 0.0, 0.0), (0.2, 0.101, 0.0)]
        finas = pesos.caras_finas(puntos, [[0, 1, 2, 3]])
        self.assertEqual(sorted(v for v, _, _, _, _ in finas), [1, 3])
        liso = pesos.lineal_en_caras_finas([0.2, 0.50, 0.4, 0.55], finas)
        self.assertAlmostEqual(liso[1], liso[3], places=3)
        self.assertAlmostEqual(liso[1], 0.525, delta=0.002)

    def test_manda_el_lado_mas_cerca(self):
        # un vértice casi en un lado (0,001) y algo cerca de otro (0,03, con lados de 0,3): manda el primero
        finas = [(0, 1, 2, 0.5, (0.06 / 0.001) ** 2 - 1.0), (0, 3, 4, 0.5, (0.06 / 0.03) ** 2 - 1.0)]
        liso = pesos.lineal_en_caras_finas([0.9, 0.8, 0.8, 0.2, 0.2], finas)
        self.assertAlmostEqual(liso[0], 0.8, delta=0.002)

    def test_sin_caras_finas_no_cambia_nada(self):
        self.assertEqual(pesos.lineal_en_caras_finas([0.1, 0.2], []), [0.1, 0.2])


class EnArco(unittest.TestCase):
    def test_mezcla_donde_pesan_los_parpados_de_ese_lado(self):
        tabla = {pesos.CABEZA: [1.0, 0.5, 0.2, 0.7], pesos.parpado("L", "sup"): [0.0, 0.5, 0.0, 0.0],
                 pesos.parpado("L", "inf"): [0.0, 0.0, 0.8, 0.0], pesos.parpado("R", "sup"): [0.0, 0.0, 0.0, 0.3]}
        self.assertEqual(pesos.mezcla_parpados(tabla, "L"), [0.0, 1.0, 1.0, 0.0])
        self.assertEqual(pesos.mezcla_parpados(tabla, "R"), [0.0, 0.0, 0.0, 1.0])
        self.assertEqual(pesos.mezcla_parpados({pesos.CABEZA: [1.0]}, "L"), [])

    def test_pesos_de_antes_de_cualquier_ojo_valen_para_los_dos(self):
        # el respaldo de un rig de antes con pesos de párpado solo en un ojo: los dos lados siguen lineales (antes,
        # el que se conectaba primero, sin pesos de antes, escribía «en arco» y el otro se iba con él)
        solo_r = {pesos.CABEZA: [1.0, 0.7, 1.0], pesos.parpado("L", "sup"): [0.0, 0.0, 0.0],
                  pesos.parpado("R", "inf"): [0.0, 0.3, 0.0]}
        self.assertTrue(pesos.parpados_de_antes(solo_r, 3))
        self.assertFalse(pesos.parpados_de_antes(solo_r, 4))  # de otra malla: no cuentan
        self.assertFalse(pesos.parpados_de_antes({pesos.CABEZA: [1.0, 1.0, 1.0]}, 3))
        self.assertFalse(pesos.parpados_de_antes({}, 3))

    def test_la_cuerda_mete_la_piel_en_el_ojo(self):
        # por qué hace falta: a medias, el skin lineal acerca la piel al centro del ojo (y el arco no)
        p = (0.0, -0.3, 1.0)  # piel de debajo del ojo, a 1,04 radios del centro
        r0 = math.sqrt(sum(x * x for x in p))
        r1 = math.sqrt(sum(x * x for x in _lineal(p, 0.5, -67.0)))
        self.assertLess(r1, 1.0)
        self.assertGreater(r0, 1.0)


class TramosCeja(unittest.TestCase):
    # guías de la ceja izquierda muy juntas (en D, en X): a 0,16 y 0,22 (las de N1, aún más: 0,14 y 0,15)
    POS = {"L_ceja_int": (0.30, 1.0, 0.50), "L_ceja_med": (0.46, 1.03, 0.47), "L_ceja_ext": (0.68, 1.0, 0.40),
           "R_ceja_int": (-0.30, 1.0, 0.50), "R_ceja_med": (-0.46, 1.03, 0.47), "R_ceja_ext": (-0.68, 1.0, 0.40)}
    MED = {"D": 1.0}

    def _subir(self, lado, puntos, nombres_=("ceja_int_subir", "ceja_med_subir", "ceja_ext_subir")):
        salida = {}
        for nombre in nombres_:
            comp = formas.buscar(nombre + "_" + lado)[0].componentes[0]
            self.assertTrue(formas._tramo_ceja(comp, lado, puntos, self.POS, self.MED, salida))
        return salida

    def test_el_reparto_suma_uno_entre_las_guias(self):
        ts = (1.0, 2.0, 3.5)
        for j in range(26):
            t = 1.0 + 2.5 * j / 25.0
            self.assertAlmostEqual(sum(formas.reparto_ceja(ts, k, t) for k in range(3)), 1.0, places=9)
        for k, t in enumerate(ts):
            self.assertEqual([formas.reparto_ceja(ts, j, t) for j in range(3)], [1.0 if j == k else 0.0 for j in range(3)])
        self.assertEqual(formas.reparto_ceja(ts, 0, 0.5), 1.0)
        self.assertEqual(formas.reparto_ceja(ts, 1, 0.5), 0.0)

    def test_los_tres_suben_la_ceja_lo_mismo(self):
        # por la línea de la ceja (a la altura y profundidad de las guías repartidas): como mucho lo de un tramo
        puntos = []
        for j in range(21):
            t = 0.30 + 0.38 * j / 20.0
            ts = [self.POS["L_ceja_" + z][0] for z in ("int", "med", "ext")]
            partes = [formas.reparto_ceja(ts, k, t) for k in range(3)]
            y = sum(f * self.POS["L_ceja_" + z][1] for f, z in zip(partes, ("int", "med", "ext")))
            z_ = sum(f * self.POS["L_ceja_" + z][2] for f, z in zip(partes, ("int", "med", "ext")))
            puntos.append((t, y, z_))
        salida = self._subir("L", puntos)
        sube = [salida[i][1] for i in range(len(puntos))]
        self.assertLessEqual(max(sube), 0.10 + 1e-9)
        self.assertGreaterEqual(min(sube), 0.09 - 1e-9)
        # con las elipses de antes, entre la interior y la media subía mucho más
        viejo = {}
        for nombre in ("ceja_int_subir", "ceja_med_subir", "ceja_ext_subir"):
            comp = formas.buscar(nombre + "_L")[0].componentes[0]._replace(mascara=None)
            formas._componente(comp, "L", puntos, None, self.POS, dict(self.MED, y_boca=0.0), viejo)
        self.assertGreater(max(viejo[i][1] for i in viejo), 0.15)

    def test_solo_sube_su_tramo(self):
        # con las guías más separadas que el paso, entero en su guía y nada en las de al lado
        puntos = [self.POS["L_ceja_" + z] for z in ("int", "med", "ext")]
        paso = formas.PASO_CEJA
        try:
            formas.PASO_CEJA = 0.1
            salida = self._subir("L", puntos, ("ceja_med_subir",))
        finally:
            formas.PASO_CEJA = paso
        self.assertAlmostEqual(salida[1][1], 0.10, places=9)
        self.assertNotIn(0, salida)
        self.assertNotIn(2, salida)

    def test_guias_muy_juntas_paso_mas_largo(self):
        # a 0,16 y 0,22 D, con el paso de 0,28 D: sigue sumando 1, nada es negativo, el paso es más suave y cada
        # tramo solo llega casi entero a su guía
        ts = [self.POS["L_ceja_" + z][0] for z in ("int", "med", "ext")]
        paso = formas.PASO_CEJA
        self.assertGreater(paso, ts[1] - ts[0])
        ts_finos = [ts[0] - 0.3 + 0.0005 * j for j in range(1921)]
        for t in ts_finos:
            partes = [formas.reparto_ceja(ts, k, t, paso) for k in range(3)]
            self.assertAlmostEqual(sum(partes), 1.0, places=9)
            self.assertTrue(all(f >= -1e-12 for f in partes))
        for k in range(3):
            self.assertGreater(formas.reparto_ceja(ts, k, ts[k], paso), 0.8)
            valores = [formas.reparto_ceja(ts, k, t, paso) for t in ts_finos]
            pendiente = max(abs(b - a) for a, b in zip(valores, valores[1:])) / 0.0005
            self.assertLessEqual(pendiente, 1.5 / paso + 1e-6)
            sin_paso = [formas.reparto_ceja(ts, k, t) for t in ts_finos]
            self.assertGreater(max(abs(b - a) for a, b in zip(sin_paso, sin_paso[1:])) / 0.0005, 1.5 / paso)

    def test_lo_que_llega_cada_tramo_en_n1(self):
        # las guías de N1 (en X, en D: 0,139 y 0,147 entre ellas): el precio del paso largo (``PASO_CEJA``) es que el
        # tramo del medio solo, como mucho, sube el 70 % de su forma (los de las puntas, enteros más allá de su guía)
        ts = [0.2804, 0.4191, 0.5660]
        paso = formas.PASO_CEJA
        medio = max(formas.reparto_ceja(ts, 1, ts[0] + 0.001 * j, paso) for j in range(300))
        self.assertAlmostEqual(medio, 0.70, delta=0.01)
        self.assertAlmostEqual(formas.reparto_ceja(ts, 0, ts[0], paso), 0.84, delta=0.01)
        self.assertAlmostEqual(formas.reparto_ceja(ts, 2, ts[2], paso), 0.86, delta=0.01)
        self.assertEqual(formas.reparto_ceja(ts, 0, ts[0] - paso, paso), 1.0)

    def test_el_otro_lado_igual(self):
        puntos = [(0.38, 1.01, 0.49), (-0.38, 1.01, 0.49), (0.75, 1.0, 0.4), (-0.75, 1.0, 0.4)]
        izq, der = self._subir("L", puntos), self._subir("R", puntos)
        self.assertAlmostEqual(izq[0][1], der[1][1], places=9)
        self.assertAlmostEqual(izq[2][1], der[3][1], places=9)
        self.assertNotIn(1, izq)
        self.assertNotIn(0, der)

    def test_guias_desordenadas_como_antes(self):
        # la del medio por dentro de la de dentro: la elipse de siempre alrededor de su guía (no una forma vacía)
        pos = dict(self.POS, L_ceja_med=(0.20, 1.03, 0.47))
        comp = formas.buscar("ceja_med_subir_L")[0].componentes[0]
        self.assertFalse(formas._tramo_ceja(comp, "L", [(0.2, 1.0, 0.5)], pos, self.MED, {}))
        puntos = [(0.20, 1.03, 0.47), (0.25, 1.05, 0.47), (0.9, 1.0, 0.4)]
        med = dict(self.MED, y_boca=0.0)
        indices, deltas = formas.generar("ceja_med_subir_L", puntos, pos, None, med)
        elipse = {}
        formas._componente(comp._replace(mascara=None), "L", puntos, None, pos, med, elipse)
        # más lo que sube la frente con ella (la segunda componente)
        formas._componente(formas.buscar("ceja_med_subir_L")[0].componentes[1], "L", puntos, None, pos, med, frente := {})
        self.assertEqual(indices, [0, 1])
        self.assertAlmostEqual(deltas[0][1], 0.10 + frente.get(0, (0, 0, 0))[1], places=9)
        self.assertAlmostEqual(deltas[1][1], elipse[1][1] + frente.get(1, (0, 0, 0))[1], places=9)

    def test_sin_corte_en_las_guias_de_las_puntas(self):
        # las guías de N1 (en D): la de fuera 0,14 D más atrás que la del medio. Con el paso más largo que la
        # distancia entre guías, en la guía de la punta el reparto aún no es solo suyo; la altura y la Z alrededor
        # de las que cae la forma saltaban ahí a las de esa guía: la forma se cortaba en una línea (un 16 % de lo
        # que sube, con un pico en la piel de N1)
        pos = {"L_ceja_int": (0.2804, 2.7506, 0.9985), "L_ceja_med": (0.4191, 2.8300, 0.9965),
               "L_ceja_ext": (0.5661, 2.7605, 0.8523)}
        pos.update({"R" + k[1:]: (-v[0], v[1], v[2]) for k, v in list(pos.items())})
        e = 1e-7
        for nombre in ("ceja_int_subir", "ceja_med_subir", "ceja_ext_subir", "ceja_int_bajar", "ceja_ext_bajar"):
            comp = formas.buscar(nombre + "_L")[0].componentes[0]
            for borde in (pos["L_ceja_int"][0], pos["L_ceja_ext"][0]):
                for y, z in ((2.671, 0.798), (2.758, 0.863), (2.835, 0.909), (2.758, 1.017)):
                    salida = {}
                    self.assertTrue(formas._tramo_ceja(comp, "L", [(borde - e, y, z), (borde + e, y, z)], pos,
                                                       self.MED, salida))
                    a, b = salida.get(0, [0.0] * 3), salida.get(1, [0.0] * 3)
                    for c in range(3):
                        self.assertAlmostEqual(a[c], b[c], delta=1e-5, msg=(nombre, borde, y, z))


class DetrasDelOjo(unittest.TestCase):
    POS = {"L_ojo": (3.0, 20.0, 5.0), "L_parpado_sup": (3.0, 20.8, 6.3), "L_parpado_inf": (3.0, 19.3, 6.3)}

    def _peso(self, z):
        s, f = pesos.pesos_parpado((4.4, 19.9, z), self.POS, {"D": 7.0}, "L", 0.5)
        return s + f

    def test_sin_salto_por_detras_del_centro(self):
        # la piel que se va hacia atrás (la esquina de fuera) deja de ir con los párpados poco a poco
        r = pesos.radio_parpado(self.POS, "L")
        corte = 5.0 - pesos.ATRAS_PARPADO[0] * r
        delante, detras = self._peso(corte + 1e-4), self._peso(corte - 1e-4)
        self.assertGreater(delante, 0.1)
        self.assertAlmostEqual(delante, detras, places=3)
        zs = [corte - k * 0.01 for k in range(200)]
        valores = [self._peso(z) for z in zs]
        self.assertTrue(all(b <= a + 1e-12 for a, b in zip(valores, valores[1:])))
        self.assertEqual(self._peso(5.0 - pesos.ATRAS_PARPADO[1] * r - 1e-6), 0.0)


if __name__ == "__main__":
    unittest.main()
