"""Equipo «boca», ronda 3 (sin Maya).

* Los labios siguen juntos con la boca cerrada aunque el de arriba tape el borde del de abajo: se apoya en la piel
  del labio de abajo, y es con ese apoyo con el que se iguala (antes, con el borde escondido: se abría una rendija).
* Las formas de la boca no meten la piel en los dientes tampoco desde los labios juntos (el reposo del rig).
"""

import unittest
from unittest import mock

import cara_malla
from facerig import formas, pesos, plantillas, reparar, zonas

from test_boca_formas import _normales


def _cara_tapada(atras=0.1, abombar=True, hueco=0.3):
    """La cara de prueba con la boca entreabierta y el borde del labio de abajo escondido detrás del de arriba (como
    en las cabezas de verdad): el borde de abajo va ``atras`` hacia dentro y, con ``abombar``, la fila de debajo
    hacia fuera, hasta la Z del borde de arriba (con los labios juntos, el de arriba se apoya en ella). Nada en las
    comisuras."""
    m = cara_malla.cara(hueco=hueco)
    nx = int(round((cara_malla.X1 - cara_malla.X0) / cara_malla.PASO)) + 1
    ny = int(round((cara_malla.Y1 - cara_malla.Y0) / cara_malla.PASO)) + 1
    j_boca = int(round((cara_malla.Y_BOCA - cara_malla.Y0) / cara_malla.PASO))
    puntos = []
    for i, (x, y, z) in enumerate(m.puntos):
        u = max(1.0 - (x / cara_malla.MEDIA_BOCA) ** 2, 0.0)
        if i >= nx * ny:  # el borde de abajo (los vértices duplicados)
            z -= atras * u
        elif abombar and i // nx == j_boca - 1 and u > 0.0:
            z = m.puntos[i + nx][2]  # el borde de arriba, en la misma X
        puntos.append((x, y, z))
    m = reparar.Malla(puntos, m.caras)
    pos = dict(cara_malla.guias())
    med = plantillas.medidas(pos)
    med["hueco"] = hueco
    mapa = zonas.Mapa(m, cara_malla.ojos())
    lados = zonas.Lados(m.puntos, pos, med, mapa)
    tabla = pesos.calcular(m.puntos, pos, lados=lados)
    return m, pos, med, mapa, formas.Zonas(lados, tabla), _normales(m)


def _cerca(mapa, puntos, med):
    banda = formas.BANDA_PAREJA * med["D"]
    salida = {}
    for i in range(len(puntos)):
        d = mapa.borde_boca(i)
        lado = mapa.lado_boca(i) if d is not None and d < banda else None
        if lado:
            salida[i] = (d, lado)
    return salida


def _rendija(m, mapa, med, zonas_, cerca, movimiento=None):
    """``{v: separación}`` (en D) de cada vértice del borde de arriba (lejos de las comisuras) con la piel del labio
    de abajo en su vertical, con los labios juntos (y ``movimiento``, ``{i: delta}``, encima)."""
    juntos = formas._labios_juntos(m.puntos, med, zonas_)
    movimiento = movimiento or {}
    puestos = [tuple(juntos[i][k] + movimiento.get(i, (0.0, 0.0, 0.0))[k] for k in range(3))
               for i in range(len(juntos))]
    tris = []
    for cara in mapa.caras_piel:
        if all(v in cerca and cerca[v][1] > 0.0 for v in cara):
            tris.extend((cara[0], cara[k], cara[k + 1]) for k in range(1, len(cara) - 1))
    arriba, _, _ = mapa.boca
    salida = {}
    for v in arriba:
        if abs(m.puntos[v][0]) > 0.6 * cara_malla.MEDIA_BOCA:
            continue
        apoyo = formas._apoyo(puestos[v], tris, {j: puestos[j] for t in tris for j in t}, puestos, cerca,
                              formas.ALTO_APOYO * med["D"])
        if apoyo is not None:
            salida[v] = (puestos[v][1] - apoyo[0]) / med["D"]
    return salida


class LabioTapado(unittest.TestCase):
    """El borde de arriba por delante del de abajo: en reposo se apoya en la piel del labio de abajo."""

    @classmethod
    def setUpClass(cls):
        cls.m, cls.pos, cls.med, cls.mapa, cls.zonas, cls.normales = _cara_tapada()
        cls.cerca = _cerca(cls.mapa, cls.m.puntos, cls.med)

    def _bordes_en_el_centro(self):
        arriba, abajo, _ = self.mapa.boca
        u = min(arriba, key=lambda v: abs(self.m.puntos[v][0]))
        b = min(abajo, key=lambda v: abs(self.m.puntos[v][0]))
        return u, b

    def test_se_apoya_en_la_piel_no_en_el_borde(self):
        contactos = formas._contactos(self.m.puntos, self.med, self.zonas, self.cerca)
        u, b = self._bordes_en_el_centro()
        ys, zs, ds, yi, zi, di = formas._en_x(contactos, 0.0)
        pu, pb = self.m.puntos[u], self.m.puntos[b]
        self.assertAlmostEqual(ys, pu[1], places=6)  # arriba, el borde
        self.assertAlmostEqual(zs, pu[2], places=6)
        self.assertEqual(ds, 0.0)
        self.assertGreater(zi, pb[2] + 0.05)  # abajo, por delante de su borde, por la piel
        self.assertLess(yi, pb[1])
        self.assertGreater(di, 0.0)
        self.assertLess(abs(zi - pu[2]), 0.02)  # justo debajo del borde de arriba

    def test_parejas(self):
        parejas = formas._parejas(self.m.puntos, self.med, self.zonas)
        u, b = self._bordes_en_el_centro()
        contactos = formas._contactos(self.m.puntos, self.med, self.zonas, self.cerca)
        _, _, _, yi, zi, _ = formas._en_x(contactos, 0.0)
        t, pareja = parejas[u]  # el borde de arriba, con el apoyo
        self.assertAlmostEqual(t, 1.0)
        self.assertAlmostEqual(pareja[1], yi, places=6)
        self.assertAlmostEqual(pareja[2], zi, places=6)
        t, pareja, propio = parejas[b]  # el de abajo, escondido: como el contacto
        self.assertEqual(t, 1.0)
        pu = self.m.puntos[u]
        self.assertAlmostEqual(pareja[1], pu[1], places=6)
        self.assertAlmostEqual(pareja[2], pu[2], places=6)
        self.assertAlmostEqual(propio[1], yi, places=6)
        self.assertAlmostEqual(propio[2], zi, places=6)
        # más allá del apoyo, cada uno vuelve a lo suyo poco a poco
        self.assertTrue(any(len(p) == 2 and 0.0 < p[0] < 1.0 and self.mapa.lado_boca(i) > 0.0
                            for i, p in parejas.items()))

    def _abre(self, nombre, zonas_):
        """Lo más que se separa (en D) el borde de arriba de la piel del de abajo con la forma, con la boca
        cerrada."""
        reposo = _rendija(self.m, self.mapa, self.med, zonas_, self.cerca)
        self.assertGreater(len(reposo), 5)
        indices, deltas = formas.generar(nombre, self.m.puntos, self.pos, self.normales, self.med, zonas=zonas_)
        ahora = _rendija(self.m, self.mapa, self.med, zonas_, self.cerca, dict(zip(indices, deltas)))
        return max(ahora[v] - reposo[v] for v in reposo if v in ahora)

    def test_con_la_boca_cerrada_no_se_abre_rendija(self):
        for nombre in ("boca_abajo", "boca_arriba", "sonrisa_L", "tristeza_L", "comisura_fuera_L", "hinchar_L"):
            self.assertLess(self._abre(nombre, self.zonas), 3e-4, nombre)

    def test_igualando_con_el_borde_escondido_se_abria(self):
        # lo de antes (la pareja del borde de arriba, el borde de abajo): así se ve que la prueba mira algo
        with mock.patch.object(formas, "DELANTE_APOYO", 1e9):
            self.assertGreater(self._abre("sonrisa_L", _cara_tapada()[4]), 1e-3)

    def test_sin_tapar_como_antes(self):
        # con los dos bordes a la misma Z (la cara de siempre), las parejas son las de los bordes
        m, pos, med, mapa, zonas_, _ = _cara_tapada(atras=0.0, abombar=False)
        parejas = formas._parejas(m.puntos, med, zonas_)
        self.assertTrue(parejas)
        self.assertTrue(all(len(p) == 2 for p in parejas.values()))


class DientesDesdeLosLabiosJuntos(unittest.TestCase):
    """Con la boca entreabierta en el modelo, el rig la tiene cerrada en reposo («Cerrar labios»): el labio de abajo
    sube y queda delante de los dientes de arriba. Las formas se suman ahí (con la boca cerrada) o en el sitio del
    modelo (al abrirla): no deben meter la piel en los dientes desde ninguno de los dos."""

    def setUp(self):
        # dientes de arriba (y >= 0) a z = 0; por debajo, nada
        self.dientes = formas.Dientes([(x * 0.01, y * 0.01, 0.0) for x in range(-50, 51) for y in range(0, 21)],
                                      1.0)
        self.margen = formas.MARGEN_DIENTES

    def test_mira_tambien_desde_los_labios_juntos(self):
        modelo = (0.0, -0.3, 0.02)  # el labio de abajo en el modelo: sin dientes detrás
        junto = (0.0, 0.05, 0.02)   # con los labios juntos: delante de los de arriba
        d = (0.0, 0.0, -0.05)
        self.assertEqual(self.dientes.falta(modelo, d), 0.0)
        salida = {0: [0.0, 0.0, -0.05]}
        self.dientes.apartar(salida, [modelo])
        self.assertEqual(salida[0][2], -0.05)  # desde el modelo solo, no se ve
        salida = {0: [0.0, 0.0, -0.05]}
        self.dientes.apartar(salida, [modelo], tambien=[junto])
        self.assertAlmostEqual(salida[0][2], -0.05 + self.dientes.falta(junto, d))
        self.assertGreater(salida[0][2], -0.05)

    def test_labios_juntos(self):
        m, pos, med, mapa, zonas_, _ = _cara_tapada()
        juntos = formas._labios_juntos(m.puntos, med, zonas_)
        self.assertIs(formas._labios_juntos(m.puntos, med, zonas_), juntos)  # se guarda para las demás formas
        cerrar = dict(zip(*formas.generar("cerrar_labios", m.puntos, pos, None, med, zonas=zonas_)))
        for i, p in enumerate(m.puntos):
            if i in cerrar:
                for k in range(3):
                    self.assertAlmostEqual(juntos[i][k], p[k] + cerrar[i][k], places=9)
            else:
                self.assertIs(juntos[i], p)
        cerrada = dict(med, hueco=0.0)
        self.assertIs(formas._labios_juntos(m.puntos, cerrada), m.puntos)


if __name__ == "__main__":
    unittest.main()
