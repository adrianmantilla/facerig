"""Lo que une las partes de FaceRig, sin Maya (o con lo de Maya hecho a mano): la boca del mapa a la altura de los
dientes y una sola lista de caras de piel."""

import unittest

import cara_malla
from facerig import plantillas, reparar, zonas

OJOS = cara_malla.ojos()


def _media(puntos, cara, eje):
    return sum(puntos[v][eje] for v in cara) / len(cara)


def _con_desgarro(boca, y=6.0, media=0.5, alto=0.15):
    """Cara de ``cara_malla`` con un agujero en el centro, a la altura del mentón (lejos de los dientes)."""
    m = cara_malla.cara(boca=boca)
    P = m.puntos
    m.quitar_caras([f for f, c in enumerate(m.caras)
                    if abs(_media(P, c, 0)) < media and abs(_media(P, c, 1) - y) < alto])
    return m


class MapaConDientes(unittest.TestCase):
    """``zonas.Mapa`` reconoce la boca como al revisar la cabeza: el borde a la altura de los dientes."""

    def test_un_desgarro_lejos_de_los_dientes_no_es_la_boca(self):
        m = _con_desgarro("cerrada")
        sin = zonas.Mapa(m, OJOS)
        self.assertAlmostEqual(sin.media_boca(), 0.5)  # sin los dientes, el desgarro del mentón hace de boca
        self.assertLess(max(m.puntos[v][1] for v in sin.boca[0] + sin.boca[1]), 6.5)
        con = zonas.Mapa(m, OJOS, cara_malla.Y_BOCA)
        self.assertIsNone(con.boca)  # con ellos no hay boca: las zonas salen de las guías
        lados = zonas.Lados(m.puntos, cara_malla.guias(), plantillas.medidas(cara_malla.guias()), con)
        self.assertFalse(lados.con_boca())

    def test_con_la_boca_abierta_es_la_de_los_dientes(self):
        m = _con_desgarro("abierta")
        mapa = zonas.Mapa(m, OJOS, cara_malla.Y_BOCA)
        ys = [m.puntos[v][1] for v in mapa.boca[0] + mapa.boca[1]]
        self.assertLess(abs(min(ys) - cara_malla.Y_BOCA), 0.3)
        self.assertLess(abs(max(ys) - cara_malla.Y_BOCA), 0.3)
        self.assertAlmostEqual(mapa.media_boca(), 2.5)

    def test_una_sola_lista_de_caras_de_piel(self):
        # con el saco de la boca sin etiquetar (de la propia malla) hay piel que no se ve de frente: ``tapados``
        # la busca con las mismas caras de piel que usan los párpados (``caras_piel``)
        m = cara_malla.cara()
        _, ciclos, ind = reparar.reconocer(m, OJOS)
        reparar.saco_boca(m, ciclos[ind["boca"]], cara_malla.OJO[1] - cara_malla.Y_BOCA)
        m.etiquetas = [None] * len(m.caras)
        mapa = zonas.Mapa(m, OJOS)
        self.assertFalse(hasattr(mapa, "_caras_piel"))
        self.assertEqual(mapa.caras_piel, [c for f, c in enumerate(m.caras) if m.piel(f)])
        caja = (-3.0, 3.0, cara_malla.Y_BOCA - 1.5, cara_malla.Y_BOCA + 1.5)
        self.assertTrue(mapa.tapados(caja, 0.05))
        mapa.caras_piel = []
        self.assertEqual(mapa.tapados(caja, 0.05), set())


if __name__ == "__main__":
    unittest.main()
