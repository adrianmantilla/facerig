"""Lip sync y emociones en pistas distintas: un cambio de emoción en mitad de una vocal no le quita fuerza a la boca
(lo que nombra una pista «propios» va encima de las poses de las «normal»). Sin Maya."""

import unittest

from facerig import pistas

VIS_O = "C_boca_CTRL.vis_O"
COMISURA = "L_comisura_CTRL.translateY"
CEJA = "L_ceja_CTRL.translateY"
CANALES = (VIS_O, COMISURA, CEJA)
DEFECTOS = {k: 0.0 for k in CANALES}
ALEGRIA = {COMISURA: 0.8, CEJA: 0.3, VIS_O: 0.1}
TRISTEZA = {COMISURA: -0.6, CEJA: -0.4}
SONRISA = {COMISURA: 0.8, CEJA: 0.3}   # sin boca propia: debajo de la vocal, las dos emociones dan lo mismo


def linea(emociones):
    l = pistas.nueva(24)
    cara = l["pistas"][0]["id"]
    for nombre, valores, ini, dur in emociones:
        pistas.anadir_expresion(l, cara, nombre, valores, ini, dur)
    boca = pistas.anadir_pista(l, "expresion", nombre="Lip sync", modo="propios", solapes=True)
    for ini, dur in ((2090, 14), (2103, 12), (2114, 10)):  # tres vocales O seguidas, con solape
        b = pistas.anadir_expresion(l, boca["id"], "vis_O", {VIS_O: 1.0}, ini, dur)
        b["entrada"], b["salida"] = 4.0, 4.0
    return l


def curva(l, canal, a=2095, z=2120):
    prep = pistas.preparar(l)
    return [pistas.evaluar(l, t / 2.0, CANALES, DEFECTOS, preparada=prep)[canal] for t in range(2 * a, 2 * z)]


class EmocionBajoLaBoca(unittest.TestCase):
    def test_un_cambio_de_emocion_no_cambia_la_vocal(self):
        sin = curva(linea([("sonrisa", SONRISA, 2000, 200)]), VIS_O)
        for cambio in ([("sonrisa", SONRISA, 2000, 112), ("tristeza", TRISTEZA, 2112, 100)],   # acaba dentro
                       [("sonrisa", SONRISA, 2000, 108), ("tristeza", TRISTEZA, 2108, 100)]):  # empieza dentro
            con = curva(linea(cambio), VIS_O)
            for t, (x, y) in enumerate(zip(sin, con)):
                self.assertAlmostEqual(x, y, places=9, msg="fotograma {}".format(2095 + t / 2.0))

    def test_entre_vocales_se_ve_la_emocion(self):
        l = linea([("alegria", ALEGRIA, 2000, 200)])
        prep = pistas.preparar(l)
        # fuera de las bocas, la boca de la emoción; la comisura (que no nombra el lip sync), la de la emoción
        v = pistas.evaluar(l, 2050, CANALES, DEFECTOS, preparada=prep)
        self.assertAlmostEqual(v[VIS_O], 0.1)
        v = pistas.evaluar(l, 2108, CANALES, DEFECTOS, preparada=prep)
        self.assertAlmostEqual(v[COMISURA], 0.8)
        self.assertAlmostEqual(v[VIS_O], 1.0)

    def test_la_vocal_sostenida_no_se_cierra_a_medias(self):
        con = curva(linea([("alegria", ALEGRIA, 2000, 112), ("tristeza", TRISTEZA, 2112, 100)]), VIS_O, 2107, 2111)
        self.assertGreater(min(con), 0.95)


if __name__ == "__main__":
    unittest.main()
