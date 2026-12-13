"""Sabotaje del editor de pistas: Maya a veces borra por dentro trozos de la ventana (un menú, una casilla...) y
el editor seguía usándolos. Aquí se borra a propósito cada trozo, uno a uno, y se comprueba que:

* soltar una expresión y los atajos siguen animando la cara (la vista previa se aplica);
* ningún fallo sale sin control (se enseña en la banda roja y queda para el diagnóstico).
"""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from facerig.qt import destruir, sigue_vivo  # noqa: E402
from test_editor_pistas import APP, FondoFalso, esperar  # noqa: E402,F401


def _editor():
    from facerig.editor_pistas import EditorPistas
    e = EditorPistas(FondoFalso())
    e.resize(1100, 400)
    e.show()
    e.confirmar = lambda *a: True
    e.pedir_texto = lambda *a, **k: "x"
    APP.processEvents()
    return e


def _piezas(e):
    """Los trozos de la ventana que el editor guarda para usarlos después (``self.algo``): son los que, si Maya los
    borra por dentro, rompen el editor (el «already deleted» del menú «Línea»). Menos la línea de tiempo (sin ella no
    hay nada que hacer) y los relojes."""
    piezas = []
    for nombre, valor in sorted(vars(e).items()):
        if isinstance(valor, (QtWidgets.QWidget, QtGui.QAction)) and valor is not e.vista and not isinstance(
                valor, QtCore.QTimer):
            piezas.append(nombre)
    return piezas


def _soltar(e, nombre, f):
    """Soltar una expresión en la línea de tiempo como lo haría el ratón (pasa por dropEvent)."""
    datos = QtCore.QMimeData()
    datos.setData("application/x-facerig-pose", QtCore.QByteArray(nombre.encode("utf-8")))
    pos = QtCore.QPointF(e.vista.x_de(f), e.vista.filas()[0][1] + 10)
    ev = QtGui.QDropEvent(pos, QtCore.Qt.CopyAction, datos, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    e.vista.dropEvent(ev)


class Sabotaje(unittest.TestCase):

    def test_borrar_cada_trozo(self):
        base = _editor()
        piezas = _piezas(base)
        base.cerrar()
        destruir(base)
        self.assertGreater(len(piezas), 10)
        malos = []
        for nombre in piezas:
            e = _editor()
            objetivo = getattr(e, nombre, None)
            if os.environ.get("SABOTAJE_DETALLE"):
                print("sabotaje:", nombre, flush=True)
            destruir(objetivo)
            previas = e.fondo.previas
            try:
                _soltar(e, "alegria", 10)
                esperar()
                e._seguro(e.parpadeo_automatico)
                e._seguro(e.deshacer)
                e._seguro(e.rehacer)
                esperar()
                bloques_antes, previas_antes = sum(len(p["bloques"]) for p in e.linea["pistas"]), e.fondo.previas
                creadas = len(e.fondo.creadas)
                e.crear_animacion()
                if len(e.fondo.creadas) <= creadas:
                    malos.append("{}: Crear animación no crea la capa".format(nombre))
                e.quitar_capa()
                e.borrar_todo()
                if any(p["bloques"] for p in e.linea["pistas"]):
                    malos.append("{}: Borrar todo no borra".format(nombre))
                if [x for x in getattr(e, "_errores", []) if "already deleted" not in x]:
                    malos.append("{}: fallo interno: {}".format(nombre, e._errores[-1].strip().splitlines()[-1]))
            except Exception as error:  # noqa: BLE001
                malos.append("{}: se escapa {!r}".format(nombre, error))
            else:
                if bloques_antes == 0 or previas_antes <= previas:
                    malos.append("{}: la cara no se anima (bloques {}, vistas previas {})".format(
                        nombre, bloques_antes, previas_antes - previas))
            e.cerrar()
            destruir(e)
            APP.processEvents()
        self.assertEqual(malos, [])

    def test_ventana_rota_se_dice(self):
        e = _editor()
        destruir(e.deslizador)
        e.soltar_pose("alegria", 10, None)
        e.vista.elegir(e.linea["pistas"][0]["bloques"][0]["id"])
        esperar()
        self.assertFalse(e.banda_error.isHidden())
        self.assertIn("cierra y abre", e.texto_error.text())
        e.cerrar()
        destruir(e)

    def test_aviso_en_una_linea(self):
        e = _editor()
        e.resize(600, 400)
        APP.processEvents()
        largo = "palabra " * 80
        e._decir(largo)
        self.assertEqual(e.aviso.text(), largo)
        self.assertLess(len(QtWidgets.QLabel.text(e.aviso)), len(largo))
        self.assertEqual(e.aviso.toolTip(), largo)
        self.assertLessEqual(e.aviso.sizeHint().height(), e.aviso.fontMetrics().height() + 8)
        e.cerrar()
        destruir(e)

    def test_un_fallo_se_ve(self):
        e = _editor()
        e.fondo.vista_previa = lambda linea: 1 / 0
        e.soltar_pose("alegria", 10, None)
        esperar()
        self.assertFalse(e.banda_error.isHidden())
        self.assertIn("ZeroDivisionError", e.texto_error.text())
        texto = e.mostrar_diagnostico()
        self.assertIn("bloques: 1", texto)
        self.assertIn("ZeroDivisionError", texto)
        self.assertEqual(QtWidgets.QApplication.clipboard().text(), texto)
        e._caja_diagnostico.close()
        e.cerrar()
        destruir(e)


if __name__ == "__main__":
    unittest.main()
