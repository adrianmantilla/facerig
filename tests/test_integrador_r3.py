"""Lo que junta la tercera ronda (sin Maya: lo de Maya hecho a mano).

Construir deja antes cada pieza como la única malla de su nodo («piezas_boca_abierta» lo hace al reconocer y al
asignar; una escena guardada antes, con las dos arcadas como dos formas del mismo nodo, llegaba a construir así y el
skin fallaba: ahora, con lo de «flujos», el rig no se queda a medias, pero tampoco se hacía).

entrecerrar y ojo_apretar no meten en el globo la piel de junto al ojo («ojos_cejas») y tampoco la despegan de él (la
medida nueva, de «medida», cuenta el párpado despegado): lo que la acercaría al centro desliza por su esfera.
"""

import math
import shutil
import tempfile
import unittest
from unittest import mock

from facerig import api, formas, pesos
from facerig.ajustes import Ajustes
from facerig.errores import ErrorFaceRig
from test_ojos_r3 import _cara, _generar, _hacia_el_ojo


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
        # construir con el rig hecho no cambia las piezas: falla antes de tocar nada (error_ya_construido)
        with self.assertRaises(ErrorFaceRig) as error:
            self._construir({"cabeza": "|cab", "dientes_sup": "|D", "dientes_inf": "|D"},
                            {"|D": ["|D|supShape", "|D|infShape"]}, construido=True)
        self.assertEqual(error.exception.clave, "error_ya_construido")


def _sin_globo(nombre, m, pos, med, mapa):
    original = formas._apartar_del_ojo
    formas._apartar_del_ojo = lambda *a, **k: None
    try:
        return _generar(nombre, m, pos, med, mapa)
    finally:
        formas._apartar_del_ojo = original


class GloboSinDespegar(unittest.TestCase):
    """``formas._apartar_del_ojo``: el vértice que una forma del globo acercaría al centro del ojo acaba a la misma
    distancia que en reposo (ni dentro ni despegado), hacia donde iba."""

    POS = {"L_ojo": (0.0, 0.0, 0.0), "L_parpado_sup": (0.0, 1.0, 0.0), "L_parpado_inf": (0.0, -1.0, 0.0)}  # r = 1

    def _apartar(self, p, d):
        salida = {0: list(d)}
        formas._apartar_del_ojo(salida, [p], self.POS, "L")
        return salida[0]

    def test_desliza_por_su_esfera(self):
        a = math.radians(40.0)
        p = (0.0, -0.9 * math.sin(a), 0.9 * math.cos(a))  # borde del párpado de abajo, a 0,9 r
        d = (0.0, 0.2, -0.02)  # sube y entra
        fin = [p[k] + x for k, x in enumerate(self._apartar(p, d))]
        self.assertAlmostEqual(math.dist(fin, (0.0, 0.0, 0.0)), 0.9, places=12)  # ni dentro ni despegado
        bruto = [p[k] + d[k] for k in range(3)]  # hacia donde iba
        coseno = sum(f * b for f, b in zip(fin, bruto)) / (math.dist(fin, (0, 0, 0)) * math.dist(bruto, (0, 0, 0)))
        self.assertAlmostEqual(coseno, 1.0, places=12)
        # quitando solo lo que iba hacia el centro (lo de antes) se despegaba
        v = [x / 0.9 for x in p]
        hacia = sum(d[k] * v[k] for k in range(3))
        tangente = [p[k] + d[k] - hacia * v[k] for k in range(3)]
        self.assertGreater(math.dist(tangente, (0.0, 0.0, 0.0)), 0.9 + 0.01)

    def test_lo_que_se_aleja_no_cambia(self):
        p = (0.0, -0.5, 0.7)
        for d in ((0.0, -0.05, 0.05), (0.1, 0.0, 0.0)):  # hacia fuera; de lado (se aleja de segundo orden)
            self.assertEqual(self._apartar(p, d), list(d))

    def test_entre_las_dos_distancias_a_medias(self):
        p = (0.0, 0.0, 1.1)  # entre GLOBO[0] y GLOBO[1] veces r
        d = (0.0, 0.2, -0.1)
        fin = math.dist([p[k] + x for k, x in enumerate(self._apartar(p, d))], (0.0, 0.0, 0.0))
        bruto = math.dist([p[k] + d[k] for k in range(3)], (0.0, 0.0, 0.0))
        self.assertLess(bruto + 1e-6, fin)
        self.assertLess(fin, 1.1 - 1e-6)

    def test_en_la_cara(self):
        m, pos, med, mapa = _cara(0.5)
        c, r = pos["L_ojo"], pesos.radio_parpado(pos, "L")
        junto = [i for i, p in enumerate(m.puntos) if math.dist(p, c) < formas.GLOBO[0] * r]
        cuantos = 0
        for nombre in ("entrecerrar_L", "ojo_apretar_L"):
            sin = _hacia_el_ojo(m, pos, _sin_globo(nombre, m, pos, med, mapa))
            con = _hacia_el_ojo(m, pos, _generar(nombre, m, pos, med, mapa))
            for i in junto:
                if sin.get(i, 0.0) > 1e-6:  # sin el globo se acercaba: ahora, a la misma distancia
                    cuantos += 1
                    self.assertAlmostEqual(con[i], 0.0, places=9, msg=(nombre, i))
        self.assertGreater(cuantos, 0)


if __name__ == "__main__":
    unittest.main()
