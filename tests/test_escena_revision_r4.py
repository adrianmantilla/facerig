"""Revisión del grupo «escena» (ronda 4): lo que se ha arreglado tras revisar la rama.

    cd tests && PYTHONPATH=../scripts:.:../herramientas QT_QPA_PLATFORM=offscreen $MAYAPY -m unittest test_escena_revision_r4
"""

import math
import unittest

from facerig import comprobaciones


def _resultado(clave, estado, arreglo=None, **valores):
    return comprobaciones.Resultado(clave, estado, valores, arreglo)


def _datos_movida(x=0.0, giro=0.0, simetria=0.007, **cambios):
    """La cabeza de ``test_escena_r4`` movida ``x`` cm y girada ``giro``° (en Y), con su plano de simetría."""
    caja = ((-8.5 + x, 0.0, -9.0), (8.5 + x, 22.0, 11.5))
    n = (math.cos(math.radians(giro)), 0.0, -math.sin(math.radians(giro)))
    plano = {"normal": n, "d": x * n[0], "simetria": 1.0, "asimetria": 0.001, "fiable": True, "giro": giro, "x": x,
             "centro": (0.0, 11.0, 1.25), "ancho": 17.0}
    datos = {"es_malla": True, "caras": 8000, "ngons": 0, "historial": False, "congelada": True, "pivote_origen": True,
             "caja": caja, "simetria": simetria, "plano": plano, "bordes": {"boca": {"hueco": 0.3}},
             "boca_interior": True, "ojos": {"L": ((2.6 + x, 13.5, 6.5), 1.0), "R": ((-2.6 + x, 13.5, 6.5), 1.0)}}
    datos.update(cambios)
    return datos


class OtraCabeza(unittest.TestCase):
    """Con otra cabeza completa en la escena, la que se usa solo «no está en el centro» si de verdad no lo está."""

    def _revisar(self, **cambios):
        datos = _datos_movida(otras_cabezas=["copia"], nombre_cabeza="cabeza", **cambios)
        return {r.clave: r for r in comprobaciones.revisar(datos)}

    def test_movida_tan_poco_que_no_se_nota_se_centra(self):
        # 0,05 cm (0,003 anchos, como A16) o 0,5°: se propone «centrar» por las parejas de su plano, pero está en el
        # centro. Antes era un error («no está en el centro: puede que no sea la buena») y «Preparar» paraba
        for cambios in ({"x": 0.05}, {"giro": 0.5}):
            res = self._revisar(**cambios)
            self.assertEqual((res["chk_centrada"].estado, res["chk_centrada"].arreglo), ("aviso", "centrar"))
            self.assertEqual(res["chk_otra_cabeza"].estado, "aviso")
            self.assertFalse(comprobaciones.bloquea(list(res.values())))
            self.assertIn("centrar", comprobaciones.pendientes(list(res.values())))

    def test_movida_o_girada_de_verdad_para(self):
        for cambios in ({"x": 0.34}, {"x": 6.0}, {"giro": 2.0}, {"giro": 5.0}, {"giro": 20.0}):
            res = self._revisar(**cambios)
            self.assertEqual(res["chk_otra_cabeza"].estado, "error", cambios)
            self.assertTrue(comprobaciones.bloquea(list(res.values())))

    def test_centrada_avisa(self):
        res = self._revisar(simetria=1.0, plano=None)
        self.assertEqual(res["chk_otra_cabeza"].estado, "aviso")


if __name__ == "__main__":
    unittest.main()
