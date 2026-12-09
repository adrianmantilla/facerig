"""Revisión de los accesorios (ronda 4): rehacer las formas de los accesorios (``rig_maya.formas_accesorios``) es un
solo paso de deshacer, también si algo falla a medias, y una barba gruesa sin nombre no es rígida
(``accesorios.cruza_la_boca``). Sin Maya: lo de Maya hecho a mano."""

import unittest
from unittest import mock

from facerig import rig_maya


class _Cmds(object):
    """Lo de Maya que usa ``formas_accesorios`` (lo demás va con mock), apuntando cada orden."""

    def __init__(self):
        self.ordenes = []

    def objExists(self, nodo):
        return True

    def undoInfo(self, **opciones):
        self.ordenes.append(("undoInfo", opciones))

    def delete(self, nodo):
        self.ordenes.append(("delete", nodo))

    def connectAttr(self, fuente, destino, force=False):
        self.ordenes.append(("connectAttr", fuente, destino))


class FormasDeUnaVez(unittest.TestCase):
    # el pelo: 0 y 1 pegados a la ceja (que sube con «ceja_subir_L»), 2 lejos
    FORMAS = {"ceja_subir_L": ([0, 1], [(0.0, 1.0, 0.0), (0.0, 1.0, 0.0)])}
    CERCANOS = [((0, 1, 1), (0.5, 0.5, 0.0)), ((0, 1, 1), (0.5, 0.5, 0.0)), ((0, 1, 1), (0.5, 0.5, 0.0))]

    def _formas(self, crear_en):
        cmds = _Cmds()
        cabeza = [(0.0, 0.0, 0.0), (0.0, 30.0, 0.0)]
        pelo = [(0.0, 20.0, 1.0), (0.1, 20.0, 1.0), (0.0, 29.0, 9.0)]
        with mock.patch.object(rig_maya, "cmds", cmds), \
                mock.patch.object(rig_maya.malla_maya, "es_malla", lambda n: True), \
                mock.patch.object(rig_maya.malla_maya, "puntos_base",
                                  lambda n, espacio=None: cabeza if n == "cab" else pelo), \
                mock.patch.object(rig_maya.formas_maya, "leer_todas", lambda bs=None: dict(self.FORMAS)), \
                mock.patch.object(rig_maya.formas_maya, "crear_en", crear_en), \
                mock.patch.object(rig_maya, "_escala_mundo", lambda n: 1.0), \
                mock.patch.object(rig_maya, "_formas_propias", lambda t: ["frn_pelo_formas"]), \
                mock.patch.object(rig_maya, "_medir",
                                  lambda t, cab, puntos, medidos=None: (self.CERCANOS, [0.0, 0.0, 9.0])), \
                mock.patch.object(rig_maya, "_caras", lambda t: [[0, 1, 2]]), \
                mock.patch.object(rig_maya, "_rigido", lambda *a, **k: False), \
                mock.patch.object(rig_maya, "_matriz_formas", lambda cab, t: None):
            try:
                return rig_maya.formas_accesorios("cab", ["|pelo"]), cmds.ordenes
            except RuntimeError:
                return None, cmds.ordenes

    def test_un_solo_paso_de_deshacer(self):
        hechos, ordenes = self._formas(lambda t, nombre, salen: nombre)
        self.assertEqual(hechos, ["|pelo"])
        self.assertEqual(ordenes[0], ("undoInfo", {"openChunk": True, "chunkName": "facerig_formas_accesorios"}))
        self.assertEqual(ordenes[-1], ("undoInfo", {"closeChunk": True}))
        # entre medias, borrar el blendShape de antes y conectar el nuevo a las formas de la cabeza
        self.assertIn(("delete", "frn_pelo_formas"), ordenes)
        self.assertIn(("connectAttr", "facerig_formas.ceja_subir_L", "frn_pelo_formas.ceja_subir_L"), ordenes)
        self.assertEqual(sum(1 for o in ordenes if o[0] == "undoInfo"), 2)

    def test_si_falla_a_medias_se_cierra_igual(self):
        def falla(t, nombre, salen):
            raise RuntimeError("no se puede")

        hechos, ordenes = self._formas(falla)
        self.assertIsNone(hechos)
        self.assertEqual(ordenes[0][1].get("openChunk"), True)
        self.assertEqual(ordenes[-1], ("undoInfo", {"closeChunk": True}))

    def test_sin_accesorios_no_abre_nada(self):
        cmds = _Cmds()
        with mock.patch.object(rig_maya, "cmds", cmds), \
                mock.patch.object(rig_maya.malla_maya, "es_malla", lambda n: True):
            self.assertEqual(rig_maya.formas_accesorios("cab", []), [])
        self.assertEqual(cmds.ordenes, [])


class BarbaGruesa(unittest.TestCase):
    """Una barba gruesa sin nombre (un casquete pegado a la piel por su borde: en N2, el 23 % de sus vértices a menos
    de 0,03 del alto) no es rígida: con un solo peso, el de la cabeza, el mentón se le salía al abrir la boca (10,7 %
    del alto), y en v3 la seguía (0,9 %)."""
    ALTO = 30.0
    Y_BOCA = 10.0

    def _barba(self):
        # el borde, pegado a la piel: 4 en las mejillas (por encima de la boca) y 5 en el mentón (por debajo); el
        # resto, abombado lejos de ella (9 de 40 cerca: menos de accesorios.PEGADO_BLANDO)
        alturas = [10.0 + 0.1 * self.ALTO] * 4 + [10.0 - 0.2 * self.ALTO] * 5 + [10.0 - 0.1 * self.ALTO] * 31
        distancias = [0.0] * 9 + [0.09 * self.ALTO] * 31
        return alturas, distancias

    def test_cruza_la_boca(self):
        from facerig import accesorios
        alturas, distancias = self._barba()
        self.assertTrue(accesorios.cruza_la_boca(alturas, distancias, self.ALTO, self.Y_BOCA))
        # sin la línea de la boca, nada que decir
        self.assertFalse(accesorios.cruza_la_boca(alturas, distancias, self.ALTO, None))
        # un cigarro: toca los dos labios, junto a la línea (a 0,02 del alto)
        labios = [10.0 + 0.02 * self.ALTO, 10.0 - 0.02 * self.ALTO, 10.0 + 0.5 * self.ALTO]
        self.assertFalse(accesorios.cruza_la_boca(labios, [0.0, 0.0, 0.3 * self.ALTO], self.ALTO, self.Y_BOCA))
        # un sombrero, unas gafas: solo por encima
        self.assertFalse(accesorios.cruza_la_boca([10.0 + 0.3 * self.ALTO] * 5, [0.0] * 5, self.ALTO, self.Y_BOCA))
        # lo que no toca la piel no cuenta (unos pendientes)
        self.assertFalse(accesorios.cruza_la_boca(alturas, [0.05 * self.ALTO] * len(alturas), self.ALTO,
                                                  self.Y_BOCA))
        # un pelo largo que roza el cuello con un solo vértice de 40: no
        pelo = [10.0 + 0.3 * self.ALTO] * 39 + [10.0 - 0.15 * self.ALTO]
        self.assertFalse(accesorios.cruza_la_boca(pelo, [0.0] * 40, self.ALTO, self.Y_BOCA))

    def test_no_es_rigida(self):
        from facerig import accesorios
        alturas, distancias = self._barba()
        self.assertTrue(accesorios.rigido("polySurface7", distancias, self.ALTO))  # por cómo se apoya, sí
        self.assertFalse(accesorios.rigido("polySurface7", distancias, self.ALTO, cruza_boca=True))
        # el nombre, delante de un ojo o entre los dientes, mandan
        self.assertTrue(accesorios.rigido("casco", distancias, self.ALTO, cruza_boca=True))
        self.assertTrue(accesorios.rigido("polySurface7", distancias, self.ALTO, boca=True, cruza_boca=True))
        self.assertTrue(accesorios.rigido("polySurface7", distancias, self.ALTO, delante_ojo=True, cruza_boca=True))

    def test_en_el_rig(self):
        alturas, distancias = self._barba()
        puntos = [(0.0, y, 0.0) for y in alturas]
        caras = [[i, i + 1, i + 2] for i in range(len(puntos) - 2)]  # un solo trozo
        with mock.patch.object(rig_maya, "_ojos_reposo", lambda medidos=None: []), \
                mock.patch.object(rig_maya, "_en_la_boca", lambda t, puntos, medidos=None: None):
            with mock.patch.object(rig_maya, "_y_boca", lambda medidos=None: self.Y_BOCA):
                self.assertFalse(rig_maya._rigido("|polySurface7", puntos, distancias, self.ALTO, caras, {}))
            with mock.patch.object(rig_maya, "_y_boca", lambda medidos=None: None):  # sin guías, como antes
                self.assertTrue(rig_maya._rigido("|polySurface7", puntos, distancias, self.ALTO, caras, {}))


if __name__ == "__main__":
    unittest.main()
