"""El editor de pistas y el modo Animar del panel, con Qt sin pantalla y un fondo falso (sin Maya)."""

import os
import shutil
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets  # noqa: E402

from falsos import ControladorFalso  # noqa: E402
from facerig import pistas, poses  # noqa: E402
from facerig.ajustes import Ajustes  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


class FondoFalso(object):
    def __init__(self):
        self.guardada = ""
        self.previas = 0
        self.creadas = []
        self.t = 1.0
        self.quitada = False
        self.movidos = {}

    def defectos(self):
        return {}

    def retoques(self, linea, bloque_id, t):
        cambios, self.movidos = self.movidos, {}
        return cambios

    def poses(self):
        return sorted(poses.INCLUIDAS)

    def pose(self, nombre):
        return poses.INCLUIDAS[nombre]

    def texto_pose(self, nombre):
        return nombre

    def leer(self):
        return pistas.de_texto(self.guardada, 24)

    def guardar(self, linea):
        self.guardada = pistas.a_texto(linea)

    def vista_previa(self, linea):
        self.previas += 1

    def quitar_vista_previa(self):
        self.quitada = True

    def crear_animacion(self, linea):
        self.creadas.append("FaceRig_animacion")
        return "FaceRig_animacion"

    def capas(self):
        return list(self.creadas)

    def quitar_capa(self, capa):
        self.creadas.remove(capa)

    def poner_rango(self, linea):
        pass

    def tiempo(self):
        return self.t

    def poner_tiempo(self, t):
        self.t = t

    def reproducir(self):
        pass

    def es_audio(self, ruta):
        return ruta.lower().endswith(".wav")

    def duracion_audio(self, ruta):
        return 48.0

    def picos(self, ruta):
        return [0.5] * 50


def esperar():
    """Deja que salte el temporizador de la vista previa."""
    bucle = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(250, bucle.quit)
    bucle.exec()


class Editor(unittest.TestCase):

    def setUp(self):
        from facerig.editor_pistas import EditorPistas
        self.fondo = FondoFalso()
        self.e = EditorPistas(self.fondo)
        self.e.resize(1000, 320)
        self.e.show()
        APP.processEvents()

    def tearDown(self):
        self.e.cerrar()
        self.e.deleteLater()
        APP.processEvents()

    def test_soltar_mover_estirar_y_deshacer(self):
        b = self.e.soltar_pose("alegria", 10, None)
        self.assertEqual(self.e.vista.seleccion, b["id"])
        esperar()
        self.assertIn("alegria", self.fondo.guardada)
        self.assertGreater(self.fondo.previas, 0)
        self.e.cambiar(lambda l: pistas.mover(l, b["id"], 30))
        self.e.cambiar(lambda l: pistas.estirar(l, b["id"], "fin", 90))
        self.assertEqual(pistas.bloque(self.e.linea, b["id"])[1]["inicio"], 30)
        self.assertEqual(pistas.fin(pistas.bloque(self.e.linea, b["id"])[1]), 90)
        self.e.deshacer()
        self.e.deshacer()
        self.assertEqual(pistas.bloque(self.e.linea, b["id"])[1]["inicio"], 10)
        self.e.rehacer()
        self.assertEqual(pistas.bloque(self.e.linea, b["id"])[1]["inicio"], 30)

    def test_arrastrar_con_el_raton(self):
        b = self.e.soltar_pose("sorpresa", 10, None)
        v = self.e.vista
        _, y, alto = next(f for f in v.filas() if f[0]["bloques"])
        r = v.rect_bloque(b, y, alto)
        desde = QtCore.QPointF(r.center().x(), r.center().y())
        hasta = desde + QtCore.QPointF(10 * v.escala, 0)
        for tipo, pos, boton in ((QtCore.QEvent.MouseButtonPress, desde, QtCore.Qt.LeftButton),
                                 (QtCore.QEvent.MouseMove, desde + QtCore.QPointF(5, 0), QtCore.Qt.NoButton),
                                 (QtCore.QEvent.MouseMove, hasta, QtCore.Qt.NoButton),
                                 (QtCore.QEvent.MouseButtonRelease, hasta, QtCore.Qt.LeftButton)):
            from PySide6.QtGui import QMouseEvent
            ev = QMouseEvent(tipo, pos, v.mapToGlobal(pos), boton,
                             QtCore.Qt.LeftButton if tipo != QtCore.QEvent.MouseButtonRelease else QtCore.Qt.NoButton,
                             QtCore.Qt.NoModifier)
            QtWidgets.QApplication.sendEvent(v, ev)
        self.assertEqual(pistas.bloque(self.e.linea, b["id"])[1]["inicio"], 20)
        # estirar desde el borde derecho
        b = pistas.bloque(self.e.linea, b["id"])[1]
        r = v.rect_bloque(b, y, alto)
        desde = QtCore.QPointF(r.right(), r.center().y())
        hasta = desde + QtCore.QPointF(12 * v.escala, 0)
        for tipo, pos in ((QtCore.QEvent.MouseButtonPress, desde), (QtCore.QEvent.MouseMove, hasta),
                          (QtCore.QEvent.MouseButtonRelease, hasta)):
            from PySide6.QtGui import QMouseEvent
            ev = QMouseEvent(tipo, pos, v.mapToGlobal(pos), QtCore.Qt.LeftButton,
                             QtCore.Qt.LeftButton if tipo != QtCore.QEvent.MouseButtonRelease else QtCore.Qt.NoButton,
                             QtCore.Qt.NoModifier)
            QtWidgets.QApplication.sendEvent(v, ev)
        b = pistas.bloque(self.e.linea, b["id"])[1]
        self.assertEqual((b["inicio"], pistas.fin(b)), (20, 56))
        self.e.deshacer()
        self.assertEqual(pistas.fin(pistas.bloque(self.e.linea, b["id"])[1]), 44)

    def test_cortar_duplicar_borrar_intensidad(self):
        b = self.e.soltar_pose("enfado", 0, None)
        self.e.poner_tiempo(10)
        self.e.cortar()
        self.assertEqual(len(self.e.linea["pistas"][0]["bloques"]), 2)
        self.e.duplicar()
        self.assertEqual(len(self.e.linea["pistas"][0]["bloques"]), 3)
        self.e.vista.elegir(b["id"])
        self.e.deslizador.setValue(140)
        self.assertAlmostEqual(pistas.bloque(self.e.linea, b["id"])[1]["intensidad"], 1.4)
        self.e.espejo.setChecked(True)
        self.assertTrue(pistas.bloque(self.e.linea, b["id"])[1]["espejo"])
        self.e.borrar()
        self.assertEqual(len(self.e.linea["pistas"][0]["bloques"]), 2)
        self.assertIsNone(self.e.vista.seleccion)

    def test_audio_parpadeo_y_crear(self):
        self.assertIsNone(self.e.crear_animacion())
        self.e.soltar_pose("alegria", 0, None)
        self.e.soltar_audio("/tmp/voz.wav", 5)
        self.assertEqual(self.e.linea["pistas"][2]["bloques"][0]["duracion"], 48)
        self.e.parpadeo_automatico()
        self.assertTrue(self.e.linea["pistas"][1]["bloques"])
        self.e.vista.repaint()  # dibuja todos los tipos de bloque sin fallar
        self.assertEqual(self.e.crear_animacion(), "FaceRig_animacion")
        self.e.quitar_capa()
        self.assertEqual(self.fondo.creadas, [])

    def test_lee_lo_guardado(self):
        from facerig.editor_pistas import EditorPistas
        self.e.soltar_pose("alegria", 0, None)
        esperar()
        otro = EditorPistas(self.fondo)
        self.assertEqual(otro.linea["pistas"][0]["bloques"][0]["pose"], "alegria")
        otro.cerrar()
        otro.deleteLater()


def rueda(widget, delta, mods=QtCore.Qt.NoModifier, horizontal=False):
    from PySide6.QtGui import QWheelEvent
    pos = QtCore.QPointF(400, 60)
    angulo = QtCore.QPoint(delta, 0) if horizontal else QtCore.QPoint(0, delta)
    ev = QWheelEvent(pos, widget.mapToGlobal(pos), QtCore.QPoint(0, 0), angulo, QtCore.Qt.NoButton, mods,
                     QtCore.Qt.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(widget, ev)


def clic(widget, pos):
    from PySide6.QtGui import QMouseEvent
    for tipo, botones in ((QtCore.QEvent.MouseButtonPress, QtCore.Qt.LeftButton),
                          (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton)):
        QtWidgets.QApplication.sendEvent(widget, QMouseEvent(tipo, pos, widget.mapToGlobal(pos), QtCore.Qt.LeftButton,
                                                             botones, QtCore.Qt.NoModifier))


class Navegar(unittest.TestCase):

    def setUp(self):
        from facerig.editor_pistas import EditorPistas
        self.fondo = FondoFalso()
        self.e = EditorPistas(self.fondo)
        self.e.resize(1000, 300)
        self.e.show()
        APP.processEvents()

    def tearDown(self):
        self.e.cerrar()
        self.e.deleteLater()
        APP.processEvents()

    def test_scroll_vertical_con_muchas_pistas(self):
        for zona in ("boca", "ojos", "cejas", "mejillas", "mandibula", "boca", "ojos"):
            self.e.cambiar(lambda l, z=zona: pistas.anadir_pista(l, "expresion", z))
        APP.processEvents()
        v = self.e.vista
        self.assertGreater(v.desp_maximo(), 0)
        self.assertTrue(self.e.barra_v.isVisible())
        rueda(v, -240)
        self.assertGreater(v.desp_y, 0)
        self.assertEqual(self.e.barra_v.value(), int(v.desp_y))
        # la última pista se alcanza y se puede soltar en ella
        self.e.barra_v.setValue(self.e.barra_v.maximum())
        ultima, y, alto = v.filas()[-1]
        self.assertLessEqual(y + alto, v.height() + 1)
        self.assertEqual(v.fila_en(y + alto / 2.0)[0]["id"], ultima["id"])
        self.assertIsNone(v.fila_en(5))  # la regla no es una pista

    def test_zoom(self):
        v = self.e.vista
        antes = v.escala
        rueda(v, 120, QtCore.Qt.ControlModifier)
        self.assertGreater(v.escala, antes)
        antes = v.escala
        rueda(v, -120, QtCore.Qt.AltModifier, horizontal=True)  # el Mac vuelve horizontal la rueda con Alt
        self.assertLess(v.escala, antes)
        antes = v.escala
        self.e.zoom(1.25)
        self.assertGreater(v.escala, antes)
        self.e.soltar_pose("alegria", 200, None)
        self.e.ver_todo()
        self.assertLessEqual(v.x_de(224), v.width())
        origen = v.origen
        rueda(v, -120, QtCore.Qt.ShiftModifier)
        self.assertGreater(v.origen, origen)

    def test_clic_abre_las_opciones(self):
        b = self.e.soltar_pose("sorpresa", 10, None)
        v = self.e.vista
        _, y, alto = next(f for f in v.filas() if f[0]["bloques"])
        r = v.rect_bloque(b, y, alto)
        clic(v, r.center())
        menu = self.e._menu
        self.assertTrue(menu.isVisible())
        textos = [a.text() for a in menu.actions()]
        self.assertIn("Duplicar", textos)
        espejo = menu.findChild(QtWidgets.QCheckBox)
        espejo.setChecked(True)
        self.assertTrue(pistas.bloque(self.e.linea, b["id"])[1]["espejo"])
        deslizador = menu.findChild(QtWidgets.QSlider)
        deslizador.setValue(50)
        self.assertAlmostEqual(pistas.bloque(self.e.linea, b["id"])[1]["intensidad"], 0.5)
        menu.close()

    def test_retocar_con_los_tiradores(self):
        b = self.e.soltar_pose("alegria", 0, None)
        self.e.retocar.setChecked(True)
        self.e.poner_tiempo(12)
        esperar()
        self.fondo.movidos = {"L_ceja_CTRL.translateY": 0.7}
        self.e._mirar_tiempo()
        b = pistas.bloque(self.e.linea, b["id"])[1]
        self.assertTrue(b.get("retocada"))
        self.assertAlmostEqual(pistas.evaluar(self.e.linea, 12, ["L_ceja_CTRL.translateY"], {})[
            "L_ceja_CTRL.translateY"], 0.7)
        self.e.deshacer()
        self.assertFalse(pistas.bloque(self.e.linea, b["id"])[1].get("retocada"))
        # apagado no retoca
        self.e.retocar.setChecked(False)
        self.fondo.movidos = {"L_ceja_CTRL.translateY": 0.7}
        self.e._mirar_tiempo()
        self.assertFalse(pistas.bloque(self.e.linea, b["id"])[1].get("retocada"))


class ModoAnimar(unittest.TestCase):

    def setUp(self):
        from facerig.panel import PanelFaceRig
        self.carpeta = tempfile.mkdtemp()
        self.ajustes = Ajustes(self.carpeta)
        self.c = ControladorFalso(self.ajustes, os.path.join(self.carpeta, "poses.json"))
        self.abiertas = []
        self.cerradas = []
        self.p = PanelFaceRig(self.c, abrir_pistas=lambda: self.abiertas.append(1),
                              cerrar_pistas=lambda: self.cerradas.append(1))
        self.p.resize(430, 900)
        self.p.show()
        APP.processEvents()

    def tearDown(self):
        self.p.cerrar()
        self.p.deleteLater()
        APP.processEvents()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_entrar_y_salir(self):
        from facerig.panel import PASOS, VISTAS
        probar = self.p._pagina_de_probar()
        self.p.poner_modo("animar")
        self.assertEqual(self.p.vistas.currentIndex(), VISTAS.index("animar"))
        self.assertEqual(self.ajustes["modo"], "animar")
        self.assertEqual(self.abiertas, [1])
        self.assertEqual(self.p.hueco_animar.itemAt(0).widget(), probar)  # los ajustes de Probar, en Animar
        self.p.poner_modo("animar")
        self.assertEqual(self.abiertas, [1])  # no se abre otra vez
        self.p.poner_modo("avanzado")
        self.assertEqual(self.cerradas, [1])
        self.assertEqual(self.p.paginas.widget(PASOS.index("probar")), probar)  # Probar vuelve a su pestaña
        self.p.ir_a(PASOS.index("probar"))
        self.assertEqual(self.p.paginas.currentWidget(), probar)


if __name__ == "__main__":
    unittest.main()
