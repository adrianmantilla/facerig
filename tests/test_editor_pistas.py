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
        self.guardadas = {}
        self.tocadas, self.actualizadas = set(), []
        self.secuencias_ = {}

    def poner_bucle(self, a, z):
        self.bucle_ = (a, z)
        return {"min": 0, "max": 100}

    def quitar_bucle(self, antes):
        self.bucle_ = None

    def playblast(self, ruta, tramo):
        self.playblast_ = (ruta, tramo)
        return ruta

    def ruta_video(self):
        return "/tmp/x.mov"

    def guardar_pose(self, nombre, valores):
        self.guardadas[nombre] = dict(valores)

    def secuencias(self):
        return dict(self.secuencias_)

    def guardar_secuencia(self, nombre, datos):
        self.secuencias_[nombre] = datos

    def borrar_secuencia(self, nombre):
        self.secuencias_.pop(nombre, None)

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

    def capa_al_dia(self, capa):
        return capa not in self.tocadas

    def actualizar_animacion(self, linea, capa, forzar=False):
        if not forzar and capa in self.tocadas:
            return False
        self.tocadas.discard(capa)
        self.actualizadas.append(pistas.a_texto(linea))
        return capa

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
        # la capa sigue a la línea: un cambio la rehace (y ya no hay vista previa)
        previas = self.fondo.previas
        self.e.soltar_pose("enfado", 60, None)
        esperar()
        self.assertIn('"enfado"', self.fondo.actualizadas[-1])
        self.assertEqual(self.fondo.previas, previas)
        self.assertEqual(self.e.boton_crear.text(), "Crear animación")
        # con claves tocadas a mano no se pisa: avisa y el botón pasa a «Actualizar animación»
        self.fondo.tocadas.add("FaceRig_animacion")
        n = len(self.fondo.actualizadas)
        self.e.soltar_pose("miedo", 90, None)
        esperar()
        self.assertEqual(len(self.fondo.actualizadas), n)
        self.assertEqual(self.e.boton_crear.text(), "Actualizar animación")
        self.assertIn("a mano", self.e.aviso.text())
        self.e.crear_animacion()  # fuerza
        self.assertIn('"miedo"', self.fondo.actualizadas[-1])
        self.assertEqual(self.fondo.creadas, ["FaceRig_animacion"])
        self.assertEqual(self.e.boton_crear.text(), "Crear animación")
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


def raton(widget, pasos, mods=QtCore.Qt.NoModifier):
    """``pasos``: [(tipo, QPointF)] con tipo «p» (pulsar), «m» (mover) o «s» (soltar)."""
    from PySide6.QtGui import QMouseEvent
    tipos = {"p": QtCore.QEvent.MouseButtonPress, "m": QtCore.QEvent.MouseMove, "s": QtCore.QEvent.MouseButtonRelease,
             "d": QtCore.QEvent.MouseButtonDblClick}
    for tipo, pos in pasos:
        botones = QtCore.Qt.NoButton if tipo == "s" else QtCore.Qt.LeftButton
        QtWidgets.QApplication.sendEvent(widget, QMouseEvent(tipos[tipo], pos, widget.mapToGlobal(pos),
                                                             QtCore.Qt.LeftButton, botones, mods))


class Comodidades(unittest.TestCase):

    def setUp(self):
        from facerig.editor_pistas import EditorPistas
        self.fondo = FondoFalso()
        self.e = EditorPistas(self.fondo)
        self.e.resize(1100, 400)
        self.e.show()
        self.e.pedir_texto = lambda *a, **k: self.respuesta
        self.respuesta = "nombre"
        APP.processEvents()
        self.v = self.e.vista

    def tearDown(self):
        menu = getattr(self.e, "_menu", None)
        if menu is not None:
            menu.close()
        self.e.cerrar()
        self.e.deleteLater()
        APP.processEvents()

    def centro(self, b):
        p, b = pistas.bloque(self.e.linea, b["id"])
        _, y, alto = next(f for f in self.v.filas() if f[0]["id"] == p["id"])
        return self.v.rect_bloque(b, y, alto).center()

    def test_seleccion_multiple_y_mover_juntos(self):
        a = self.e.soltar_pose("alegria", 10, None)
        b = self.e.soltar_pose("enfado", 60, None)
        raton(self.v, [("p", self.centro(a)), ("s", self.centro(a))], QtCore.Qt.ControlModifier)
        self.assertEqual(self.v.seleccionados, {a["id"], b["id"]})
        if getattr(self.e, "_menu", None):
            self.e._menu.close()
        desde = self.centro(b)
        hasta = desde + QtCore.QPointF(10 * self.v.escala, 0)
        raton(self.v, [("p", desde), ("m", desde + QtCore.QPointF(4, 0)), ("m", hasta), ("s", hasta)])
        inicios = sorted(x["inicio"] for x in self.e.linea["pistas"][0]["bloques"])
        self.assertEqual(inicios, [20, 70])
        self.e.deshacer()
        self.assertEqual(sorted(x["inicio"] for x in self.e.linea["pistas"][0]["bloques"]), [10, 60])
        # caja de selección
        self.v.elegir(None)
        _, y, alto = self.v.filas()[0]
        raton(self.v, [("p", QtCore.QPointF(self.v.x_de(0), y + 2)), ("m", QtCore.QPointF(self.v.x_de(100), y + alto - 2)),
                       ("s", QtCore.QPointF(self.v.x_de(100), y + alto - 2))])
        self.assertEqual(len(self.v.seleccionados), 2)
        # borrar los dos
        self.e.borrar()
        self.assertEqual(self.e.linea["pistas"][0]["bloques"], [])

    def test_variante_e_intensidad_con_rueda(self):
        b = self.e.soltar_pose("alegria", 10, None)
        raton(self.v, [("p", self.centro(b)), ("s", self.centro(b))], QtCore.Qt.ShiftModifier)
        b = pistas.bloque(self.e.linea, b["id"])[1]
        familia = self.e.familia("alegria")
        self.assertEqual(b["pose"], familia[(familia.index("alegria") + 1) % len(familia)])
        self.assertNotIn("vis_A", familia)
        from PySide6.QtGui import QWheelEvent
        pos = self.centro(b)
        QtWidgets.QApplication.sendEvent(self.v, QWheelEvent(pos, self.v.mapToGlobal(pos), QtCore.QPoint(0, 0),
                                                             QtCore.QPoint(120, 0), QtCore.Qt.NoButton,
                                                             QtCore.Qt.AltModifier, QtCore.Qt.NoScrollPhase, False))
        self.assertAlmostEqual(pistas.bloque(self.e.linea, b["id"])[1]["intensidad"], 1.05)

    def test_soltar_encima_reemplaza(self):
        from PySide6.QtGui import QDropEvent
        b = self.e.soltar_pose("alegria", 10, None)
        datos = QtCore.QMimeData()
        datos.setData("application/x-facerig-pose", QtCore.QByteArray(b"enfado"))
        ev = QDropEvent(self.centro(b), QtCore.Qt.CopyAction, datos, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
        self.v.dropEvent(ev)
        bloques = self.e.linea["pistas"][0]["bloques"]
        self.assertEqual([x["pose"] for x in bloques], ["enfado"])

    def test_guardar_pose_y_secuencia(self):
        a = self.e.soltar_pose("alegria", 10, None)
        self.respuesta = "mi sonrisa"
        self.e.guardar_en_biblioteca(a)
        self.assertIn("mi sonrisa", self.fondo.guardadas)
        self.assertEqual(pistas.bloque(self.e.linea, a["id"])[1]["pose"], "mi sonrisa")
        b = self.e.soltar_pose("enfado", 40, None)
        self.v.elegir(a["id"])
        self.v.elegir(b["id"], alternar=True)
        self.respuesta = "reacción"
        self.e.guardar_secuencia()
        textos = [self.e.lista.item(i).text() for i in range(self.e.lista.count())]
        self.assertIn("▶ reacción", textos)
        nuevos = self.e.soltar_secuencia("reacción", 200)
        self.assertEqual([x["inicio"] for x in nuevos], [200, 230])
        self.assertEqual(self.v.seleccionados, {x["id"] for x in nuevos})

    def test_marcadores(self):
        raton(self.v, [("d", QtCore.QPointF(self.v.x_de(30), 12))])
        self.assertEqual([m["t"] for m in self.e.linea["marcadores"]], [30])
        self.e.anadir_marcador(80)
        self.e.poner_tiempo(0)
        self.e.saltar_marcador(True)
        self.assertEqual(self.e.tiempo, 30)
        self.e.saltar_marcador(True)
        self.assertEqual(self.e.tiempo, 80)
        # arrastrar un marcador
        x = self.v.x_de(30)
        raton(self.v, [("p", QtCore.QPointF(x, 4)), ("m", QtCore.QPointF(x + 5 * self.v.escala, 4)),
                       ("s", QtCore.QPointF(x + 5 * self.v.escala, 4))])
        self.assertEqual(self.e.linea["marcadores"][0]["t"], 35)

    def test_exportar_importar(self):
        self.e.soltar_pose("alegria", 10, None)
        ruta = os.path.join(tempfile.mkdtemp(), "linea.json")
        self.e.exportar_a(ruta)
        self.e.borrar()
        self.e.cambiar(lambda l: pistas.borrar(l, [b["id"] for p in l["pistas"] for b in p["bloques"]]))
        self.assertTrue(self.e.importar_de(ruta))
        self.assertEqual(self.e.linea["pistas"][0]["bloques"][0]["pose"], "alegria")
        self.e.deshacer()
        self.assertEqual(self.e.linea["pistas"][0]["bloques"], [])

    def test_voz_lipsync_acentos_y_vida(self):
        from test_pistas_extra import voz_sintetica
        ruta = os.path.join(tempfile.mkdtemp(), "voz.wav")
        voz_sintetica(ruta)
        self.e.soltar_pose("alegria", 0, None)
        self.e.soltar_audio(ruta, 10)  # hace el lip sync solo
        lip = next(p for p in self.e.linea["pistas"] if p["nombre"] == "Lip sync")
        self.assertGreaterEqual(len(lip["bloques"]), 6)
        self.assertTrue(all(b["inicio"] >= 10 - 4 for b in lip["bloques"]))
        self.respuesta = "ma pe mo ma pe mo"
        self.e.lipsync(pedir=True)
        lip = next(p for p in self.e.linea["pistas"] if p["nombre"] == "Lip sync")
        self.assertEqual("".join(b["pose"][4:] for b in lip["bloques"]), "MAMEMOMAMEMO")
        self.e.acentos()
        self.assertTrue(any(p["nombre"] == "Acentos" for p in self.e.linea["pistas"]))
        self.e.vida_automatica()
        self.assertTrue(any(p["tipo"] == "vida" and p["bloques"] for p in self.e.linea["pistas"]))
        self.v.repaint()
        # sin lip sync al soltar
        self.e.poner_opcion("lipsync", False)
        self.assertFalse(self.e.linea["lipsync_al_soltar"])
        n = len(lip["bloques"])
        self.e.soltar_audio(ruta, 200)
        lip = next(p for p in self.e.linea["pistas"] if p["nombre"] == "Lip sync")
        self.assertEqual(len(lip["bloques"]), n)

    def test_borrar_todo(self):
        self.e.soltar_pose("alegria", 10, None)
        self.e.anadir_marcador(30)
        self.e.cambiar(lambda l: pistas.anadir_pista(l, "vida"))
        self.e.poner_opcion("variar", False)
        preguntas = []
        self.e.confirmar = lambda *a: preguntas.append(a) or False
        self.assertFalse(self.e.borrar_todo())  # cancelado: no toca nada
        self.assertEqual(len(self.e.linea["pistas"][0]["bloques"]), 1)
        self.e.confirmar = lambda *a: preguntas.append(a) or True
        self.fondo.creadas.append("FaceRig_animacion")
        self.fondo.tocadas.add("FaceRig_animacion")  # con claves a mano: también se va
        self.assertTrue(self.e.borrar_todo())
        self.assertEqual(self.fondo.creadas, [])
        self.assertEqual(len(preguntas), 2)
        self.assertEqual(sum(len(p["bloques"]) for p in self.e.linea["pistas"]), 0)
        self.assertEqual([p["tipo"] for p in self.e.linea["pistas"]], ["expresion", "parpadeo", "audio"])
        self.assertFalse(self.e.linea.get("marcadores"))
        self.assertFalse(self.e.linea["variar"])  # las opciones se quedan
        self.assertFalse(self.e.borrar_todo())  # ya vacía: ni pregunta
        self.assertEqual(len(preguntas), 2)
        self.e.deshacer()
        self.assertEqual(len(self.e.linea["pistas"][0]["bloques"]), 1)
        self.assertEqual(len(self.e.linea["marcadores"]), 1)

    def test_cambio_de_escena(self):
        self.e.soltar_pose("alegria", 10, None)
        self.e.anadir_marcador(30)
        otra = pistas.nueva(24)
        pistas.anadir_expresion(otra, otra["pistas"][0]["id"], "enfado", {"L_ceja_CTRL.translateY": -0.5}, 40, 20)
        self.fondo.leer = lambda: pistas.de_texto(pistas.a_texto(otra))
        guardada = self.fondo.guardada
        self.e.cambio_de_escena()
        self.assertEqual([b["pose"] for b in self.e.linea["pistas"][0]["bloques"]], ["enfado"])
        self.assertFalse(self.e.linea.get("marcadores"))
        esperar()
        self.assertEqual(self.fondo.guardada, guardada)  # no guarda la línea vieja en la escena nueva
        self.e.deshacer()  # el deshacer era de la otra escena
        self.assertEqual([b["pose"] for b in self.e.linea["pistas"][0]["bloques"]], ["enfado"])

    def test_menu_linea_borrado_no_rompe(self):
        # en Maya, al cambiar de espacio de trabajo, Qt borraba por dentro las acciones del menú «Línea»
        from facerig.qt import destruir
        destruir(self.e.menu_linea)
        b = self.e.soltar_pose("alegria", 10, None)
        self.assertIsNotNone(b)
        previas = self.fondo.previas
        esperar()
        self.assertGreater(self.fondo.previas, previas)  # la cara se anima igual

    def test_opciones_de_la_linea(self):
        self.e.poner_opcion("mirada", False)
        self.assertEqual(self.e.linea["mirada_adelanto"], 0.0)
        self.e.poner_opcion("variar", False)
        self.assertFalse(self.e.linea["variar"])
        self.e.deshacer()
        self.assertTrue(self.e.opcion("variar"))
        self.e._llenar_menu_linea()
        marcadas = [a.isChecked() for a in self.e.menu_linea.actions() if a.isCheckable()]
        self.assertEqual(marcadas, [False, True, True, True, False])   # mirada, variar, fundir, lipsync, bucle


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


class Mejoras(unittest.TestCase):
    """Cuadro de opciones, ajuste al hueco, imán, copiar y pegar, fundido, bucle, onda y playblast."""

    def setUp(self):
        from facerig.editor_pistas import EditorPistas
        self.e = EditorPistas(FondoFalso())
        self.e.resize(1100, 400)
        self.e.show()
        APP.processEvents()

    def tearDown(self):
        self.e.cerrar()
        self.e.deleteLater()
        APP.processEvents()

    def test_soltar_en_hueco_corto_se_ajusta(self):
        a = self.e.soltar_pose("alegria", 0, None)
        b = self.e.soltar_pose("alegria", 34, None)
        c = self.e.soltar_pose("enfado", 24, None)       # hueco de 10 entre a y b
        self.assertEqual((c["inicio"], c["duracion"]), (24.0, 10.0))
        self.assertEqual(b["inicio"], 34.0)
        d = self.e.soltar_pose("enfado", 58, None)       # hueco grande: duración normal
        self.assertEqual(d["duracion"], 24.0)

    def test_iman_a_marcadores(self):
        self.e.anadir_marcador(50)
        self.e.vista.escala = 10.0
        self.assertEqual(self.e.vista.iman(50.3), 50)

    def test_copiar_y_pegar_por_el_portapapeles(self):
        b = self.e.soltar_pose("alegria", 10, None)
        self.e.vista.elegir(b["id"])
        self.assertEqual(len(self.e.copiar()["bloques"]), 1)
        from facerig.editor_pistas import EditorPistas
        otro = EditorPistas(FondoFalso())   # «otra escena»
        otro.tiempo = 100
        nuevos = otro.pegar()
        self.assertEqual([x["inicio"] for x in nuevos], [100.0])
        self.assertEqual(nuevos[0]["pose"], "alegria")
        QtWidgets.QApplication.clipboard().setText("otra cosa")
        self.assertEqual(otro.pegar(), [])
        otro.cerrar()
        otro.deleteLater()

    def test_fundir_es_opcion(self):
        self.assertTrue(self.e.opcion("fundir"))
        self.e.poner_opcion("fundir", False)
        self.assertFalse(self.e.linea["fundir"])
        self.e.borrar_todo()
        self.assertFalse(self.e.opcion("fundir"))

    def test_bucle(self):
        b = self.e.soltar_pose("alegria", 10, None)
        self.e.vista.elegir(b["id"])
        self.assertEqual(self.e.bucle(), (10.0, 34.0))
        self.assertEqual(self.e.fondo.bucle_, (10.0, 34.0))
        self.e.bucle()
        self.assertIsNone(self.e.fondo.bucle_)
        self.e.vista.elegir(None)
        self.e.anadir_marcador(5)
        self.e.anadir_marcador(60)
        self.e.tiempo = 20
        self.assertEqual(self.e.bucle(), (5, 60))
        self.e.cerrar()
        self.assertIsNone(self.e.fondo.bucle_)

    def test_playblast(self):
        self.e.soltar_pose("alegria", 10, None)
        self.assertEqual(self.e.playblast("/tmp/y.mov"), "/tmp/y.mov")
        self.assertEqual(self.e.fondo.playblast_, ("/tmp/y.mov", (10.0, 34.0)))

    def test_cuadro_de_opciones_sin_hueco_arriba(self):
        b = self.e.soltar_pose("alegria", 10, None)
        menu = self.e.menu_bloque(b, QtCore.QPoint(10, 10))
        APP.processEvents()
        caja = menu.actions()[0].defaultWidget()
        titulo = caja.findChildren(QtWidgets.QLabel)[0]
        self.assertLess(titulo.y(), 20)
        self.assertGreaterEqual(caja.height(), caja.sizeHint().height())
        for caja_n in caja.findChildren(QtWidgets.QDoubleSpinBox):
            self.assertGreaterEqual(caja_n.sizeHint().height(), caja_n.fontMetrics().height() + 4)
        menu.close()


class Biblioteca(unittest.TestCase):
    """La lista de expresiones: rejilla compacta, pestañas y buscador."""

    def setUp(self):
        from facerig.editor_pistas import EditorPistas
        self.fondo = FondoFalso()
        self.fondo.poses = lambda: ["alegria", "enfado", "vis_A", "mi_cara"]
        self.fondo.es_propia = lambda n: n == "mi_cara"
        self.fondo.texto_pose = lambda n: {"alegria": "Alegría"}.get(n, n)
        self.e = EditorPistas(self.fondo)
        self.e.resize(1100, 400)
        self.e.show()
        APP.processEvents()

    def tearDown(self):
        self.e.cerrar()
        self.e.deleteLater()
        APP.processEvents()

    def visibles(self):
        return [self.e.lista.item(i).data(QtCore.Qt.UserRole) for i in range(self.e.lista.count())
                if not self.e.lista.item(i).isHidden()]

    def test_pestanas(self):
        self.assertEqual(self.visibles(), ["alegria", "enfado", "vis_A", "mi_cara"])
        self.e.grupos.setCurrentIndex(self.e.GRUPOS.index("boca"))
        self.assertEqual(self.visibles(), ["vis_A"])
        self.e.grupos.setCurrentIndex(self.e.GRUPOS.index("propias"))
        self.assertEqual(self.visibles(), ["mi_cara"])
        self.e.grupos.setCurrentIndex(self.e.GRUPOS.index("emociones"))
        self.assertEqual(self.visibles(), ["alegria", "enfado"])

    def test_buscador_sin_tildes_y_se_mantiene_al_refrescar(self):
        self.e.buscador.setText("ALEG")
        self.assertEqual(self.visibles(), ["alegria"])
        self.e.buscador.setText("alegría")
        self.assertEqual(self.visibles(), ["alegria"])
        self.e.refrescar_poses()
        self.assertEqual(self.visibles(), ["alegria"])
        self.e.buscador.clear()
        self.assertEqual(len(self.visibles()), 4)

    def test_rejilla_compacta(self):
        self.assertLessEqual(self.e.lista.iconSize().width(), 32)
        self.e.lista.resize(236, 300)
        APP.processEvents()
        self.e.lista.doItemsLayout()
        columnas = self.e.lista.viewport().width() // self.e.lista.gridSize().width()
        self.assertGreaterEqual(columnas, 3)
        tops = {self.e.lista.visualItemRect(self.e.lista.item(i)).top() for i in range(3)}
        self.assertEqual(len(tops), 1)   # las tres primeras en la misma fila


def _captura_falsa(carpeta, n=48, fps=24):
    """Un JSON como el del analizador: boca cerrada la primera mitad y abierta la segunda."""
    import json
    datos = {"version": 1, "video": "falso.mov", "fps": fps, "ancho": 10, "alto": 10,
             "fotogramas": [{"formas": {"jawOpen": 0.0 if i < n // 2 else 1.0}, "cabeza": [0.0, 0.0, 0.0]}
                            for i in range(n)]}
    ruta = os.path.join(carpeta, "captura.json")
    with open(ruta, "w") as f:
        json.dump(datos, f)
    return ruta


class Captura(unittest.TestCase):
    """El bloque de captura de vídeo en el editor (sin MediaPipe: con un análisis ya hecho)."""

    def setUp(self):
        import tempfile
        from facerig.editor_pistas import EditorPistas
        self.carpeta = tempfile.mkdtemp()
        self.e = EditorPistas(FondoFalso())
        self.e.resize(1100, 400)
        self.e.show()
        APP.processEvents()

    def tearDown(self):
        self.e.cerrar()
        self.e.deleteLater()
        APP.processEvents()

    def test_poner_captura_y_opciones(self):
        b = self.e.poner_captura(_captura_falsa(self.carpeta), 10, "falso.mov")
        p = pistas.bloque(self.e.linea, b["id"])[0]
        self.assertEqual(p["tipo"], "captura")
        self.assertEqual((b["inicio"], b["duracion"]), (10.0, 47.0))
        c = "C_mandibula_CTRL.translateY"
        abierta = pistas.evaluar(self.e.linea, 50, [c], {c: 0.0})[c]
        self.assertLess(abierta, -0.5)
        self.e.cambiar(lambda l: pistas.poner(l, b["id"], zonas={"mandibula": 0.5}))
        self.assertAlmostEqual(pistas.evaluar(self.e.linea, 50, [c], {c: 0.0})[c], abierta / 2.0, places=3)
        menu = self.e.menu_bloque(pistas.bloque(self.e.linea, b["id"])[1], QtCore.QPoint(10, 10))
        textos = [w.text() for w in menu.findChildren(QtWidgets.QLabel)]
        from facerig.i18n import t
        self.assertIn(t("pistas_captura_suavizado"), textos)
        self.assertIn(t("zona_boca"), textos)
        menu.close()
        self.e.deshacer()
        self.assertAlmostEqual(pistas.evaluar(self.e.linea, 50, [c], {c: 0.0})[c], abierta, places=3)

    def test_sin_analisis_no_rompe(self):
        ruta = _captura_falsa(self.carpeta)
        b = self.e.poner_captura(ruta, 0)
        os.remove(ruta)
        pistas._CAPTURAS.clear()
        c = "C_mandibula_CTRL.translateY"
        self.assertEqual(pistas.evaluar(self.e.linea, 40, [c], {c: 0.0})[c], 0.0)
        self.e.vista.repaint()
        self.assertTrue(pistas.bloque(self.e.linea, b["id"]))

    def test_video_sin_instalar_pregunta(self):
        from facerig import captura_proceso
        antes = captura_proceso.instalado
        captura_proceso.instalado = lambda: False
        self.e.confirmar = lambda *a, **k: False
        try:
            self.assertIsNone(self.e.soltar_video("/no/existe.mov", 0))
        finally:
            captura_proceso.instalado = antes
