"""Lo que junta la tercera ronda (sin Maya: lo de Maya hecho a mano).

Construir deja antes cada pieza como la única malla de su nodo («piezas_boca_abierta» lo hace al reconocer y al
asignar; una escena guardada antes, con las dos arcadas como dos formas del mismo nodo, llegaba a construir así y el
skin fallaba: ahora, con lo de «flujos», el rig no se queda a medias, pero tampoco se hacía).
"""

import shutil
import tempfile
import unittest
from unittest import mock

from facerig import api
from facerig.ajustes import Ajustes


class UnaMallaPorPieza(unittest.TestCase):
    """Construir arregla antes, como «Arreglar» las formas de más, el nodo de una pieza que lleva otra malla."""

    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        self.c = api.Controlador(Ajustes(carpeta))

    def _construir(self, mallas, formas, construido=False):
        """``mallas``: las piezas de los datos; ``formas``: ``{nodo: [formas de malla no intermedias]}``. Devuelve las
        llamadas en orden y los nodos que se han arreglado."""
        llamadas, arreglados = [], []

        def lista(nombre):
            def f(*args, **kwargs):
                llamadas.append(nombre)
            return f

        def list_relatives(nodo, **kwargs):
            self.assertEqual((kwargs.get("type"), kwargs.get("noIntermediate")), ("mesh", True))
            return list(formas.get(nodo, []))

        def arreglar(c, nodos):
            llamadas.append("arreglar_formas")
            arreglados.extend(nodos)

        datos = {"mallas": dict(mallas), "modulos": ["mandibula"]}
        with mock.patch.object(api.Controlador, "construido", lambda c: construido), \
                mock.patch.object(api.Controlador, "datos", lambda c: datos), \
                mock.patch.object(api.Controlador, "_nombres_al_dia", lambda c: None), \
                mock.patch.object(api.Controlador, "_arreglar_formas", arreglar), \
                mock.patch.object(api.Controlador, "guardar_guias_en_escena", lista("guardar_guias")), \
                mock.patch.object(api.Controlador, "_comprobar_al_construir", lista("comprobar")), \
                mock.patch.object(api.guias_maya, "existen", lambda: True), \
                mock.patch.object(api.malla_maya, "es_malla", lambda n: bool(n)), \
                mock.patch.object(api.malla_maya, "transform_de", lambda n: n), \
                mock.patch.object(api.cmds, "ls", lambda n, long=False: [n], create=True), \
                mock.patch.object(api.cmds, "listRelatives", list_relatives, create=True), \
                mock.patch.object(api.rig_maya, "restos", lambda: []), \
                mock.patch.object(api.rig_maya, "leer_respaldo", lambda: None), \
                mock.patch.object(api.rig_maya, "construir", lista("construir")):
            self.c.construir()
        return llamadas, arreglados

    def test_dos_piezas_en_un_nodo(self):
        # una escena de antes: las dos arcadas, dos formas del mismo nodo, y las dos piezas, ese nodo
        llamadas, arreglados = self._construir(
            {"cabeza": "|cab", "dientes_sup": "|D", "dientes_inf": "|D", "union": "|cuello"},
            {"|cab": ["|cab|cabShape"], "|D": ["|D|supShape", "|D|infShape"]})
        self.assertEqual(arreglados, ["|D"])  # una vez, aunque sea dos piezas
        self.assertEqual(llamadas, ["arreglar_formas", "guardar_guias", "construir", "comprobar"])

    def test_malla_de_mas_en_una_pieza(self):
        llamadas, arreglados = self._construir({"cabeza": "|cab", "ojo_L": "|ojo"},
                                               {"|cab": ["|cab|cabShape"], "|ojo": ["|ojo|ojoShape", "|ojo|copia"]})
        self.assertEqual(arreglados, ["|ojo"])
        self.assertEqual(llamadas[0], "arreglar_formas")

    def test_cada_pieza_una_malla(self):
        llamadas, arreglados = self._construir({"cabeza": "|cab", "dientes_sup": "|D", "lengua": ""},
                                               {"|cab": ["|cab|cabShape"], "|D": ["|D|DShape"]})
        self.assertEqual(arreglados, [])
        self.assertEqual(llamadas, ["guardar_guias", "construir", "comprobar"])

    def test_con_el_rig_hecho_no_se_toca(self):
        # construir con el rig hecho no cambia las piezas (falla en rig_maya.construir, como siempre)
        llamadas, arreglados = self._construir({"cabeza": "|cab", "dientes_sup": "|D", "dientes_inf": "|D"},
                                               {"|D": ["|D|supShape", "|D|infShape"]}, construido=True)
        self.assertEqual(arreglados, [])


if __name__ == "__main__":
    unittest.main()
