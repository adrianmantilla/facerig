"""La boca sin Maya: el hueco entre los dientes, la línea entre los labios cerca de él y cuándo valen las guías
de los labios."""

import math
import unittest

import cara_malla
import sintetica
from facerig import comprobaciones, labios, reparar

OJOS = cara_malla.ojos()
Y_OJOS = cara_malla.OJO[1]


def _cara(pliegues=()):
    """Cara cerrada (la piel pasa de un labio a otro) con pliegues horizontales ``(y, media anchura, hondo)``."""
    X0, X1, Y0, Y1, PASO = cara_malla.X0, cara_malla.X1, cara_malla.Y0, cara_malla.Y1, cara_malla.PASO
    nx, ny = int(round((X1 - X0) / PASO)) + 1, int(round((Y1 - Y0) / PASO)) + 1
    puntos = []
    for j in range(ny):
        for i in range(nx):
            x, y = X0 + i * PASO, Y0 + j * PASO
            z = sintetica.sobre(x, y)[2]
            for yp, media, hondo in pliegues:
                if abs(x) < media:
                    z -= hondo * (1.0 - (x / media) ** 2) * math.exp(-((y - yp) / 0.18) ** 2)
            puntos.append((x, y, z))
    caras = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            cx, cy = X0 + (i + 0.5) * PASO, Y0 + (j + 0.5) * PASO
            ox = cara_malla.OJO[0] * (1 if cx > 0 else -1)
            if (cx - ox) ** 2 + ((cy - cara_malla.OJO[1]) / 0.45) ** 2 < 1.0:
                continue
            a = j * nx + i
            caras.append([a, a + 1, a + nx + 1, a + nx])
    return reparar.Malla(puntos, caras)


def _dientes(y_hueco, z_delante=9.0):
    """Arcadas de puntos: incisivos de arriba hasta 0,05 por encima de ``y_hueco`` y de abajo hasta 0,05 por debajo.
    La de abajo lleva detrás una encía más alta que los incisivos y muelas más altas a los lados (no cuentan)."""
    sup, inf = [], []
    for k in range(-15, 16):
        x = 0.1 * k
        z = z_delante - 0.6 * x * x
        for t in range(6):
            sup.append((x, y_hueco + 0.05 + 0.2 * t, z))
            inf.append((x, y_hueco - 0.05 - 0.2 * t, z - 0.05))
    inf += [(0.1 * k, y_hueco + 0.3, z_delante - 1.0) for k in range(-3, 4)]   # encía de detrás
    inf += [(s * 1.5, y_hueco + 0.4, z_delante - 1.4) for s in (-1, 1)]       # muelas
    return sup, inf


def _guias(y, media=2.4):
    pos = dict(sintetica.guias())
    pos["C_labio_sup"] = (0.0, y + 0.3, sintetica.sobre(0.0, y + 0.3)[2])
    pos["C_labio_inf"] = (0.0, y - 0.3, sintetica.sobre(0.0, y - 0.3)[2])
    pos["L_comisura"] = (media, y, sintetica.sobre(media, y)[2])
    pos["R_comisura"] = (-media, y, pos["L_comisura"][2])
    return pos


class Dientes(unittest.TestCase):
    def test_hueco_entre_los_incisivos(self):
        sup, inf = _dientes(8.0)
        self.assertAlmostEqual(labios.hueco_incisivos(sup, inf), 8.0, delta=0.01)
        # arcadas cambiadas, una sola o vacías: no se sabe
        self.assertIsNone(labios.hueco_incisivos(inf, sup))
        self.assertIsNone(labios.hueco_incisivos(sup + inf, sup + inf))
        self.assertIsNone(labios.hueco_incisivos(sup, []))


class Linea(unittest.TestCase):
    # los labios en y = 7.3 y otro pliegue bajo la nariz, en 9.0: sin dientes gana el de debajo de la nariz (está
    # más cerca de donde suele estar la boca); con dientes, el que está a su altura
    PLIEGUES = ((7.3, 2.4, 0.25), (9.0, 2.0, 0.25))

    def test_el_pliegue_mas_cercano_a_los_dientes(self):
        m = _cara(self.PLIEGUES)
        self.assertAlmostEqual(labios.buscar_linea(m, OJOS).y_centro, 9.0, delta=0.1)
        linea = labios.buscar_linea(m, OJOS, y_dientes=7.4)
        self.assertAlmostEqual(linea.y_centro, 7.3, delta=0.1)
        self.assertGreater(linea.media, 1.5)

    def test_sin_pliegue_a_la_altura_de_los_dientes(self):
        linea = labios.buscar_linea(_cara(), OJOS, y_dientes=8.0)
        self.assertEqual(linea.y_centro, 8.0)
        self.assertAlmostEqual(linea.media, labios.MEDIA_BOCA * (Y_OJOS - 8.0))
        self.assertIsNone(labios.buscar_linea(_cara(), OJOS))

    def test_guias_en_la_muesca_y_a_la_altura_de_los_dientes(self):
        m = _cara(self.PLIEGUES)
        D = Y_OJOS - 7.3
        self.assertTrue(labios.linea_valida(m, labios.Linea(7.3, 2.4, 7.3, 0.0), D))
        self.assertTrue(labios.linea_valida(m, labios.Linea(7.3, 2.4, 7.3, 0.0), D, y_dientes=7.4))
        # en el otro pliegue: en una muesca, pero lejos de los dientes
        self.assertTrue(labios.linea_valida(m, labios.Linea(9.0, 2.4, 9.0, 0.0), Y_OJOS - 9.0))
        self.assertFalse(labios.linea_valida(m, labios.Linea(9.0, 2.4, 9.0, 0.0), Y_OJOS - 9.0, y_dientes=7.4))
        # en la piel lisa entre los dos pliegues: no es la boca
        self.assertFalse(labios.linea_valida(m, labios.Linea(8.15, 2.4, 8.15, 0.0), Y_OJOS - 8.15))

    def test_separar_con_guias_malas_corta_junto_a_los_dientes(self):
        m = _cara(self.PLIEGUES)
        cortados = labios.separar_labios(m, _guias(9.0), OJOS, y_dientes=7.4)
        self.assertGreater(cortados, 10)
        boca = reparar.reconocer(m, OJOS)[0]["boca"]
        self.assertAlmostEqual((boca["arriba"][1] + boca["abajo"][1]) / 2.0, 7.3, delta=0.15)
        # con las guías buenas, por ellas
        m = _cara(self.PLIEGUES)
        self.assertGreater(labios.separar_labios(m, _guias(7.3), OJOS, y_dientes=7.4), 10)
        boca = reparar.reconocer(m, OJOS)[0]["boca"]
        self.assertAlmostEqual((boca["arriba"][1] + boca["abajo"][1]) / 2.0, 7.3, delta=0.15)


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
