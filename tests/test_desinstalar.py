"""El desinstalador (``desinstalar.py``): quitar FaceRig de las preferencias de Maya sin tocar lo demás."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import desinstalar  # noqa: E402

PLUGIN_PREFS = ('evalDeferred("autoLoadPlugin(\\"\\", \\"fbxmaya\\", \\"fbxmaya\\")");\n'
                'evalDeferred("autoLoadPlugin(\\"\\", \\"facerig_plugin.py\\", \\"facerig_plugin\\")");\n')
ORDENES = """//Maya Preference 2025

runTimeCommand
\t-annotation "Otra cosa"
\t-command ("print(1)")
\tOtraOrden;

runTimeCommand
\t-annotation "Abre o cierra el panel de FaceRig"
\t-category "Custom Scripts.FaceRig"
\t-command ("import facerig.interfaz_maya as m\\nm.alternar()")
\tFaceRigPanel;
"""
OPCIONES = """optionVar -version 3;
optionVar -cat "Workspaces"
 -sv "workspaceLayoutToLoadOnStartup" "FaceRig Avanzado"
 -iv "otraOpcion" 1
 ;
optionVar
 -iv "FaceRigCargadoUnaVez" 1
 -sv "facerig_espacio_guardado" "{}"
 -iv "BT_SetObjSpc" 1
 ;
"""
ESTANTERIA = """global proc shelf_Prueba () {
    global string $gBuffStr;
    shelfButton
        -label "Otro"
        -command "print 1"
    ;
    shelfButton
        -label "FaceRig"
        -command "import facerig.interfaz_maya as m"
    ;

}
"""


class Preferencias(unittest.TestCase):

    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.version = os.path.join(self.base, "2025")
        prefs = os.path.join(self.version, "prefs")
        for sub in ("workspaces", "shelves"):
            os.makedirs(os.path.join(prefs, sub))
        for nombre, texto in (("pluginPrefs.mel", PLUGIN_PREFS), ("userRunTimeCommands.mel", ORDENES),
                              ("userPrefs.mel", OPCIONES), (os.path.join("shelves", "shelf_Prueba.mel"), ESTANTERIA),
                              (os.path.join("workspaces", "FaceRig.json"), "{}"),
                              (os.path.join("workspaces", "General.json"), "{}")):
            with open(os.path.join(prefs, nombre), "w", encoding="utf-8") as f:
                f.write(texto)
        os.makedirs(os.path.join(self.base, "modules"))
        with open(os.path.join(self.base, "modules", "facerig.mod"), "w") as f:
            f.write("+ FaceRig 0.2.2 /ruta/con espacios/facerig-0.2.2\nscripts: scripts\n")
        with open(os.path.join(self.base, "modules", "otro.mod"), "w") as f:
            f.write("+ Otro 1.0 /otro\n")

    def _leer(self, nombre):
        with open(os.path.join(self.version, "prefs", nombre), encoding="utf-8") as f:
            return f.read()

    def test_quita_solo_lo_de_facerig(self):
        hecho = desinstalar.limpiar_version(self.version)
        self.assertTrue(hecho)
        self.assertNotIn("facerig", self._leer("pluginPrefs.mel"))
        self.assertIn("fbxmaya", self._leer("pluginPrefs.mel"))
        ordenes = self._leer("userRunTimeCommands.mel")
        self.assertNotIn("FaceRig", ordenes)
        self.assertIn("OtraOrden;", ordenes)
        opciones = self._leer("userPrefs.mel")
        self.assertNotIn("FaceRigCargadoUnaVez", opciones)
        self.assertNotIn("facerig_espacio", opciones)
        self.assertIn('"workspaceLayoutToLoadOnStartup" "Maya Classic"', opciones)
        self.assertIn("BT_SetObjSpc", opciones)
        estanteria = self._leer(os.path.join("shelves", "shelf_Prueba.mel"))
        self.assertNotIn("facerig", estanteria)
        self.assertIn('-label "Otro"', estanteria)
        self.assertEqual(estanteria.count("{"), estanteria.count("}"))
        self.assertFalse(os.path.exists(os.path.join(self.version, "prefs", "workspaces", "FaceRig.json")))
        self.assertTrue(os.path.exists(os.path.join(self.version, "prefs", "workspaces", "General.json")))
        self.assertEqual(desinstalar.limpiar_version(self.version), [])

    def test_modulos_y_versiones(self):
        mods = desinstalar.mods_de_facerig([self.base])
        self.assertEqual([(os.path.basename(r), c) for r, c in mods], [("facerig.mod", "/ruta/con espacios/facerig-0.2.2")])
        self.assertEqual(desinstalar.versiones([self.base]), [self.version])


if __name__ == "__main__":
    unittest.main()
