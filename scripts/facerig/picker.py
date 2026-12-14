"""Panel de expresiones: una consola de mezclas con un tirador por control, ordenada por zonas.

Mueve los mismos canales que los controles de la cara, así que da igual animar desde aquí o
desde el visor. Clic en un tirador: selecciona el control en Maya (Mayús para añadir).
Arrastrar: mueve el control. Doble clic: lo devuelve al reposo.

No hay cara dibujada: cada zona (cejas, ojos, nariz y mejillas, boca, mandíbula) es una tarjeta,
de arriba abajo como en el rostro, con tres columnas: el lado R a la izquierda, el centro y el lado L
a la derecha (como en la cámara frontal). Lo que va en dos ejes es una casilla hundida con una cruz en
el reposo; lo que va en uno, un deslizador. Cada uno lleva su nombre corto debajo. Al mover un tirador
se dibuja una estela desde el reposo y su casilla se tiñe; la tarjeta de la zona elegida se enciende en
cobre. Un rombo rojo marca los controles con clave en este fotograma (relleno) o animados (hueco).

Se dibuja en un espacio de 240 × 379 que se escala al panel.
"""

from collections import namedtuple

from facerig import nombres, poses
from facerig.estilo import (ACENTO, ACENTO_CLARO, APAGADO, ELEVADA_ABAJO, ELEVADA_ARRIBA, FILO_CLARO,
                            FILO_OSCURO, FONDO, HUNDIDA, TENUE)
from facerig.i18n import t
from facerig.qt import QtCore, QtGui, QtWidgets, posicion_exacta, posicion_local

Qt = QtCore.Qt

# tipo: "2d" (x e y), "v" (solo y), "h" (solo x). nombre/eje_x/eje_y: textos de la etiqueta. signo_y: -1 si el
# texto del eje va al revés que el canal (la mandíbula se abre bajando). corto: nombre bajo el tirador.
Tirador = namedtuple("Tirador", "control tipo x y ancho alto canal_x canal_y invertir_x zona nombre eje_x eje_y signo_y "
                                "corto")
Tirador.__new__.__defaults__ = (None, None, None, 1.0, None)

ANCHO, ALTO = 240.0, 379.0
TX, TY, TZ = "translateX", "translateY", "translateZ"
RZ = "rotateZ"

# tarjetas de la consola: (zona que la enciende, texto del título, y, alto)
# (cada una deja arriba una franja de 17 para su título: ningún tirador entra en ella)
TARJETAS = (("cejas", "zona_cejas", 14, 81), ("ojos", "zona_ojos", 103, 61),
            ("mejillas", "con_nariz_mejillas", 172, 61), ("boca", "zona_boca", 241, 65),
            ("mandibula", "zona_mandibula", 314, 61))
COLUMNAS = (("con_lado_R", 42), ("con_centro", 120), ("con_lado_L", 198))


def _par(base, tipo, x, y, ancho, alto, canal_x, canal_y, zona, invertir_r=False, nombre=None, eje_x=None,
         eje_y=None, signo_y=1.0, corto=None):
    """Tiradores de los dos lados: el de la izquierda del personaje (L) a la derecha de la pantalla."""
    return [Tirador("L_" + base, tipo, ANCHO / 2 + x, y, ancho, alto, canal_x, canal_y, False, zona, nombre, eje_x, eje_y,
                    signo_y, corto),
            Tirador("R_" + base, tipo, ANCHO / 2 - x, y, ancho, alto, canal_x, canal_y, invertir_r, zona, nombre, eje_x,
                    eje_y, signo_y, corto)]


TIRADORES = (
    # cejas
    _par("ceja_CTRL", "2d", 97, 45, 30, 24, TX, TY, "cejas", nombre="tir_ceja", eje_x="eje_lado", eje_y="eje_subir",
         corto="con_ceja")
    + _par("ceja_CTRL", "h", 97, 75, 30, 6, RZ, None, "cejas", nombre="tir_ceja_inclinar", eje_x="eje_inclinar",
           corto="con_inclinar")
    + _par("ceja_int_CTRL", "v", 44, 45, 8, 24, None, TY, "cejas", nombre="tir_ceja_int", eje_y="eje_subir",
           corto="con_int")
    + _par("ceja_med_CTRL", "v", 58, 45, 8, 24, None, TY, "cejas", nombre="tir_ceja_med", eje_y="eje_subir",
           corto="con_med")
    + _par("ceja_ext_CTRL", "v", 72, 45, 8, 24, None, TY, "cejas", nombre="tir_ceja_ext", eje_y="eje_subir",
           corto="con_ext")
    # ojos
    + _par("parpado_inf_CTRL", "v", 52, 134, 8, 24, None, TY, "ojos", nombre="tir_parpado_inf", eje_y="eje_subir",
           corto="con_inf")
    + _par("parpado_CTRL", "v", 70, 134, 8, 24, None, TY, "ojos", nombre="tir_parpado", eje_y="eje_abrir",
           corto="con_abrir")
    + _par("parpado_CTRL", "v", 88, 134, 8, 24, None, "parpadeo", "ojos", nombre="tir_parpadeo", eje_y="eje_cerrar",
           corto="con_parpadeo")
    # nariz y mejillas
    + _par("aleta_CTRL", "h", 54, 203, 22, 6, TX, None, "mejillas", nombre="tir_aleta", eje_x="eje_abrir",
           corto="con_aleta")
    + _par("mejilla_CTRL", "2d", 88, 203, 30, 24, TZ, TY, "mejillas", invertir_r=True, nombre="tir_mejilla",
           eje_x="eje_hinchar", eje_y="eje_subir", corto="con_mejilla")
    # boca (la casilla de la comisura, la primera de sus dos)
    + _par("labio_inf_CTRL", "v", 46, 274, 8, 26, None, TY, "boca", nombre="tir_labio_inf", eje_y="eje_subir",
           corto="con_inf")
    + _par("labio_sup_CTRL", "v", 59, 274, 8, 26, None, TY, "boca", nombre="tir_labio_sup", eje_y="eje_subir",
           corto="con_sup")
    + _par("comisura_CTRL", "2d", 96, 274, 30, 26, TX, TY, "boca", nombre="tir_comisura", eje_x="eje_estirar",
           eje_y="eje_sonrisa", corto="con_comisura")
    + _par("comisura_CTRL", "v", 72, 274, 8, 26, None, TZ, "boca", nombre="tir_comisura_z", eje_y="eje_adelante",
           corto="con_z")
    # mandíbula
    + _par("cuello_CTRL", "v", 82, 345, 8, 24, None, TY, "mandibula", nombre="tir_cuello", eje_y="eje_tensar",
           signo_y=-1.0, corto="con_cuello")
    + [Tirador("C_estirar_CTRL", "v", ANCHO / 2, 45, 8, 24, None, TY, False, "cabeza", "tir_estirar", None,
               "eje_estirar", 1.0, "con_estirar"),
       Tirador("C_mirada_CTRL", "2d", ANCHO / 2, 134, 46, 24, TX, TY, False, "ojos", "tir_mirada", "eje_lado",
               "eje_arriba", 1.0, "con_mirada"),
       Tirador("C_nariz_CTRL", "2d", ANCHO / 2 - 12, 203, 26, 24, TX, TY, False, "mejillas", "tir_nariz", "eje_lado",
               "eje_arrugar", 1.0, "con_nariz"),
       Tirador("C_punta_nariz_CTRL", "2d", ANCHO / 2 + 14, 203, 20, 24, TX, TY, False, "mejillas", "tir_punta_nariz",
               "eje_lado", "eje_arriba", 1.0, "con_punta"),
       Tirador("C_labio_sup_CTRL", "v", 96, 274, 8, 26, None, TY, False, "boca", "tir_labio_sup", None, "eje_subir",
               1.0, "con_sup"),
       Tirador("C_labio_inf_CTRL", "v", 110, 274, 8, 26, None, TY, False, "boca", "tir_labio_inf", None, "eje_subir",
               1.0, "con_inf"),
       Tirador("C_boca_entera_CTRL", "2d", 136, 274, 28, 26, TX, TY, False, "boca", "tir_boca_entera", "eje_lado",
               "eje_subir", 1.0, "con_boca"),
       Tirador("C_mandibula_CTRL", "2d", 112, 345, 50, 24, TX, TY, False, "mandibula", "tir_mandibula", "eje_lado",
               "eje_abrir", -1.0, "con_mandibula"),
       Tirador("C_menton_CTRL", "v", 150, 345, 8, 24, None, TY, False, "mandibula", "tir_menton", None, "eje_subir",
               1.0, "con_menton")]
)

COLOR_LADO = {"L": QtGui.QColor(64, 140, 242), "R": QtGui.QColor(242, 77, 71), "C": QtGui.QColor(242, 204, 51)}
COLOR_CLAVE = QtGui.QColor(255, 90, 95)
CARRIL = "#2c2e32"   # la cruz de las casillas


def espejar_valor(canal, valor):
    """Valor del control del otro lado (los del lado derecho no se escalan en negativo: X va al revés)."""
    return poses.en_espejo(canal, valor)


class PanelExpresiones(QtWidgets.QWidget):
    """Necesita un controlador con valor, poner_valor, rango, reposo, existe_control, seleccionar_control y
    estado_claves."""

    def __init__(self, controlador, parent=None):
        super(PanelExpresiones, self).__init__(parent)
        self.c = controlador
        self.setMinimumSize(200, 300)
        self.ancho_maximo = None   # ancho a partir del cual la consola deja de crecer (heightForWidth)
        pol = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        pol.setHeightForWidth(True)
        self.setSizePolicy(pol)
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

    def sizeHint(self):
        return QtCore.QSize(320, int(320 * ALTO / ANCHO))

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, ancho):
        """Alto que deja la consola a su tamaño con este ancho (las tarjetas no se estiran)."""
        if self.ancho_maximo:
            ancho = min(ancho, self.ancho_maximo)
        return max(self.minimumHeight(), int(ancho * ALTO / ANCHO))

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
        if self._existen is not None and not any(self._existen.values()):
            # sin rig todavía (o el panel se abrió antes de construirlo): volver a mirar en cada lectura
            self._existen = None
            self._rangos, self._reposos = {}, {}
            if self.tiradores():
                self.update()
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
        oy = min((self.height() - ALTO * s) / 2.0, 4.0)   # arriba del todo si sobra alto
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
            self._mover(h, posicion_exacta(evento))

    def mouseMoveEvent(self, evento):
        pos = posicion_local(evento)
        if self._arrastre is not None:
            self._mover(self._arrastre, posicion_exacta(evento))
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

    # --- dibujo: la consola ----------------------------------------------------------------------

    def _tarjeta_encendida(self, zona):
        return self.zona is None or self.zona == zona

    def _consola(self, p):
        """Las tarjetas de cada zona, en relieve (en el espacio de 240 × 344)."""
        for zona, _, y, alto in TARJETAS:
            caja = QtCore.QRectF(4, y, ANCHO - 8, alto)
            p.setOpacity(1.0 if self._tarjeta_encendida(zona) else 0.45)
            sombra = QtGui.QColor(0, 0, 0, 110)
            p.setPen(Qt.NoPen)
            p.setBrush(sombra)
            p.drawRoundedRect(caja.translated(0, 1.4), 6, 6)
            degradado = QtGui.QLinearGradient(caja.topLeft(), caja.bottomLeft())
            degradado.setColorAt(0.0, QtGui.QColor(ELEVADA_ARRIBA))
            degradado.setColorAt(1.0, QtGui.QColor(ELEVADA_ABAJO))
            elegida = self.zona == zona
            p.setPen(QtGui.QPen(QtGui.QColor(ACENTO if elegida else FILO_OSCURO), 0.9 if elegida else 0.6))
            p.setBrush(QtGui.QBrush(degradado))
            p.drawRoundedRect(caja, 6, 6)
            if not elegida:  # filo de luz arriba
                p.setPen(QtGui.QPen(QtGui.QColor(FILO_CLARO), 0.5))
                p.drawLine(QtCore.QPointF(caja.left() + 6, caja.top() + 0.6), QtCore.QPointF(caja.right() - 6, caja.top() + 0.6))
        p.setOpacity(1.0)

    def _textos(self, p, s, ox, oy, tiradores):
        """Columnas, títulos de las tarjetas y el nombre corto de cada tirador (en píxeles, para que se lean)."""
        fuente = QtGui.QFont(self.font())
        fuente.setPixelSize(int(max(9, round(4.4 * s))))
        p.setFont(fuente)
        medida = QtGui.QFontMetricsF(fuente)
        for clave, x in COLUMNAS:
            p.setPen(QtGui.QColor(TENUE))
            p.drawText(QtCore.QRectF(ox + (x - 40) * s, oy, 80 * s, 12 * s), Qt.AlignCenter, t(clave))
        titulo = QtGui.QFont(fuente)
        titulo.setBold(True)
        titulo.setLetterSpacing(QtGui.QFont.PercentageSpacing, 110)
        p.setFont(titulo)
        for zona, clave, y, _ in TARJETAS:
            p.setOpacity(1.0 if self._tarjeta_encendida(zona) else 0.45)
            p.setPen(QtGui.QColor(ACENTO_CLARO if self.zona == zona else APAGADO))
            p.drawText(QtCore.QPointF(ox + 10 * s, oy + (y + 4) * s + medida.ascent()), t(clave).upper())
        p.setFont(fuente)
        # nombres cortos: primero las casillas; uno que pisaría a otro nombre, a un tirador o se saldría de su
        # tarjeta no se pone (al pasar el ratón sale igual el nombre completo)
        tarjetas = {zona: QtCore.QRectF(ox + 6 * s, oy + y * s, (ANCHO - 12) * s, alto * s)
                    for zona, _, y, alto in TARJETAS}
        tarjetas["cabeza"] = tarjetas["cejas"]
        ocupado = [(h, self._caja(h).adjusted(-1, -1, 1, 1)) for h in tiradores]
        ocupado += [(h, QtCore.QRectF(self._punto(h).x() - 5 * s, self._punto(h).y() - 5 * s, 10 * s, 10 * s))
                    for h in tiradores]
        puestos = []
        for h in sorted(tiradores, key=lambda h: h.tipo != "2d"):
            if not h.corto:
                continue
            caja = self._caja(h)
            texto = t(h.corto)
            ancho = medida.horizontalAdvance(texto) + 2
            sitio = QtCore.QRectF(caja.center().x() - ancho / 2, caja.bottom() + 1.5 * s, ancho, medida.height())
            punto = self._punto(h)   # si su propio tirador está abajo del todo, el nombre baja con él
            propio = QtCore.QRectF(punto.x() - 4.6 * s, punto.y() - 4.6 * s, 9.2 * s, 9.2 * s)
            if sitio.intersects(propio):
                sitio.moveTop(propio.bottom() + 0.5 * s)
            borde = tarjetas.get(h.zona)
            if borde is not None:
                if sitio.left() < borde.left():
                    sitio.moveLeft(borde.left())
                if sitio.right() > borde.right():
                    sitio.moveRight(borde.right())
                if not borde.contains(sitio):
                    continue
            if any(sitio.intersects(r) for r in puestos) or any(sitio.intersects(r) for o, r in ocupado if o is not h):
                continue
            puestos.append(sitio.adjusted(-2, 0, 2, 0))
            p.setOpacity(1.0 if self.activo(h) else 0.35)
            p.setPen(QtGui.QColor(TENUE if self._movido(h) else APAGADO))
            p.drawText(sitio, Qt.AlignHCenter | Qt.AlignTop, texto)
        p.setOpacity(1.0)

    # --- dibujo: los tiradores -------------------------------------------------------------------

    def _movido(self, h):
        for canal in (h.canal_x, h.canal_y):
            if canal and abs(self._valor(h.control, canal, self._reposo(h.control, canal))
                             - self._reposo(h.control, canal)) > 1e-3:
                return True
        return False

    def _surco(self, p, caja, s):
        """El surco hundido de un deslizador: oscuro, con un filo de luz debajo."""
        r = min(caja.width(), caja.height()) / 2.0
        p.setPen(QtGui.QPen(QtGui.QColor(FILO_CLARO), 0.5 * s))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(caja.translated(0, 0.5 * s), r, r)
        p.setPen(QtGui.QPen(QtGui.QColor(FILO_OSCURO), 0.5 * s))
        p.setBrush(QtGui.QColor(HUNDIDA))
        p.drawRoundedRect(caja, r, r)

    def _dibujar_tirador(self, p, h, s):
        color = COLOR_LADO.get(h.control[0], COLOR_LADO["C"])
        caja = self._caja(h)
        punto = self._punto(h)
        reposo = self._punto_reposo(h)
        movido = self._movido(h)
        p.setOpacity(1.0 if self.activo(h) else 0.25)
        if h.tipo == "v":
            x = caja.center().x()
            self._surco(p, QtCore.QRectF(x - 2.3 * s, caja.top(), 4.6 * s, caja.height()), s)
            p.setPen(QtGui.QPen(QtGui.QColor("#666666"), 0.6 * s))
            p.drawLine(QtCore.QPointF(x - 2.6 * s, reposo.y()), QtCore.QPointF(x + 2.6 * s, reposo.y()))
            radio = 3.4
        elif h.tipo == "h":
            y = caja.center().y()
            self._surco(p, QtCore.QRectF(caja.left(), y - 2.3 * s, caja.width(), 4.6 * s), s)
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
                borde, fondo = QtGui.QColor(FILO_OSCURO), QtGui.QColor(HUNDIDA)
            p.setPen(QtGui.QPen(borde, 0.6 * s))
            p.setBrush(QtGui.QColor(HUNDIDA))
            p.drawRoundedRect(caja, 3 * s, 3 * s)
            if movido:
                p.setBrush(fondo)
                p.drawRoundedRect(caja, 3 * s, 3 * s)
            p.setPen(QtGui.QPen(QtGui.QColor(CARRIL), 0.6 * s))  # cruz de lado a lado por el reposo
            p.drawLine(QtCore.QPointF(caja.left() + 2 * s, reposo.y()), QtCore.QPointF(caja.right() - 2 * s, reposo.y()))
            p.drawLine(QtCore.QPointF(reposo.x(), caja.top() + 2 * s), QtCore.QPointF(reposo.x(), caja.bottom() - 2 * s))
            p.setPen(QtGui.QPen(QtGui.QColor("#5a5c61"), 0.6 * s))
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
        tiradores = self.tiradores()
        s, ox, oy = self._escala()
        p.save()
        p.translate(ox, oy)
        p.scale(s, s)
        self._consola(p)
        p.restore()
        if not tiradores:  # el aviso, en una franja oscura abajo, sobre las tarjetas vacías
            franja = QtCore.QRectF(self.rect()).adjusted(8, 0, -8, -8)
            franja.setTop(franja.bottom() - 2.6 * self.fontMetrics().height())
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(20, 20, 22, 225))
            p.drawRoundedRect(franja, 8, 8)
            p.setPen(QtGui.QColor("#b8babf"))
            p.drawText(franja.adjusted(8, 0, -8, 0), Qt.AlignCenter | Qt.TextWordWrap, t("picker_vacio"))
            p.end()
            return
        self._textos(p, s, ox, oy, tiradores)
        # primero los apagados (fuera de la zona), luego los activos; el que está bajo el ratón, el último
        orden = sorted(tiradores, key=lambda h: (self.activo(h), h is self._encima or h is self._arrastre))
        for h in orden:
            self._dibujar_tirador(p, h, s)
        h = self._arrastre or self._encima
        if h is not None:
            self._etiqueta(p, h, s)
        p.end()
