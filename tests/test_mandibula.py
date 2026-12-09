"""Pesos de la mandíbula, de la capa de retoque y de las orejas, y su corrección en la autocomprobación (sin
Maya)."""

import math
import random
import unittest

import cara_malla
from facerig import autocomprobar, controles, formas, pesos, plantillas, reparar, zonas

J_COM = controles.joint_retoque("L", "comisura")
J_SUP = controles.joint_retoque("C", "labio_sup")
J_INF = controles.joint_retoque("C", "labio_inf")
J_CEJA = controles.joint_retoque("L", "ceja_ext")
PARPADO = pesos.parpado("L", "sup")


def _cara(curva=0.0):
    m = cara_malla.cara(curva=curva)
    pos = cara_malla.guias(curva)
    med = plantillas.medidas(pos)
    mapa = zonas.Mapa(m, cara_malla.ojos())
    return m, pos, med, mapa, zonas.Lados(m.puntos, pos, med, mapa)


def _rejilla(n, paso=1.0):
    """Puntos de una rejilla n × n en el plano z = 0 y su grafo por las aristas."""
    puntos = [(i * paso, j * paso, 0.0) for j in range(n) for i in range(n)]
    grafo = {}
    for j in range(n):
        for i in range(n):
            v = j * n + i
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = i + di, j + dj
                if 0 <= a < n and 0 <= b < n:
                    grafo.setdefault(v, []).append((b * n + a, paso))
    return puntos, grafo


class FondoMenton(unittest.TestCase):
    POS = {"C_menton": (0.0, 0.0, 0.0)}

    def _perfil(self, fondo):
        """Piel del centro detrás del mentón: la y de cada franja de z (de atrás a delante) es ``fondo(dz)``."""
        puntos = []
        for k in range(60):
            dz = -0.6 + 0.5 * (k + 0.5) / 60.0
            puntos.append((0.0, fondo(dz), dz))
            puntos.append((0.0, fondo(dz) + 0.3, dz))  # la piel de encima (no es el fondo)
        return puntos

    def test_barbilla_alta(self):
        puntos = self._perfil(lambda dz: -0.5)
        self.assertAlmostEqual(pesos.fondo_menton(puntos, self.POS, 1.0), -0.5)

    def test_un_vertice_suelto_no_manda(self):
        puntos = self._perfil(lambda dz: -0.5) + [(0.0, -0.95, -0.3)]
        self.assertAlmostEqual(pesos.fondo_menton(puntos, self.POS, 1.0), -0.5)

    def test_sin_fondo(self):
        # la piel sigue bajando hacia el cuello: no hay fondo de barbilla
        self.assertIsNone(pesos.fondo_menton(self._perfil(lambda dz: 1.5 * dz), self.POS, 1.0))
        self.assertIsNone(pesos.fondo_menton([(0.0, 1.0, 0.0)], self.POS, 1.0))
        # fuera de la franja del centro no cuenta
        lejos = [(0.2, y, z) for _, y, z in self._perfil(lambda dz: -0.5)]
        self.assertIsNone(pesos.fondo_menton(lejos, self.POS, 1.0))

    def test_solo_validos(self):
        puntos = self._perfil(lambda dz: -0.5)
        self.assertIsNone(pesos.fondo_menton(puntos, self.POS, 1.0, valido=lambda i: False))

    def test_la_linea_baja_hasta_el_fondo(self):
        pos = dict(cara_malla.guias())
        med = dict(plantillas.medidas(pos))
        D = med["D"]
        m = pos["C_menton"]
        p = (0.0, m[1] - 0.4 * D, m[2] - 0.3 * D)  # bajo la barbilla, por detrás del mentón
        sin = pesos.peso_mandibula(p, pos, med, fy=1.0)
        med["y_fondo_menton"] = m[1] - 0.5 * D
        self.assertGreater(pesos.peso_mandibula(p, pos, med, fy=1.0), sin + 0.3)
        # si el fondo apenas baja de la guía, no cambia nada
        med["y_fondo_menton"] = m[1] - 0.1 * D
        self.assertAlmostEqual(pesos.peso_mandibula(p, pos, med, fy=1.0), sin)


class Suavizar(unittest.TestCase):
    def test_quita_el_pico_y_respeta_los_fijos(self):
        puntos, grafo = _rejilla(9)
        valores = [0.0] * len(puntos)
        valores[40] = 1.0  # el del centro
        fijos = {0, 1, 2}
        valores[1] = 0.7
        w = pesos.suavizar(valores, grafo, fijos)
        self.assertLess(w[40], 0.5)
        self.assertGreater(w[41], 0.0)
        self.assertEqual(w[1], 0.7)
        self.assertEqual(valores[40], 1.0)  # no cambia la lista que se le da

    def test_firmeza(self):
        """Con firmeza a medias, el vértice se acerca a la media de sus vecinos menos que uno libre."""
        puntos, grafo = _rejilla(9)
        valores = [0.0] * len(puntos)
        valores[40] = 1.0
        libre = pesos.suavizar(valores, grafo)[40]
        medio = pesos.suavizar(valores, grafo, {40: 0.5})[40]
        self.assertLess(libre, medio)
        self.assertLess(medio, 1.0)
        self.assertEqual(pesos.suavizar(valores, grafo, {40: 1.0})[40], 1.0)
        self.assertEqual(pesos.suavizar(valores, grafo, {40: 0.0}), pesos.suavizar(valores, grafo))

    def test_constante(self):
        puntos, grafo = _rejilla(5)
        w = pesos.suavizar([0.3] * len(puntos), grafo)
        self.assertTrue(all(abs(v - 0.3) < 1e-12 for v in w))


class Mandibula(unittest.TestCase):
    def test_fijos(self):
        m, pos, med, mapa, lados = _cara()
        D = med["D"]
        cx = mapa.media_boca()
        fijos = pesos.fijos_mandibula(lados, D)
        arriba, abajo, esquinas = mapa.boca
        for v in arriba:
            self.assertEqual(fijos.get(v, 0.0), 1.0 if abs(m.puntos[v][0]) < 0.9 * cx else 0.0)
        for v in abajo:  # el borde de abajo, del todo hasta 0,6 medias bocas y cada vez menos hasta 0,9
            x = abs(m.puntos[v][0])
            self.assertAlmostEqual(fijos.get(v, 0.0), 1.0 - zonas.suave(0.6 * cx, 0.9 * cx, x))
        tramo = sorted((v for v in abajo if m.puntos[v][0] > 0.0), key=lambda v: m.puntos[v][0])
        self.assertTrue(any(0.0 < fijos.get(v, 0.0) < 1.0 for v in tramo))
        for v in esquinas:
            self.assertNotIn(v, fijos)
        for i in mapa.piel:
            if i in arriba or i in abajo:
                continue
            s, d = mapa.lado_boca(i), mapa.borde_boca(i)
            if s is None or d is None or abs(m.puntos[i][0]) >= 0.9 * cx:
                continue
            if s > 0:
                self.assertNotIn(i, fijos)  # la piel del labio de abajo se suaviza
            elif d < 0.15 * D:
                self.assertIn(i, fijos)  # la del de arriba, junto al borde, no

    def test_fijos_con_lo_tapado(self):
        """Lo que queda muy por detrás de la piel junto a la boca (el saco de la propia malla) no se suaviza."""
        m, pos, med, mapa, lados = _cara()
        D = med["D"]
        pedido = []

        def tapados(caja, margen):
            pedido.append((caja, margen))
            return {len(m.puntos) + 7}

        mapa.tapados = tapados
        self.assertIn(len(m.puntos) + 7, pesos.fijos_mandibula(lados, D))
        (x0, x1, y0, y1), margen = pedido[0]
        cx = mapa.media_boca()
        arriba, abajo, _ = mapa.boca
        self.assertAlmostEqual(x1, pesos.TAPADO_X * cx)
        self.assertAlmostEqual(x0, -x1)
        self.assertAlmostEqual(y0, min(m.puntos[v][1] for v in abajo) - pesos.TAPADO_Y * D)
        self.assertAlmostEqual(y1, max(m.puntos[v][1] for v in arriba) + pesos.TAPADO_Y * D)
        self.assertAlmostEqual(margen, pesos.TAPADO_MARGEN * D)

    def test_sin_borde_de_la_boca(self):
        m, pos, med, _, _ = _cara()
        lados = zonas.Lados(m.puntos, pos, med)
        self.assertEqual(pesos.fijos_mandibula(lados, med["D"]), {})

    def test_labios_unidos(self):
        """Sin el borde de la boca (labios unidos), el corte sigue seco en la línea de la boca y el resto se suaviza."""
        m = cara_malla.cara(boca="cerrada")
        pos = cara_malla.guias()
        med = plantillas.medidas(pos)
        D = med["D"]
        mapa = zonas.Mapa(m, cara_malla.ojos())
        self.assertFalse(mapa.boca)
        lados = zonas.Lados(m.puntos, pos, med, mapa)
        cx = lados.cx
        w = pesos.pesos_mandibula(m.puntos, pos, med, lados)
        bruto = [pesos.peso_mandibula(p, pos, med, lados.abajo(i, pesos.banda_mandibula(p[0], D, cx)))
                 for i, p in enumerate(m.puntos)]
        cerca = 0
        for i in mapa.piel:
            x, y, _ = m.puntos[i]
            dy = y - lados.linea(x)
            if abs(x) < 0.6 * cx and 0.04 * D < dy < 0.3 * D:
                self.assertLess(w[i], 0.01)  # el labio de arriba no baja con la mandíbula
                cerca += 1
            elif abs(x) < 0.6 * cx and -0.3 * D < dy < -0.04 * D:
                self.assertGreater(w[i], 0.95)  # y el de abajo va con ella
                cerca += 1
        self.assertGreater(cerca, 20)
        fijos = pesos.fijos_mandibula(lados, D)
        self.assertTrue(fijos)
        self.assertTrue(all(abs(m.puntos[i][0]) < 0.9 * cx for i in fijos))
        self.assertTrue(any(abs(w[i] - bruto[i]) > 1e-3 for i in mapa.piel))  # lo de lejos sí se suaviza

    def test_suave_y_corte_seco_en_los_labios(self):
        m, pos, med, mapa, lados = _cara()
        D = med["D"]
        cx = mapa.media_boca()
        w = pesos.pesos_mandibula(m.puntos, pos, med, lados)
        bruto = [pesos.peso_mandibula(p, pos, med, lados.abajo(i, pesos.banda_mandibula(p[0], D, lados.cx)))
                 for i, p in enumerate(m.puntos)]

        def salto(valores):
            return max(abs(valores[v] - valores[u]) for v, vec in mapa.piel.items() for u, _ in vec)

        self.assertLessEqual(salto(w), salto(bruto) + 1e-9)
        arriba, abajo, _ = mapa.boca
        for v in arriba:
            if abs(m.puntos[v][0]) < 0.6 * cx:
                self.assertLess(w[v], 0.05)
        for v in abajo:
            if abs(m.puntos[v][0]) < 0.6 * cx:
                self.assertGreater(w[v], 0.95)
        self.assertTrue(all(0.0 <= v <= 1.0 for v in w))
        # hacia la comisura el borde de abajo va bajando, sin un vértice hundido entre sus vecinos
        borde = sorted((v for v in abajo if m.puntos[v][0] > 0.5 * cx), key=lambda v: m.puntos[v][0])
        for a, b in zip(borde, borde[1:]):
            self.assertLessEqual(w[b], w[a] + 0.02)


class Tapados(unittest.TestCase):
    PUNTOS = [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1),
              (0.25, 0.25, 0), (0.75, 0.25, 0), (0.75, 0.75, 0), (0.25, 0.75, 0),
              (2, 0, 0), (3, 0, 0), (3, 1, 0), (2, 1, 0)]
    CARAS = [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10, 11]]

    def test_lo_de_detras(self):
        """Un cuadrado delante (z = 1) tapa a otro más pequeño detrás (z = 0); el de al lado no está tapado."""
        mapa = zonas.Mapa(reparar.Malla(self.PUNTOS, self.CARAS))
        self.assertEqual(mapa.tapados((-1, 4, -1, 2), 0.5), {4, 5, 6, 7})
        self.assertEqual(mapa.tapados((-1, 4, -1, 2), 1.5), set())  # más hondo de lo que hay
        self.assertEqual(mapa.tapados((0.5, 4, -1, 2), 0.5), {5, 6})  # solo lo de dentro de la caja
        self.assertEqual(mapa.tapados((5, 6, 5, 6), 0.5), set())

    def test_lo_de_dentro_no_tapa(self):
        """Lo que FaceRig añade por dentro no es piel: ni tapa ni está tapado."""
        m = reparar.Malla(self.PUNTOS, self.CARAS, etiquetas=[reparar.BOCA, None, None])
        self.assertEqual(zonas.Mapa(m).tapados((-1, 4, -1, 2), 0.5), set())


class Retoque(unittest.TestCase):
    def test_radios(self):
        pos = cara_malla.guias()
        med = plantillas.medidas(pos)
        D = med["D"]
        for cx in (0.5 * D, 0.1 * D):
            for sitio in ("labio_sup", "labio_inf", "comisura"):
                r = pesos.radio_retoque(sitio, "L", pos, D, cx)
                self.assertLessEqual(r, controles.RADIO_RETOQUE[sitio] * D + 1e-12)
                self.assertLessEqual(r, 0.45 * cx + 1e-12)
        self.assertAlmostEqual(pesos.radio_retoque("comisura", "L", pos, D, 0.1 * D), 0.045 * D)
        for sitio in ("ceja_int", "ceja_med", "ceja_ext"):
            r = pesos.radio_retoque(sitio, "L", pos, D, 0.3 * D)
            hasta = math.dist(pos["L_" + sitio], pos["L_parpado_sup"])
            self.assertLessEqual(r, 0.8 * hasta + 1e-12)
            self.assertLessEqual(r, controles.RADIO_RETOQUE[sitio] * D + 1e-12)

    def test_sigue_a(self):
        self.assertEqual(pesos.sigue_a(pesos.CABEZA), "cabeza")
        self.assertEqual(pesos.sigue_a(pesos.MANDIBULA), "mandibula")
        self.assertEqual(pesos.sigue_a(J_COM), "medio")
        self.assertEqual(pesos.sigue_a(J_INF), "mandibula")
        self.assertEqual(pesos.sigue_a(J_SUP), "cabeza")
        self.assertEqual(pesos.sigue_a(J_CEJA), "cabeza")
        self.assertIsNone(pesos.sigue_a(PARPADO))
        self.assertIsNone(pesos.sigue_a(pesos.oreja("L", 1)))

    def test_cada_uno_quita_a_con_quien_va(self):
        base = {pesos.CABEZA: 0.6, pesos.MANDIBULA: 0.1, PARPADO: 0.3}
        r = pesos.repartir_retoque(base, {J_SUP: 0.5})
        self.assertAlmostEqual(r[J_SUP], 0.5)
        self.assertAlmostEqual(r[pesos.CABEZA], 0.1)
        self.assertAlmostEqual(r[pesos.MANDIBULA], 0.1)
        self.assertAlmostEqual(r[PARPADO], 0.3)  # nunca de los párpados
        r = pesos.repartir_retoque(base, {J_SUP: 0.8})  # no hay tanta cabeza
        self.assertAlmostEqual(r[J_SUP], 0.6)
        self.assertAlmostEqual(r[pesos.CABEZA], 0.0)
        r = pesos.repartir_retoque({pesos.CABEZA: 0.3, pesos.MANDIBULA: 0.7}, {J_INF: 0.5})
        self.assertAlmostEqual(r[J_INF], 0.5)
        self.assertAlmostEqual(r[pesos.MANDIBULA], 0.2)
        self.assertAlmostEqual(r[pesos.CABEZA], 0.3)

    def test_comisura_a_medias(self):
        r = pesos.repartir_retoque({pesos.CABEZA: 0.5, pesos.MANDIBULA: 0.5}, {J_COM: 0.6})
        self.assertAlmostEqual(r[J_COM], 0.6)
        self.assertAlmostEqual(r[pesos.CABEZA], 0.2)
        self.assertAlmostEqual(r[pesos.MANDIBULA], 0.2)
        # tope: el doble de la menor
        r = pesos.repartir_retoque({pesos.CABEZA: 0.9, pesos.MANDIBULA: 0.1}, {J_COM: 0.6})
        self.assertAlmostEqual(r[J_COM], 0.2)
        self.assertAlmostEqual(r[pesos.CABEZA], 0.8)
        self.assertAlmostEqual(r[pesos.MANDIBULA], 0.0)
        # en la esquina se queda también lo que le falta, de las dos en proporción
        r = pesos.repartir_retoque({pesos.CABEZA: 0.9, pesos.MANDIBULA: 0.1}, {J_COM: 0.6}, esquina=1.0)
        self.assertAlmostEqual(r[J_COM], 0.6)
        self.assertAlmostEqual(r[pesos.CABEZA], 0.4)
        self.assertAlmostEqual(r[pesos.MANDIBULA], 0.0)
        # sin mandíbula, la comisura va con la cabeza
        r = pesos.repartir_retoque({pesos.CABEZA: 1.0}, {J_COM: 0.6})
        self.assertAlmostEqual(r[J_COM], 0.6)
        self.assertAlmostEqual(r[pesos.CABEZA], 0.4)
        self.assertNotIn(pesos.MANDIBULA, r)

    def test_quieto_se_mueve_igual(self):
        """Sin la esquina, lo que sigue a la cabeza y a la mandíbula (contando los retoques) no cambia."""
        azar = random.Random(3)
        for _ in range(200):
            h, j = azar.random(), azar.random()
            p = azar.random() * 0.5
            t = h + j + p
            base = {pesos.CABEZA: h / t, pesos.MANDIBULA: j / t, PARPADO: p / t}
            extra = {k: azar.random() * 0.4 for k in (J_COM, J_SUP, J_INF, J_CEJA)}
            r = pesos.repartir_retoque(base, extra)
            self.assertAlmostEqual(sum(r.values()), 1.0)
            self.assertTrue(all(v >= -1e-12 for v in r.values()))
            self.assertAlmostEqual(r[PARPADO], base[PARPADO])
            mand = r[pesos.MANDIBULA] + r[J_INF] + 0.5 * r[J_COM]
            cab = r[pesos.CABEZA] + r[J_SUP] + r[J_CEJA] + 0.5 * r[J_COM]
            self.assertAlmostEqual(mand, base[pesos.MANDIBULA])
            self.assertAlmostEqual(cab, base[pesos.CABEZA])
            self.assertAlmostEqual(pesos.mandibula_efectiva({k: [v] for k, v in r.items()})[0], base[pesos.MANDIBULA])

    def test_mandibula_efectiva(self):
        tabla = {pesos.CABEZA: [0.5, 0.0], pesos.MANDIBULA: [0.1, 0.2], J_INF: [0.2, 0.4], J_COM: [0.2, 0.4]}
        ef = pesos.mandibula_efectiva(tabla)
        self.assertAlmostEqual(ef[0], 0.4)
        self.assertAlmostEqual(ef[1], 0.8)
        self.assertIsNone(pesos.mandibula_efectiva({pesos.CABEZA: [1.0]}))

    def test_formas_con_la_mandibula_efectiva(self):
        """Las formas (y los labios pegajosos) ven lo que sigue de verdad a la mandíbula."""
        m, pos, med, mapa, lados = _cara()
        retoque = controles.puntos_retoque(pos, ["boca", "mandibula"])
        tabla = pesos.calcular(m.puntos, pos, retoque=retoque, lados=lados)
        self.assertEqual(formas.Zonas(lados, tabla).mandibula, pesos.mandibula_efectiva(tabla))
        solo = tabla[pesos.MANDIBULA]
        self.assertEqual(formas.Zonas(lados, solo).mandibula, solo)
        self.assertIsNone(formas.Zonas(lados, {pesos.CABEZA: [1.0] * len(m.puntos)}).mandibula)

    def test_en_la_cara(self):
        """Con la capa de retoque, la cara sigue a la mandíbula igual que sin ella (salvo en las esquinas de la
        boca) y los párpados no pierden nada."""
        m, pos, med, mapa, lados = _cara()
        cx = mapa.media_boca()
        retoque = controles.puntos_retoque(pos, ["boca", "mandibula", "cejas", "ojos"])
        sin = pesos.calcular(m.puntos, pos, lados=lados)
        con = pesos.calcular(m.puntos, pos, retoque=retoque, lados=lados)
        ef = pesos.mandibula_efectiva(con)
        for i, p in enumerate(m.puntos):
            self.assertAlmostEqual(sum(v[i] for v in con.values()), 1.0, places=6)
            self.assertAlmostEqual(con[PARPADO][i], sin[PARPADO][i])
            if abs(p[0]) < 0.8 * cx:
                self.assertAlmostEqual(ef[i], sin[pesos.MANDIBULA][i], places=6)
        # el control de la comisura mueve la esquina de la boca
        esquina = max(mapa.boca[2], key=lambda v: m.puntos[v][0])
        self.assertGreater(con[J_COM][esquina], 0.5)


class Orejas(unittest.TestCase):
    def test_falda(self):
        puntos, grafo = _rejilla(21, 0.1)  # 2 × 2
        n = len(puntos)
        oreja = {i for i, p in enumerate(puntos) if p[0] >= 1.5}
        j1, j2 = pesos.oreja("L", 1), pesos.oreja("L", 2)
        tabla = {pesos.CABEZA: [0.0 if i in oreja else 0.9 for i in range(n)],
                 pesos.MANDIBULA: [0.0 if i in oreja else 0.1 for i in range(n)],
                 j1: [1.0 if i in oreja else 0.0 for i in range(n)], j2: [0.0] * n}
        pos = {"L_oreja": (1.5, 0.0, 0.0), "L_oreja_punta": (1.5, 1.0, 0.0)}  # largo 1
        pesos.falda_oreja(tabla, puntos, pos, "L", grafo, alcance=0.8)
        fila = [j * 21 + i for j in (0,) for i in range(21)]  # y = 0, de x = 0 a 2
        wo = [tabla[j1][v] + tabla[j2][v] for v in fila]
        for a, b in zip(wo, wo[1:]):
            self.assertLessEqual(a, b + 1e-12)  # crece hacia la oreja
        self.assertEqual(wo[0], 0.0)  # a 1.5 de la oreja ya no llega
        self.assertGreater(wo[12], 0.5)  # a 0.3
        for v in range(n):
            self.assertAlmostEqual(sum(t[v] for t in tabla.values()), 1.0)
            self.assertAlmostEqual(tabla[pesos.MANDIBULA][v], 0.0 if v in oreja else 0.1)  # solo quita a la cabeza
        # la mitad de arriba (por la altura en la oreja) va con la punta
        arriba = 20 * 21 + 14  # x = 1.4, y = 2
        self.assertGreater(tabla[j2][arriba], 0.0)
        self.assertEqual(tabla[j2][14], 0.0)

    def test_sin_oreja(self):
        puntos, grafo = _rejilla(3)
        tabla = {pesos.CABEZA: [1.0] * 9, pesos.oreja("L", 1): [0.0] * 9, pesos.oreja("L", 2): [0.0] * 9}
        pesos.falda_oreja(tabla, puntos, {"L_oreja": (0, 0, 0), "L_oreja_punta": (0, 1, 0)}, "L", grafo)
        self.assertEqual(tabla[pesos.CABEZA], [1.0] * 9)


class Autocomprobar(unittest.TestCase):
    def test_pasar_pesos(self):
        tabla = {pesos.CABEZA: [0.5, 1.0], pesos.MANDIBULA: [0.5, 0.0]}
        self.assertEqual(autocomprobar.pasar_pesos(tabla, [0, 1], pesos.CABEZA, pesos.MANDIBULA), [0])
        self.assertEqual(tabla[pesos.CABEZA], [1.0, 1.0])
        self.assertEqual(autocomprobar.pasar_pesos(tabla, [0], "otro", pesos.MANDIBULA), [])

    def test_corregir_con_retoques(self):
        tabla = {pesos.CABEZA: [0.0, 0.2, 1.0], pesos.MANDIBULA: [0.1, 0.0, 0.0], J_COM: [0.4, 0.3, 0.0],
                 J_INF: [0.1, 0.0, 0.0], J_SUP: [0.3, 0.2, 0.0], PARPADO: [0.1, 0.3, 0.0]}
        a_cabeza, a_mandibula = autocomprobar.corregir_pesos(tabla, [0, 2], [1])
        self.assertEqual(a_cabeza, [0])  # el 2 no tenía nada que pasar
        self.assertEqual(a_mandibula, [1])
        self.assertAlmostEqual(tabla[pesos.CABEZA][0], 0.6)
        self.assertEqual((tabla[pesos.MANDIBULA][0], tabla[J_COM][0], tabla[J_INF][0]), (0.0, 0.0, 0.0))
        self.assertEqual(tabla[J_SUP][0], 0.3)  # el retoque del labio de arriba ya va con la cabeza
        self.assertAlmostEqual(tabla[pesos.MANDIBULA][1], 0.7)
        self.assertEqual((tabla[pesos.CABEZA][1], tabla[J_COM][1], tabla[J_SUP][1]), (0.0, 0.0, 0.0))
        self.assertEqual((tabla[PARPADO][0], tabla[PARPADO][1]), (0.1, 0.3))  # los párpados no se tocan
        for i in range(3):
            self.assertAlmostEqual(sum(t[i] for t in tabla.values()), 1.0)
        self.assertEqual(autocomprobar.corregir_pesos(tabla, [0], [1]), ([], []))  # ya no queda nada


if __name__ == "__main__":
    unittest.main()
