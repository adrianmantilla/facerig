"""Capa de reacciones (sin Maya): lo que un gesto o la mirada arrastra en otra forma, con su curva y su dial, y la
curva con la que los párpados siguen a la mirada."""

import unittest
from unittest import mock

from facerig import controles, formas, nombres, rig_maya

from test_parpados_r4 import _Red

TODOS = ["mandibula", "ojos", "cejas", "boca", "mejillas", "lengua"]


class Curvas(unittest.TestCase):

    def test_curvas(self):
        for curva in ("lineal", "concava", "suave"):
            self.assertEqual(controles.curva_reaccion(curva, 0.0), 0.0)
            self.assertEqual(controles.curva_reaccion(curva, 1.0), 1.0)
            self.assertEqual(controles.curva_reaccion(curva, -3.0), 0.0)  # recortada a 0..1
            self.assertEqual(controles.curva_reaccion(curva, 5.0), 1.0)
        self.assertAlmostEqual(controles.curva_reaccion("concava", 0.5), 0.25)
        self.assertAlmostEqual(controles.curva_reaccion("suave", 0.5), 0.5)
        self.assertAlmostEqual(controles.curva_reaccion("lineal", 0.3), 0.3)

    def test_la_mejilla_sube_sobre_todo_al_final(self):
        """Con la sonrisa a medias la mejilla sube menos de lo que subía (0,5 por unidad, en línea) y con la sonrisa
        entera, más: poco al principio y mucho al final."""
        r = controles.reacciones({"mejilla_arriba_L"})["mejilla_arriba_L"][0]
        self.assertEqual(r.fuente, "L_comisura_CTRL")
        self.assertLess(controles.peso_reaccion(r, 0.5), 0.5 * 0.5)
        self.assertGreater(controles.peso_reaccion(r, 1.0), 0.5)
        self.assertEqual(controles.peso_reaccion(r, -1.0), 0.0)  # la tristeza no la sube
        self.assertEqual(controles.peso_reaccion(r, 1.0, dial=0.0), 0.0)
        self.assertEqual(controles.peso_reaccion(r, 1.0, reactividad=0.0), 0.0)

    def test_mirar_arriba_sube_las_cejas_y_abajo_no(self):
        reac = controles.reacciones(formas.lista(TODOS, cerrar_labios=True))
        for lado in nombres.LADOS:
            r = reac[nombres.forma("ceja_med_subir", lado)][0]
            self.assertEqual(r.fuente, nombres.joint(lado, "ojo"))
            self.assertGreater(controles.peso_reaccion(r, -30.0), 0.0)  # rotateX negativo: mira arriba
            self.assertEqual(controles.peso_reaccion(r, 30.0), 0.0)
            arriba = reac[nombres.forma("ojo_mira_arriba", lado)][0]
            abajo = reac[nombres.forma("ojo_mira_abajo", lado)][0]
            self.assertEqual(controles.peso_reaccion(arriba, -30.0), 1.0)
            self.assertEqual(controles.peso_reaccion(abajo, -30.0), 0.0)
            self.assertEqual(controles.peso_reaccion(abajo, 15.0), 0.5)

    def test_reacciones_solo_de_formas_presentes(self):
        self.assertEqual(controles.reacciones(set()), {})
        reac = controles.reacciones({"menton_arriba"})
        self.assertEqual([r.fuente for r in reac["menton_arriba"]], ["C_boca_CTRL"])

    def test_formas_nuevas(self):
        lista = formas.lista(TODOS, cerrar_labios=True)
        for base in ("ojo_abrir", "ojo_mira_arriba", "ojo_mira_abajo", "mejilla_chupar"):
            for lado in nombres.LADOS:
                self.assertIn(nombres.forma(base, lado), lista)


class Mirada(unittest.TestCase):

    def test_curva_de_la_mirada(self):
        """Va igual que el ojo hasta 15°, se queda corta a 30° y se para en el tope; simétrica."""
        self.assertEqual(controles.mirada_curva(0.0), 0.0)
        self.assertAlmostEqual(controles.mirada_curva(10.0), 10.0)
        self.assertAlmostEqual(controles.mirada_curva(-10.0), -10.0)
        self.assertAlmostEqual(controles.mirada_curva(30.0), 27.0)
        self.assertAlmostEqual(controles.mirada_curva(90.0), controles.MIRADA_TOPE)
        self.assertAlmostEqual(controles.mirada_curva(-90.0), -controles.MIRADA_TOPE)
        anterior = -1e9
        for g in range(-60, 61):
            v = controles.mirada_curva(float(g))
            self.assertGreaterEqual(v, anterior)
            anterior = v


class RedDeReacciones(unittest.TestCase):
    """``rig_maya._reaccion`` da en Maya lo mismo que ``controles.peso_reaccion``."""

    def _red(self, r, valor, dial=1.0, reactividad=1.0):
        red = _Red((r.fuente, "C_cabeza_CTRL"))
        red.valores["{}.{}".format(r.fuente, r.canal)] = valor
        red.valores["C_cabeza_CTRL." + r.dial] = dial
        red.valores["C_cabeza_CTRL.reactividad"] = reactividad
        with mock.patch.object(rig_maya, "cmds", red), mock.patch.object(rig_maya, "_tipos", {}):
            nodo, atributo, factor = rig_maya._reaccion("forma", 0, r)
            return red.valor(nodo + "." + atributo) * factor

    def test_igual_que_en_python(self):
        for r in controles.REACCIONES:
            r = r._replace(fuente=r.fuente.format(l="L"))
            for valor in (-40.0, -1.0, -0.3, 0.0, 0.25, 0.5, 0.8, 1.0, 2.0, 20.0):
                for dial, reac in ((1.0, 1.0), (0.5, 2.0)):
                    self.assertAlmostEqual(self._red(r, valor, dial, reac),
                                           controles.peso_reaccion(r, valor, dial, reac), places=9,
                                           msg=(r.forma, valor))

    def test_sin_fuente_no_hay_reaccion(self):
        r = controles.REACCIONES[0]._replace(fuente="L_no_existe_CTRL")
        red = _Red(("C_cabeza_CTRL",))
        with mock.patch.object(rig_maya, "cmds", red), mock.patch.object(rig_maya, "_tipos", {}):
            self.assertIsNone(rig_maya._reaccion("forma", 0, r))


if __name__ == "__main__":
    unittest.main()
