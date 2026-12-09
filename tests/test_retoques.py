"""Capa de retoque: el tramo de las cejas que caen dentro del párpado, los ojos sin borde y el tope de la comisura
en el labio de abajo (sin Maya)."""

import unittest

import cara_malla
from facerig import controles, pesos, plantillas, zonas

J_EXT = controles.joint_retoque("L", "ceja_ext")
J_MED = controles.joint_retoque("L", "ceja_med")
J_SUP = controles.joint_retoque("C", "labio_sup")
J_COM = controles.joint_retoque("L", "comisura")
SUP, INF = pesos.parpado("L", "sup"), pesos.parpado("L", "inf")
OREJA = pesos.oreja("L", 1)
CEJA = [("L", "ceja_ext", (0.0, 0.0, 0.0), "cejas", "cabeza")]


def _cara(**kw):
    m = cara_malla.cara(**kw)
    pos = cara_malla.guias()
    med = plantillas.medidas(pos)
    mapa = zonas.Mapa(m, cara_malla.ojos())
    return m, pos, med, mapa, zonas.Lados(m.puntos, pos, med, mapa)


def _linea(parpado_hasta=0.5):
    """Puntos en la recta y = z = 0 de x = 0 a 2, con párpado (0,8 arriba y 0,1 abajo) hasta ``parpado_hasta`` y
    casi nada (0,05) después."""
    puntos = [(0.1 * i, 0.0, 0.0) for i in range(21)]
    sup = [0.8 if p[0] < parpado_hasta - 1e-9 else 0.05 for p in puntos]
    inf = [0.1 if p[0] < parpado_hasta - 1e-9 else 0.0 for p in puntos]
    return puntos, {SUP: sup, INF: inf, pesos.CABEZA: [1.0 - a - b for a, b in zip(sup, inf)]}


class Tramos(unittest.TestCase):
    def test_hasta_la_piel_que_no_es_del_parpado(self):
        puntos, tabla = _linea()
        tramos = pesos.tramos_retoque(CEJA, puntos, tabla, {("L", "ceja_ext"): 1.0}, {}, 10.0, 1.0)
        fin, alcance = tramos[("L", "ceja_ext")]
        self.assertEqual(fin, puntos[5])  # el más cercano sin párpado
        self.assertAlmostEqual(alcance, 2.0)  # el de una guía allí: 0,2 D sin la guía del párpado
        # con la guía del párpado, el de una guía en el fin (0,8 veces la distancia), sin bajar del de la guía
        pos = {"L_parpado_sup": (0.5, -1.5, 0.0)}
        _, alcance = pesos.tramos_retoque(CEJA, puntos, tabla, {("L", "ceja_ext"): 1.0}, pos, 10.0, 1.0)[
            ("L", "ceja_ext")]
        self.assertAlmostEqual(alcance, 1.2)
        pos = {"L_parpado_sup": (0.5, -1.0, 0.0)}
        _, alcance = pesos.tramos_retoque(CEJA, puntos, tabla, {("L", "ceja_ext"): 1.0}, pos, 10.0, 1.0)[
            ("L", "ceja_ext")]
        self.assertAlmostEqual(alcance, 1.0)

    def test_solo_la_piel(self):
        puntos, tabla = _linea()
        piel = [i for i in range(len(puntos)) if i != 5]  # el de x = 0,5 no es piel
        fin, _ = pesos.tramos_retoque(CEJA, puntos, tabla, {("L", "ceja_ext"): 1.0}, {}, 10.0, 1.0, piel)[
            ("L", "ceja_ext")]
        self.assertEqual(fin, puntos[6])

    def test_sin_tramo(self):
        puntos, tabla = _linea(parpado_hasta=0.0)  # la guía ya está fuera del párpado
        self.assertEqual(pesos.tramos_retoque(CEJA, puntos, tabla, {("L", "ceja_ext"): 1.0}, {}, 10.0, 1.0), {})
        puntos, tabla = _linea(parpado_hasta=0.9)  # no hay piel sin párpado a menos de 0,8 alcances
        self.assertEqual(pesos.tramos_retoque(CEJA, puntos, tabla, {("L", "ceja_ext"): 1.0}, {}, 10.0, 1.0), {})
        lejos = [("L", "ceja_ext", (0.0, 5.0, 0.0), "cejas", "cabeza")]  # ni piel cerca
        self.assertEqual(pesos.tramos_retoque(lejos, puntos, tabla, {("L", "ceja_ext"): 1.0}, {}, 10.0, 1.0), {})
        # la boca no tiene tramo, ni las cejas sin párpados en la tabla
        boca = [("L", "comisura", (0.0, 0.0, 0.0), "boca", "medio")]
        self.assertEqual(pesos.tramos_retoque(boca, puntos, tabla, {("L", "comisura"): 1.0}, {}, 10.0, 1.0), {})
        solo_cabeza = {pesos.CABEZA: [1.0] * len(puntos)}
        self.assertEqual(pesos.tramos_retoque(CEJA, puntos, solo_cabeza, {("L", "ceja_ext"): 1.0}, {}, 10.0, 1.0),
                         {})

    def test_peso_por_el_tramo(self):
        med = {"D": 10.0, "y_boca": -100.0, "ancho_boca": 1.0}
        radios = {("L", "ceja_ext"): 1.0}
        tramos = {("L", "ceja_ext"): ((2.0, 0.0, 0.0), 2.0)}

        def w(p):
            return pesos.pesos_retoque(p, {}, med, CEJA, 0.0, radios, tramos).get(J_EXT, 0.0)

        for x in (0.0, 0.7, 2.0):  # entero por todo el tramo
            self.assertAlmostEqual(w((x, 0.0, 0.0)), 1.0)
        self.assertAlmostEqual(w((1.0, 0.75, 0.0)), (1.0 - (0.75 / 1.5) ** 2) ** 2)  # alcance 1,5 a medio tramo
        self.assertAlmostEqual(w((-0.5, 0.0, 0.0)), (1.0 - 0.5 ** 2) ** 2)  # antes de la guía, el de la guía
        self.assertAlmostEqual(w((3.0, 0.0, 0.0)), (1.0 - 0.5 ** 2) ** 2)  # después del fin, el del fin
        self.assertEqual(w((0.0, 1.0, 0.0)), 0.0)
        # sin tramos, como siempre
        self.assertAlmostEqual(pesos.pesos_retoque((0.5, 0.0, 0.0), {}, med, CEJA, 0.0, radios)[J_EXT],
                               (1.0 - 0.25) ** 2)


class OjoSinBorde(unittest.TestCase):
    def test_la_ceja_se_queda_lo_que_falta(self):
        base = {pesos.CABEZA: 0.2, SUP: 0.6, INF: 0.2}
        r = pesos.repartir_retoque(base, {J_EXT: 0.9}, parpados={"L": (SUP, INF)})
        self.assertAlmostEqual(r[J_EXT], 0.9)
        self.assertAlmostEqual(r[pesos.CABEZA], 0.0)
        self.assertAlmostEqual(r[SUP], 0.6 - 0.7 * 0.75)  # en proporción a lo que tiene cada párpado
        self.assertAlmostEqual(r[INF], 0.2 - 0.7 * 0.25)
        self.assertAlmostEqual(sum(r.values()), 1.0)
        # sin párpados libres, o con los del otro ojo, solo de la cabeza
        for parpados in (None, {}, {"R": (pesos.parpado("R", "sup"), pesos.parpado("R", "inf"))}):
            r = pesos.repartir_retoque(base, {J_EXT: 0.9}, parpados=parpados)
            self.assertAlmostEqual(r[J_EXT], 0.2)
            self.assertAlmostEqual(r[SUP], 0.6)
            self.assertAlmostEqual(r[INF], 0.2)

    def test_sin_pasar_de_lo_que_hay(self):
        base = {pesos.CABEZA: 0.1, SUP: 0.2, OREJA: 0.7}
        r = pesos.repartir_retoque(base, {J_EXT: 0.9}, parpados={"L": (SUP, INF)})
        self.assertAlmostEqual(r[J_EXT], 0.3)
        self.assertAlmostEqual(r[SUP], 0.0)
        self.assertAlmostEqual(r[OREJA], 0.7)  # nunca de las orejas
        self.assertAlmostEqual(sum(r.values()), 1.0)

    def test_la_boca_nunca(self):
        base = {pesos.CABEZA: 0.2, pesos.MANDIBULA: 0.1, SUP: 0.7}
        r = pesos.repartir_retoque(base, {J_SUP: 0.9}, parpados={"L": (SUP, INF)})
        self.assertAlmostEqual(r[J_SUP], 0.2)
        self.assertAlmostEqual(r[SUP], 0.7)

    def test_en_la_cara(self):
        """Con los ojos tapados (sin su borde en el mapa) los párpados llegan a la ceja: el retoque se queda lo que
        le falta y solo donde está la ceja. Con el borde, los párpados no pierden nada."""
        for tapados in (True, False):
            m, pos, med, mapa, lados = _cara(ojos_tapados=tapados)
            retoque = controles.puntos_retoque(pos, ["boca", "mandibula", "cejas"])
            sin = pesos.calcular(m.puntos, pos, lados=lados)
            con = pesos.calcular(m.puntos, pos, retoque=retoque, lados=lados)
            cejas = [controles.joint_retoque("L", s) for s in ("ceja_int", "ceja_med", "ceja_ext")]
            for i in range(len(m.puntos)):
                self.assertAlmostEqual(sum(v[i] for v in con.values()), 1.0, places=6)
                pierde = sin[SUP][i] + sin[INF][i] - con[SUP][i] - con[INF][i]
                self.assertGreater(pierde, -1e-9)
                if tapados:
                    self.assertLessEqual(pierde, sum(con[j][i] for j in cejas) + 1e-9)
                else:
                    self.assertAlmostEqual(pierde, 0.0)
            if tapados:
                self.assertGreater(max(con[J_EXT]), 0.9)
                self.assertGreater(max(con[J_MED]), 0.8)


class TramoEnLaCara(unittest.TestCase):
    def test_ceja_dentro_del_parpado(self):
        """Una guía de la ceja hundida en el párpado: su peso se estira hasta la piel de al lado y la ceja se
        mueve entera con su control, sin quitar nada a los párpados."""
        m, pos, med, mapa, lados = _cara()
        sin = pesos.calcular(m.puntos, pos, lados=lados)
        ojo, guia_parpado = pos["L_ojo"], pos["L_parpado_sup"]

        def parpado(i):
            return sin[SUP][i] + sin[INF][i]

        # la guía en la piel de encima del ojo que va con el párpado a medias, lo más lejos de su guía
        dentro = max((i for i in mapa.piel if 0.2 < parpado(i) < 0.6 and m.puntos[i][1] > ojo[1] + 0.3),
                     key=lambda i: zonas.math.dist(m.puntos[i], guia_parpado))
        pos = dict(pos)
        pos["L_ceja_ext"] = m.puntos[dentro]
        retoque = [r for r in controles.puntos_retoque(pos, ["cejas"]) if r[0] == "L" and r[1] == "ceja_ext"]
        alcance = pesos.radios_retoque(retoque, pos, med["D"], lados.cx)
        tramos = pesos.tramos_retoque(retoque, m.puntos, sin, alcance, pos, med["D"], lados.cx, mapa.piel)
        fin, r_fin = tramos[("L", "ceja_ext")]
        i_fin = m.puntos.index(fin)
        self.assertLessEqual(parpado(i_fin), pesos.PARPADO_TRAMO)
        self.assertLessEqual(zonas.math.dist(fin, pos["L_ceja_ext"]), pesos.TRAMO_CEJA * alcance[("L", "ceja_ext")])
        self.assertGreaterEqual(r_fin, alcance[("L", "ceja_ext")])
        con = pesos.calcular(m.puntos, pos, retoque=retoque, lados=lados)
        self.assertAlmostEqual(con[J_EXT][dentro], 1.0 - parpado(dentro), places=6)  # la guía, como antes
        self.assertAlmostEqual(con[J_EXT][i_fin], 1.0 - parpado(i_fin), places=6)
        self.assertGreater(max(con[J_EXT]), 0.9)  # antes, lo de la guía (1 - 0,2 a 0,6)
        for i in range(len(m.puntos)):
            self.assertAlmostEqual(con[SUP][i], sin[SUP][i])
            self.assertAlmostEqual(con[INF][i], sin[INF][i])


class TopeComisura(unittest.TestCase):
    def _tope(self, tabla, puntos, arriba, cx):
        """Lo más que se puede quedar la comisura en el labio de abajo según |x| / cx (antes de abrirse hacia la
        esquina): lo que tiene el borde de arriba, lo más hasta esa X."""
        alto, xs, topes = 0.0, [], []
        for x, w in sorted((puntos[v][0] / cx, tabla[J_COM][v]) for v in arriba if puntos[v][0] > 0.0):
            alto = max(alto, w)
            xs.append(x)
            topes.append(alto)
        return lambda x: pesos.interpolar(xs, topes, x)

    def test_el_labio_de_abajo_no_se_queda_mas(self):
        m, pos, med, mapa, lados = _cara()
        D, cx = med["D"], lados.cx
        n = len(m.puntos)
        # una comisura que en el labio de abajo, que va a medias, se queda mucho más que en el de arriba
        tabla = {pesos.CABEZA: [0.0] * n, pesos.MANDIBULA: [0.0] * n, J_COM: [0.0] * n}
        for i, p in enumerate(m.puntos):
            a = lados.abajo(i, 0.02 * D, arriba=1.0)
            cerca = max(0.0, 1.0 - abs(p[0] - pos["L_comisura"][0]) / cx) if p[0] > 0.0 else 0.0
            tabla[J_COM][i] = min(0.8 * cerca * (a + (1.0 - a) * max(0.0, p[0] / cx - 0.8) * 5.0), 0.8)
            tabla[pesos.MANDIBULA][i] = (1.0 - tabla[J_COM][i]) * 0.5 * a
            tabla[pesos.CABEZA][i] = 1.0 - tabla[J_COM][i] - tabla[pesos.MANDIBULA][i]
        antes = {k: list(v) for k, v in tabla.items()}
        pesos.tope_comisura(tabla, m.puntos, lados, "L", pos["L_comisura"], D)
        arriba, abajo, _ = mapa.boca
        tope = self._tope(tabla, m.puntos, arriba, cx)
        for v in abajo:
            x = m.puntos[v][0] / cx
            if 0.0 < x < pesos.TOPE_COMISURA[0]:
                # en el borde de abajo, lo que va con el labio de abajo no pasa del tope
                a = lados.abajo(v, 0.02 * D, arriba=1.0)
                esperado = antes[J_COM][v] - max(antes[J_COM][v] - tope(x), 0.0) * a
                self.assertAlmostEqual(tabla[J_COM][v], esperado)
                self.assertLessEqual(tabla[J_COM][v], tope(x) + (1.0 - a) + 1e-9)
        ef0, ef1 = pesos.mandibula_efectiva(antes), pesos.mandibula_efectiva(tabla)
        cambia = 0
        for i, p in enumerate(m.puntos):
            self.assertAlmostEqual(sum(v[i] for v in tabla.values()), 1.0)
            self.assertAlmostEqual(ef0[i], ef1[i])  # lo que sigue a la mandíbula no cambia
            if tabla[J_COM][i] != antes[J_COM][i]:
                cambia += 1
                self.assertLess(tabla[J_COM][i], antes[J_COM][i])
                self.assertGreater(lados.abajo(i, 0.02 * D, arriba=1.0), 0.0)
                self.assertLess(p[0], pesos.TOPE_COMISURA[1] * cx)
        self.assertGreater(cambia, 0)
        self.assertLess(max(tabla[J_COM][v] for v in abajo if 0.0 < m.puntos[v][0] < 0.7 * cx), 0.05)

    def test_sin_mandibula_o_sin_boca_no_hace_nada(self):
        m, pos, med, mapa, lados = _cara()
        n = len(m.puntos)
        tabla = {pesos.CABEZA: [0.5] * n, J_COM: [0.5] * n}
        pesos.tope_comisura(tabla, m.puntos, lados, "L", pos["L_comisura"], med["D"])
        self.assertEqual(tabla[J_COM], [0.5] * n)
        tabla = {pesos.CABEZA: [0.25] * n, pesos.MANDIBULA: [0.25] * n, J_COM: [0.5] * n}
        sin_mapa = zonas.Lados(m.puntos, pos, med)
        pesos.tope_comisura(tabla, m.puntos, sin_mapa, "L", pos["L_comisura"], med["D"])
        self.assertEqual(tabla[J_COM], [0.5] * n)

    def test_en_la_cara(self):
        """Con calcular: en el borde del labio de abajo, la comisura no pasa de la del de arriba (hasta la esquina)
        y la esquina sigue yendo con su control."""
        m, pos, med, mapa, lados = _cara()
        retoque = controles.puntos_retoque(pos, ["boca", "mandibula"])
        tabla = pesos.calcular(m.puntos, pos, retoque=retoque, lados=lados)
        arriba, abajo, esquinas = mapa.boca
        tope = self._tope(tabla, m.puntos, arriba, lados.cx)
        for v in abajo:
            x = m.puntos[v][0] / lados.cx
            if 0.0 < x < pesos.TOPE_COMISURA[0]:
                a = lados.abajo(v, 0.02 * med["D"], arriba=1.0)
                self.assertLessEqual(tabla[J_COM][v], tope(x) + (1.0 - a) + 1e-9)
        esquina = max(esquinas, key=lambda v: m.puntos[v][0])
        self.assertGreater(tabla[J_COM][esquina], 0.5)


class Nombres(unittest.TestCase):
    def test_sitio(self):
        self.assertEqual(pesos.sitio_retoque(J_EXT), ("L", "ceja_ext"))
        self.assertEqual(pesos.sitio_retoque(J_SUP), ("C", "labio_sup"))
        self.assertEqual(pesos.sitio_retoque("R_retoque_comisura"), ("R", "comisura"))


if __name__ == "__main__":
    unittest.main()
