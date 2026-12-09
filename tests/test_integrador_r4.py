"""Ronda 4, integración: lo que juntan dos grupos en la misma función.

* ``Controlador.revisar``: la auditoría con los ojos sin reconocer (grupo escena) y, con el rig hecho, la cabeza medida
  como se modeló y sin arreglos que cambien la malla (grupo flujos).
* ``Controlador.arreglar_todo``: una revisión al empezar y otra después de cada arreglo (flujos) y, con un error que
  impide seguir, nada más que volver a reconocer las piezas (escena).

Sin Maya: lo de Maya hecho a mano.
"""

import contextlib
import shutil
import tempfile
import unittest
from unittest import mock

from facerig import api, comprobaciones
from facerig.ajustes import Ajustes


def _resultado(clave, estado, arreglo=None, **valores):
    return comprobaciones.Resultado(clave, estado, valores, arreglo)


class _Base(object):
    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        self.c = api.Controlador(Ajustes(carpeta))


class RevisarJuntado(_Base, unittest.TestCase):
    """``revisar`` con lo de los dos grupos: la auditoría y sus ojos sueltos sin el rig; con el rig, la cara como se
    modeló, sin auditoría de las piezas y sin arreglos que cambien la malla."""

    def _revisar(self, construido, auditoria):
        llamadas = {"datos_malla": [], "auditoria": 0, "como_se_modelo": 0, "interior": 0, "info": []}

        def datos_malla(cabeza, ojos, y_dientes, ojos_sueltos=None):
            llamadas["datos_malla"].append(ojos_sueltos)
            return {"es_malla": True, "historial": True, "comisura_hundida": 0.4, "bordes": {}}

        def _auditoria(self_, mallas):
            llamadas["auditoria"] += 1
            return dict(auditoria)

        @contextlib.contextmanager
        def como_se_modelo(self_):
            llamadas["como_se_modelo"] += 1
            yield

        def interior(*args, **kwargs):
            llamadas["interior"] += 1
            return {}

        r = comprobaciones.Resultado
        res = [r("chk_historial", "aviso", {}, "historial"), r("chk_uv", "aviso", {"n": 3}, "uv")]
        with mock.patch.object(api.Controlador, "datos", lambda self_: {"mallas": {"cabeza": "cab"}}), \
                mock.patch.object(api.Controlador, "construido", lambda self_: construido), \
                mock.patch.object(api.Controlador, "_datos_viejos", lambda self_, d: {}), \
                mock.patch.object(api.Controlador, "_ojos", lambda self_, m: {}), \
                mock.patch.object(api.Controlador, "_auditoria", _auditoria), \
                mock.patch.object(api.Controlador, "_cara_como_se_modelo", como_se_modelo), \
                mock.patch.object(api.malla_maya, "es_malla", lambda m: True), \
                mock.patch.object(api.malla_maya, "y_dientes", lambda *a, **k: None), \
                mock.patch.object(api.malla_maya, "datos", datos_malla), \
                mock.patch.object(api.malla_maya, "historial_de_modelado", lambda m: []), \
                mock.patch.object(api.reparar_maya, "interior", interior), \
                mock.patch.object(api.comprobaciones, "revisar", lambda i: llamadas["info"].append(i) or res), \
                mock.patch.object(api.escena, "escribir", lambda d: None):
            salida = self.c.revisar()
        return salida, llamadas

    def test_sin_rig_audita_y_busca_el_plano_con_los_ojos_sueltos(self):
        sueltos = {"L": ((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))}
        salida, llamadas = self._revisar(False, {"ojos_sueltos": sueltos, "otras_cabezas": ["cabeza2"]})
        self.assertEqual(llamadas["auditoria"], 1)
        self.assertEqual(llamadas["datos_malla"], [sueltos])
        self.assertEqual(llamadas["interior"], 1)
        self.assertEqual(llamadas["como_se_modelo"], 0)
        self.assertEqual(llamadas["info"][0]["otras_cabezas"], ["cabeza2"])
        self.assertTrue(llamadas["info"][0]["historial"])
        self.assertEqual(comprobaciones.pendientes(salida), ["historial", "uv"])

    def test_con_rig_mide_como_se_modelo_sin_auditar_las_piezas(self):
        salida, llamadas = self._revisar(True, {"ojos_sueltos": {"L": None}})
        self.assertEqual(llamadas["auditoria"], 0)
        self.assertEqual(llamadas["datos_malla"], [None])
        self.assertEqual(llamadas["interior"], 0)
        self.assertEqual(llamadas["como_se_modelo"], 1)
        self.assertFalse(llamadas["info"][0]["historial"])  # el rig no es historial de modelado
        self.assertNotIn("comisura_hundida", llamadas["info"][0])
        self.assertEqual(comprobaciones.pendientes(salida), ["uv"])


class ArreglarTodoJuntado(_Base, unittest.TestCase):
    """``arreglar_todo`` revisa al empezar y tras cada arreglo, y para con un error que impide seguir."""

    def _arreglar_todo(self, revisiones):
        """``revisiones``: lo que da cada revisión, por orden (la última se repite). Devuelve (lo hecho, arreglos
        llamados, número de revisiones)."""
        cola = list(revisiones)
        hechos, n = [], [0]

        def revisar(self_):
            n[0] += 1
            return cola.pop(0) if len(cola) > 1 else cola[0]

        with mock.patch.object(api.Controlador, "revisar", revisar), \
                mock.patch.object(api.Controlador, "arreglar", lambda self_, que: hechos.append(que)):
            salida = self.c.arreglar_todo()
        return salida, hechos, n[0]

    def test_con_un_error_una_sola_revision_y_nada_arreglado(self):
        bloqueada = [_resultado("chk_orientacion", "error", grados=180),
                     _resultado("chk_simetria", "aviso", "simetria", pct=40.0),
                     _resultado("chk_pivote", "aviso", "pivote")]
        self.assertEqual(self._arreglar_todo([bloqueada]), ([], [], 1))

    def test_reiniciar_aunque_haya_un_error_y_despues_para(self):
        antes = [_resultado("chk_datos_viejos", "aviso", "reiniciar"), _resultado("chk_cuerpo", "error", alto=90.0),
                 _resultado("chk_pivote", "aviso", "pivote")]
        despues = [_resultado("chk_cuerpo", "error", alto=90.0), _resultado("chk_pivote", "aviso", "pivote")]
        self.assertEqual(self._arreglar_todo([antes, despues]), (["reiniciar"], ["reiniciar"], 2))

    def test_un_error_que_sale_tras_un_arreglo_para_lo_demas(self):
        # centrar la cabeza deja ver que va unida al cuerpo: no se sigue arreglando
        antes = [_resultado("chk_pivote", "aviso", "pivote"),
                 _resultado("chk_centrada", "aviso", "centrar", x=3.0, grados=5.0),
                 _resultado("chk_uv", "aviso", "uv", n=3)]
        despues = [_resultado("chk_cuerpo", "error", alto=90.0),
                   _resultado("chk_centrada", "aviso", "centrar", x=3.0, grados=5.0),
                   _resultado("chk_uv", "aviso", "uv", n=3)]
        self.assertEqual(self._arreglar_todo([antes, despues]), (["pivote"], ["pivote"], 2))

    def test_el_error_de_los_labios_no_para(self):
        # los labios juntos se separan después, con las guías: no impiden lo demás
        res = [_resultado("chk_labios", "error", "labios"), _resultado("chk_uv", "aviso", "uv", n=3)]
        salida, hechos, n = self._arreglar_todo([res, [_resultado("chk_uv", "aviso", "uv", n=3)], []])
        self.assertEqual((salida, hechos, n), (["labios", "uv"], ["labios", "uv"], 3))


if __name__ == "__main__":
    unittest.main()
