"""Panel de expresiones: la cara dibujada con deslizadores 2D sobre cada control.

Mueve los mismos canales que los controles de la cara, así que da igual animar desde aquí o
desde el visor. Clic en un tirador: selecciona el control en Maya (Mayús para añadir).
Arrastrar: mueve el control. Doble clic: lo devuelve al reposo.

Se dibuja en un espacio de 200 × 250 (x a la derecha = +X del personaje visto de frente:
su izquierda queda a la derecha de la pantalla, como en la cámara frontal).
"""

from collections import namedtuple

from facerig.i18n import t
from facerig.qt import QtCore, QtGui, QtWidgets, posicion_local

Qt = QtCore.Qt

# tipo: "2d" (x e y), "v" (solo y), "h" (solo x)
Tirador = namedtuple("Tirador", "control tipo x y ancho alto canal_x canal_y invertir_x zona")

ANCHO, ALTO = 200.0, 250.0
TX, TY, TZ = "translateX", "translateY", "translateZ"


def _par(base, tipo, x, y, ancho, alto, canal_x, canal_y, zona, invertir_r=False):
    """Tiradores de los dos lados: el de la izquierda del personaje a la derecha de la pantalla."""
    return [Tirador("L_" + base, tipo, ANCHO / 2 + x, y, ancho, alto, canal_x, canal_y, False, zona),
            Tirador("R_" + base, tipo, ANCHO / 2 - x, y, ancho, alto, canal_x, canal_y, invertir_r, zona)]


TIRADORES = (
    _par("ceja_CTRL", "2d", 42, 52, 46, 26, TX, TY, "cejas")
    + _par("ceja_int_CTRL", "v", 18, 30, 8, 18, None, TY, "cejas")
    + _par("ceja_med_CTRL", "v", 42, 26, 8, 18, None, TY, "cejas")
    + _par("ceja_ext_CTRL", "v", 66, 30, 8, 18, None, TY, "cejas")
    + _par("parpado_CTRL", "v", 42, 86, 8, 20, None, TY, "ojos")
    + _par("parpado_CTRL", "v", 56, 86, 8, 20, None, "parpadeo", "ojos")
    + _par("mejilla_CTRL", "2d", 52, 130, 26, 26, TZ, TY, "mejillas", invertir_r=True)
    + _par("comisura_CTRL", "2d", 36, 176, 24, 24, TX, TY, "boca")
    + [Tirador("C_mirada_CTRL", "2d", ANCHO / 2, 86, 40, 22, TX, TY, False, "ojos"),
       Tirador("C_nariz_CTRL", "2d", ANCHO / 2, 128, 24, 18, TX, TY, False, "mejillas"),
       Tirador("C_labio_sup_CTRL", "v", ANCHO / 2, 166, 8, 14, None, TY, False, "boca"),
       Tirador("C_labio_inf_CTRL", "v", ANCHO / 2, 190, 8, 14, None, TY, False, "boca"),
       Tirador("C_mandibula_CTRL", "2d", ANCHO / 2, 226, 40, 24, TX, TY, False, "mandibula")]
)

COLOR_LADO = {"L": QtGui.QColor(64, 140, 242), "R": QtGui.QColor(242, 77, 71), "C": QtGui.QColor(242, 204, 51)}


class PanelExpresiones(QtWidgets.QWidget):
    """Necesita un controlador con valor, poner_valor, rango, existe_control y seleccionar_control."""

    def __init__(self, controlador, parent=None):
        super(PanelExpresiones, self).__init__(parent)
        self.c = controlador
        self.setMinimumSize(200, 250)
        self.setMouseTracking(True)
        self.setToolTip(t("picker_ayuda"))
        self._arrastre = None   # (tirador, inicio_raton, inicio_valores)
        self._encima = None
        self._valores = {}
        self._rangos = {}
        self.clave_al_soltar = False
        self.temporizador = QtCore.QTimer(self)
        self.temporizador.setInterval(400)
        self.temporizador.timeout.connect(self.leer)

    # --- datos ------------------------------------------------------------------------------------

    def tiradores(self):
        return [h for h in TIRADORES if self.c.existe_control(h.control)]

    def _rango(self, control, canal):
        clave = (control, canal)
        if clave not in self._rangos:
            self._rangos[clave] = self.c.rango(control, canal)
        return self._rangos[clave]

    def leer(self):
        if self._arrastre is not None:
            return
        nuevos = {}
        for h in self.tiradores():
            for canal in (h.canal_x, h.canal_y):
                if canal:
                    nuevos[(h.control, canal)] = self.c.valor(h.control, canal)
        if nuevos != self._valores:
            self._valores = nuevos
            self.update()

    def olvidar_rangos(self):
        self._rangos = {}
        self.leer()

    def showEvent(self, evento):
        self.olvidar_rangos()
        self.temporizador.start()
        super(PanelExpresiones, self).showEvent(evento)

    def hideEvent(self, evento):
        self.temporizador.stop()
        super(PanelExpresiones, self).hideEvent(evento)

    # --- geometría ---------------------------------------------------------------------------------

    def _escala(self):
        s = min(self.width() / ANCHO, self.height() / ALTO)
        ox = (self.width() - ANCHO * s) / 2.0
        oy = (self.height() - ALTO * s) / 2.0
        return s, ox, oy

    def _caja(self, h):
        s, ox, oy = self._escala()
        return QtCore.QRectF(ox + (h.x - h.ancho / 2.0) * s, oy + (h.y - h.alto / 2.0) * s, h.ancho * s, h.alto * s)

    def _norm(self, h, canal, valor):
        mn, mx = self._rango(h.control, canal)
        if mx - mn < 1e-9:
            return 0.5
        return min(max((valor - mn) / (mx - mn), 0.0), 1.0)

    def _punto(self, h):
        caja = self._caja(h)
        fx = fy = 0.5
        if h.canal_x:
            fx = self._norm(h, h.canal_x, self._valores.get((h.control, h.canal_x), 0.0))
            if h.invertir_x:
                fx = 1.0 - fx
        if h.canal_y:
            fy = self._norm(h, h.canal_y, self._valores.get((h.control, h.canal_y), 0.0))
            if h.canal_y == "parpadeo":
                fy = 1.0 - fy  # cerrar el ojo es bajar
        return QtCore.QPointF(caja.left() + fx * caja.width(), caja.bottom() - fy * caja.height())

    def _tirador_en(self, pos):
        s, _, _ = self._escala()
        mejor, distancia = None, 9.0 * max(s, 1.0)
        for h in self.tiradores():
            p = self._punto(h)
            d = ((p.x() - pos.x()) ** 2 + (p.y() - pos.y()) ** 2) ** 0.5
            if d < distancia:
                mejor, distancia = h, d
        if mejor is None:
            for h in self.tiradores():
                if self._caja(h).contains(QtCore.QPointF(pos)):
                    return h
        return mejor

    # --- ratón -------------------------------------------------------------------------------------

    def mousePressEvent(self, evento):
        h = self._tirador_en(posicion_local(evento))
        if h is None:
            return
        anadir = bool(evento.modifiers() & Qt.ShiftModifier)
        self.c.seleccionar_control(h.control, anadir)
        if evento.button() == Qt.LeftButton:
            self._arrastre = h
            self._mover(h, posicion_local(evento))

    def mouseMoveEvent(self, evento):
        pos = posicion_local(evento)
        if self._arrastre is not None:
            self._mover(self._arrastre, pos)
            return
        h = self._tirador_en(pos)
        if h is not self._encima:
            self._encima = h
            self.setCursor(Qt.PointingHandCursor if h else Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, evento):
        h = self._arrastre
        self._arrastre = None
        if h is not None and self.clave_al_soltar:
            for canal in (h.canal_x, h.canal_y):
                if canal:
                    self.c.poner_valor(h.control, canal, self._valores.get((h.control, canal), 0.0), clave=True)

    def mouseDoubleClickEvent(self, evento):
        h = self._tirador_en(posicion_local(evento))
        if h is None:
            return
        for canal in (h.canal_x, h.canal_y):
            if canal:
                reposo = self.c.reposo(h.control, canal)
                self.c.poner_valor(h.control, canal, reposo, clave=self.clave_al_soltar)
                self._valores[(h.control, canal)] = reposo
        self.update()

    def _mover(self, h, pos):
        caja = self._caja(h)
        for canal, eje in ((h.canal_x, "x"), (h.canal_y, "y")):
            if not canal:
                continue
            if eje == "x":
                f = (pos.x() - caja.left()) / max(caja.width(), 1e-6)
                if h.invertir_x:
                    f = 1.0 - f
            else:
                f = (caja.bottom() - pos.y()) / max(caja.height(), 1e-6)
                if canal == "parpadeo":
                    f = 1.0 - f
            f = min(max(f, 0.0), 1.0)
            mn, mx = self._rango(h.control, canal)
            valor = mn + f * (mx - mn)
            self._valores[(h.control, canal)] = valor
            self.c.poner_valor(h.control, canal, valor)
        self.update()

    # --- dibujo ------------------------------------------------------------------------------------

    def paintEvent(self, evento):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QtGui.QColor("#2f2f2f"))
        s, ox, oy = self._escala()
        cara = QtCore.QRectF(ox + 22 * s, oy + 8 * s, (ANCHO - 44) * s, (ALTO - 16) * s)
        p.setPen(QtGui.QPen(QtGui.QColor("#5a5a5a"), 1.2))
        p.setBrush(QtGui.QColor("#383838"))
        p.drawEllipse(cara)
        tiradores = self.tiradores()
        if not tiradores:
            p.setPen(QtGui.QColor("#9c9c9c"))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, t("picker_vacio"))
            p.end()
            return
        for h in tiradores:
            caja = self._caja(h)
            lado = h.control[0]
            color = COLOR_LADO.get(lado, COLOR_LADO["C"])
            p.setPen(QtGui.QPen(QtGui.QColor("#4f4f4f"), 1.0))
            p.setBrush(QtGui.QColor(30, 30, 30, 120))
            p.drawRoundedRect(caja, 3 * s, 3 * s)
            punto = self._punto(h)
            radio = 4.2 * s if h is self._encima or h is self._arrastre else 3.4 * s
            p.setPen(QtGui.QPen(color.lighter(130), 1.0))
            p.setBrush(color)
            p.drawEllipse(punto, radio, radio)
        p.end()
