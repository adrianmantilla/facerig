"""El editor de pistas del modo Animar: una línea de tiempo con pistas (toda la cara o una zona, parpadeo y audio)
a la que se arrastran expresiones de la biblioteca y archivos de sonido.

* Arrastrar un bloque lo mueve (también a otra pista del mismo tipo); arrastrar sus bordes lo estira o lo comprime.
* Dos bloques de pistas distintas que se solapan hacen la transición solos durante el solape.
* Nada de esto pone claves: se ve en el visor (vista previa) y «Crear animación» lo pasa a claves en una capa aparte.
  Borrar un bloque lo quita también de lo que se ve.
* Atajos: Supr borra, C corta en el cursor de tiempo, Ctrl+D duplica, Ctrl+Z / Ctrl+Mayús+Z deshacen y rehacen,
  + y - acercan y alejan, espacio reproduce.

La parte de Maya va en un «fondo» (``FondoMaya``): así el editor se puede probar sin Maya con uno falso.
"""

import math
import os

from facerig import estilo, miniaturas, pistas
from facerig.i18n import t
from facerig.qt import QtCore, QtGui, QtWidgets, posicion_local

Qt = QtCore.Qt
MIME_POSE = "application/x-facerig-pose"
CABECERA = 128         # ancho de la columna con el nombre de cada pista
REGLA = 24             # alto de la regla de fotogramas
ALTO_PISTA = {"expresion": 46, "parpadeo": 30, "audio": 52}
BORDE = 6              # píxeles en los que se agarra el borde de un bloque para estirarlo
IMAN = 6               # píxeles a los que un borde se pega a otro, al cursor o a un fotograma entero
COLORES = {None: "#c8683c", "boca": "#d0794f", "ojos": "#4f8fd0", "cejas": "#8f6fd0", "mejillas": "#4fb08f",
           "mandibula": "#b0904f", "parpadeo": "#5a9fd8", "audio": "#6f8f6f"}


class FondoMaya(object):
    """Lo que el editor necesita de Maya y de FaceRig."""

    def __init__(self, controlador):
        from facerig import pistas_maya
        self.c = controlador
        self.pm = pistas_maya
        self._canales = None
        self._ajenos = None   # canales que mueve otra cosa (una curva del usuario sin vista previa encima)

    def poses(self):
        return self.c.poses()

    def pose(self, nombre):
        return self.c.biblioteca.pose(nombre)

    def texto_pose(self, nombre):
        return nombre if self.c.es_propia(nombre) else t("pose_" + nombre)

    def fps(self):
        return self.pm.fps()

    def leer(self):
        return self.pm.leer()

    def guardar(self, linea):
        self.pm.guardar(linea)

    def _datos(self):
        if self._canales is None:
            self._canales = self.pm.canales()
        return self._canales

    def defectos(self):
        return self._datos()[1]

    def retoques(self, linea, bloque_id, t_, tolerancia=1e-4):
        """``{canal: valor}`` de los canales del bloque que se han movido en el visor (con los tiradores o el
        picker) y ya no dan lo que calcula la línea en ``t_``."""
        from maya import cmds
        lista, defectos, limites = self._datos()
        if self._ajenos is None:
            self._ajenos = self.pm.ajenos(lista)
        claves = [k for k in pistas.canales_de(linea, bloque_id, lista) if k not in self._ajenos]
        esperado = pistas.evaluar(linea, t_, claves, defectos, limites)
        cambios = {}
        for k in claves:
            try:
                v = cmds.getAttr(k)
            except (RuntimeError, ValueError):
                continue
            if abs(v - esperado[k]) > tolerancia:
                cambios[k] = v
        return cambios

    def vista_previa(self, linea):
        self.pm.vista_previa(linea, self._datos())
        self._ajenos = None
        self.pm.poner_audio(linea)

    def quitar_vista_previa(self):
        self.pm.quitar_vista_previa()
        self._canales = None

    def crear_animacion(self, linea):
        self._canales = None
        return self.pm.crear_animacion(linea)

    def capas(self):
        return self.pm.capas()

    def quitar_capa(self, capa):
        self.pm.quitar_capa(capa)

    def poner_rango(self, linea):
        self.pm.poner_rango(linea)

    def tiempo(self):
        from maya import cmds
        return cmds.currentTime(query=True)

    def poner_tiempo(self, t_):
        from maya import cmds
        cmds.currentTime(t_, edit=True)

    def reproducir(self):
        from maya import cmds
        cmds.play(state=not cmds.play(query=True, state=True))

    def es_audio(self, ruta):
        return self.pm.es_audio(ruta)

    def duracion_audio(self, ruta):
        return self.pm.duracion_audio(ruta)

    def picos(self, ruta):
        return self.pm.picos(ruta)


def _texto_pista(p):
    if p["nombre"]:
        return p["nombre"]
    if p["tipo"] == "expresion":
        return t("pista_cara") if p["zona"] is None else t("zona_" + p["zona"])
    return t("pista_" + p["tipo"])


class LineaTiempo(QtWidgets.QWidget):
    """Las pistas dibujadas, con la regla y el cursor de tiempo."""

    seleccion_cambiada = QtCore.Signal()

    def __init__(self, editor):
        super(LineaTiempo, self).__init__(editor)
        self.editor = editor
        self.escala = 6.0          # píxeles por fotograma
        self.origen = 0.0          # fotograma a la izquierda
        self.desp_y = 0.0          # píxeles que se han bajado las pistas (la regla se queda arriba)
        self.seleccion = None      # id del bloque elegido
        self._arrastre = None
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumHeight(REGLA + 60)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

    # --- geometría -------------------------------------------------------------------------------------------

    @property
    def linea(self):
        return self.editor.linea

    def x_de(self, f):
        return CABECERA + (f - self.origen) * self.escala

    def f_de(self, x):
        return self.origen + (x - CABECERA) / self.escala

    def filas(self):
        """``[(pista, y, alto)]`` (y en la ventana: ya con el desplazamiento vertical)."""
        y = REGLA - self.desp_y
        salida = []
        for p in self.linea["pistas"]:
            alto = ALTO_PISTA[p["tipo"]]
            salida.append((p, y, alto))
            y += alto
        return salida

    def alto_pistas(self):
        return sum(ALTO_PISTA[p["tipo"]] for p in self.linea["pistas"])

    def desp_maximo(self):
        return max(0.0, self.alto_pistas() - (self.height() - REGLA))

    def poner_desp(self, y):
        self.desp_y = min(max(float(y), 0.0), self.desp_maximo())
        self.update()
        self.editor.sincronizar_barras()

    def poner_origen(self, f):
        self.origen = max(float(f), -10.0)
        self.update()
        self.editor.sincronizar_barras()

    def resizeEvent(self, e):
        super(LineaTiempo, self).resizeEvent(e)
        self.poner_desp(self.desp_y)

    def sizeHint(self):
        return QtCore.QSize(800, REGLA + self.alto_pistas() + 8)

    def rect_bloque(self, b, y, alto):
        x0, x1 = self.x_de(b["inicio"]), self.x_de(pistas.fin(b))
        return QtCore.QRectF(x0, y + 3, max(x1 - x0, 2.0), alto - 6)

    def fila_en(self, y):
        if y < REGLA:
            return None
        for p, y0, alto in self.filas():
            if y0 <= y < y0 + alto:
                return p, y0, alto
        return None

    def bloque_en(self, pos):
        """``(pista, bloque, parte)``: parte es «inicio», «fin» (un borde) o «cuerpo»."""
        fila = self.fila_en(pos.y())
        if fila is None or pos.x() < CABECERA:
            return None
        p, y, alto = fila
        for b in p["bloques"]:
            r = self.rect_bloque(b, y, alto)
            if r.left() - BORDE <= pos.x() <= r.right() + BORDE:
                if abs(pos.x() - r.left()) <= BORDE and r.width() > 2 * BORDE:
                    return p, b, "inicio"
                if abs(pos.x() - r.right()) <= BORDE and r.width() > 2 * BORDE:
                    return p, b, "fin"
                if r.left() <= pos.x() <= r.right():
                    return p, b, "cuerpo"
        return None

    def iman(self, f, ignorar=None):
        """El fotograma ``f`` pegado a un borde de otro bloque o al cursor si queda a menos de IMAN píxeles; si no,
        al fotograma entero."""
        cerca = [self.editor.tiempo]
        for p in self.linea["pistas"]:
            for b in p["bloques"]:
                if b["id"] != ignorar:
                    cerca.extend((b["inicio"], pistas.fin(b)))
        mejor = min(cerca, key=lambda c: abs(c - f)) if cerca else None
        if mejor is not None and abs(mejor - f) * self.escala <= IMAN:
            return mejor
        return float(round(f))

    # --- dibujo ----------------------------------------------------------------------------------------------

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        ancho = self.width()
        p.fillRect(self.rect(), QtGui.QColor(estilo.HUNDIDA))
        p.save()
        p.setClipRect(QtCore.QRectF(0, REGLA, ancho, self.height() - REGLA))
        for pista, y, alto in self.filas():
            if y + alto < REGLA or y > self.height():
                continue
            fondo = QtGui.QColor(estilo.FONDO if pista["tipo"] == "expresion" else estilo.ELEVADA_ABAJO)
            p.fillRect(QtCore.QRectF(0, y, ancho, alto - 1), fondo)
            p.setPen(QtGui.QColor(estilo.FILO_OSCURO))
            p.drawLine(0, y + alto - 1, ancho, y + alto - 1)
            for b in pista["bloques"]:
                self._bloque(p, pista, b, y, alto)
            self._cabecera(p, pista, y, alto)
        p.restore()
        self._regla(p, ancho)
        # cursor de tiempo
        x = self.x_de(self.editor.tiempo)
        if x >= CABECERA:
            p.setPen(QtGui.QPen(QtGui.QColor(estilo.ERROR), 1.5))
            p.drawLine(QtCore.QPointF(x, 0), QtCore.QPointF(x, self.height()))
        p.end()

    def _regla(self, p, ancho):
        p.fillRect(QtCore.QRectF(0, 0, ancho, REGLA), QtGui.QColor(estilo.ELEVADA_ARRIBA))
        fps = self.linea["fps"]
        paso = 1
        for c in (1, 2, 5, 10, 12, 24, 48, 120, 240):
            if c * self.escala >= 40:
                paso = c
                break
        else:
            paso = 480
        p.setPen(QtGui.QColor(estilo.TENUE))
        f = math.floor(self.origen / paso) * paso
        while self.x_de(f) < ancho:
            x = self.x_de(f)
            if x >= CABECERA:
                p.drawLine(QtCore.QPointF(x, REGLA - 6), QtCore.QPointF(x, REGLA))
                texto = "{:g}".format(f)
                if paso >= fps and f % fps == 0:
                    texto = "{:g}s".format(f / fps)
                p.drawText(QtCore.QPointF(x + 3, REGLA - 8), texto)
            f += paso

    def _cabecera(self, p, pista, y, alto):
        p.fillRect(QtCore.QRectF(0, y, CABECERA, alto - 1), QtGui.QColor(estilo.ELEVADA_ARRIBA))
        color = QtGui.QColor(COLORES.get(pista["zona"] if pista["tipo"] == "expresion" else pista["tipo"],
                                         estilo.ACENTO))
        p.fillRect(QtCore.QRectF(0, y, 4, alto - 1), color)
        p.setPen(QtGui.QColor(estilo.TEXTO))
        p.drawText(QtCore.QRectF(10, y, CABECERA - 56, alto - 1), Qt.AlignVCenter | Qt.AlignLeft,
                   _texto_pista(pista))
        for i, (clave, letra) in enumerate((("silencio", "M"), ("solo", "S"))):
            r = self._boton_cabecera(y, alto, i)
            activo = pista.get(clave)
            p.setPen(QtGui.QColor(estilo.FILO_CLARO))
            p.setBrush(QtGui.QColor(estilo.AVISO if activo and clave == "solo" else
                                    (estilo.ERROR if activo else estilo.HUNDIDA)))
            p.drawRoundedRect(r, 3, 3)
            p.setPen(QtGui.QColor(estilo.FONDO if activo else estilo.TENUE))
            p.drawText(r, Qt.AlignCenter, letra)

    @staticmethod
    def _boton_cabecera(y, alto, i):
        return QtCore.QRectF(CABECERA - 44 + i * 21, y + (alto - 18) / 2.0, 18, 18)

    def _bloque(self, p, pista, b, y, alto):
        r = self.rect_bloque(b, y, alto)
        if r.right() < CABECERA:
            return
        clave = pista["zona"] if pista["tipo"] == "expresion" else pista["tipo"]
        color = QtGui.QColor(COLORES.get(clave, estilo.ACENTO))
        apagado = pista.get("silencio")
        if apagado:
            color.setAlpha(90)
        p.save()
        p.setClipRect(QtCore.QRectF(CABECERA, REGLA, self.width() - CABECERA, self.height() - REGLA))
        p.setPen(QtGui.QPen(QtGui.QColor(estilo.TEXTO), 2) if b["id"] == self.seleccion else
                 QtGui.QPen(color.darker(160), 1))
        p.setBrush(color.darker(115))
        p.drawRoundedRect(r, 5, 5)
        if b["tipo"] == "expresion":
            # entrada y salida suaves: rampas más claras
            claro = QtGui.QColor(color)
            claro.setAlpha(110)
            p.setPen(Qt.NoPen)
            p.setBrush(claro)
            e, s = b["entrada"] * self.escala, b["salida"] * self.escala
            p.drawPolygon(QtGui.QPolygonF([r.bottomLeft(), QtCore.QPointF(r.left() + e, r.top()),
                                           QtCore.QPointF(r.left() + e, r.bottom())]))
            p.drawPolygon(QtGui.QPolygonF([r.bottomRight(), QtCore.QPointF(r.right() - s, r.top()),
                                           QtCore.QPointF(r.right() - s, r.bottom())]))
            icono = self.editor.icono(b["pose"])
            x_texto = r.left() + 6
            if icono is not None and r.width() > 60:
                lado = r.height() - 8
                p.drawPixmap(QtCore.QRectF(r.left() + 4, r.top() + 4, lado, lado), icono, QtCore.QRectF(icono.rect()))
                x_texto += lado + 4
            texto = self.editor.texto_pose(b["pose"])
            if b.get("intensidad", 1.0) != 1.0:
                texto += " · {:.0f} %".format(100 * b["intensidad"])
            if b.get("espejo"):
                texto += " · ⇋"
            if b.get("retocada"):
                texto += " · ✎"
            p.setPen(QtGui.QColor(estilo.TEXTO))
            p.drawText(QtCore.QRectF(x_texto, r.top(), r.right() - x_texto - 4, r.height()),
                       Qt.AlignVCenter | Qt.AlignLeft, texto)
        elif b["tipo"] == "audio":
            picos = self.editor.picos(b["ruta"])
            if picos:
                p.setPen(QtGui.QPen(QtGui.QColor(estilo.TEXTO), 1))
                medio = r.center().y()
                n = len(picos)
                for i in range(int(r.width())):
                    v = picos[min(n - 1, int(i * n / max(r.width(), 1.0)))]
                    h = v * (r.height() / 2.0 - 3)
                    p.drawLine(QtCore.QPointF(r.left() + i, medio - h), QtCore.QPointF(r.left() + i, medio + h))
            p.setPen(QtGui.QColor(estilo.TEXTO))
            p.drawText(r.adjusted(6, 2, -4, 0), Qt.AlignTop | Qt.AlignLeft, os.path.basename(b["ruta"]))
        p.restore()

    # --- ratón -----------------------------------------------------------------------------------------------

    def mousePressEvent(self, e):
        pos = posicion_local(e)
        self.setFocus()
        if pos.y() < REGLA:
            self._arrastre = {"modo": "tiempo"}
            self.editor.poner_tiempo(max(self.f_de(pos.x()), 0.0) if pos.x() >= CABECERA else self.editor.tiempo)
            return
        fila = self.fila_en(pos.y())
        if fila is not None and pos.x() < CABECERA:
            p, y, alto = fila
            for i, clave in enumerate(("silencio", "solo")):
                if self._boton_cabecera(y, alto, i).contains(pos):
                    self.editor.cambiar(lambda l, p=p, clave=clave: pistas.pista(l, p["id"]).__setitem__(
                        clave, not pistas.pista(l, p["id"]).get(clave)))
                    return
            if e.button() == Qt.RightButton:
                self.editor.menu_pista(p, self.mapToGlobal(QtCore.QPointF(pos).toPoint()))
            return
        cosa = self.bloque_en(pos)
        if cosa is None:
            self.elegir(None)
            return
        p, b, parte = cosa
        self.elegir(b["id"])
        if e.button() == Qt.RightButton:
            self.editor.menu_bloque(b, self.mapToGlobal(QtCore.QPointF(pos).toPoint()))
            return
        self._arrastre = {"modo": parte, "id": b["id"], "x0": pos.x(), "inicio": b["inicio"], "fin": pistas.fin(b),
                          "antes": pistas.a_texto(self.linea), "movido": False}

    def mouseMoveEvent(self, e):
        pos = posicion_local(e)
        a = self._arrastre
        if a is None:
            cosa = self.bloque_en(pos)
            self.setCursor(Qt.SizeHorCursor if cosa and cosa[2] != "cuerpo" else
                           (Qt.OpenHandCursor if cosa else Qt.ArrowCursor))
            return
        if a["modo"] == "tiempo":
            self.editor.poner_tiempo(max(self.f_de(pos.x()), 0.0))
            return
        df = (pos.x() - a["x0"]) / self.escala
        if not a["movido"] and abs(pos.x() - a["x0"]) < 3:
            return
        a["movido"] = True
        if a["modo"] == "cuerpo":
            nuevo = self.iman(a["inicio"] + df, a["id"])
            fin_iman = self.iman(a["fin"] + df, a["id"])
            if abs(fin_iman - (a["fin"] + df)) < abs(nuevo - (a["inicio"] + df)):
                nuevo = fin_iman - (a["fin"] - a["inicio"])
            fila = self.fila_en(pos.y())
            destino = fila[0]["id"] if fila else None
            pistas.mover(self.linea, a["id"], max(nuevo, 0.0), destino)
        else:
            base = a["inicio"] if a["modo"] == "inicio" else a["fin"]
            pistas.estirar(self.linea, a["id"], a["modo"], self.iman(base + df, a["id"]))
        self.editor.al_cambiar(guardar=False)

    def mouseReleaseEvent(self, e):
        a, self._arrastre = self._arrastre, None
        if a and a.get("movido"):
            self.editor.apuntar_deshacer(a["antes"])
            self.editor.al_cambiar()
        elif a and a["modo"] != "tiempo" and e.button() == Qt.LeftButton:
            # un clic sin arrastrar: las opciones del bloque
            try:
                b = pistas.bloque(self.linea, a["id"])[1]
            except KeyError:
                return
            self.editor.menu_bloque(b, self.mapToGlobal(QtCore.QPointF(posicion_local(e)).toPoint()))

    def mouseDoubleClickEvent(self, e):
        cosa = self.bloque_en(posicion_local(e))
        if cosa is not None and cosa[1]["tipo"] == "expresion":
            self.editor.poner_tiempo(cosa[1]["inicio"] + cosa[1]["duracion"] / 2.0)

    def wheelEvent(self, e):
        """Rueda: arriba y abajo entre pistas; a los lados (o con Mayús), por el tiempo; con Cmd/Ctrl o Alt, zoom
        (en el Mac, Alt vuelve horizontal la rueda: se mira el eje que traiga)."""
        d = e.angleDelta()
        if not d.x() and not d.y():
            d = e.pixelDelta()
        mods = e.modifiers()
        if mods & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier):
            v = d.y() if abs(d.y()) >= abs(d.x()) else d.x()
            if v:
                self.editor.zoom(1.0 + min(abs(v), 240) / 800.0 if v > 0 else 1.0 / (1.0 + min(abs(v), 240) / 800.0),
                                 posicion_local(e).x())
        elif mods & Qt.ShiftModifier:
            self.poner_origen(self.origen - (d.y() or d.x()) / 120.0 * 40 / self.escala)
        else:
            if d.x():
                self.poner_origen(self.origen - d.x() / 120.0 * 40 / self.escala)
            if d.y():
                self.poner_desp(self.desp_y - d.y() / 120.0 * 30)
        e.accept()

    def event(self, e):
        # pellizco del trackpad: zoom
        if e.type() == QtCore.QEvent.NativeGesture:
            try:
                tipo = e.gestureType()
                if tipo == Qt.ZoomNativeGesture:
                    self.editor.zoom(1.0 + e.value(), posicion_local(e).x())
                    return True
            except AttributeError:
                pass
        return super(LineaTiempo, self).event(e)

    def elegir(self, bloque_id):
        if bloque_id != self.seleccion:
            self.seleccion = bloque_id
            self.seleccion_cambiada.emit()
        self.update()

    # --- soltar expresiones y sonido -------------------------------------------------------------------------

    def dragEnterEvent(self, e):
        m = e.mimeData()
        if m.hasFormat(MIME_POSE) or any(self.editor.es_audio(u.toLocalFile()) for u in m.urls()):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        e.acceptProposedAction()

    def dropEvent(self, e):
        pos = posicion_local(e)
        f = max(self.iman(self.f_de(pos.x())), 0.0)
        fila = self.fila_en(pos.y())
        m = e.mimeData()
        if m.hasFormat(MIME_POSE):
            nombre = bytes(m.data(MIME_POSE)).decode("utf-8")
            self.editor.soltar_pose(nombre, f, fila[0]["id"] if fila else None)
        else:
            for u in m.urls():
                ruta = u.toLocalFile()
                if self.editor.es_audio(ruta):
                    self.editor.soltar_audio(ruta, f)
        e.acceptProposedAction()


class ListaPoses(QtWidgets.QListWidget):
    """La biblioteca de expresiones, de la que se arrastran a las pistas."""

    def __init__(self, parent=None):
        super(ListaPoses, self).__init__(parent)
        self.setViewMode(QtWidgets.QListView.IconMode)
        self.setResizeMode(QtWidgets.QListView.Adjust)
        self.setMovement(QtWidgets.QListView.Static)
        self.setIconSize(QtCore.QSize(40, 40))
        self.setGridSize(QtCore.QSize(84, 70))
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragOnly)

    def mimeTypes(self):
        return [MIME_POSE]

    def mimeData(self, items):
        datos = QtCore.QMimeData()
        if items:
            datos.setData(MIME_POSE, QtCore.QByteArray(items[0].data(Qt.UserRole).encode("utf-8")))
        return datos


class EditorPistas(QtWidgets.QWidget):
    """El editor entero: biblioteca, barra, pistas y las propiedades del bloque elegido."""

    def __init__(self, fondo, parent=None):
        super(EditorPistas, self).__init__(parent)
        self.fondo = fondo
        self.linea = fondo.leer()
        self.tiempo = 1.0
        self._deshacer, self._rehacer = [], []
        self._iconos, self._picos = {}, {}
        estilo.aplicar(self, "FaceRigPistas")
        self.setMinimumSize(560, 260)

        capa = QtWidgets.QVBoxLayout(self)
        capa.setContentsMargins(8, 6, 8, 6)
        capa.setSpacing(6)
        capa.addWidget(self._barra())

        division = QtWidgets.QSplitter(Qt.Horizontal)
        izquierda = QtWidgets.QWidget()
        capa_izq = QtWidgets.QVBoxLayout(izquierda)
        capa_izq.setContentsMargins(0, 0, 0, 0)
        capa_izq.addWidget(estilo.etiqueta(t("pistas_biblioteca"), "tenue"))
        self.lista = ListaPoses()
        self.lista.itemDoubleClicked.connect(lambda item: self.soltar_pose(item.data(Qt.UserRole), self.tiempo, None))
        capa_izq.addWidget(self.lista, 1)
        division.addWidget(izquierda)
        derecha = QtWidgets.QWidget()
        capa_der = QtWidgets.QVBoxLayout(derecha)
        capa_der.setContentsMargins(0, 0, 0, 0)
        self.vista = LineaTiempo(self)
        self.vista.seleccion_cambiada.connect(self._leer_propiedades)
        rejilla = QtWidgets.QGridLayout()
        rejilla.setContentsMargins(0, 0, 0, 0)
        rejilla.setSpacing(0)
        self.barra_v = QtWidgets.QScrollBar(Qt.Vertical)
        self.barra_h = QtWidgets.QScrollBar(Qt.Horizontal)
        self.barra_v.valueChanged.connect(lambda v: self.vista.poner_desp(v) if v != int(self.vista.desp_y) else None)
        self.barra_h.valueChanged.connect(self._barra_h_movida)
        rejilla.addWidget(self.vista, 0, 0)
        rejilla.addWidget(self.barra_v, 0, 1)
        rejilla.addWidget(self.barra_h, 1, 0)
        capa_der.addLayout(rejilla, 1)
        capa_der.addWidget(self._propiedades())
        division.addWidget(derecha)
        division.setStretchFactor(1, 4)
        division.setSizes([190, 700])
        capa.addWidget(division, 1)
        self.aviso = estilo.etiqueta(t("pistas_ayuda"), "tenue", ajuste=True)
        capa.addWidget(self.aviso)

        self._temporizador = QtCore.QTimer(self)
        self._temporizador.setSingleShot(True)
        self._temporizador.setInterval(150)
        self._temporizador.timeout.connect(self._aplicar)
        self._reloj = QtCore.QTimer(self)
        self._reloj.setInterval(80)
        self._reloj.timeout.connect(self._mirar_tiempo)
        self._reloj.start()
        self._atajos()
        self.refrescar_poses()
        self._leer_propiedades()
        self._aplicar()

    # --- piezas de la ventana --------------------------------------------------------------------------------

    def _barra(self):
        barra = QtWidgets.QWidget()
        fila = QtWidgets.QHBoxLayout(barra)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(6)
        anadir = QtWidgets.QToolButton()
        anadir.setText(t("pistas_anadir"))
        anadir.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        menu = QtWidgets.QMenu(anadir)
        for zona in pistas.ZONAS:
            texto = t("pista_cara") if zona is None else t("zona_" + zona)
            menu.addAction(texto, lambda z=zona: self.cambiar(lambda l: pistas.anadir_pista(l, "expresion", z)))
        menu.addSeparator()
        menu.addAction(t("pista_parpadeo"), lambda: self.cambiar(lambda l: pistas.anadir_pista(l, "parpadeo")))
        menu.addAction(t("pista_audio"), lambda: self.cambiar(lambda l: pistas.anadir_pista(l, "audio")))
        anadir.setMenu(menu)
        fila.addWidget(anadir)
        for texto, accion, ayuda in ((t("pistas_parpadeo_auto"), self.parpadeo_automatico, t("pistas_parpadeo_ayuda")),
                                     (t("pistas_cortar"), self.cortar, t("pistas_cortar_ayuda")),
                                     (t("pistas_duplicar"), self.duplicar, None),
                                     (t("pistas_borrar"), self.borrar, None),
                                     (t("pistas_rango"), lambda: self.fondo.poner_rango(self.linea),
                                      t("pistas_rango_ayuda"))):
            b = QtWidgets.QPushButton(texto)
            if ayuda:
                b.setToolTip(ayuda)
            b.clicked.connect(lambda *_, a=accion: a())
            fila.addWidget(b)
        fila.addSpacing(8)
        for texto, accion, ayuda in (("−", lambda: self.zoom(0.8), t("pistas_alejar")),
                                     ("+", lambda: self.zoom(1.25), t("pistas_acercar")),
                                     (t("pistas_ver_todo"), self.ver_todo, t("pistas_ver_todo_ayuda"))):
            b = QtWidgets.QPushButton(texto)
            b.setToolTip(ayuda)
            if len(texto) == 1:
                b.setFixedWidth(28)
            b.clicked.connect(lambda *_, a=accion: a())
            fila.addWidget(b)
        fila.addSpacing(8)
        self.retocar = QtWidgets.QCheckBox(t("pistas_retocar"))
        self.retocar.setToolTip(t("pistas_retocar_ayuda"))
        self.retocar.toggled.connect(lambda v: self.aviso.setText(t("pistas_retocar_ayuda") if v else t("pistas_ayuda")))
        fila.addWidget(self.retocar)
        fila.addStretch(1)
        self.boton_quitar = QtWidgets.QPushButton(t("pistas_quitar_capa"))
        self.boton_quitar.setToolTip(t("pistas_quitar_capa_ayuda"))
        self.boton_quitar.clicked.connect(self.quitar_capa)
        fila.addWidget(self.boton_quitar)
        crear = QtWidgets.QPushButton(t("pistas_crear"))
        estilo.rol(crear, "primario")
        crear.setToolTip(t("pistas_crear_ayuda"))
        crear.clicked.connect(self.crear_animacion)
        fila.addWidget(crear)
        return barra

    def _propiedades(self):
        marco = QtWidgets.QWidget()
        fila = QtWidgets.QHBoxLayout(marco)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(8)
        self.etiqueta_bloque = estilo.etiqueta(t("pistas_nada_elegido"), "tenue")
        fila.addWidget(self.etiqueta_bloque, 1)
        fila.addWidget(QtWidgets.QLabel(t("intensidad")))
        self.deslizador = QtWidgets.QSlider(Qt.Horizontal)
        self.deslizador.setRange(int(100 * pistas.INTENSIDAD[0]), int(100 * pistas.INTENSIDAD[1]))
        self.deslizador.setFixedWidth(140)
        self.deslizador.valueChanged.connect(self._intensidad)
        self.deslizador.sliderPressed.connect(lambda: setattr(self, "_antes_deslizar", pistas.a_texto(self.linea)))
        self.deslizador.sliderReleased.connect(self._fin_deslizar)
        fila.addWidget(self.deslizador)
        self.valor_intensidad = QtWidgets.QLabel("100 %")
        self.valor_intensidad.setMinimumWidth(42)
        fila.addWidget(self.valor_intensidad)
        self.espejo = QtWidgets.QCheckBox(t("pistas_espejo"))
        self.espejo.toggled.connect(lambda v: self._poner(espejo=v))
        fila.addWidget(self.espejo)
        self.entrada = QtWidgets.QDoubleSpinBox()
        self.salida = QtWidgets.QDoubleSpinBox()
        for texto, ayuda, caja in ((t("pistas_entrada"), t("pistas_entrada_ayuda"), self.entrada),
                                   (t("pistas_salida"), t("pistas_salida_ayuda"), self.salida)):
            caja.setRange(0.0, 9999.0)
            caja.setDecimals(0)
            caja.setSuffix(" f")
            caja.setToolTip(ayuda)
            fila.addWidget(QtWidgets.QLabel(texto))
            fila.addWidget(caja)
        self.entrada.valueChanged.connect(lambda v: self._poner(entrada=v))
        self.salida.valueChanged.connect(lambda v: self._poner(salida=v))
        return marco

    def _atajos(self):
        for tecla, accion in (("Delete", self.borrar), ("Backspace", self.borrar), ("C", self.cortar),
                              ("Ctrl+D", self.duplicar), ("Ctrl+Z", self.deshacer), ("Ctrl+Shift+Z", self.rehacer),
                              ("+", lambda: self.zoom(1.25)), ("=", lambda: self.zoom(1.25)),
                              ("-", lambda: self.zoom(0.8)), ("Space", self.fondo.reproducir)):
            atajo = QtGui.QShortcut(QtGui.QKeySequence(tecla), self) if hasattr(QtGui, "QShortcut") else \
                QtWidgets.QShortcut(QtGui.QKeySequence(tecla), self)
            atajo.setContext(Qt.WidgetWithChildrenShortcut)
            atajo.activated.connect(accion)

    # --- lo que viene del fondo ------------------------------------------------------------------------------

    def refrescar_poses(self):
        self.lista.clear()
        for nombre in self.fondo.poses():
            item = QtWidgets.QListWidgetItem(QtGui.QIcon(self.icono(nombre) or QtGui.QPixmap()), self.texto_pose(nombre))
            item.setData(Qt.UserRole, nombre)
            item.setTextAlignment(Qt.AlignCenter)
            self.lista.addItem(item)

    def icono(self, nombre):
        if nombre not in self._iconos:
            try:
                self._iconos[nombre] = miniaturas.pixmap(nombre)
            except Exception:
                self._iconos[nombre] = None
        return self._iconos[nombre]

    def texto_pose(self, nombre):
        try:
            return self.fondo.texto_pose(nombre)
        except Exception:
            return nombre

    def picos(self, ruta):
        if ruta not in self._picos:
            self._picos[ruta] = self.fondo.picos(ruta)
        return self._picos[ruta]

    def es_audio(self, ruta):
        return bool(ruta) and self.fondo.es_audio(ruta)

    def _mirar_tiempo(self):
        try:
            ahora = self.fondo.tiempo()
        except Exception:
            return
        if ahora != self.tiempo:
            self.tiempo = ahora
            self.vista.update()
            return
        if self.retocar.isChecked():
            self._mirar_retoques()

    def _mirar_retoques(self):
        """Con «Retocar con los tiradores»: si se ha movido algún control de la zona del bloque elegido (con el
        cursor dentro de él), la pose del bloque se cambia para que la cara quede así en ese fotograma. Espera a
        que se suelte el ratón y a que la vista previa esté al día."""
        b = self._elegido()
        if b is None or b["tipo"] != "expresion" or not b["inicio"] <= self.tiempo <= pistas.fin(b):
            return
        if self._temporizador.isActive() or self.vista._arrastre is not None or \
                QtWidgets.QApplication.mouseButtons() != Qt.NoButton:
            return
        try:
            deseados = self.fondo.retoques(self.linea, b["id"], self.tiempo)
        except Exception:
            return
        if deseados:
            t_, defectos = self.tiempo, self.fondo.defectos()
            hechos = self.cambiar(lambda l: pistas.retocar(l, b["id"], t_, deseados, defectos))
            if hechos:
                self.aviso.setText(t("pistas_retocada").format(self.texto_pose(b["pose"]), len(hechos)))

    def poner_tiempo(self, f):
        self.tiempo = float(round(f))
        self.fondo.poner_tiempo(self.tiempo)
        self.vista.update()

    # --- cambios y deshacer ----------------------------------------------------------------------------------

    def cambiar(self, funcion):
        """Hace un cambio en la línea que se puede deshacer y lo aplica (vista previa y guardar)."""
        antes = pistas.a_texto(self.linea)
        resultado = funcion(self.linea)
        self.apuntar_deshacer(antes)
        self.al_cambiar()
        return resultado

    def apuntar_deshacer(self, antes):
        if antes != pistas.a_texto(self.linea):
            self._deshacer.append(antes)
            del self._deshacer[:-100]
            self._rehacer = []

    def deshacer(self):
        if self._deshacer:
            self._rehacer.append(pistas.a_texto(self.linea))
            self.linea = pistas.de_texto(self._deshacer.pop(), self.linea["fps"])
            self.al_cambiar()

    def rehacer(self):
        if self._rehacer:
            self._deshacer.append(pistas.a_texto(self.linea))
            self.linea = pistas.de_texto(self._rehacer.pop(), self.linea["fps"])
            self.al_cambiar()

    def al_cambiar(self, guardar=True):
        """Redibuja y, enseguida, rehace la vista previa (sin esperar a soltar el ratón, pero sin hacerlo en cada
        píxel)."""
        self.vista.updateGeometry()
        self.vista.poner_desp(self.vista.desp_y)
        self._leer_propiedades()
        self._guardar = guardar or getattr(self, "_guardar", False)
        self._temporizador.start()

    def _aplicar(self):
        try:
            self.fondo.vista_previa(self.linea)
            if getattr(self, "_guardar", True):
                self.fondo.guardar(self.linea)
            self._guardar = False
        except Exception as error:  # que un fallo de Maya no rompa el editor
            self.aviso.setText(str(error))
        self.boton_quitar.setEnabled(bool(self.fondo.capas()))

    # --- acciones --------------------------------------------------------------------------------------------

    def _pista_de(self, tipo, zona_o_id=None):
        for p in self.linea["pistas"]:
            if p["tipo"] == tipo and (zona_o_id is None or p["id"] == zona_o_id):
                return p
        return pistas.anadir_pista(self.linea, tipo)

    def soltar_pose(self, nombre, f, pista_id=None):
        destino = None
        if pista_id is not None:
            p = pistas.pista(self.linea, pista_id)
            if p["tipo"] == "expresion":
                destino = p["id"]
        valores = self.fondo.pose(nombre)

        def hacer(l):
            pid = destino if destino is not None else self._pista_de("expresion")["id"]
            return pistas.anadir_expresion(l, pid, nombre, valores, f, l["fps"])
        b = self.cambiar(hacer)
        self.vista.elegir(b["id"])
        return b

    def soltar_audio(self, ruta, f):
        dura = self.fondo.duracion_audio(ruta)
        b = self.cambiar(lambda l: pistas.anadir_audio(l, self._pista_de("audio")["id"], ruta, f, dura))
        self.vista.elegir(b["id"])
        return b

    def parpadeo_automatico(self):
        r = pistas.rango(self.linea) or (1.0, 1.0 + 10 * self.linea["fps"])
        semilla = len(self._deshacer) + 1
        self.cambiar(lambda l: pistas.parpadeos_automaticos(l, self._pista_de("parpadeo")["id"], r[0], r[1], semilla))

    def _elegido(self):
        if self.vista.seleccion is None:
            return None
        try:
            return pistas.bloque(self.linea, self.vista.seleccion)[1]
        except KeyError:
            self.vista.seleccion = None
            return None

    def borrar(self):
        b = self._elegido()
        if b is not None:
            self.cambiar(lambda l: pistas.borrar(l, b["id"]))
            self.vista.elegir(None)

    def cortar(self):
        """Corta en el cursor de tiempo el bloque elegido o, si no hay, los que pasan por él."""
        b = self._elegido()
        ids = [b["id"]] if b is not None else [x["id"] for p in self.linea["pistas"] for x in p["bloques"]
                                              if x["inicio"] < self.tiempo < pistas.fin(x)]
        if ids:
            self.cambiar(lambda l: [pistas.cortar(l, i, self.tiempo) for i in ids])

    def duplicar(self):
        b = self._elegido()
        if b is not None:
            nuevo = self.cambiar(lambda l: pistas.duplicar(l, b["id"]))
            self.vista.elegir(nuevo["id"])

    def zoom(self, factor, x=None):
        """Acerca (factor > 1) o aleja la línea de tiempo dejando quieto el fotograma bajo ``x``."""
        v = self.vista
        x = (CABECERA + v.width()) / 2.0 if x is None else max(x, CABECERA)
        f = v.f_de(x)
        v.escala = min(max(v.escala * factor, 0.3), 60.0)
        v.poner_origen(f - (x - CABECERA) / v.escala)

    def ver_todo(self):
        """Encaja todos los bloques en lo que se ve."""
        v = self.vista
        r = pistas.rango(self.linea) or (0.0, 10.0 * self.linea["fps"])
        ancho = max(v.width() - CABECERA - 20, 100)
        v.escala = min(max(ancho / max(r[1] - r[0], 1.0), 0.3), 60.0)
        v.poner_origen(r[0] - 10.0 / v.escala)

    def _final_visible(self):
        r = pistas.rango(self.linea)
        fin = r[1] if r else 0.0
        return max(fin + 2 * self.linea["fps"], self.vista.f_de(self.vista.width()))

    def sincronizar_barras(self):
        """Pone las barras de desplazamiento de acuerdo con lo que se ve."""
        if not hasattr(self, "barra_v"):
            return
        v = self.vista
        for barra in (self.barra_v, self.barra_h):
            barra.blockSignals(True)
        maximo = int(v.desp_maximo())
        self.barra_v.setRange(0, maximo)
        self.barra_v.setPageStep(max(int(v.height() - REGLA), 1))
        self.barra_v.setSingleStep(20)
        self.barra_v.setValue(int(v.desp_y))
        self.barra_v.setVisible(maximo > 0)
        visibles = (v.width() - CABECERA) / v.escala
        self.barra_h.setRange(-10, int(max(self._final_visible() - visibles, -10)) + 1)
        self.barra_h.setPageStep(max(int(visibles), 1))
        self.barra_h.setSingleStep(max(int(visibles / 20), 1))
        self.barra_h.setValue(int(round(v.origen)))
        for barra in (self.barra_v, self.barra_h):
            barra.blockSignals(False)

    def _barra_h_movida(self, valor):
        if int(round(self.vista.origen)) != valor:
            self.vista.poner_origen(valor)

    def crear_animacion(self):
        if pistas.rango(self.linea) is None:
            self.aviso.setText(t("pistas_vacia"))
            return None
        capa = self.fondo.crear_animacion(self.linea)
        self.aviso.setText(t("pistas_creada").format(capa))
        self.boton_quitar.setEnabled(True)
        return capa

    def quitar_capa(self):
        capas = self.fondo.capas()
        if capas:
            self.fondo.quitar_capa(capas[-1])
            self.aviso.setText(t("pistas_capa_quitada").format(capas[-1]))
        self._aplicar()

    def menu_pista(self, p, donde):
        menu = QtWidgets.QMenu(self)
        menu.addAction(t("pistas_quitar_pista"), lambda: self.cambiar(lambda l: pistas.quitar_pista(l, p["id"])))
        if p["tipo"] == "parpadeo":
            menu.addAction(t("pistas_parpadeo_auto"), self.parpadeo_automatico)
        menu.exec_(donde) if hasattr(menu, "exec_") else menu.exec(donde)

    def menu_bloque(self, b, donde):
        """Las opciones de un bloque (clic en él): intensidad, espejo, duración, entrada y salida, y cortar,
        duplicar, volver a la expresión de la biblioteca y borrar. No bloquea: se cierra al pulsar fuera."""
        self.vista.elegir(b["id"])
        menu = QtWidgets.QMenu(self)
        estilo.aplicar(menu, "FaceRigPistasMenu")
        caja = QtWidgets.QWidget()
        rejilla = QtWidgets.QGridLayout(caja)
        rejilla.setContentsMargins(12, 8, 12, 8)
        rejilla.setHorizontalSpacing(8)
        bid = b["id"]
        nombre = self.texto_pose(b["pose"]) if b["tipo"] == "expresion" else (
            t("pista_parpadeo") if b["tipo"] == "parpadeo" else os.path.basename(b["ruta"]))
        rejilla.addWidget(estilo.etiqueta(nombre, "grande"), 0, 0, 1, 3)
        fila = 1
        if b["tipo"] in ("expresion", "parpadeo"):
            deslizador = QtWidgets.QSlider(Qt.Horizontal)
            deslizador.setRange(int(100 * pistas.INTENSIDAD[0]), int(100 * pistas.INTENSIDAD[1]))
            deslizador.setValue(int(round(100 * b.get("intensidad", 1.0))))
            deslizador.setMinimumWidth(150)
            valor = QtWidgets.QLabel("{:.0f} %".format(100 * b.get("intensidad", 1.0)))
            antes = {"texto": None}

            def mover(v):
                valor.setText("{} %".format(v))
                if deslizador.isSliderDown():
                    if antes["texto"] is None:
                        antes["texto"] = pistas.a_texto(self.linea)
                    pistas.poner(self.linea, bid, intensidad=v / 100.0)
                    self.al_cambiar(guardar=False)
                else:
                    self.cambiar(lambda l: pistas.poner(l, bid, intensidad=v / 100.0))

            def soltar():
                if antes["texto"] is not None:
                    self.apuntar_deshacer(antes["texto"])
                    antes["texto"] = None
                self.al_cambiar()
            deslizador.valueChanged.connect(mover)
            deslizador.sliderReleased.connect(soltar)
            rejilla.addWidget(QtWidgets.QLabel(t("intensidad")), fila, 0)
            rejilla.addWidget(deslizador, fila, 1)
            rejilla.addWidget(valor, fila, 2)
            fila += 1
        duracion = QtWidgets.QDoubleSpinBox()
        duracion.setRange(pistas.DURACION_MINIMA, 99999.0)
        duracion.setDecimals(0)
        duracion.setSuffix(" f")
        duracion.setValue(b["duracion"])
        duracion.setEnabled(b["tipo"] != "audio")
        duracion.editingFinished.connect(lambda: self.cambiar(
            lambda l: pistas.estirar(l, bid, "fin", pistas.bloque(l, bid)[1]["inicio"] + duracion.value())))
        rejilla.addWidget(QtWidgets.QLabel(t("pistas_duracion")), fila, 0)
        rejilla.addWidget(duracion, fila, 1)
        fila += 1
        if b["tipo"] == "expresion":
            for texto, clave in ((t("pistas_entrada"), "entrada"), (t("pistas_salida"), "salida")):
                caja_n = QtWidgets.QDoubleSpinBox()
                caja_n.setRange(0.0, 9999.0)
                caja_n.setDecimals(0)
                caja_n.setSuffix(" f")
                caja_n.setValue(b[clave])
                caja_n.editingFinished.connect(lambda c=caja_n, k=clave: self.cambiar(
                    lambda l: pistas.poner(l, bid, **{k: c.value()})))
                rejilla.addWidget(QtWidgets.QLabel(texto), fila, 0)
                rejilla.addWidget(caja_n, fila, 1)
                fila += 1
            espejo = QtWidgets.QCheckBox(t("pistas_espejo"))
            espejo.setChecked(bool(b.get("espejo")))
            espejo.toggled.connect(lambda v: self.cambiar(lambda l: pistas.poner(l, bid, espejo=v)))
            rejilla.addWidget(espejo, fila, 0, 1, 3)
        accion = QtWidgets.QWidgetAction(menu)
        accion.setDefaultWidget(caja)
        menu.addAction(accion)
        menu.addSeparator()
        menu.addAction(t("pistas_ir"), lambda: self.poner_tiempo(b["inicio"]))
        menu.addAction(t("pistas_cortar"), self.cortar)
        menu.addAction(t("pistas_duplicar"), self.duplicar)
        if b["tipo"] == "expresion" and b.get("retocada"):
            menu.addAction(t("pistas_restaurar"), lambda: self.cambiar(
                lambda l: pistas.restaurar_pose(l, bid, self.fondo.pose(b["pose"]))))
        menu.addSeparator()
        menu.addAction(t("pistas_borrar"), self.borrar)
        self._menu = menu
        menu.popup(donde)
        return menu

    # --- propiedades del bloque elegido ----------------------------------------------------------------------

    def _leer_propiedades(self):
        b = self._elegido()
        hay = b is not None and b["tipo"] in ("expresion", "parpadeo")
        for w in (self.deslizador, self.espejo, self.entrada, self.salida):
            w.blockSignals(True)
        self.deslizador.setEnabled(hay)
        self.espejo.setEnabled(hay and b["tipo"] == "expresion")
        self.entrada.setEnabled(hay and b["tipo"] == "expresion")
        self.salida.setEnabled(hay and b["tipo"] == "expresion")
        if b is None:
            self.etiqueta_bloque.setText(t("pistas_nada_elegido"))
        else:
            nombre = self.texto_pose(b["pose"]) if b["tipo"] == "expresion" else (
                t("pista_parpadeo") if b["tipo"] == "parpadeo" else os.path.basename(b["ruta"]))
            self.etiqueta_bloque.setText(t("pistas_bloque").format(nombre, b["inicio"], pistas.fin(b)))
        if hay:
            self.deslizador.setValue(int(round(100 * b.get("intensidad", 1.0))))
            self.valor_intensidad.setText("{:.0f} %".format(100 * b.get("intensidad", 1.0)))
            if b["tipo"] == "expresion":
                self.espejo.setChecked(bool(b.get("espejo")))
                self.entrada.setValue(b["entrada"])
                self.salida.setValue(b["salida"])
        for w in (self.deslizador, self.espejo, self.entrada, self.salida):
            w.blockSignals(False)

    def _poner(self, **cambios):
        b = self._elegido()
        if b is not None:
            self.cambiar(lambda l: pistas.poner(l, b["id"], **cambios))

    def _intensidad(self, v):
        b = self._elegido()
        if b is None:
            return
        self.valor_intensidad.setText("{} %".format(v))
        pistas.poner(self.linea, b["id"], intensidad=v / 100.0)
        if not self.deslizador.isSliderDown():
            self.apuntar_deshacer(getattr(self, "_antes_deslizar", None) or pistas.a_texto(self.linea))
        self.al_cambiar(guardar=not self.deslizador.isSliderDown())

    def _fin_deslizar(self):
        antes = getattr(self, "_antes_deslizar", None)
        if antes:
            self.apuntar_deshacer(antes)
        self._antes_deslizar = None
        self.al_cambiar()

    def cerrar(self):
        """Para los relojes y quita la vista previa (al salir del modo Animar)."""
        self._reloj.stop()
        if self._temporizador.isActive():
            self._temporizador.stop()
            self._aplicar()
        self.fondo.quitar_vista_previa()
