"""Revisión del grupo «escena» (ronda 4): lo que se ha arreglado tras revisar la rama.

    cd tests && PYTHONPATH=../scripts:.:../herramientas QT_QPA_PLATFORM=offscreen \
        $MAYAPY -m unittest test_escena_revision_r4
"""

import math
import unittest

from facerig import comprobaciones, reparar
from facerig.errores import ErrorFaceRig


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


class GrandesJuntoALaCabeza(unittest.TestCase):
    """«centrar» no mueve lo mucho más grande que la cabeza (``deteccion_maya.cerca_de`` lo deja fuera): si toca la
    cabeza (un cuerpo aparte), se quedaría atrás. Con CHICO_REALISTA movida 0,05 o 0,6 anchos y un cuerpo entero aparte
    (D08_A01, D08_A21), la cabeza quedaba a X = 0 y el cuerpo, 0,05 y 0,6 anchos a un lado."""

    CABEZA = ((-8.5, 150.0, -9.0), (8.5, 172.0, 11.5))  # 17 x 22 x 20,5

    def test_cuerpo_aparte_y_decorado(self):
        cajas = {"Body": ((-75.0, 0.0, -12.0), (75.0, 152.0, 12.0)),        # brazos en T, hasta el cuello
                 "pelo": ((-9.5, 160.0, -11.0), (9.5, 175.0, 10.0)),        # pegado, pequeño: va con la cabeza
                 "camisa": ((-30.0, 100.0, -15.0), (30.0, 152.0, 15.0)),    # 3 veces la cabeza: va con ella
                 "suelo": ((-500.0, -0.1, -500.0), (500.0, 0.0, 500.0)),    # lejos de la cabeza
                 "cupula": ((-900.0, -900.0, -900.0), (900.0, 900.0, 900.0))}  # la rodea: también se quedaría
        self.assertEqual(reparar.grandes_junto_a(self.CABEZA, cajas), ["Body", "cupula"])

    def test_sin_nada_grande(self):
        self.assertEqual(reparar.grandes_junto_a(self.CABEZA, {}), [])
        # justo en el límite de tamaño (4 veces el lado mayor de la cabeza, 22 cm) no cuenta
        self.assertEqual(reparar.grandes_junto_a(self.CABEZA, {"x": ((-44.0, 120.0, 0.0), (44.0, 160.0, 1.0))}), [])
        self.assertEqual(reparar.grandes_junto_a(self.CABEZA, {"x": ((-44.1, 120.0, 0.0), (44.1, 160.0, 1.0))}),
                         ["x"])
        # un cuerpo más abajo, sin llegar a la cabeza (ampliada 1,2 veces: hasta 147,8)
        self.assertEqual(reparar.grandes_junto_a(self.CABEZA, {"Body": ((-75.0, 0.0, -12.0), (75.0, 147.0, 12.0))}),
                         [])


class LoQueSeMueve(unittest.TestCase):
    """Con un cuerpo aparte, «centrar» solo para si la cabeza se mueve tanto que se notaría que ya no está pegada a
    él: movida 0,003 anchos (A16, 0,04 cm en CHICO_REALISTA) se centra como antes; 0,05 anchos (D08_A01), para."""

    CABEZA = GrandesJuntoALaCabeza.CABEZA  # 17 de ancho
    QUIETA = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]

    def test_quieta_y_trasladada(self):
        self.assertAlmostEqual(reparar.lo_que_se_mueve(self.CABEZA, (self.QUIETA, (0.0, 0.0, 0.0))), 0.0)
        tope = reparar.SEPARACION_MAXIMA * 17.0
        a16 = reparar.lo_que_se_mueve(self.CABEZA, (self.QUIETA, (-0.003 * 17.0, 0.0, 0.0)))
        a01 = reparar.lo_que_se_mueve(self.CABEZA, (self.QUIETA, (-0.05 * 17.0, 0.0, 0.0)))
        self.assertAlmostEqual(a01, 0.85)
        self.assertLess(a16, tope)
        self.assertGreater(a01, tope)

    def test_girada(self):
        # 5° en Y alrededor del centro de la cabeza: la esquina más lejos del eje (a 13,3 cm) se mueve 2·r·sen 2,5°
        g = math.radians(5.0)
        R = [[math.cos(g), 0.0, math.sin(g)], [0.0, 1.0, 0.0], [-math.sin(g), 0.0, math.cos(g)]]
        c = (0.0, 161.0, 1.25)
        t = [c[i] - sum(R[i][j] * c[j] for j in range(3)) for i in range(3)]
        esperado = 2.0 * math.hypot(8.5, 10.25) * math.sin(g / 2.0)
        self.assertAlmostEqual(reparar.lo_que_se_mueve(self.CABEZA, (R, t)), esperado)
        self.assertGreater(esperado, reparar.SEPARACION_MAXIMA * 17.0)


class PanelNormalSinCentrar(unittest.TestCase):
    """«Preparar cabeza» (Normal) cuando «Arreglar todo» no puede llevar la cabeza a X = 0."""

    def setUp(self):
        import os
        import shutil
        import tempfile
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        from falsos import ControladorFalso
        from facerig.ajustes import Ajustes
        from facerig.panel import PanelFaceRig
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        ajustes = Ajustes(self.carpeta)
        ajustes["modo"] = "sencillo"
        self.c = ControladorFalso(ajustes, os.path.join(self.carpeta, "poses.json"))
        self.p = PanelFaceRig(self.c)
        self.colocadas = []
        colocar = self.c.colocar_guias
        self.c.colocar_guias = lambda plantilla=None: self.colocadas.append(plantilla) or colocar(plantilla)

    def _textos(self):
        from PySide6 import QtWidgets
        return [etiqueta.text() for etiqueta in self.p.findChildren(QtWidgets.QLabel)]

    def test_pieza_conectada_para_sin_colocar_guias(self):
        # un ojo con una restricción (una mirada hecha a mano): «centrar» da error antes de mover nada. Antes se
        # seguía como si faltasen los labios: guías con la cabeza fuera de X = 0 y la fila «los labios están unidos»
        from facerig.i18n import t
        movida = [_resultado("chk_centrada", "aviso", "centrar", x=0.93, grados=0.0)]
        self.c.revisar = lambda: movida

        def falla():
            self.c._apuntar("arreglar_todo")
            raise ErrorFaceRig("error_pieza_conectada", nombre="ojo_L")
        self.c.arreglar_todo = falla
        self.p.boton_preparar.click()
        self.assertIn(("arreglar_todo",), self.c.llamadas)
        self.assertEqual(self.colocadas, [])
        self.assertFalse(self.c.hay_guias())
        textos = self._textos()
        self.assertTrue(any(t("error_pieza_conectada", nombre="ojo_L") in x for x in textos))
        self.assertTrue(any(t("chk_centrada_aviso", x=0.93, grados=0.0) in x for x in textos))
        self.assertFalse(any(t("n_labios_luego") in x for x in textos))

    def test_sin_labios_y_centrada_sigue_como_siempre(self):
        # «centrar» hecho y luego faltan los labios: se colocan las guías y se separan al construir, como siempre
        from facerig.i18n import t
        revisiones = [[_resultado("chk_centrada", "aviso", "centrar", x=0.93, grados=0.0),
                       _resultado("chk_labios", "aviso", "labios")],
                      [_resultado("chk_centrada", "bien"), _resultado("chk_labios", "aviso", "labios")]]
        self.c.revisar = lambda: revisiones.pop(0) if len(revisiones) > 1 else revisiones[0]

        def sin_labios():
            self.c._apuntar("arreglar_todo")
            raise ErrorFaceRig("error_sin_labios")
        self.c.arreglar_todo = sin_labios
        self.p.boton_preparar.click()
        self.assertEqual(len(self.colocadas), 1)
        textos = self._textos()
        self.assertTrue(any(t("n_labios_luego") in x for x in textos))
        self.assertTrue(any(t("n_aviso_centrar", x=0.93, grados=0.0) in x for x in textos))


class AvisoSimetriaTrasCentrar(unittest.TestCase):
    """Con la cabeza movida o girada no se ofrece «simetria» (cortaría por X = 0): «Arreglar todo» la hace después de
    centrar (CHICO_REALISTA asimétrica y girada 5°, ASI_A17; la cabeza Tripo movida 0,05 anchos), pero el panel no
    decía que la textura queda en espejo porque antes no estaba pendiente."""

    def setUp(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from facerig.panel import PanelFaceRig
        self.filas = PanelFaceRig._filas_avisos

    def _antes(self, simetria):
        return [_resultado("chk_centrada", "aviso", "centrar", x=0.08, grados=4.5),
                _resultado("chk_simetria", simetria, None, pct=93.0)]

    def test_centrada_y_hecha_simetrica(self):
        from facerig.i18n import t
        despues = [_resultado("chk_centrada", "bien"), _resultado("chk_simetria", "bien", pct=100.0)]
        textos = [x for _, x in self.filas(self._antes("aviso"), despues)]
        self.assertEqual(textos, [t("n_aviso_centrar", x=0.08, grados=4.5), t("n_aviso_simetria")])

    def test_centrada_sin_hacerla_simetrica(self):
        # ya era simétrica en su plano, o sigue sin serlo: no se ha reflejado nada
        from facerig.i18n import t
        for antes, despues, arreglo in (("bien", "bien", None), ("aviso", "aviso", "simetria")):
            textos = [x for _, x in self.filas(self._antes(antes), [
                _resultado("chk_centrada", "bien"), _resultado("chk_simetria", despues, arreglo, pct=95.0)])]
            self.assertIn(t("n_aviso_centrar", x=0.08, grados=4.5), textos)
            self.assertNotIn(t("n_aviso_simetria"), textos)


if __name__ == "__main__":
    unittest.main()
