"""Pruebas del panel con Qt sin pantalla (QT_QPA_PLATFORM=offscreen) y un controlador falso."""

import ast
import os
import shutil
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from falsos import ControladorFalso  # noqa: E402
from facerig.ajustes import Ajustes  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def metodos_publicos(ruta, clase):
    with open(ruta, encoding="utf-8") as f:
        arbol = ast.parse(f.read())
    for nodo in arbol.body:
        if isinstance(nodo, ast.ClassDef) and nodo.name == clase:
            return {n.name for n in nodo.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")}
    raise AssertionError(clase)


class Base(unittest.TestCase):
    def setUp(self):
        from facerig.panel import PanelFaceRig
        self.carpeta = tempfile.mkdtemp()
        self.ajustes = Ajustes(self.carpeta)
        self.c = ControladorFalso(self.ajustes, os.path.join(self.carpeta, "poses.json"))
        self.p = PanelFaceRig(self.c)
        self.p.resize(430, 900)
        self.p.show()

    def tearDown(self):
        self.p.cerrar()
        self.p.close()
        self.p.deleteLater()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def botones(self, texto):
        from facerig.i18n import t
        return [b for b in self.p.findChildren(QtWidgets.QPushButton) if b.text() == t(texto)]

    def pulsar(self, texto, indice=0):
        visibles = [b for b in self.botones(texto) if b.isVisibleTo(self.p.paginas.currentWidget()) or True]
        visibles[indice].click()
        APP.processEvents()


class Contrato(unittest.TestCase):
    def test_falso_igual_que_el_de_maya(self):
        reales = metodos_publicos(os.path.join(RAIZ, "scripts", "facerig", "api.py"), "Controlador")
        falsos = metodos_publicos(os.path.join(RAIZ, "tests", "falsos.py"), "ControladorFalso")
        self.assertEqual(reales - falsos, set())


class Panel(Base):
    def test_pasos_y_modo(self):
        for i in range(6):
            self.p.ir_a(i)
            self.assertEqual(self.p.paginas.currentIndex(), i)
            self.assertEqual(self.c.paso(), i)
        self.p.poner_modo("avanzado")
        self.assertTrue(self.p.boton_visores.isVisibleTo(self.p))
        self.assertFalse(self.ajustes["espacio_auto"])
        self.p.poner_modo("sencillo")
        self.assertFalse(self.p.boton_visores.isVisibleTo(self.p))
        self.p.boton_modo.setChecked(True)
        self.assertTrue(self.c.modo_activo())
        self.p.boton_modo.setChecked(False)
        self.assertFalse(self.c.modo_activo())

    def test_flujo_completo(self):
        from facerig.i18n import t
        self.p.ir_a(0)
        self.pulsar("revisar")
        self.assertIn(t("chk_malla_error"), [l.text() for l in self.p.findChildren(QtWidgets.QLabel)])
        self.pulsar("reconocer_piezas")
        self.assertEqual(self.p.campos_malla["cabeza"].text(), "CARA")
        self.pulsar("revisar")
        arreglar = self.botones("arreglar")
        self.assertTrue(arreglar)
        arreglar[0].click()
        self.assertIn(("arreglar", "historial"), self.c.llamadas)

        self.p.ir_a(2)
        self.pulsar("construir")
        self.assertEqual(self.p.mensaje.text(), t("error_sin_guias"))

        self.p.ir_a(1)
        self.pulsar("colocar_guias")
        self.assertTrue(self.c.hay_guias())
        self.assertGreater(self.p.arbol_guias.topLevelItemCount(), 3)

        self.p.ir_a(2)
        self.pulsar("construir")
        self.assertTrue(self.c.construido())
        self.assertFalse(self.p.boton_construir.isEnabled())

        self.p.ir_a(3)
        arbol = self.p.arbol_formas
        self.assertGreater(arbol.topLevelItemCount(), 2)
        sonrisa = arbol.findItems(t("forma_sonrisa_L"), QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)[0]
        arbol.setCurrentItem(sonrisa)
        self.p.boton_esculpir.click()
        self.assertEqual(self.c.en_edicion(), "sonrisa_L")
        self.assertTrue(self.p.boton_terminar.isEnabled())
        self.p.boton_terminar.click()
        self.assertEqual(self.c._estados["sonrisa_L"], "esculpida")
        sonrisa = arbol.findItems(t("forma_sonrisa_L"), QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)[0]
        arbol.setCurrentItem(sonrisa)
        self.p.boton_espejo_forma.click()
        self.assertEqual(self.c._estados["sonrisa_R"], "espejo")

        self.p.ir_a(4)
        self.assertEqual(self.p.combo_influencia.count(), 2)
        self.pulsar("pintar_pesos")
        self.assertIn(("pintar", "C_cabeza_jnt"), self.c.llamadas)

        self.p.ir_a(5)
        self.assertGreater(self.p.lista_poses.count(), 10)
        self.p.lista_poses.setCurrentRow(0)
        self.pulsar("aplicar_pose")
        self.assertEqual(self.c.llamadas[-1][:2], ("pose", "alegria"))
        self.pulsar("crear_rango")
        self.assertIn("131", self.p.mensaje.text())

    def test_volver_y_reconstruir(self):
        self.c.detectar()
        self.c.colocar_guias()
        self.c.construir()
        self.p.ir_a(2)
        self.assertTrue(self.p.boton_volver.isEnabled())
        self.p.boton_reconstruir.click()
        self.assertTrue(self.c.construido())
        self.p.boton_volver.click()
        self.assertFalse(self.c.construido())
        self.assertTrue(self.p.boton_construir.isEnabled())


class Expresiones(Base):
    def test_arrastrar_y_doble_clic(self):
        self.c.detectar()
        self.c.colocar_guias()
        self.c.construir()
        self.p.ir_a(5)
        pk = self.p.picker
        pk.resize(200, 250)
        APP.processEvents()
        pk.leer()
        tiradores = pk.tiradores()
        self.assertTrue(any(h.control == "C_mandibula_CTRL" for h in tiradores))
        mand = [h for h in tiradores if h.control == "C_mandibula_CTRL"][0]
        centro = pk._punto(mand)
        caja = pk._caja(mand)
        abajo = QtCore.QPointF(centro.x(), caja.bottom())
        for tipo, pos in ((QtCore.QEvent.MouseButtonPress, centro), (QtCore.QEvent.MouseMove, abajo),
                          (QtCore.QEvent.MouseButtonRelease, abajo)):
            boton = QtCore.Qt.LeftButton if tipo != QtCore.QEvent.MouseMove else QtCore.Qt.NoButton
            ev = QtGui.QMouseEvent(tipo, pos, pk.mapToGlobal(pos.toPoint()), QtCore.Qt.LeftButton,
                                   QtCore.Qt.LeftButton if tipo == QtCore.QEvent.MouseMove else boton,
                                   QtCore.Qt.NoModifier)
            QtWidgets.QApplication.sendEvent(pk, ev)
        self.assertEqual(self.c.seleccion, ["C_mandibula_CTRL"])
        self.assertAlmostEqual(self.c.valor("C_mandibula_CTRL", "translateY"), -1.0, places=2)
        ev = QtGui.QMouseEvent(QtCore.QEvent.MouseButtonDblClick, abajo, pk.mapToGlobal(abajo.toPoint()),
                               QtCore.Qt.LeftButton, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(pk, ev)
        self.assertEqual(self.c.valor("C_mandibula_CTRL", "translateY"), 0.0)
        pk.grab()  # que se dibuje sin errores

    def test_simetria_zona_y_claves(self):
        self.c.detectar()
        self.c.colocar_guias()
        self.c.construir()
        self.p.ir_a(5)
        pk = self.p.picker
        pk.resize(400, 500)
        APP.processEvents()
        pk.olvidar_rangos()
        self.p.boton_simetria.setChecked(True)
        com = [h for h in pk.tiradores() if h.control == "L_comisura_CTRL"][0]
        caja = pk._caja(com)
        pk._mover(com, QtCore.QPointF(caja.right(), caja.top()))   # estirar y sonreír a tope
        self.assertAlmostEqual(self.c.valor("L_comisura_CTRL", "translateX"), 1.0, places=2)
        self.assertAlmostEqual(self.c.valor("R_comisura_CTRL", "translateX"), -1.0, places=2)  # espejo en X
        self.assertAlmostEqual(self.c.valor("R_comisura_CTRL", "translateY"), 1.0, places=2)
        lineas = pk.texto_etiqueta(com)
        self.assertIn("izq.", lineas[0])
        self.assertTrue(any("1,00" in x for x in lineas[1:]))
        # zona: solo la boca responde
        self.p.elegir_zona("boca")
        self.assertEqual(self.p.combo_zona.currentData(), "boca")
        mand = [h for h in pk.tiradores() if h.control == "C_mandibula_CTRL"][0]
        self.assertIsNone(pk._tirador_en(pk._punto(mand)))
        self.assertIs(pk._tirador_en(pk._punto(com)), com)
        self.p.elegir_zona(None)
        self.assertIs(pk._tirador_en(pk._punto(mand)), mand)
        # claves: el rombo sale para los controles animados
        self.c.claves = {"L_comisura_CTRL": "clave", "C_mandibula_CTRL": "animado"}
        pk.leer()
        self.assertEqual(pk._claves.get("L_comisura_CTRL"), "clave")
        pk._encima = com
        pk.grab()

    def test_miniaturas_de_poses(self):
        from facerig import miniaturas, poses
        for nombre in list(poses.INCLUIDAS) + ["mi_pose"]:
            imagen = miniaturas.pixmap(nombre).toImage()
            pintados = sum(1 for x in range(0, 40, 2) for y in range(0, 40, 2) if imagen.pixelColor(x, y).alpha() > 0)
            self.assertGreater(pintados, 10, nombre)

    def test_ventana_grande(self):
        v = self.p.abrir_expresiones()
        self.assertTrue(v.isVisible())
        self.assertIs(self.p.grande, v.grande)
        v.close()

    def test_grande_acoplable(self):
        """En Maya el panel grande lo abre otra función (un panel acoplable) y queda enlazado con Probar."""
        from facerig import panel
        abiertos = []

        def abrir():  # como en Maya: si ya está abierto, el mismo
            if not abiertos:
                abiertos.append(panel.nuevo_grande(self.c))
            return abiertos[0]

        self.c.detectar()
        self.c.colocar_guias()
        self.c.construir()
        self.p.abrir_grande = abrir
        self.p.boton_simetria.setChecked(True)
        self.p.check_clave.setChecked(True)
        self.p.elegir_zona("boca")
        g = self.p.abrir_expresiones()
        self.assertIs(g, abiertos[0])
        # lleva su propia simetría y clave al soltar, al día con Probar
        self.assertTrue(g.boton_simetria.isChecked() and g.check_clave.isChecked())
        self.assertTrue(g.picker.simetria and g.picker.clave_al_soltar)
        self.assertEqual(g.picker.zona, "boca")
        # Probar → grande
        self.p.boton_simetria.setChecked(False)
        self.assertFalse(g.boton_simetria.isChecked() or g.picker.simetria)
        # grande → Probar
        g.boton_simetria.setChecked(True)
        g.check_clave.setChecked(False)
        self.assertTrue(self.p.boton_simetria.isChecked() and self.p.picker.simetria)
        self.assertFalse(self.p.check_clave.isChecked() or self.p.picker.clave_al_soltar)
        self.assertFalse(g.picker.clave_al_soltar)
        # abrirlo otra vez no duplica nada
        self.assertIs(self.p.abrir_expresiones(), g)
        # Poner clave: la zona elegida
        self.c.zonas_clave = []
        g.boton_clave.click()
        self.assertEqual(self.c.zonas_clave[-1], ["boca"])
        self.assertIn("canales", g.mensaje.text())
        self.assertLessEqual(g.minimumSizeHint().width(), 330)  # cabe encajado en una columna
        g.deleteLater()
        APP.processEvents()
        QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        self.assertEqual(self.p._pickers(), [self.p.picker])
        self.p.boton_simetria.setChecked(False)  # sin errores aunque el grande ya no exista
        self.p.elegir_zona(None)

    def test_grande_sin_panel(self):
        """Abierto desde el menú o el estante, sin el panel FaceRig: funciona solo."""
        from facerig import panel
        self.c.detectar()
        self.c.colocar_guias()
        self.c.construir()
        g = panel.nuevo_grande(self.c)
        g.boton_simetria.setChecked(True)
        g.check_clave.setChecked(True)
        self.assertTrue(g.picker.simetria and g.picker.clave_al_soltar)
        self.c.zonas_clave = []
        self.assertIsNotNone(g.poner_clave())
        self.assertEqual(self.c.zonas_clave[-1], None)
        g.grab()


if __name__ == "__main__":
    unittest.main()
