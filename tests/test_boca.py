"""La boca sin Maya: qué borde es la boca cuando se sabe a qué altura está el hueco entre los dientes."""

import math
import unittest

import cara_malla
import sintetica
from facerig import comprobaciones

OJOS = cara_malla.ojos()


class Bordes(unittest.TestCase):
    def _bucle(self, y, media, n=12, alto=0.1):
        return [(media * math.cos(2 * math.pi * k / n), y + alto * math.sin(2 * math.pi * k / n),
                 sintetica.sobre(media * math.cos(2 * math.pi * k / n), y)[2]) for k in range(n)]

    def test_la_boca_es_la_que_esta_a_la_altura_de_los_dientes(self):
        m = cara_malla.cara(boca="cerrada")
        caja, pts = m.caja(), m.puntos
        falsa, buena = self._bucle(6.0, 2.5), self._bucle(8.5, 1.0)
        sin = comprobaciones.reconocer_bordes([falsa, buena], caja, OJOS, pts)
        self.assertEqual(sin["indices"]["boca"], 0)  # la más ancha
        con = comprobaciones.reconocer_bordes([falsa, buena], caja, OJOS, pts, y_dientes=8.5)
        self.assertEqual(con["indices"]["boca"], 1)

    def test_un_desgarro_lejos_de_los_dientes_no_es_la_boca(self):
        m = cara_malla.cara(boca="cerrada")
        desgarro = self._bucle(6.0, 0.4, n=10)
        sin = comprobaciones.reconocer_bordes([desgarro], m.caja(), OJOS, m.puntos)
        self.assertEqual(sin["indices"].get("boca"), 0)
        con = comprobaciones.reconocer_bordes([desgarro], m.caja(), OJOS, m.puntos, y_dientes=8.5)
        self.assertIsNone(con["boca"])
        self.assertEqual(con["indices"]["agujeros"], [0])

    def test_lo_que_esta_a_la_altura_de_los_dientes_no_se_tapa(self):
        m = cara_malla.cara(boca="cerrada")
        boca, cerca = self._bucle(8.5, 2.4), self._bucle(8.2, 0.3, n=9, alto=0.05)
        r = comprobaciones.reconocer_bordes([boca, cerca], m.caja(), OJOS, m.puntos, y_dientes=8.5)
        self.assertEqual(r["indices"]["boca"], 0)
        self.assertEqual(r["indices"]["protegidos"], [1])
        self.assertEqual(r["agujeros"], [])
        # sin dientes, es un agujero más
        r = comprobaciones.reconocer_bordes([boca, cerca], m.caja(), OJOS, m.puntos)
        self.assertEqual(r["indices"]["agujeros"], [1])

    def test_aviso_si_la_boca_no_esta_a_la_altura_de_los_dientes(self):
        datos = {"es_malla": True, "caras": 8000, "ngons": 0, "historial": False, "congelada": True,
                 "pivote_origen": True, "caja": sintetica.caja(), "simetria": 1.0, "boca_interior": True,
                 "bordes": {"boca": {"hueco": 0.3, "arriba": (0, 8.65, 9), "abajo": (0, 8.35, 9)}},
                 "ojos": sintetica.rasgos()["ojos"]}
        for y, aviso in ((8.5, False), (None, False), (7.5, True)):
            datos["y_dientes"] = y
            claves = {r.clave for r in comprobaciones.revisar(datos) if r.estado != comprobaciones.BIEN}
            self.assertEqual("chk_boca_dientes" in claves, aviso)


if __name__ == "__main__":
    unittest.main()
