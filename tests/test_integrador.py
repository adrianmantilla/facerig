"""Lo que une los grupos de la ronda 2, sin Maya (o con lo de Maya hecho a mano): los correctivos de la mandíbula atrás
y de lado salen de los pesos y se rehacen con ellos y con los dientes de construir; la piel que va en arco sale de los
pesos de ahora, también en los accesorios."""

import unittest
from unittest import mock

from facerig import formas, formas_maya, pesos
from test_mandibula_atras import _Cara

MANDIBULA = ("mandibula_atras_corr", "mandibula_atras_cerrada_corr", "mandibula_lado_corr_L",
             "mandibula_lado_labios_corr_R")


class SalenDeLosPesos(unittest.TestCase):

    def test_cuales(self):
        for n in MANDIBULA + ("boca_cerrada_corr", "boca_abierta_corr"):
            self.assertTrue(formas.sale_de_los_pesos(formas.buscar(n)[0]), n)
        for n in ("sonrisa_L", "cerrar_labios", "fruncir_U", "menton_arriba", "ceja_int_subir_L"):
            self.assertFalse(formas.sale_de_los_pesos(formas.buscar(n)[0]), n)


class MandibulaConLosPesos(unittest.TestCase):
    """Con el labio de abajo entero en la mandíbula (como ``autocomprobar.corregir_pesos``), los correctivos de la
    mandíbula atrás y de lado cambian; al rehacerlos se usan los dientes de construir, no los supuestos."""

    @classmethod
    def setUpClass(cls):
        cls.cara = _Cara()
        cls.tabla = pesos.calcular(cls.cara.puntos, cls.cara.pos, lados=cls.cara.lados)

    def _hacer(self, n, tabla, dientes):
        c = self.cara
        return formas.generar(n, c.puntos, c.pos, None, c.med, dientes, formas.Zonas(c.lados, tabla))

    def _labio_en_la_mandibula(self):
        c = self.cara
        labio = [i for i, p in enumerate(c.puntos)
                 if 0.0 < c.y_boca - p[1] < 0.15 * c.D and abs(p[0]) < 0.9 * c.cx and p[2] > 0.0
                 and 0.0 < self.tabla[pesos.MANDIBULA][i] < 1.0]
        self.assertTrue(labio)  # seguía a medias
        otra = {k: list(v) for k, v in self.tabla.items()}
        for i in labio:
            for k in otra:
                otra[k][i] = 1.0 if k == pesos.MANDIBULA else 0.0
        return otra

    def test_cambian_con_los_pesos(self):
        otra = self._labio_en_la_mandibula()
        for n in ("mandibula_atras_corr", "mandibula_lado_corr_L"):
            self.assertFalse(formas_maya._iguales(self._hacer(n, self.tabla, self.cara.dientes),
                                                  self._hacer(n, otra, self.cara.dientes)), n)

    def test_los_dientes_cuentan(self):
        # sin la malla de dientes se suponen otros: la forma sale distinta
        self.assertFalse(formas_maya._iguales(self._hacer("mandibula_atras_corr", self.tabla, self.cara.dientes),
                                              self._hacer("mandibula_atras_corr", self.tabla, None)))

    def test_rehacer_con_los_dientes_de_construir(self):
        c = self.cara
        otra = self._labio_en_la_mandibula()
        presentes = {n: i for i, n in enumerate(MANDIBULA)}
        guardadas = {n: self._hacer(n, self.tabla, c.dientes) for n in presentes}  # las de construir
        datos = {"guias": {k: list(v) for k, v in c.pos.items()}, "boca": "entreabierta", "hueco": c.med["hueco"],
                 "formas": {}, "mallas": {"dientes_sup": "dientes"}}
        escritas = {}

        def escribir(n, i, d, bs=None):
            escritas[n] = (list(i), list(d))

        with mock.patch.object(formas_maya, "existe", lambda bs=None: True), \
                mock.patch.object(formas_maya, "alias", lambda bs=None: dict(presentes)), \
                mock.patch.object(formas_maya, "leer", lambda n, bs=None: guardadas[n]), \
                mock.patch.object(formas_maya, "escribir", escribir), \
                mock.patch.object(formas_maya, "dientes", lambda mallas, cabeza, D: c.dientes), \
                mock.patch.object(formas_maya.malla_maya, "puntos_base", lambda cabeza: c.puntos), \
                mock.patch.object(formas_maya.malla_maya, "normales_base", lambda cabeza: None):
            # con los mismos pesos, nada cambia (los dientes son los de construir)
            self.assertEqual(formas_maya.rehacer_de_pesos("cabeza", c.lados.mapa, self.tabla, datos), [])
            hechas = formas_maya.rehacer_de_pesos("cabeza", c.lados.mapa, otra, datos)
        self.assertIn("mandibula_atras_corr", hechas)
        for n in hechas:
            i, d = self._hacer(n, otra, c.dientes)
            self.assertEqual(escritas[n][0], list(i), n)
            self.assertEqual(escritas[n][1], list(d), n)


if __name__ == "__main__":
    unittest.main()


class ParpadosEnArcoConLosPesos(unittest.TestCase):
    """Qué piel va en arco (``blendWeights`` 1) sale de los pesos de los dos párpados a la vez
    (``pesos.mezcla_ojos``): al cambiar los pesos (espejo, restablecer, pintar y comprobar) y en los accesorios que
    copian los de la piel (en Maya lo prueba ``herramientas/prueba_maya.py``)."""

    def test_los_dos_ojos(self):
        tabla = {pesos.CABEZA: [1.0, 0.5, 0.5, 0.6, 1.0],
                 pesos.parpado("L", "sup"): [0.0, 0.5, 0.0, 0.0, 0.0],
                 pesos.parpado("L", "inf"): [0.0, 0.0, 0.5, 0.0, 0.0],
                 pesos.parpado("R", "sup"): [0.0, 0.0, 0.0, 0.4, 0.0],
                 pesos.parpado("R", "inf"): [0.0, 0.0, 0.0, 0.0, 0.0]}
        self.assertEqual(pesos.mezcla_ojos(tabla), [0.0, 1.0, 1.0, 1.0, 0.0])

    def test_un_ojo_solo(self):
        # un ojo sin párpados (o con sus joints fuera del skin) no quita el arco del otro, esté antes o después
        for lado, otro in (("L", "R"), ("R", "L")):
            tabla = {pesos.CABEZA: [1.0, 0.7, 1.0], pesos.parpado(lado, "sup"): [0.0, 0.3, 0.0]}
            self.assertEqual(pesos.mezcla_ojos(tabla), [0.0, 1.0, 0.0], lado)
            tabla[pesos.parpado(otro, "inf")] = [0.0, 0.0, 0.0]
            self.assertEqual(pesos.mezcla_ojos(tabla), [0.0, 1.0, 0.0], lado)

    def test_sin_parpados(self):
        self.assertEqual(pesos.mezcla_ojos({pesos.CABEZA: [1.0, 1.0]}), [])
