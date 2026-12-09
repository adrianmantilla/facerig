"""Revisión de la ronda 4 de los flujos: lo que la revisión encontró y arregló.

* Espejo de pesos: los vértices sin pareja exacta toman los pesos del punto más cercano en la malla en reposo
  también con la cara en otra pose (antes se buscaba en la cara posada y el espejo cambiaba con la pose).

Sin Maya: lo de Maya hecho a mano.
"""

import contextlib
import os
import shutil
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from facerig import api  # noqa: E402

from test_flujos_r4 import _controlador  # noqa: E402


# --- espejo: el más cercano, con la cara en reposo --------------------------------------------------------------


class EspejoEnReposo(unittest.TestCase):
    def setUp(self):
        self.c, carpeta = _controlador()
        self.addCleanup(shutil.rmtree, carpeta, True)

    def _cercanos(self, falla=None):
        orden = []
        envolvente = {"v": 1.0}

        @contextlib.contextmanager
        def en_reposo():
            orden.append("reposo")
            try:
                yield
            finally:
                orden.append("pose")

        def copiar(**kwargs):
            orden.append(("copySkinWeights", envolvente["v"]))
            if falla:
                raise falla

        def poner(plug, valor):
            envolvente["v"] = valor
            orden.append(("envolvente", valor))

        with mock.patch.object(api.cmds, "objExists", lambda n: True, create=True), \
                mock.patch.object(api.cmds, "getAttr", lambda plug: envolvente["v"], create=True), \
                mock.patch.object(api.cmds, "setAttr", poner, create=True), \
                mock.patch.object(api.cmds, "copySkinWeights", copiar, create=True), \
                mock.patch.object(api.rig_maya, "_cara_en_reposo", en_reposo), \
                mock.patch.object(api.rig_maya, "leer_pesos", lambda skin, malla: {"C_cabeza_jnt": [1.0]}):
            try:
                r = self.c._pesos_mas_cercanos("cab", "L")
            except RuntimeError as error:
                r = error
        return r, orden, envolvente["v"]

    def test_copia_con_la_cara_en_reposo_y_las_formas_apagadas(self):
        r, orden, envolvente = self._cercanos()
        self.assertEqual(r, {"C_cabeza_jnt": [1.0]})
        self.assertEqual(orden, ["reposo", ("envolvente", 0.0), ("copySkinWeights", 0.0), ("envolvente", 1.0),
                                 "pose"])
        self.assertEqual(envolvente, 1.0)

    def test_si_falla_vuelven_la_pose_y_las_formas(self):
        r, orden, envolvente = self._cercanos(falla=RuntimeError("no"))
        self.assertIsInstance(r, RuntimeError)
        self.assertEqual(orden[0], "reposo")
        self.assertEqual(orden[-2:], [("envolvente", 1.0), "pose"])
        self.assertEqual(envolvente, 1.0)


if __name__ == "__main__":
    unittest.main()
