"""El instalador: buscar las versiones de Maya, mirar numpy e instalarlo (sin Maya ni internet)."""

import os
import stat
import sys
import tempfile
import unittest

from facerig import instalacion


def _falso_mayapy(ruta, salida="", codigo=0):
    """Un «mayapy» de mentira: un script que escribe ``salida`` y sale con ``codigo``."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w") as f:
        f.write("#!/bin/sh\nprintf '%s\\n' \"{}\"\nexit {}\n".format(salida, codigo))
    os.chmod(ruta, os.stat(ruta).st_mode | stat.S_IEXEC)
    return ruta


class Versiones(unittest.TestCase):

    def test_version_de_la_ruta(self):
        self.assertEqual(instalacion.version_de("/Applications/Autodesk/maya2026/Maya.app/Contents/bin/mayapy"), 2026)
        self.assertEqual(instalacion.version_de("C:\\Program Files\\Autodesk\\Maya2025\\bin\\mayapy.exe"), 2025)
        self.assertEqual(instalacion.version_de("/usr/autodesk/maya2027/bin/mayapy"), 2027)
        self.assertIsNone(instalacion.version_de("/usr/bin/python3"))

    def test_mayas_solo_las_que_valen_y_de_nueva_a_vieja(self):
        base = tempfile.mkdtemp()
        for v in (2024, 2025, 2026, 2027):
            carpeta = os.path.join(base, "maya{}".format(v), "bin")
            os.makedirs(carpeta)
            open(os.path.join(carpeta, "mayapy"), "w").close()
        encontradas = instalacion.mayas([os.path.join(base, "maya*", "bin", "mayapy")])
        self.assertEqual([v for v, _ in encontradas], [2027, 2026, 2025])

    def test_mayapy_de_esta(self):
        base = tempfile.mkdtemp()
        # Mac: Maya.app/Contents/MacOS/Maya y Maya.app/Contents/bin/mayapy
        os.makedirs(os.path.join(base, "MacOS"))
        mayapy = os.path.join(base, "bin", "mayapy")
        os.makedirs(os.path.dirname(mayapy))
        open(mayapy, "w").close()
        self.assertEqual(instalacion.mayapy_de_esta(os.path.join(base, "MacOS", "Maya")), mayapy)
        # Windows: bin/maya.exe y bin/mayapy.exe
        exe = os.path.join(base, "bin", "mayapy.exe")
        open(exe, "w").close()
        self.assertEqual(instalacion.mayapy_de_esta(os.path.join(base, "bin", "maya.exe")), exe)

    def test_raices_del_sistema(self):
        self.assertTrue(all("ayapy" in r for r in instalacion.raices()))


@unittest.skipIf(os.name == "nt", "los mayapy de mentira son scripts de sh")
class Numpy(unittest.TestCase):

    def test_version_numpy(self):
        base = tempfile.mkdtemp()
        self.assertEqual(instalacion.version_numpy(_falso_mayapy(os.path.join(base, "a", "mayapy"), "2.3.5")), "2.3.5")
        self.assertIsNone(instalacion.version_numpy(_falso_mayapy(os.path.join(base, "b", "mayapy"), "", 1)))
        self.assertIsNone(instalacion.version_numpy(os.path.join(base, "no_existe")))

    def test_instalar_numpy_bien_y_mal(self):
        base = tempfile.mkdtemp()
        lineas = []
        ok, motivo = instalacion.instalar_numpy(_falso_mayapy(os.path.join(base, "a", "mayapy"), "Successfully"),
                                                lambda l: lineas.append(l))
        self.assertEqual((ok, motivo), (True, ""))
        self.assertIn("Successfully", lineas)
        ok, motivo = instalacion.instalar_numpy(
            _falso_mayapy(os.path.join(base, "b", "mayapy"), "ERROR: Could not fetch URL (connection refused)", 1))
        self.assertFalse(ok)
        self.assertIn("internet", motivo)
        ok, motivo = instalacion.instalar_numpy(_falso_mayapy(os.path.join(base, "c", "mayapy"), "algo"),
                                                lambda l: False)
        self.assertEqual((ok, motivo), (False, "cancelado"))

    def test_ruta_usuario_con_un_python_de_verdad(self):
        self.assertTrue(instalacion.ruta_usuario(sys.executable))


if __name__ == "__main__":
    unittest.main()
