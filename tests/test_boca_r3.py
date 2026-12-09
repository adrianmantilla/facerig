"""Equipo «boca», ronda 3 (sin Maya).

* Las formas de la boca no meten la piel en los dientes tampoco desde los labios juntos (el reposo del rig).
"""

import unittest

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
