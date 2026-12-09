"""Reconocer las piezas (ronda 4): la boca muy abierta (30° a 45°), la mandíbula a un lado, la lengua levantada hacia el
paladar o sacada, los dientes sueltos (cada diente en su malla), los ojos con nombres que confunden, un ojo con las
pestañas del otro y los dos ojos en una sola malla, que se parte en dos para el rig.

La detección se prueba con las mallas de prueba de ``test_piezas`` y ``test_piezas_r3`` (movidas y giradas como la
mandíbula de verdad); lo de Maya, sin Maya, con lo que hace falta de ``cmds`` hecho a mano.
"""

import unittest

from facerig import deteccion
from test_piezas import COMPLETA, MORDIDA, Caja, Elipsoide, Varias, escena_completa, ojo
from test_piezas_r3 import BISAGRA, D, NOMBRES, Movida, _abrir, _escena, _giro, _girar_cabeza, arcada_honda


def _dientes_sueltos(arriba):
    """Una arcada honda (``arcada_honda``) partida en sus trozos, como la deja «Separar»: la encía (el trozo mayor) y
    cada diente en su malla."""
    partes = arcada_honda(arriba).partes
    return partes[-1], partes[:-1]


class BocaMuyAbierta(unittest.TestCase):
    def test_mandibula_girada_hasta_45(self):
        """Con la mandíbula girada de 30° a 45°, la de abajo se va hacia atrás y ya no queda debajo de la de arriba
        vista desde arriba: siguen siendo las dos arcadas (antes, desde 30°, faltaban), con nombres o sin ellos."""
        for grados in (30, 35, 40, 45):
            for con_nombres in (False, True):
                esc, piezas = _escena(con_nombres)
                _abrir(esc, piezas, grados, bajar=0.02 * grados)
                self.assertEqual(esc.reconocer().piezas, piezas, (grados, con_nombres))

    def test_sin_nada_en_medio_de_lado(self):
        """Abierta, la de abajo tiene que quedar debajo de la de arriba vista de frente y, vista de lado, a menos de
        FONDO_ABIERTA: una pieza ancha que queda muy atrás no es la arcada de abajo."""
        esc, piezas = _escena(False)
        _abrir(esc, piezas, 0, bajar=0.3 * D)
        vista = deteccion._Escena(esc.info(), esc.rayo, esc.forma)
        sup, inf = piezas["dientes_sup"], piezas["dientes_inf"]
        self.assertTrue(deteccion._sin_nada_en_medio(vista, sup, inf, [sup, inf], D))
        lejos = Movida(esc.mallas[inf], d=(0.0, 0.0, -(deteccion.FONDO_ABIERTA + 0.6) * D))
        esc.mallas[inf] = lejos
        vista = deteccion._Escena(esc.info(), esc.rayo, esc.forma)
        self.assertFalse(deteccion._sin_nada_en_medio(vista, sup, inf, [sup, inf], D))
        de_lado = Movida(arcada_honda(False), d=(3.0 * D, -0.3 * D, 0.0))
        esc.mallas[inf] = de_lado
        vista = deteccion._Escena(esc.info(), esc.rayo, esc.forma)
        self.assertFalse(deteccion._sin_nada_en_medio(vista, sup, inf, [sup, inf], D))

    def test_por_nombre_aunque_queden_lejos(self):
        """Muy abierta, la de abajo se va tan atrás que no parece debajo de la de arriba: si los nombres dicen cuál es
        la de arriba y cuál la de abajo, son ellas."""
        esc, piezas = _escena(True)
        _abrir(esc, piezas, 0, bajar=0.4 * D)
        esc.mallas[piezas["dientes_inf"]] = Movida(esc.mallas[piezas["dientes_inf"]],
                                                   d=(0.0, 0.0, -(deteccion.FONDO_ABIERTA + 0.3) * D))
        r = esc.reconocer()
        self.assertEqual(r.piezas["dientes_sup"], piezas["dientes_sup"])
        self.assertEqual(r.piezas["dientes_inf"], piezas["dientes_inf"])

    def test_mandibula_a_un_lado(self):
        """La mandíbula movida a un lado (0,25 D) y girada 8°: la de abajo y la lengua quedan lejos del eje, pero
        siguen siendo los dientes de abajo y la lengua (con los de arriba en su sitio)."""
        for con_nombres in (False, True):
            esc, piezas = _escena(con_nombres)
            for p in ("dientes_inf", "lengua"):
                esc.mallas[piezas[p]] = Movida(esc.mallas[piezas[p]], _giro("y", 8.0), BISAGRA, (0.25 * D, 0.0, 0.0))
            self.assertEqual(esc.reconocer().piezas, piezas, con_nombres)

    def test_a_un_lado_no_cambia_lo_que_ya_habia(self):
        """Lo que se busca lejos del eje solo se queda si encuentra más piezas sin cambiar las que ya había: una pieza
        apartada del eje sin los dientes de arriba no se toma por los de abajo."""
        esc, piezas = _escena(False)
        del esc.mallas[piezas["dientes_sup"]]
        esc.mallas[piezas["dientes_inf"]] = Movida(esc.mallas[piezas["dientes_inf"]], d=(0.25 * D, 0.0, 0.0))
        self.assertNotIn("dientes_inf", esc.reconocer().piezas)


class Lengua(unittest.TestCase):
    def _lengua(self, esc, piezas, **movida):
        esc.mallas[piezas["lengua"]] = Movida(esc.mallas[piezas["lengua"]], **movida)

    def test_levantada_hacia_el_paladar(self):
        """Sin nombre y con la boca abierta, la lengua levantada 30° hacia el paladar: su centro pasa 0,2 D de la
        mordida y lo más bajo de ella, 0,03 D (como en las cabezas de prueba con la lengua levantada). Sigue siendo la
        lengua (antes se perdía: el centro, como mucho 0,15 D, y nada por encima de la mordida)."""
        esc, piezas = _escena(False)
        _abrir(esc, {"dientes_inf": piezas["dientes_inf"], "lengua": None}, 0, bajar=0.3 * D)  # la lengua, aparte
        mordida = MORDIDA - deteccion.HUECO_MORDIDA[1] * D / 2.0  # abierta: un poco por debajo del filo de arriba
        subir = mordida + 0.03 * D - (MORDIDA - 1.2)
        self._lengua(esc, piezas, R=_giro("x", -30.0), pivote=(0.0, MORDIDA - 1.2, 3.2), d=(0.0, subir, 0.0))
        caja = esc.mallas[piezas["lengua"]].caja()
        self.assertGreater((caja[0][1] + caja[1][1]) / 2.0 - mordida, 0.15 * D)
        self.assertEqual(esc.reconocer().piezas.get("lengua"), piezas["lengua"])

    def test_por_encima_de_la_mordida_no(self):
        """Una pieza entera por encima de la mordida (lo más bajo de ella, más que LENGUA_RAIZ) no es la lengua, aunque
        tenga su forma y su centro no pase de LENGUA_MORDIDA."""
        esc = escena_completa()
        esc.mallas["polySurface6"] = Caja((-1.2, MORDIDA + 0.15 * D, 3.2), (1.2, MORDIDA + 0.25 * D, 6.9))
        self.assertNotIn("lengua", esc.reconocer().piezas)

    def test_sacada(self):
        """La lengua sacada hacia delante tiene el centro fuera de la boca: desde un poco más atrás, la cabeza la
        envuelve, y sigue siendo la lengua."""
        for con_nombres in (False, True):
            esc, piezas = _escena(con_nombres)
            _abrir(esc, piezas, 15, bajar=0.3)
            self._lengua(esc, piezas, d=(0.0, 0.0, 6.0))
            r = esc.reconocer()
            self.assertEqual(r.piezas.get("lengua"), piezas["lengua"], con_nombres)
            self.assertEqual(r.piezas["dientes_inf"], piezas["dientes_inf"], con_nombres)

    def test_un_diente_largo_no_es_la_lengua(self):
        """Sin nombre, una lengua es al menos tan ancha como una arcada (MIN_ANCHO_ARCADA): un diente suelto, largo
        y plano, no lo es."""
        esc = escena_completa()
        del esc.mallas["polySurface6"]
        esc.mallas["polySurface7"] = Caja((-0.3, MORDIDA - 1.2, 4.0), (0.3, MORDIDA - 0.9, 6.0))
        r = esc.reconocer()
        self.assertNotIn("lengua", r.piezas)
        self.assertEqual(r.piezas["dientes_inf"], "polySurface5")


class DientesSueltos(unittest.TestCase):
    def _escena(self, con_nombres=False, grados=0.0, bajar=0.0):
        """Las dos arcadas partidas en sus trozos: la encía de cada una es la pieza y cada diente, una malla más."""
        esc, piezas = _escena(con_nombres)
        sueltos = {}
        for p, arriba in (("dientes_sup", True), ("dientes_inf", False)):
            encia, dientes = _dientes_sueltos(arriba)
            esc.mallas[piezas[p]] = encia
            sueltos[p] = []
            for i, d in enumerate(dientes):
                nombre = "polySurface{}".format(100 + 20 * arriba + i)
                esc.mallas[nombre] = d
                sueltos[p].append(nombre)
        if grados or bajar:
            for p in ("dientes_inf", "lengua"):
                for n in [piezas[p]] + sueltos.get(p, []):
                    esc.mallas[n] = Movida(esc.mallas[n], _giro("x", grados), BISAGRA, (0.0, -bajar, 0.0))
        return esc, piezas, sueltos

    def test_van_con_su_arcada(self):
        """Cada diente suelto es una parte de su arcada: los de arriba van con la cabeza y los de abajo con la
        mandíbula. Ninguno es una arcada ni la lengua."""
        for con_nombres in (False, True):
            esc, piezas, sueltos = self._escena(con_nombres)
            r = esc.reconocer()
            self.assertEqual(r.piezas, piezas, con_nombres)
            self.assertEqual({k: sorted(v) for k, v in r.partes.items()},
                             {k: sorted(v) for k, v in sueltos.items()}, con_nombres)

    def test_con_la_boca_abierta(self):
        for grados, bajar in ((0, 0.3 * D), (20, 0.4), (30, 0.6)):
            esc, piezas, sueltos = self._escena(False, grados, bajar)
            r = esc.reconocer()
            self.assertEqual(r.piezas, piezas, grados)
            self.assertEqual({k: sorted(v) for k, v in r.partes.items()},
                             {k: sorted(v) for k, v in sueltos.items()}, grados)

    def test_un_trozo_solo_no(self):
        """Dientes sueltos son varios (MIN_SUELTOS): un trozo pequeño solo en la boca no es una parte de los dientes."""
        esc = escena_completa()
        esc.mallas["pSphere98"] = Elipsoide((0.0, MORDIDA + 0.5, 6.0), (0.2, 0.2, 0.2))
        self.assertEqual(esc.reconocer().partes, {})

    def test_lo_de_fuera_de_la_boca_no(self):
        """Lo pequeño que no cabe en la caja de una arcada (un pendiente, un piercing en la nariz) no es un diente."""
        esc, piezas, sueltos = self._escena()
        esc.mallas["pSphere90"] = Elipsoide((0.0, MORDIDA + 3.0, 9.0), (0.2, 0.2, 0.2))
        esc.mallas["pSphere91"] = Elipsoide((8.5, MORDIDA + 2.0, 0.0), (0.3, 0.3, 0.3))
        partes = esc.reconocer().partes
        self.assertNotIn("pSphere90", partes.get("dientes_sup", []) + partes.get("dientes_inf", []))
        self.assertNotIn("pSphere91", partes.get("dientes_sup", []) + partes.get("dientes_inf", []))

    def test_de_lo_que_se_llama_lengua_o_pelo_no(self):
        esc, piezas, sueltos = self._escena()
        n = sueltos["dientes_inf"][0]
        esc.mallas["hair_" + n] = esc.mallas.pop(n)
        partes = esc.reconocer().partes
        self.assertNotIn("hair_" + n, partes["dientes_inf"])
        self.assertEqual(len(partes["dientes_inf"]), len(sueltos["dientes_inf"]) - 1)


class CabezaCabeceando(unittest.TestCase):
    def test_la_de_arriba_sola_no_es_las_dos(self):
        """Con la cabeza cabeceando y la boca abierta, la arcada de arriba sola puede parecer las dos (``arcadas``):
        si enderezada salen dos mallas distintas, se queda eso."""
        for con_nombres in (False, True):
            esc, piezas = _escena(con_nombres)
            _abrir(esc, piezas, 0, bajar=0.3 * D)
            _girar_cabeza(esc, "x", 30.0)
            r = esc.reconocer()
            self.assertNotEqual(r.piezas.get("dientes_sup"), r.piezas.get("dientes_inf"), con_nombres)


if __name__ == "__main__":
    unittest.main()
