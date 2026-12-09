"""Ronda 4, revisión del grupo «labios»: los labios pegajosos se sueltan del todo con la boca abierta del todo.

Con la ventana de despegue centrada en k·despegar (``rig_maya.ventana_despegue``), con «despegar» por encima de 2/3
la del centro acababa más allá de la mandíbula abierta del todo (translateY = -1, el tope del control): con «despegar»
a 1, abierta del todo, la franja del centro seguía a 1 y «Cerrar labios» a 0,5, y el labio de arriba bajaba en V hasta
media boca (en v3, que acababa en despegar, abierta del todo siempre estaba suelta). Ahora la ventana acaba como muy
tarde en ``rig_maya.DESPEGUE_FIN``; con «despegar» por defecto (0,5) no cambia nada.

La red se comprueba sin Maya, con el ``GrafoFalso`` de ``test_labios_r4``."""

import unittest
from unittest import mock

from facerig import controles, formas, rig_maya
from test_labios_r4 import PASOS, GrafoFalso

DESPEGAR_MIN, DESPEGAR_MAX = controles.PEGAJOSOS[1][1], controles.PEGAJOSOS[1][2]
ABIERTA = 1.0  # la mandíbula abierta del todo (translateY = -1, el tope del control)


def _red(suelta):
    g = GrafoFalso()
    for atributo, valor in (("C_mandibula_CTRL.translateY", 0.0), ("C_boca_CTRL.pegajosos", 1.0),
                            ("C_boca_CTRL.despegar", 0.5), ("C_boca_CTRL.cerrar_labios", 1.0)):
        g.valores[atributo] = valor
    with mock.patch.object(rig_maya, "cmds", g), mock.patch.object(rig_maya, "_tipos", {}):
        rig_maya._conectar_forma("bs", "cerrar_labios", [("C_boca_CTRL", "cerrar_labios", 1.0)], suelta)
        rig_maya._conectar_pegajosos("bs")
    return g


def _pesos(g, despegar, apertura):
    """Los pesos de las franjas (1 el centro) y de «Cerrar labios» con los labios pegajosos a 1."""
    g.valores["C_boca_CTRL.despegar"] = despegar
    g.valores["C_mandibula_CTRL.translateY"] = -apertura
    franjas = [g.valor("bs." + formas.nombre_pegar(b)) for b in range(1, formas.N_PEGAR + 1)]
    return franjas, g.valor("bs.cerrar_labios")


class SueltosAbiertaDelTodo(unittest.TestCase):

    def test_la_ventana_acaba_abierta_del_todo(self):
        for b in range(1, formas.N_PEGAR + 1):
            k = rig_maya.franja_despegue(b)
            for n in range(10):
                despegar = DESPEGAR_MIN + (DESPEGAR_MAX - DESPEGAR_MIN) * n / 9.0
                for minimo in (rig_maya.DESPEGUE_MINIMO, rig_maya.DESPEGUE_CERRAR_MINIMO):
                    desde, hasta = rig_maya.ventana_despegue(k, despegar, minimo)
                    self.assertLessEqual(hasta, ABIERTA)
                    self.assertGreaterEqual(hasta - desde, minimo - 1e-12)  # y nunca más estrecha que el mínimo

    def test_por_defecto_como_antes(self):
        # con «despegar» hasta 2/3 la ventana sigue centrada en k·despegar, como la dejó el grupo
        self.assertEqual(rig_maya.ventana_despegue(1.0, 0.5), (0.25, 0.75))
        for despegar in (0.1, 0.3, 0.5, 0.65):
            for b in range(1, formas.N_PEGAR + 1):
                k = rig_maya.franja_despegue(b)
                desde, hasta = rig_maya.ventana_despegue(k, despegar)
                self.assertAlmostEqual((desde + hasta) / 2.0, k * despegar)

    def test_abierta_del_todo_todo_suelto(self):
        """Con los labios pegajosos a 1, abierta del todo ni las franjas ni «Cerrar labios» siguen puestos, sea cual
        sea «despegar» (antes, con 1, la del centro seguía a 1 y «Cerrar labios» a 0,5)."""
        for suelta in (0.165, 0.42):
            g = _red(suelta)
            for despegar in (DESPEGAR_MIN, 0.5, 0.7, 0.8, DESPEGAR_MAX):
                franjas, cerrar = _pesos(g, despegar, ABIERTA)
                for b, w in enumerate(franjas, 1):
                    self.assertAlmostEqual(w, 0.0, places=9, msg=(suelta, despegar, b))
                self.assertAlmostEqual(cerrar, 0.0, places=9, msg=(suelta, despegar))

    def test_mas_despegar_nunca_suelta_antes(self):
        """Con más «despegar» cada franja (y «Cerrar labios») sigue igual o más pegada en cada apertura."""
        g = _red(0.165)
        valores = [DESPEGAR_MIN + (DESPEGAR_MAX - DESPEGAR_MIN) * n / 12.0 for n in range(13)]
        for t in range(PASOS + 1):
            a = t / float(PASOS)
            antes = None
            for despegar in valores:
                franjas, cerrar = _pesos(g, despegar, a)
                ahora = franjas + [cerrar]
                if antes is not None:
                    for x, y in zip(antes, ahora):
                        self.assertGreaterEqual(y, x - 1e-9, (a, despegar))
                antes = ahora

    def test_con_despegar_alto_sin_golpe(self):
        """Con «despegar» alto, al acabar la ventana en la boca abierta del todo, ninguna franja pierde más de 0,6 de
        su pico en un paso de 24, y «Cerrar labios» no cae más de 0,25 en uno."""
        g = _red(0.165)
        for despegar in (0.7, 0.8, 0.9, DESPEGAR_MAX):
            filas = [_pesos(g, despegar, t / float(PASOS)) for t in range(PASOS + 1)]
            for b in range(formas.N_PEGAR):
                w = [f[0][b] for f in filas]
                caida = max(w[t] - w[t + 1] for t in range(PASOS))
                self.assertLess(caida, 0.6 * max(w), (despegar, b + 1, w))
            c = [f[1] for f in filas]
            self.assertLess(max(c[t] - c[t + 1] for t in range(PASOS)), 0.25, (despegar, c))


if __name__ == "__main__":
    unittest.main()
