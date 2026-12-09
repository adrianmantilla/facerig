"""Ronda 4, integración: lo que juntan dos grupos en la misma función.

* ``Controlador.revisar``: la auditoría con los ojos sin reconocer (grupo escena) y, con el rig hecho, la cabeza medida
  como se modeló y sin arreglos que cambien la malla (grupo flujos).
* ``Controlador.arreglar_todo``: una revisión al empezar y otra después de cada arreglo (flujos) y, con un error que
  impide seguir, nada más que volver a reconocer las piezas (escena).
* El correctivo de la sonrisa con la boca abierta (sonrisa_lengua) con los labios pegajosos (labios): solo hace lo que
  deja suelto el centro de los labios.

Sin Maya: lo de Maya hecho a mano (la red de nodos, con el ``GrafoFalso`` de ``test_labios_r4``).
"""

import contextlib
import shutil
import tempfile
import unittest
from unittest import mock

from facerig import api, comprobaciones, formas, rig_maya
from facerig.ajustes import Ajustes
from test_labios_r4 import PASOS, GrafoFalso, suave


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


class SonrisaConLabiosPegajosos(unittest.TestCase):
    """El correctivo de la sonrisa con la boca abierta (``sonrisa_abierta_corr``, de 0 cerrada a 1 abierta del todo)
    baja el centro del labio de abajo, y las franjas de los labios pegajosos solo cierran lo que abre la mandíbula: con
    las dos sonrisas, los pegajosos y la mandíbula a -0,2, el centro de CHICO_REALISTA se abría 0,011 D (en v3,
    cerrado). Ahora el correctivo solo hace lo que deja suelto el centro: peso · (1 - pegajosos · lo que sigue pegada
    la franja del centro)."""

    FORMAS = ("sonrisa_abierta_corr_L", "sonrisa_abierta_corr_R")

    def _red(self, con_correctivo=True):
        g = GrafoFalso()
        for atributo, valor in (("C_mandibula_CTRL", None), ("C_mandibula_CTRL.translateY", 0.0),
                                ("C_boca_CTRL.pegajosos", 0.0), ("C_boca_CTRL.despegar", 0.5),
                                ("L_comisura_CTRL.translateY", 1.0), ("R_comisura_CTRL.translateY", 1.0)):
            g.valores[atributo] = valor
        with mock.patch.object(rig_maya, "cmds", g), mock.patch.object(rig_maya, "_tipos", {}):
            if con_correctivo:
                for forma in self.FORMAS:
                    rig_maya._conectar_forma("bs", forma, [(forma[-1] + "_comisura_CTRL", "translateY", 1.0)])
            rig_maya._conectar_pegajosos("bs")
        return g

    @staticmethod
    def _peso(g, forma, apertura, pegajosos=1.0, despegar=0.5, sonrisa=1.0):
        g.valores.update({"C_mandibula_CTRL.translateY": -apertura, "C_boca_CTRL.pegajosos": pegajosos,
                          "C_boca_CTRL.despegar": despegar, forma[-1] + "_comisura_CTRL.translateY": sonrisa})
        return g.valor("bs." + forma)

    def test_sin_pegajosos_como_antes(self):
        g = self._red()
        for forma in self.FORMAS:
            for t in range(PASOS + 1):
                a = t / float(PASOS)
                for sonrisa in (0.5, 1.0):
                    self.assertAlmostEqual(self._peso(g, forma, a, 0.0, sonrisa=sonrisa), sonrisa * a, places=12)

    def test_con_pegajosos_solo_lo_que_deja_suelto_el_centro(self):
        g = self._red()
        for despegar in (0.1, 0.3, 0.5, 1.0):
            desde, hasta = rig_maya.ventana_despegue(1.0, despegar)
            for pegajosos in (0.5, 1.0):
                for t in range(PASOS + 1):
                    a = t / float(PASOS)
                    pegado = 1.0 - suave((a - desde) / (hasta - desde))
                    esperado = a * (1.0 - pegajosos * pegado)
                    for forma in self.FORMAS:
                        self.assertAlmostEqual(self._peso(g, forma, a, pegajosos, despegar), esperado, places=9)

    def test_pegado_el_centro_nada_y_suelto_entero(self):
        # con «despegar» por defecto (0,5) el centro sigue pegado hasta 0,25 de apertura y suelto desde 0,75
        g = self._red()
        for a in (0.05, 0.1, 0.2, 0.25):
            self.assertAlmostEqual(self._peso(g, self.FORMAS[0], a), 0.0, places=12)
        for a in (0.75, 0.9, 1.0):
            self.assertAlmostEqual(self._peso(g, self.FORMAS[0], a), a, places=12)
        # y vuelve sin golpe: siempre a más y, en un paso de 24, a lo sumo 2,5 veces lo que sube sin labios pegajosos
        w = [self._peso(g, self.FORMAS[0], t / float(PASOS)) for t in range(PASOS + 1)]
        self.assertTrue(all(b >= a - 1e-12 for a, b in zip(w, w[1:])), w)
        self.assertLess(max(b - a for a, b in zip(w, w[1:])), 2.5 / PASOS)

    def test_sin_el_correctivo_nada(self):
        # rigs sin mandíbula o hechos antes del correctivo: las franjas, como siempre, y ningún nodo de más
        g = self._red(con_correctivo=False)
        self.assertFalse([n for n in g.tipos if "sonrisa" in n])
        for banda in range(1, formas.N_PEGAR + 1):
            self.assertIn("bs." + formas.nombre_pegar(banda), g.entradas)


if __name__ == "__main__":
    unittest.main()
