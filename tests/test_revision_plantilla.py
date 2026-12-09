"""Revisión de la plantilla (ronda 3): las cejas de una cabeza sin mallas de ojos. El perfil de la ceja se mide desde
el párpado si el ojo de la caja queda por encima (``plantillas.base_perfil_ceja``), un perfil que empieza por encima
de lo más bajo que puede ir la ceja no da arco (``plantillas.arco_ceja``) y, sin abertura del ojo, el borde del
párpado de cada columna baja como la ceja de la plantilla (``plantillas.borde_columna_sin_abertura``). Y la plantilla
sugerida de las cabezas de ojos más grandes inclinadas."""

import math
import unittest

from facerig import plantillas

import sintetica

CEJAS = ("L_ceja_int", "L_ceja_med", "L_ceja_ext")


def perfil(z_de_y, y0, D, desde=-0.1, hasta=1.0, paso=0.01):
    """Un perfil como los de ``guias_maya.perfiles_ceja``, contado en D desde ``y0``: ``[(y, z)]`` de abajo arriba."""
    n = int(round((hasta - desde) / paso)) + 1
    return [(y0 + (desde + paso * i) * D, z_de_y(y0 + (desde + paso * i) * D)) for i in range(n)]


class BasePerfilCeja(unittest.TestCase):
    def test_desde_el_ojo_o_desde_el_parpado_si_queda_mas_abajo(self):
        ojo = (2.0, 10.0, 5.0)
        self.assertEqual(plantillas.base_perfil_ceja(ojo, {"sup": (2.0, 10.8, 5.5)}), 10.0)
        self.assertEqual(plantillas.base_perfil_ceja(ojo, {"sup": (2.0, 8.5, 5.5)}), 8.5)  # ojo de la caja, alto
        self.assertEqual(plantillas.base_perfil_ceja(ojo, None), 10.0)
        self.assertEqual(plantillas.base_perfil_ceja(ojo, {"sup": None}), 10.0)


class PerfilQueEmpiezaArriba(unittest.TestCase):
    def test_sin_lo_de_debajo_no_hay_arco(self):
        # frente que se va hacia atrás: el arco es lo más bajo que puede ir la ceja si el perfil llega ahí; si empieza
        # más arriba, su primer punto no es el arco (antes, las tres cejas iban a él, en línea)
        def frente(y):
            return 1.0 - 0.5 * y
        y, _ = plantillas.arco_ceja(perfil(frente, 0.0, 1.0), 0.0, 0.15, 1.0)
        self.assertAlmostEqual(y, 0.15, delta=0.011)
        self.assertIsNone(plantillas.arco_ceja(perfil(frente, 0.3, 1.0), 0.0, 0.15, 1.0))
        self.assertIsNone(plantillas.arco_ceja([], 0.0, 0.15, 1.0))


class BordeSinAbertura(unittest.TestCase):
    def test_la_de_dentro_y_la_de_fuera_bajan_como_la_plantilla(self):
        for nombre in CEJAS:
            fy = plantillas._CEJA[nombre][2]
            self.assertAlmostEqual(plantillas.borde_columna_sin_abertura(nombre, 10.0, 2.0),
                                   10.0 + min(fy, 0.0) * 2.0, msg=nombre)
        self.assertLess(plantillas.borde_columna_sin_abertura("L_ceja_int", 10.0, 2.0), 10.0)
        self.assertLess(plantillas.borde_columna_sin_abertura("L_ceja_ext", 10.0, 2.0), 10.0)
        self.assertEqual(plantillas.borde_columna_sin_abertura("L_ceja_med", 10.0, 2.0), 10.0)


class EstimarSinOjos(unittest.TestCase):
    """``plantillas.estimar`` sin mallas de ojos (el ojo, el de la caja), con el párpado encontrado en la malla y,
    encima, la piel lisa de la cabeza sintética (sin pliegue ni cuenca): las cejas van por la plantilla."""

    def rasgos(self, y_parpado, desde_el_ojo=False, abertura=False):
        """La boca más baja que en ``sintetica.rasgos`` (D = 6,64): ``ceja_alto`` D pasa de 0,6 radios del ojo de la
        caja y lo más bajo que puede ir la ceja es por la plantilla. ``desde_el_ojo``: el perfil, desde el ojo de la
        caja (como antes). ``abertura``: con la abertura del ojo, el párpado igual de alto en las tres columnas."""
        r = sintetica.rasgos()
        del r["ojos"]
        r["boca"] = {"izq": sintetica.sobre(2.4, 7.0), "der": sintetica.sobre(-2.4, 7.0),
                     "arriba": sintetica.sobre(0, 7.15), "abajo": sintetica.sobre(0, 6.85), "hueco": 0.3}
        ojo, radio = plantillas.ojo_de_caja(r["caja"])
        r["parpados"] = {"L": {"sup": (ojo[0], y_parpado, ojo[2]), "inf": (ojo[0], y_parpado - 1.5, ojo[2])}}
        D = ojo[1] - 7.0
        base = ojo[1] if desde_el_ojo else plantillas.base_perfil_ceja(ojo, r["parpados"]["L"])
        x = dict(plantillas.x_cejas(ojo, radio))
        r["perfiles_ceja"] = {n: perfil(lambda y, x=x[n]: sintetica.sobre(x, y)[2], base, D) for n in CEJAS}
        if abertura:
            r["abertura"] = {"x": [x[n] for n in CEJAS], "columnas": {j: (y_parpado, None) for j in range(3)}}
        self.assertGreater(plantillas.PLANTILLAS["realista"]["ceja_alto"] * D, plantillas.CEJA_SOBRE_PARPADO * radio)
        return r, D

    @staticmethod
    def plantilla(y_parpado, D):
        alto = plantillas.PLANTILLAS["realista"]["ceja_alto"]
        return {n: y_parpado + (alto + plantillas._CEJA[n][2]) * D for n in CEJAS}

    def test_por_la_plantilla_y_no_mas_altas(self):
        # antes, sin abertura, lo más bajo que podían ir la de dentro y la de fuera se contaba desde lo más alto del
        # párpado: quedaban 0,05 y 0,04 D por encima de la plantilla
        r, D = self.rasgos(14.2)
        pos, _ = plantillas.estimar(r)
        for nombre, y in self.plantilla(14.2, D).items():
            self.assertAlmostEqual(pos[nombre][1], y, delta=0.011 * D, msg=nombre)

    def test_parpado_muy_por_debajo_del_ojo_de_la_caja(self):
        # como CHICA_CARTOON o CABEZA_3D_C sin sus ojos: con el perfil desde el ojo de la caja, el arco era su primer
        # punto y las tres cejas iban a él, en línea; desde el párpado (o sin arco, si empieza más arriba), por la
        # plantilla
        for desde_el_ojo in (False, True):
            r, D = self.rasgos(11.0, desde_el_ojo)
            pos, _ = plantillas.estimar(r)
            for nombre, y in self.plantilla(11.0, D).items():
                self.assertAlmostEqual(pos[nombre][1], y, delta=0.011 * D, msg=(nombre, desde_el_ojo))

    def test_con_abertura_como_antes(self):
        # con abertura, el borde de cada columna es el que se ve: con el párpado igual de alto en las tres, la de
        # dentro y la de fuera quedan por debajo de lo mínimo y suben a él (al arco de la piel lisa)
        r, D = self.rasgos(14.2, abertura=True)
        pos, exactas = plantillas.estimar(r)
        minimo = 14.2 + plantillas.PLANTILLAS["realista"]["ceja_alto"] * D
        for nombre in ("L_ceja_int", "L_ceja_ext"):
            self.assertAlmostEqual(pos[nombre][1], minimo, delta=0.011 * D, msg=nombre)
            self.assertIn(nombre, exactas)


if __name__ == "__main__":
    unittest.main()


class SugerenciaInclinadasOjosGrandes(unittest.TestCase):
    """CABEZA_3D_DEMO (O3) y CABEZA_3D_C (O4) inclinadas 4° hacia delante y hacia atrás (giro en X), medidas como en el
    panel: (radio del ojo / D, abertura / D). Cambian el índice más que las de cerca del límite (O4 hacia atrás,
    0,060: más que ``SUGERIR_DUDA``), pero quedan lejos de él y siguen saliendo cartoon sin preguntar."""
    BASE = {"O3": (0.23235, 0.36014), "O4": (0.27677, 0.42900)}
    INCLINADAS = {"O3": [(0.225, 0.349), (0.241, 0.374)], "O4": [(0.266, 0.426), (0.289, 0.463)]}

    def test_cartoon_sin_dudar(self):
        for nombre, medidas in self.INCLINADAS.items():
            for r, a in [self.BASE[nombre]] + medidas:
                s = plantillas.sugerir_plantilla(r, a, 1.0)
                self.assertEqual((s["plantilla"], s["dudosa"]), ("cartoon", False), (nombre, r, a))

    def test_o4_hacia_atras_cambia_el_indice_mas_que_la_duda(self):
        r, a = self.INCLINADAS["O4"][1]
        ruido = math.log(plantillas.indice_ojo(r, a) / plantillas.indice_ojo(*self.BASE["O4"]))
        self.assertGreater(ruido, plantillas.SUGERIR_DUDA)
        self.assertGreater(math.log(plantillas.indice_ojo(*self.BASE["O4"])), plantillas.SUGERIR_DUDA + ruido)
