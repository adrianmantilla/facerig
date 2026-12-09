"""Equipo «boca», ronda 3 (sin Maya).

* Los labios siguen juntos con la boca cerrada aunque el de arriba tape el borde del de abajo: se apoya en la piel
  del labio de abajo, y es con ese apoyo con el que se iguala (antes, con el borde escondido: se abría una rendija).
* Las formas de la boca no meten la piel en los dientes tampoco desde los labios juntos (el reposo del rig).
* La U (fruncir_U) sigue el arco de la boca: las comisuras salen hacia delante al entrar (sin eso se quedaban
  atrás, en un hoyo, y la boca salía en rombo).
* Hinchar empuja el carrillo entero en una dirección (por la normal de cada punto salían dobleces).
* La lengua: sus controles solo giran, con topes; al abrir la boca gira con la mandíbula solo la mitad, alrededor de
  su mitad (girando toda, la parte de atrás subía hacia el paladar).
"""

import math
import unittest
from unittest import mock

import cara_malla
import sintetica
from facerig import controles, formas, pesos, plantillas, reparar, zonas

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


class BocaEnArco(unittest.TestCase):
    """Al estrechar la boca, cada punto sigue el arco de la boca (la comisura queda detrás del centro)."""

    @classmethod
    def setUpClass(cls):
        cls.m = cara_malla.cara()
        cls.pos = dict(cara_malla.guias())
        cls.med = plantillas.medidas(cls.pos)
        cls.mapa = zonas.Mapa(cls.m, cara_malla.ojos())
        lados = zonas.Lados(cls.m.puntos, cls.pos, cls.med, cls.mapa)
        cls.zonas = formas.Zonas(lados, pesos.calcular(cls.m.puntos, cls.pos, lados=lados))

    def _encoger(self, arco, puntos=None):
        """Lo que mueve la componente de la U con ``arco``: en la cara (con su borde de los labios) o en
        ``puntos`` (con la flecha de las guías)."""
        comp = formas.C("C:boca", (0.75, 0.45, 0.45), encoger=0.13, arco=arco)
        salida = {}
        formas._encoger(comp, puntos or self.m.puntos, self.pos, self.med, salida,
                        None if puntos else self.zonas)
        return salida

    def test_flecha_del_arco(self):
        arriba, abajo, esquinas = self.mapa.boca
        p = self.m.puntos
        centro = sum(p[min(b, key=lambda v: abs(p[v][0]))][2] for b in (arriba, abajo)) / 2.0
        esquina = sum(p[v][2] for v in esquinas) / len(esquinas)
        flecha = formas._arco_boca(p, self.pos, self.med, self.zonas)
        self.assertGreater(flecha, 0.05 * self.med["D"])
        self.assertAlmostEqual(flecha, centro - esquina, places=9)
        # sin el borde de los labios, de las guías
        sin_mapa = formas._arco_boca(p, self.pos, self.med)
        com_z = (self.pos["L_comisura"][2] + self.pos["R_comisura"][2]) / 2.0
        self.assertAlmostEqual(sin_mapa, 0.6 * (self.med["z_boca"] - com_z), places=9)

    def test_sin_arco_solo_en_x(self):
        self.assertTrue(all(d[2] == 0.0 for d in self._encoger(0.0).values()))

    def test_las_comisuras_salen_hacia_delante(self):
        sin, con = self._encoger(0.0), self._encoger(0.6)
        D = self.med["D"]
        media = abs(self.pos["L_comisura"][0] - self.pos["R_comisura"][0]) / 2.0
        k = min(0.13 * D / media, formas.ENCOGER_MAX)
        flecha = formas._arco_boca(self.m.puntos, self.pos, self.med, self.zonas)
        _, _, esquinas = self.mapa.boca
        for v in esquinas:  # en la comisura, lo que sube el arco de la comisura a donde entra (W = 1; el vértice
            # más cercano a la guía, casi)
            self.assertAlmostEqual(con[v][0], sin[v][0], places=12)  # en X, lo mismo que sin arco
            esperado = 0.6 * flecha * k * (2.0 - k)
            self.assertAlmostEqual(con[v][2], esperado, delta=0.01 * esperado)
            self.assertGreater(con[v][2], 0.02 * D)
        for i, d in con.items():
            self.assertGreaterEqual(d[2], 0.0)
            if abs(self.m.puntos[i][0]) < 1e-9:  # en el centro, nada
                self.assertEqual(d[2], 0.0)

    def test_lo_de_detras_sale_casi_igual(self):
        # hacia atrás cae mucho más despacio que en X: la mejilla que se curva hacia atrás (y el saco de la boca) va
        # casi como la de delante
        x, y = 0.8 * cara_malla.MEDIA_BOCA, cara_malla.Y_BOCA + 0.2
        z = self.pos["L_comisura"][2]
        puntos = [(x, y, z + 0.1), (x, y, z - 0.4 * self.med["D"])]
        salida = self._encoger(0.6, puntos)
        self.assertGreater(salida[0][2], 0.0)
        self.assertLess(salida[1][2], salida[0][2])
        self.assertGreater(salida[1][2], 0.6 * salida[0][2])
        self.assertLess(abs(salida[1][0]), abs(salida[0][0]))  # en X cae antes (como siempre)

    def test_la_nuca_no_se_mueve(self):
        # a la altura de la boca, lo que está muy por detrás (la nuca, las orejas) no va hacia delante con el arco
        D = self.med["D"]
        x, y = 1.5 * cara_malla.MEDIA_BOCA, cara_malla.Y_BOCA
        z = self.pos["L_comisura"][2]
        puntos = [(x, y, z), (x, y, z - 0.5 * formas.ARCO_FONDO * D), (x, y, z - formas.ARCO_FONDO * D),
                  (x, y, z - 2.0 * D)]
        salida = self._encoger(0.6, puntos)
        self.assertGreater(salida[0][2], salida[1][2])
        self.assertGreater(salida[1][2], 0.0)
        for i in (2, 3):
            self.assertEqual(list(salida.get(i, (0.0, 0.0, 0.0))), [0.0, 0.0, 0.0])

    def test_la_x_sigue_en_orden(self):
        p = self.m.puntos
        con = self._encoger(0.6)
        filas = {}
        for i, q in enumerate(p):
            filas.setdefault(round(q[1], 6), []).append(i)
        for fila in filas.values():
            fila.sort(key=lambda i: p[i][0])
            xs = [p[i][0] + con.get(i, (0.0, 0.0, 0.0))[0] for i in fila]
            self.assertTrue(all(a < b for a, b in zip(xs, xs[1:])))

    def test_la_U_va_en_arco_y_la_O_no(self):
        def arco(nombre):
            return [c.arco for c in next(f for f in formas.FORMAS if f.base == nombre).componentes if c.encoger]
        self.assertGreater(arco("fruncir_U")[0], 0.0)
        self.assertEqual(arco("fruncir_O"), [0.0])  # con la mandíbula abierta, el arco estira la O
        indices, deltas = formas.generar("fruncir_U", self.m.puntos, self.pos, _normales(self.m), self.med,
                                         zonas=self.zonas)
        d = dict(zip(indices, deltas))
        _, _, esquinas = self.mapa.boca
        self.assertTrue(all(d[v][2] > 0.05 * self.med["D"] for v in esquinas))


class HincharEnUnaDireccion(unittest.TestCase):
    """Hinchar empuja el carrillo hacia fuera y algo hacia delante, todo en la misma dirección."""

    def test_hacia_fuera_y_adelante(self):
        m = cara_malla.cara(boca="cerrada")
        pos = dict(cara_malla.guias())
        med = plantillas.medidas(pos)
        normales = _normales(m)
        D = med["D"]
        for lado, s in (("L", 1.0), ("R", -1.0)):
            indices, deltas = formas.generar("hinchar_" + lado, m.puntos, pos, normales, med)
            mayor = max(range(len(deltas)), key=lambda k: sum(c * c for c in deltas[k]))
            d = deltas[mayor]
            self.assertGreater(sum(c * c for c in d) ** 0.5, 0.13 * D)  # antes, 0,08 D: casi no se veía
            self.assertGreater(d[0] * s, 2.0 * abs(d[2]))  # sobre todo hacia fuera
            self.assertGreater(d[2], 0.0)
            # el bulto, en el carrillo: por fuera de la comisura y no más arriba de la mejilla
            p = m.puntos[indices[mayor]]
            self.assertGreater(p[0] * s, abs(pos[lado + "_comisura"][0]))
            self.assertLess(p[1], pos[lado + "_mejilla"][1])
            # todo en la misma dirección (sin la normal de cada punto)
            for k in range(len(deltas)):
                n = sum(c * c for c in deltas[k]) ** 0.5
                if n > 0.3 * 0.17 * D:
                    coseno = sum(a * b for a, b in zip(deltas[k], d)) / (n * sum(c * c for c in d) ** 0.5)
                    self.assertGreater(coseno, 0.95)


class LenguaConTopes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pos = sintetica.guias()
        cls.med = plantillas.medidas(cls.pos)
        cls.defs = controles.definir(cls.pos, cls.med, ["mandibula", "boca", "lengua"])

    def test_los_controles_solo_giran_y_con_topes(self):
        lengua = [d for d in self.defs if d["zona"] == "lengua"]
        self.assertEqual([d["nombre"] for d in lengua], ["C_lengua{:02d}_CTRL".format(i + 1) for i in range(4)])
        for i, d in enumerate(lengua):  # al construir se bloquean los translate y cada giro queda entre sus topes
            self.assertEqual(d["canales"], controles.giro_lengua(i))
            self.assertEqual(d["sigue"], "lengua")

    def test_topes(self):
        g = controles.GIRO_LENGUA
        self.assertEqual(set(g), {"rotateX", "rotateY", "rotateZ"})
        arriba, abajo = -g["rotateX"][0], g["rotateX"][1]
        self.assertGreater(abajo, 0.0)
        self.assertGreaterEqual(arriba, 2.0 * abajo)  # hacia abajo, poco: ya descansa en el suelo de la boca
        for canal in ("rotateY", "rotateZ"):
            self.assertEqual(g[canal][0], -g[canal][1])  # igual a los dos lados
        # con los cuatro en el tope, la punta sube como mucho 50 grados y va de lado como mucho 40
        self.assertLessEqual(4 * arriba, 50.0)
        self.assertLessEqual(4 * g["rotateY"][1], 40.0)

    def test_al_abrir_gira_a_medias(self):
        """Con la boca abierta del todo y la lengua más larga de las cabezas (0,75 D), ni la punta se separa de los
        dientes de abajo ni la parte de atrás baja más de 0,1 D (girando alrededor de la punta, la de atrás bajaba
        0,16 D y se metía en el suelo de la boca; alrededor de la raíz, la punta se iba por encima de los dientes)."""
        sigue, en = controles.LENGUA_SIGUE, controles.LENGUA_GIRA_EN
        self.assertTrue(0.0 < sigue < 1.0)
        self.assertTrue(0.0 <= en <= 1.0)
        vuelta = 0.75 * math.sin(math.radians((1.0 - sigue) * controles.ANGULO_MANDIBULA))
        self.assertLess((1.0 - en) * vuelta, 0.1)  # la punta sube sobre los dientes de abajo
        self.assertLess(en * vuelta, 0.1)  # la raíz baja


if __name__ == "__main__":
    unittest.main()
