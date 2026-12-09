"""Formas de la boca y de las mejillas sin Maya: las que mueven los dos labios a la vez (la comisura, la boca
entera, la mejilla, el mentón) no los cruzan en reposo, y el mentón que sube aprieta el labio de abajo contra el de
arriba en vez de pasarlo por encima."""

import math
import unittest
from unittest import mock

import cara_malla
from facerig import formas, pesos, plantillas, zonas

# las que mueven los dos labios a la vez (con componentes sin máscara junto a la boca)
DE_LOS_DOS = ("sonrisa_L", "tristeza_L", "estirar_L", "hinchar_L", "mejilla_arriba_L", "cuello_tension_L",
              "boca_girar_L", "comisura_dentro_L", "comisura_fuera_L", "boca_lado_L", "boca_arriba", "boca_abajo",
              "vis_E", "vis_A", "fruncir_O", "fruncir_U", "labios_apretar", "menton_abajo")


def _normales(m):
    """Normales por vértice (media de las de las caras, por el método de Newell)."""
    suma = [[0.0, 0.0, 0.0] for _ in m.puntos]
    for cara in m.caras:
        n = [0.0, 0.0, 0.0]
        for k, a in enumerate(cara):
            p, q = m.puntos[a], m.puntos[cara[(k + 1) % len(cara)]]
            n[0] += (p[1] - q[1]) * (p[2] + q[2])
            n[1] += (p[2] - q[2]) * (p[0] + q[0])
            n[2] += (p[0] - q[0]) * (p[1] + q[1])
        for a in cara:
            for k in range(3):
                suma[a][k] += n[k]
    salida = []
    for n in suma:
        largo = math.sqrt(sum(c * c for c in n)) or 1.0
        salida.append(tuple(c / largo for c in n))
    return salida


def _cara(subir=0.0, adelantar=0.0, hueco=0.3):
    """La cara de prueba con la boca entreabierta y la guía de la comisura ``subir`` y ``adelantar`` (como en las
    cabezas de verdad, donde no cae justo en la línea de la boca: queda en la esquina que se ve de frente)."""
    m = cara_malla.cara(hueco=hueco)
    pos = dict(cara_malla.guias())
    for lado in ("L", "R"):
        x, y, z = pos[lado + "_comisura"]
        pos[lado + "_comisura"] = (x, y + subir, z + adelantar)
    med = plantillas.medidas(pos)
    med["hueco"] = hueco
    mapa = zonas.Mapa(m, cara_malla.ojos())
    lados = zonas.Lados(m.puntos, pos, med, mapa)
    tabla = pesos.calcular(m.puntos, pos, lados=lados)
    return m, pos, med, mapa, formas.Zonas(lados, tabla), _normales(m)


def _deltas(nombre, m, pos, med, zonas_, normales):
    indices, deltas = formas.generar(nombre, m.puntos, pos, normales, med, zonas=zonas_)
    return dict(zip(indices, deltas))


def _cruce(m, mapa, med, *movimientos):
    """Lo que sube el borde del labio de abajo por encima del de arriba (en D) con los labios movidos por los
    ``movimientos`` (``{i: delta}``), como lo mide medir_deformaciones (en el centro de la boca, sin las
    comisuras)."""
    def puesto(v):
        p = m.puntos[v]
        return [p[k] + sum(d.get(v, (0.0, 0.0, 0.0))[k] for d in movimientos) for k in range(3)]

    arriba, abajo, _ = mapa.boca
    cx = mapa.media_boca()
    de_abajo = sorted(puesto(v)[:2] for v in abajo)
    peor = 0.0
    for v in arriba:
        if abs(m.puntos[v][0]) >= 0.8 * cx:
            continue
        x, y = puesto(v)[:2]
        for (x0, y0), (x1, y1) in zip(de_abajo, de_abajo[1:]):
            if x0 <= x <= x1:
                y_inf = y0 + (y1 - y0) * ((x - x0) / (x1 - x0) if x1 > x0 else 0.0)
                peor = max(peor, y_inf - y)
                break
    return peor / med["D"]


class LabiosJuntos(unittest.TestCase):
    """Con la boca del modelo entreabierta y la guía de la comisura fuera de la línea de la boca, el borde de
    arriba y el de abajo quedan a distinta distancia de la guía; en reposo «Cerrar labios» los junta, así que una
    forma que los moviera distinto pasaría uno por encima del otro."""

    @classmethod
    def setUpClass(cls):
        cls.m, cls.pos, cls.med, cls.mapa, cls.zonas, cls.normales = _cara(subir=0.15, adelantar=0.3)
        cls.cerrar = _deltas("cerrar_labios", cls.m, cls.pos, cls.med, cls.zonas, cls.normales)

    def test_cerrados_en_reposo(self):
        self.assertLess(_cruce(self.m, self.mapa, self.med, self.cerrar), 1e-6)

    def test_las_formas_de_los_dos_labios_no_los_cruzan(self):
        for nombre in DE_LOS_DOS:
            d = _deltas(nombre, self.m, self.pos, self.med, self.zonas, self.normales)
            self.assertLess(_cruce(self.m, self.mapa, self.med, self.cerrar, d), 2e-4, nombre)

    def test_sin_igualar_se_cruzaban(self):
        # lo que pasaba antes: cada punto con su propia caída (así se ve que la prueba mira algo)
        with mock.patch.object(formas, "_parejas", lambda *a, **k: {}):
            cruces = {n: _cruce(self.m, self.mapa, self.med, self.cerrar,
                                _deltas(n, self.m, self.pos, self.med, self.zonas, self.normales))
                      for n in ("tristeza_L", "cuello_tension_L", "boca_girar_L")}
        for nombre, c in cruces.items():
            self.assertGreater(c, 1e-3, nombre)

    def test_en_el_borde_los_dos_labios_se_mueven_igual(self):
        arriba, abajo, _ = self.mapa.boca
        de_abajo = {round(self.m.puntos[v][0], 6): v for v in abajo}
        # (hinchar ya no mueve los labios: ver test_sonrisa_lengua_r4)
        for nombre in ("sonrisa_L", "tristeza_L", "estirar_L", "boca_girar_L"):
            d = _deltas(nombre, self.m, self.pos, self.med, self.zonas, self.normales)
            comparados = 0
            for v in arriba:
                w = de_abajo.get(round(self.m.puntos[v][0], 6))
                if w is None or v not in d:
                    continue
                for k in range(3):
                    self.assertAlmostEqual(d[v][k], d[w][k], places=9, msg=nombre)
                comparados += 1
            self.assertGreater(comparados, 5, nombre)

    def test_lejos_del_borde_como_antes(self):
        banda = formas.BANDA_PAREJA * self.med["D"]
        with mock.patch.object(formas, "_parejas", lambda *a, **k: {}):
            antes = _deltas("sonrisa_L", self.m, self.pos, self.med, self.zonas, self.normales)
        ahora = _deltas("sonrisa_L", self.m, self.pos, self.med, self.zonas, self.normales)
        lejos = [i for i in antes if (self.mapa.borde_boca(i) or 0.0) >= banda]
        self.assertTrue(lejos)
        for i in lejos:
            for k in range(3):
                self.assertAlmostEqual(antes[i][k], ahora[i][k], places=12)

    def test_las_de_un_labio_y_los_correctivos_no_cambian(self):
        # con máscara (un labio solo) y los correctivos de la mandíbula (con la boca abierta), cada punto con lo suyo
        for nombre in ("labio_sup_arriba", "labio_inf_abajo", "vis_F", "boca_abierta_corr"):
            with mock.patch.object(formas, "_parejas", lambda *a, **k: {}):
                antes = _deltas(nombre, self.m, self.pos, self.med, self.zonas, self.normales)
            ahora = _deltas(nombre, self.m, self.pos, self.med, self.zonas, self.normales)
            self.assertEqual(sorted(antes), sorted(ahora), nombre)
            for i in antes:
                for k in range(3):
                    self.assertAlmostEqual(antes[i][k], ahora[i][k], places=12, msg=nombre)

    def test_sin_zonas_no_iguala(self):
        indices, _ = formas.generar("tristeza_L", self.m.puntos, self.pos, None, self.med)
        self.assertTrue(indices)
        self.assertEqual(formas._parejas(self.m.puntos, self.med, None), {})


class Parejas(unittest.TestCase):
    def test_pareja_en_el_otro_labio(self):
        m, pos, med, mapa, zonas_, _ = _cara()
        parejas = formas._parejas(m.puntos, med, zonas_)
        self.assertIs(formas._parejas(m.puntos, med, zonas_), parejas)  # se guarda para las demás formas
        arriba, abajo, esquinas = mapa.boca
        de_abajo = {round(m.puntos[v][0], 6): v for v in abajo}
        for v in arriba:
            w = de_abajo.get(round(m.puntos[v][0], 6))
            if w is None:
                continue
            t, otro = parejas[v]
            self.assertAlmostEqual(t, 1.0)
            for k in range(3):
                self.assertAlmostEqual(otro[k], m.puntos[w][k], places=9)
            t, otro = parejas[w]
            for k in range(3):
                self.assertAlmostEqual(otro[k], m.puntos[v][k], places=9)
        for v in esquinas:
            self.assertNotIn(v, parejas)
        banda = formas.BANDA_PAREJA * med["D"]
        for i, (t, _) in parejas.items():
            self.assertLess(mapa.borde_boca(i), banda)
            self.assertTrue(0.0 <= t <= 1.0)
        self.assertTrue(any(t < 0.5 for t, _ in parejas.values()))

    def test_en_x(self):
        borde = [(0.0, 1.0, 2.0), (1.0, 3.0, 4.0), (2.0, 3.0, 0.0)]
        self.assertEqual(formas._en_x(borde, -1.0), (1.0, 2.0))
        self.assertEqual(formas._en_x(borde, 0.5), (2.0, 3.0))
        self.assertEqual(formas._en_x(borde, 1.5), (3.0, 2.0))
        self.assertEqual(formas._en_x(borde, 5.0), (3.0, 0.0))

    def test_normales_suaves_en_otro_sitio(self):
        m, _, _, _, _, normales = _cara()
        indices = list(range(0, len(m.puntos), 97))
        propias = formas._normales_suaves(m.puntos, normales, indices, 0.5)
        iguales = formas._normales_suaves(m.puntos, normales, indices, 0.5, None, {i: m.puntos[i] for i in indices})
        self.assertEqual(propias, iguales)
        # alrededor de otro punto: la media de allí
        j = indices[3]
        otra = formas._normales_suaves(m.puntos, normales, [j], 0.5, None, {j: m.puntos[indices[5]]})
        alli = formas._normales_suaves(m.puntos, normales, [indices[5]], 0.5)
        for k in range(3):
            self.assertAlmostEqual(otra[j][k], alli[indices[5]][k])


class MentonArriba(unittest.TestCase):
    """menton_arriba: la barbilla sube y empuja el labio de abajo, que se aprieta contra el de arriba (en reposo
    ya se tocan): su borde no sube, sube lo de debajo."""

    def test_no_cruza_y_sube_lo_de_debajo(self):
        m, pos, med, mapa, zonas_, normales = _cara()
        cerrar = _deltas("cerrar_labios", m, pos, med, zonas_, normales)
        d = _deltas("menton_arriba", m, pos, med, zonas_, normales)
        self.assertLess(_cruce(m, mapa, med, cerrar, d), 1e-4)
        D = med["D"]
        debajo = [i for i in d if m.puntos[i][1] < cara_malla.Y_BOCA - 0.2 * D and abs(m.puntos[i][0]) < 0.5
                  and (mapa.lado_boca(i) or 0.0) > 0.0]
        self.assertTrue(debajo)
        self.assertGreater(max(d[i][1] for i in debajo), 0.01 * D)

    def test_su_componente_del_labio_aprieta(self):
        forma, _ = formas.buscar("menton_arriba")
        del_labio = [c for c in forma.componentes if c.mascara == "inf"]
        self.assertEqual(len(del_labio), 1)
        self.assertTrue(del_labio[0].apretar)
        self.assertGreater(del_labio[0].delta[1], 0.0)


if __name__ == "__main__":
    unittest.main()
