"""Panel de expresiones: una cara dibujada con un tirador sobre cada rasgo.

Mueve los mismos canales que los controles de la cara, así que da igual animar desde aquí o
desde el visor. Clic en un tirador: selecciona el control en Maya (Mayús para añadir).
Arrastrar: mueve el control. Doble clic: lo devuelve al reposo.

Lo que solo sube y baja es un raíl; lo que va en dos ejes, una casilla con una cruz en el reposo.
Al mover un tirador se dibuja una estela desde el reposo y su casilla se tiñe. Un rombo rojo
marca los controles con clave en este fotograma (relleno) o animados (hueco). La cara dibujada
sigue a los controles: cejas, ojos, mirada, comisuras y mandíbula.

Se dibuja en un espacio de 200 × 250 (x a la derecha = +X del personaje visto de frente:
su izquierda queda a la derecha de la pantalla, como en la cámara frontal).
"""

from collections import namedtuple

from facerig import nombres, poses
from facerig.i18n import t
from facerig.qt import QtCore, QtGui, QtWidgets, posicion_local

Qt = QtCore.Qt

# tipo: "2d" (x e y), "v" (solo y), "h" (solo x). nombre/eje_x/eje_y: textos de la etiqueta. signo_y: -1 si el
# texto del eje va al revés que el canal (la mandíbula se abre bajando).
Tirador = namedtuple("Tirador", "control tipo x y ancho alto canal_x canal_y invertir_x zona nombre eje_x eje_y signo_y")
Tirador.__new__.__defaults__ = (None, None, None, 1.0)

ANCHO, ALTO = 200.0, 250.0
TX, TY, TZ = "translateX", "translateY", "translateZ"
RZ = "rotateZ"


def _par(base, tipo, x, y, ancho, alto, canal_x, canal_y, zona, invertir_r=False, nombre=None, eje_x=None,
         eje_y=None, signo_y=1.0):
    """Tiradores de los dos lados: el de la izquierda del personaje a la derecha de la pantalla."""
    return [Tirador("L_" + base, tipo, ANCHO / 2 + x, y, ancho, alto, canal_x, canal_y, False, zona, nombre, eje_x, eje_y,
                    signo_y),
            Tirador("R_" + base, tipo, ANCHO / 2 - x, y, ancho, alto, canal_x, canal_y, invertir_r, zona, nombre, eje_x,
                    eje_y, signo_y)]


TIRADORES = (
    _par("ceja_CTRL", "2d", 42, 30, 50, 22, TX, TY, "cejas", nombre="tir_ceja", eje_x="eje_lado", eje_y="eje_subir")
    + _par("ceja_CTRL", "h", 42, 13, 26, 6, RZ, None, "cejas", nombre="tir_ceja_inclinar", eje_x="eje_inclinar")
    + _par("ceja_int_CTRL", "v", 20, 55, 8, 18, None, TY, "cejas", nombre="tir_ceja_int", eje_y="eje_subir")
    + _par("ceja_med_CTRL", "v", 42, 47, 8, 18, None, TY, "cejas", nombre="tir_ceja_med", eje_y="eje_subir")
    + _par("ceja_ext_CTRL", "v", 64, 54, 8, 18, None, TY, "cejas", nombre="tir_ceja_ext", eje_y="eje_subir")
    + _par("parpado_CTRL", "v", 66, 84, 8, 22, None, TY, "ojos", nombre="tir_parpado", eje_y="eje_abrir")
    + _par("parpado_CTRL", "v", 75, 84, 8, 22, None, "parpadeo", "ojos", nombre="tir_parpadeo", eje_y="eje_cerrar")
    + _par("mejilla_CTRL", "2d", 54, 124, 24, 24, TZ, TY, "mejillas", invertir_r=True, nombre="tir_mejilla",
           eje_x="eje_hinchar", eje_y="eje_subir")
    + _par("comisura_CTRL", "2d", 40, 165, 22, 22, TX, TY, "boca", nombre="tir_comisura", eje_x="eje_estirar",
           eje_y="eje_sonrisa")
    + _par("comisura_CTRL", "v", 64, 165, 6, 18, None, TZ, "boca", nombre="tir_comisura_z", eje_y="eje_adelante")
    + _par("parpado_inf_CTRL", "v", 40, 103, 8, 12, None, TY, "ojos", nombre="tir_parpado_inf", eje_y="eje_subir")
    + _par("aleta_CTRL", "h", 25, 129, 14, 8, TX, None, "mejillas", nombre="tir_aleta", eje_x="eje_abrir")
    + _par("labio_sup_CTRL", "v", 20, 150, 8, 12, None, TY, "boca", nombre="tir_labio_sup", eje_y="eje_subir")
    + _par("labio_inf_CTRL", "v", 20, 184, 8, 12, None, TY, "boca", nombre="tir_labio_inf", eje_y="eje_subir")
    + _par("cuello_CTRL", "v", 46, 240, 8, 12, None, TY, "mandibula", nombre="tir_cuello", eje_y="eje_tensar",
           signo_y=-1.0)
    + [Tirador("C_mirada_CTRL", "2d", ANCHO / 2, 84, 30, 20, TX, TY, False, "ojos", "tir_mirada", "eje_lado", "eje_arriba"),
       Tirador("C_nariz_CTRL", "2d", ANCHO / 2, 111, 22, 14, TX, TY, False, "mejillas", "tir_nariz", "eje_lado",
               "eje_arrugar"),
       Tirador("C_labio_sup_CTRL", "v", ANCHO / 2, 149, 8, 12, None, TY, False, "boca", "tir_labio_sup", None, "eje_subir"),
       Tirador("C_labio_inf_CTRL", "v", ANCHO / 2, 185, 8, 12, None, TY, False, "boca", "tir_labio_inf", None, "eje_subir"),
       Tirador("C_mandibula_CTRL", "2d", ANCHO / 2, 212, 40, 22, TX, TY, False, "mandibula", "tir_mandibula", "eje_lado",
               "eje_abrir", -1.0),
       Tirador("C_boca_entera_CTRL", "2d", 44, 214, 28, 20, TX, TY, False, "boca", "tir_boca_entera", "eje_lado",
               "eje_subir"),
       Tirador("C_menton_CTRL", "v", 134, 214, 8, 14, None, TY, False, "mandibula", "tir_menton", None, "eje_subir"),
       Tirador("C_estirar_CTRL", "v", ANCHO / 2, 11, 8, 14, None, TY, False, "cabeza", "tir_estirar", None,
               "eje_estirar")]
)

COLOR_LADO = {"L": QtGui.QColor(64, 140, 242), "R": QtGui.QColor(242, 77, 71), "C": QtGui.QColor(242, 204, 51)}
COLOR_CLAVE = QtGui.QColor(255, 90, 95)
FONDO, SILUETA, BORDE_SILUETA, RASGO = "#2b2b2b", "#353535", "#474747", "#6a6a6a"


def espejar_valor(canal, valor):
    """Valor del control del otro lado (los del lado derecho no se escalan en negativo: X va al revés)."""
    return poses.en_espejo(canal, valor)


class PanelExpresiones(QtWidgets.QWidget):
    """Necesita un controlador con valor, poner_valor, rango, reposo, existe_control, seleccionar_control y
    estado_claves."""

    def __init__(self, controlador, parent=None):
        super(PanelExpresiones, self).__init__(parent)
        self.c = controlador
        self.setMinimumSize(200, 250)
        self.setMouseTracking(True)
        self.setToolTip(t("picker_ayuda"))
        self._arrastre = None
        self._encima = None
        self._valores = {}
        self._rangos = {}
        self._reposos = {}
        self._claves = {}
        self._existen = None
        self.clave_al_soltar = False
        self.simetria = False
        self.zona = None   # None: toda la cara; si no, solo esa zona se puede tocar
        self.temporizador = QtCore.QTimer(self)
        self.temporizador.setInterval(400)
        self.temporizador.timeout.connect(self.leer)

    # --- datos ------------------------------------------------------------------------------------

    def tiradores(self):
        if self._existen is None:
            self._existen = {h.control: bool(self.c.existe_control(h.control)) for h in TIRADORES}
        return [h for h in TIRADORES if self._existen.get(h.control)]

    def activo(self, h):
        return self.zona is None or h.zona == self.zona

    def poner_zona(self, zona):
        self.zona = zona
        if self._encima is not None and not self.activo(self._encima):
            self._encima = None
        self.update()

    def _rango(self, control, canal):
        clave = (control, canal)
        if clave not in self._rangos:
            self._rangos[clave] = self.c.rango(control, canal)
        return self._rangos[clave]

    def _reposo(self, control, canal):
        clave = (control, canal)
        if clave not in self._reposos:
            try:
                self._reposos[clave] = float(self.c.reposo(control, canal) or 0.0)
            except Exception:  # noqa: BLE001 - un canal raro no debe romper el dibujo
                self._reposos[clave] = 0.0
        return self._reposos[clave]

    def _pares(self):
        return [(h.control, canal) for h in self.tiradores() for canal in (h.canal_x, h.canal_y) if canal]

    def leer(self):
        if self._arrastre is not None:
            return
        pares = self._pares()
        nuevos = {par: self.c.valor(*par) for par in pares}
        claves = self.c.estado_claves(pares) or {}
        if nuevos != self._valores or claves != self._claves:
            self._valores = nuevos
            self._claves = claves
            self.update()

    def olvidar_rangos(self):
        self._rangos = {}
        self._reposos = {}
        self._existen = None
        self.leer()

    def showEvent(self, evento):
        self.olvidar_rangos()
        self.temporizador.start()
        super(PanelExpresiones, self).showEvent(evento)

    def hideEvent(self, evento):
        self.temporizador.stop()
        super(PanelExpresiones, self).hideEvent(evento)

    def _valor(self, control, canal, defecto=0.0):
        return self._valores.get((control, canal), defecto)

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

    def _en_caja(self, h, vx, vy):
        """Punto de la caja para unos valores de los canales (None = centro)."""
        caja = self._caja(h)
        fx = fy = 0.5
        if h.canal_x and vx is not None:
            fx = self._norm(h, h.canal_x, vx)
            if h.invertir_x:
                fx = 1.0 - fx
        if h.canal_y and vy is not None:
            fy = self._norm(h, h.canal_y, vy)
            if h.canal_y == "parpadeo":
                fy = 1.0 - fy  # cerrar el ojo es bajar
        return QtCore.QPointF(caja.left() + fx * caja.width(), caja.bottom() - fy * caja.height())

    def _punto(self, h):
        vx = self._valor(h.control, h.canal_x) if h.canal_x else None
        vy = self._valor(h.control, h.canal_y) if h.canal_y else None
        return self._en_caja(h, vx, vy)

    def _punto_reposo(self, h):
        vx = self._reposo(h.control, h.canal_x) if h.canal_x else None
        vy = self._reposo(h.control, h.canal_y) if h.canal_y else None
        return self._en_caja(h, vx, vy)

    def _tirador_en(self, pos):
        s, _, _ = self._escala()
        mejor, distancia = None, 9.0 * max(s, 1.0)
        activos = [h for h in self.tiradores() if self.activo(h)]
        for h in activos:
            p = self._punto(h)
            d = ((p.x() - pos.x()) ** 2 + (p.y() - pos.y()) ** 2) ** 0.5
            if d < distancia:
                mejor, distancia = h, d
        if mejor is None:
            for h in activos:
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

    def leaveEvent(self, evento):
        if self._encima is not None and self._arrastre is None:
            self._encima = None
            self.update()
        super(PanelExpresiones, self).leaveEvent(evento)

    def _gemelo(self, h):
        """El control del otro lado, si la simetría está puesta y existe."""
        if not self.simetria or h.control[:2] not in ("L_", "R_"):
            return None
        otro = nombres.espejo(h.control)
        return otro if self._existen and self._existen.get(otro) else None

    def mouseReleaseEvent(self, evento):
        h = self._arrastre
        self._arrastre = None
        if h is not None and self.clave_al_soltar:
            gemelo = self._gemelo(h)
            for canal in (h.canal_x, h.canal_y):
                if canal:
                    self.c.poner_valor(h.control, canal, self._valor(h.control, canal), clave=True)
                    if gemelo:
                        self.c.poner_valor(gemelo, canal, self._valor(gemelo, canal), clave=True)
        self.leer()

    def mouseDoubleClickEvent(self, evento):
        h = self._tirador_en(posicion_local(evento))
        if h is None:
            return
        gemelo = self._gemelo(h)
        for canal in (h.canal_x, h.canal_y):
            if canal:
                for control in [h.control] + ([gemelo] if gemelo else []):
                    reposo = self.c.reposo(control, canal)
                    self.c.poner_valor(control, canal, reposo, clave=self.clave_al_soltar)
                    self._valores[(control, canal)] = reposo
        self.update()

    def _mover(self, h, pos):
        caja = self._caja(h)
        gemelo = self._gemelo(h)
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
            if gemelo:
                v = espejar_valor(canal, valor)
                self._valores[(gemelo, canal)] = v
                self.c.poner_valor(gemelo, canal, v)
        self.update()

    # --- dibujo: la cara -------------------------------------------------------------------------

    def _desplaz(self, control, canal, escala):
        """Cuánto mueve un control el rasgo dibujado (en unidades de 200 × 250), de -escala a +escala."""
        if self._existen is None or not self._existen.get(control):
            return 0.0
        mn, mx = self._rango(control, canal)
        v = self._valor(control, canal, self._reposo(control, canal))
        reposo = self._reposo(control, canal)
        lado = (mx - reposo) if v >= reposo else (reposo - mn)
        return escala * (v - reposo) / max(lado, 1e-6)

    def _cara(self, p):
        """Silueta y rasgos (cejas, ojos, nariz, boca, mentón) que siguen a los controles."""
        p.setPen(QtGui.QPen(QtGui.QColor(BORDE_SILUETA), 0.8))
        p.setBrush(QtGui.QColor(SILUETA))
        abrir = max(0.0, -self._desplaz("C_mandibula_CTRL", TY, 1.0))    # 0..1
        baja = 12.0 * abrir
        silueta = QtGui.QPainterPath(QtCore.QPointF(100, 8))
        silueta.cubicTo(146, 8, 178, 36, 182, 80)
        silueta.cubicTo(184, 106, 181, 124, 176, 142)
        silueta.cubicTo(168, 186, 140, 224 + baja, 100, 238 + baja)
        silueta.cubicTo(60, 224 + baja, 32, 186, 24, 142)
        silueta.cubicTo(19, 124, 16, 106, 18, 80)
        silueta.cubicTo(22, 36, 54, 8, 100, 8)
        p.drawPath(silueta)

        lapiz = QtGui.QPen(QtGui.QColor(RASGO), 1.1)
        lapiz.setCapStyle(Qt.RoundCap)
        lapiz.setJoinStyle(Qt.RoundJoin)
        p.setPen(lapiz)
        p.setBrush(Qt.NoBrush)
        # cejas
        for lado, sg in (("L", 1), ("R", -1)):
            sube = self._desplaz(lado + "_ceja_CTRL", TY, 5.0)
            junta = self._desplaz(lado + "_ceja_CTRL", TX, 3.0) * sg
            inclina = self._desplaz(lado + "_ceja_CTRL", RZ, 4.0) * sg   # + : la punta de fuera sube
            interior = self._desplaz(lado + "_ceja_int_CTRL", TY, 3.0) - inclina
            exterior = self._desplaz(lado + "_ceja_ext_CTRL", TY, 3.0) + inclina
            ceja = QtGui.QPainterPath(QtCore.QPointF(100 + sg * 21 + junta, 56 - sube - interior))
            ceja.quadTo(100 + sg * 42 + junta, 44 - sube - self._desplaz(lado + "_ceja_med_CTRL", TY, 3.0),
                        100 + sg * 68 + junta * 0.5, 54 - sube * 0.8 - exterior)
            p.drawPath(ceja)
        # ojos: el párpado baja con el parpadeo y los iris siguen a la mirada
        mx_ = self._desplaz("C_mirada_CTRL", TX, 4.0)
        my_ = -self._desplaz("C_mirada_CTRL", TY, 3.0)
        for lado, cx in (("L", 140.0), ("R", 60.0)):
            parpadeo = self._valor(lado + "_parpado_CTRL", "parpadeo", 0.0)
            abierto = max(0.0, min(1.0, 1.0 - parpadeo + 0.25 * self._desplaz(lado + "_parpado_CTRL", TY, 1.0)))
            sube_inf = max(-1.0, min(1.0, self._desplaz(lado + "_parpado_inf_CTRL", TY, 1.0)))
            ojo = QtGui.QPainterPath(QtCore.QPointF(cx - 19, 84))
            ojo.quadTo(cx, 84 - 13 * abierto - 1, cx + 19, 84)
            ojo.quadTo(cx, 95 - 6 * sube_inf, cx - 19, 84)
            p.drawPath(ojo)
            if abierto > 0.15:
                p.save()
                p.setClipPath(ojo)
                p.setPen(Qt.NoPen)
                p.setBrush(QtGui.QColor("#4d4d4d"))
                p.drawEllipse(QtCore.QPointF(cx + mx_, 84 + my_), 5.6, 5.6)
                p.setBrush(QtGui.QColor("#262626"))
                p.drawEllipse(QtCore.QPointF(cx + mx_, 84 + my_), 2.2, 2.2)
                p.restore()
        # nariz
        arruga = self._desplaz("C_nariz_CTRL", TY, 2.0)
        aleta_l = self._desplaz("L_aleta_CTRL", TX, 2.5)
        aleta_r = -self._desplaz("R_aleta_CTRL", TX, 2.5)
        nariz = QtGui.QPainterPath(QtCore.QPointF(87 - aleta_r, 124 - arruga))
        nariz.quadTo(90 - aleta_r, 131 - arruga, 100, 131 - arruga)
        nariz.quadTo(110 + aleta_l, 131 - arruga, 113 + aleta_l, 124 - arruga)
        p.drawPath(nariz)
        # boca: comisuras (sonrisa/estirar), labios y mandíbula abierta
        # toda la boca se mueve con su control (a un lado y arriba o abajo)
        bx = self._desplaz("C_boca_entera_CTRL", TX, 6.0)
        by = -self._desplaz("C_boca_entera_CTRL", TY, 5.0)
        p.save()
        p.translate(bx, by)
        esq = {}
        for lado, sg in (("L", 1), ("R", -1)):
            esq[lado] = QtCore.QPointF(100 + sg * (38 + self._desplaz(lado + "_comisura_CTRL", TX, 5.0) * sg),
                                       164 - self._desplaz(lado + "_comisura_CTRL", TY, 6.0) + 0.5 * baja)
        sup = 160 - self._desplaz("C_labio_sup_CTRL", TY, 3.0)
        inf = 168 + baja - self._desplaz("C_labio_inf_CTRL", TY, 3.0)
        sup_l, sup_r = (sup - self._desplaz(lado + "_labio_sup_CTRL", TY, 3.0) for lado in ("L", "R"))
        inf_l, inf_r = (inf - self._desplaz(lado + "_labio_inf_CTRL", TY, 3.0) for lado in ("L", "R"))
        r, l_ = esq["R"], esq["L"]
        labio_sup = QtGui.QPainterPath(r)
        labio_sup.quadTo(80, sup_r - 2, 92, sup - 1)
        labio_sup.quadTo(100, sup + 1, 108, sup - 1)
        labio_sup.quadTo(120, sup_l - 2, l_.x(), l_.y())
        p.drawPath(labio_sup)
        if abrir > 0.05:
            hueco = QtGui.QPainterPath(r)
            hueco.quadTo(100, sup + 6, l_.x(), l_.y())
            hueco.quadTo(100, inf + 2, r.x(), r.y())
            p.save()
            p.setBrush(QtGui.QColor("#232323"))
            p.drawPath(hueco)
            p.restore()
        else:
            raya = QtGui.QPainterPath(r)
            raya.quadTo(100, sup + 9, l_.x(), l_.y())
            p.drawPath(raya)
        labio_inf = QtGui.QPainterPath(r)
        labio_inf.quadTo(82, inf_r + 12, 100, inf + 8)
        labio_inf.quadTo(118, inf_l + 12, l_.x(), l_.y())
        p.drawPath(labio_inf)
        p.restore()
        lapiz.setColor(QtGui.QColor(90, 90, 90))
        p.setPen(lapiz)
        menton = QtGui.QPainterPath(QtCore.QPointF(86, 226 + baja))
        menton.quadTo(100, 232 + baja, 114, 226 + baja)
        p.drawPath(menton)

    # --- dibujo: los tiradores -------------------------------------------------------------------

    def _movido(self, h):
        for canal in (h.canal_x, h.canal_y):
            if canal and abs(self._valor(h.control, canal, self._reposo(h.control, canal))
                             - self._reposo(h.control, canal)) > 1e-3:
                return True
        return False

    def _dibujar_tirador(self, p, h, s):
        color = COLOR_LADO.get(h.control[0], COLOR_LADO["C"])
        caja = self._caja(h)
        punto = self._punto(h)
        reposo = self._punto_reposo(h)
        movido = self._movido(h)
        p.setOpacity(1.0 if self.activo(h) else 0.25)
        if h.tipo == "v":
            x = caja.center().x()
            lapiz = QtGui.QPen(QtGui.QColor("#4b4b4b"), 2.2 * s)
            lapiz.setCapStyle(Qt.RoundCap)
            p.setPen(lapiz)
            p.drawLine(QtCore.QPointF(x, caja.top()), QtCore.QPointF(x, caja.bottom()))
            p.setPen(QtGui.QPen(QtGui.QColor("#666666"), 0.6 * s))
            p.drawLine(QtCore.QPointF(x - 2.6 * s, reposo.y()), QtCore.QPointF(x + 2.6 * s, reposo.y()))
            radio = 3.4
        elif h.tipo == "h":
            y = caja.center().y()
            lapiz = QtGui.QPen(QtGui.QColor("#4b4b4b"), 2.2 * s)
            lapiz.setCapStyle(Qt.RoundCap)
            p.setPen(lapiz)
            p.drawLine(QtCore.QPointF(caja.left(), y), QtCore.QPointF(caja.right(), y))
            p.setPen(QtGui.QPen(QtGui.QColor("#666666"), 0.6 * s))
            p.drawLine(QtCore.QPointF(reposo.x(), y - 2.6 * s), QtCore.QPointF(reposo.x(), y + 2.6 * s))
            radio = 3.4
        else:
            if movido:
                borde = QtGui.QColor(color)
                borde.setAlpha(150)
                fondo = QtGui.QColor(color)
                fondo.setAlpha(30)
            else:
                borde, fondo = QtGui.QColor("#474747"), QtGui.QColor(38, 38, 38, 190)
            p.setPen(QtGui.QPen(borde, 0.6 * s))
            p.setBrush(fondo)
            p.drawRoundedRect(caja, 3 * s, 3 * s)
            p.setPen(QtGui.QPen(QtGui.QColor("#5a5a5a"), 0.6 * s))
            p.drawLine(QtCore.QPointF(reposo.x() - 3 * s, reposo.y()), QtCore.QPointF(reposo.x() + 3 * s, reposo.y()))
            p.drawLine(QtCore.QPointF(reposo.x(), reposo.y() - 3 * s), QtCore.QPointF(reposo.x(), reposo.y() + 3 * s))
            radio = 4.0
        if movido:
            estela = QtGui.QColor(color)
            estela.setAlpha(180)
            lapiz = QtGui.QPen(estela, 1.0 * s, Qt.DashLine)
            p.setPen(lapiz)
            p.drawLine(reposo, punto)
        encima = h is self._encima or h is self._arrastre
        if encima:
            halo = QtGui.QColor(color)
            halo.setAlpha(64)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawEllipse(punto, (radio + 4.0) * s, (radio + 4.0) * s)
            radio += 1.0
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 190), 0.8 * s))
        p.setBrush(color)
        p.drawEllipse(punto, radio * s, radio * s)
        estado = self._claves.get(h.control)
        if estado:
            k = 2.2 * s
            c = QtCore.QPointF(punto.x() + (radio + 1.2) * s, punto.y() - (radio + 1.2) * s)
            rombo = QtGui.QPolygonF([QtCore.QPointF(c.x(), c.y() - k), QtCore.QPointF(c.x() + k, c.y()),
                                     QtCore.QPointF(c.x(), c.y() + k), QtCore.QPointF(c.x() - k, c.y())])
            if estado == "clave":
                p.setPen(Qt.NoPen)
                p.setBrush(COLOR_CLAVE)
            else:
                p.setPen(QtGui.QPen(COLOR_CLAVE, 0.8 * s))
                p.setBrush(QtGui.QColor(FONDO))
            p.drawPolygon(rombo)
        p.setOpacity(1.0)

    def texto_etiqueta(self, h):
        """Nombre del control y sus valores, como sale al pasar el ratón."""
        nombre = t(h.nombre) if h.nombre else h.control
        if h.control[:2] in ("L_", "R_"):
            nombre = "{} {}".format(nombre, t("lado_corto_" + h.control[0]))
        lineas = [nombre]
        for canal, eje, signo in ((h.canal_y, h.eje_y, h.signo_y), (h.canal_x, h.eje_x, 1.0)):
            if canal:
                v = signo * (self._valor(h.control, canal) - self._reposo(h.control, canal))
                lineas.append("{} {}".format(t(eje) if eje else canal, "{:.2f}".format(v).replace(".", t("coma_decimal"))))
        return lineas

    def _etiqueta(self, p, h, s):
        lineas = self.texto_etiqueta(h)
        fuente = QtGui.QFont(self.font())
        fuente.setPixelSize(int(max(11, 5.6 * s)))
        p.setFont(fuente)
        medida = QtGui.QFontMetricsF(fuente)
        ancho = max(medida.horizontalAdvance(x) for x in lineas) + 12
        alto = medida.height() * len(lineas) + 8
        punto = self._punto(h)
        x = punto.x() + 10 * s
        y = punto.y() + 8 * s
        if x + ancho > self.width() - 2:
            x = punto.x() - 10 * s - ancho
        if y + alto > self.height() - 2:
            y = punto.y() - 8 * s - alto
        caja = QtCore.QRectF(max(2.0, x), max(2.0, y), ancho, alto)
        p.setPen(QtGui.QPen(QtGui.QColor("#555555"), 1.0))
        p.setBrush(QtGui.QColor(29, 29, 29, 235))
        p.drawRoundedRect(caja, 4, 4)
        for i, linea in enumerate(lineas):
            fuente.setBold(i == 0)
            p.setFont(fuente)
            p.setPen(QtGui.QColor("#f0f0f0" if i == 0 else "#c8c8c8"))
            p.drawText(QtCore.QPointF(caja.left() + 6, caja.top() + 4 + medida.ascent() + i * medida.height()), linea)

    def paintEvent(self, evento):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QtGui.QColor(FONDO))
        tiradores = self.tiradores()
        s, ox, oy = self._escala()
        p.save()
        p.translate(ox, oy)
        p.scale(s, s)
        self._cara(p)
        p.restore()
        if not tiradores:  # el aviso, en una franja oscura abajo para que no se monte sobre la cara
            franja = QtCore.QRectF(self.rect()).adjusted(8, 0, -8, -8)
            franja.setTop(franja.bottom() - 2.6 * self.fontMetrics().height())
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(20, 20, 22, 225))
            p.drawRoundedRect(franja, 8, 8)
            p.setPen(QtGui.QColor("#b8babf"))
            p.drawText(franja.adjusted(8, 0, -8, 0), Qt.AlignCenter | Qt.TextWordWrap, t("picker_vacio"))
            p.end()
            return
        # primero los apagados (fuera de la zona), luego los activos; el que está bajo el ratón, el último
        orden = sorted(tiradores, key=lambda h: (self.activo(h), h is self._encima or h is self._arrastre))
        for h in orden:
            self._dibujar_tirador(p, h, s)
        h = self._arrastre or self._encima
        if h is not None:
            self._etiqueta(p, h, s)
        p.end()
