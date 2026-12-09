"""Revisión de los accesorios (ronda 4): rehacer las formas de los accesorios (``rig_maya.formas_accesorios``) es un
solo paso de deshacer, también si algo falla a medias. Sin Maya: lo de Maya hecho a mano."""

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


if __name__ == "__main__":
    unittest.main()
