"""La plantilla (ronda 3): la plantilla que sugiere la cabeza (un índice con su duda)."""

import math
import unittest

from facerig import plantillas


class Sugerencia(unittest.TestCase):
    # radio del ojo / D y abertura / D medidos como en el panel (con «Arreglar todo»): (r, a, plantilla, dudosa)
    CABEZAS = {"N1": (0.16307, 0.30169, "realista", False), "O2": (0.18830, 0.32012, "realista", True),
               "N2/O5": (0.20008, 0.36014, "cartoon", False), "O3": (0.23235, 0.36014, "cartoon", False),
               "N3/O1": (0.24282, 0.38851, "cartoon", False), "O4": (0.27677, 0.42900, "cartoon", False)}
    # la misma cabeza inclinada 4° y 8° hacia delante o hacia atrás (giro en X), con «Arreglar todo»
    INCLINADAS = {"N1": [(0.16163, 0.29093), (0.16729, 0.30948), (0.15858, 0.28544)],
                  "N2/O5": [(0.19451, 0.35011), (0.20628, 0.36099), (0.19043, 0.33325)],
                  "N3/O1": [(0.23371, 0.37394), (0.25297, 0.40476), (0.22666, 0.36266)],
                  "O2": [(0.18260, 0.31042), (0.19423, 0.33020), (0.17608, 0.30815)]}

    def test_las_ocho(self):
        for nombre, (r, a, plantilla, dudosa) in self.CABEZAS.items():
            s = plantillas.sugerir_plantilla(r * 10.0, a * 10.0, 10.0)
            self.assertEqual((s["plantilla"], s["dudosa"]), (plantilla, dudosa), nombre)
            self.assertAlmostEqual(s["indice"], plantillas.indice_ojo(r, a), places=3)

    def test_inclinada_nunca_dice_lo_contrario_sin_dudar(self):
        for nombre, medidas in self.INCLINADAS.items():
            esperada = self.CABEZAS[nombre][2]
            for r, a in medidas:
                s = plantillas.sugerir_plantilla(r, a, 1.0)
                self.assertTrue(s["plantilla"] == esperada or s["dudosa"], (nombre, r, a, s))

    def test_la_duda_es_mas_ancha_que_el_ruido(self):
        ruido = max(abs(math.log(plantillas.indice_ojo(r, a) / plantillas.indice_ojo(*self.CABEZAS[n][:2])))
                    for n, medidas in self.INCLINADAS.items() for r, a in medidas[:2])  # 4°
        self.assertGreater(plantillas.SUGERIR_DUDA, ruido)

    def test_escala_y_limite(self):
        a = plantillas.sugerir_plantilla(2.0, 3.6, 10.0)
        for k in (0.43, 2.3):
            self.assertEqual(plantillas.sugerir_plantilla(2.0 * k, 3.6 * k, 10.0 * k), a)
        self.assertAlmostEqual(plantillas.indice_ojo(plantillas.SUGERIR_OJO, plantillas.SUGERIR_ABERTURA), 1.0)
        # un ojo pequeño con una abertura justo en su límite ya no queda en el aire: el índice lo deja claro
        self.assertFalse(plantillas.sugerir_plantilla(1.0, 10.0 * plantillas.SUGERIR_ABERTURA, 10.0)["dudosa"])

    def test_sin_datos(self):
        self.assertIsNone(plantillas.sugerir_plantilla(None, 3.0, 10.0))
        self.assertIsNone(plantillas.sugerir_plantilla(2.0, None, 10.0))
        self.assertIsNone(plantillas.sugerir_plantilla(2.0, 3.0, 0.0))


if __name__ == "__main__":
    unittest.main()
