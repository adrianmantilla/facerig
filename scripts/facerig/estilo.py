"""Estilo táctil de FaceRig: oscuro, con relieve (superficies elevadas y hundidas) y acento cobre.

Es el estilo propio de FaceRig y no el de MantiTools (gris Maya, acento azul y línea blanca fina).
Se hace con tres técnicas, cada una donde rinde:

* **QSS** para casi todo: degradados, radios y bordes de dos tonos (claro arriba, oscuro abajo en lo
  elevado; al revés en lo hundido) dan el relieve. La hoja va acotada al nombre de objeto del panel
  para no cambiar el resto de Maya.
* **Pintado propio** para las piezas con sombra o brillo: ``Tarjeta``, ``BotonPrincipal``,
  ``Interruptor`` y ``Pasos``. Las sombras y los brillos se pintan una vez en una imagen por tamaño y
  escala de pantalla (Retina, 125–150 % en Windows) y luego solo se copian: nada de
  ``QGraphicsDropShadowEffect``, que se recalcula en cada repintado.
* Sin animaciones continuas: el panel no se repinta mientras se mueve el visor.

Uso::

    from facerig import estilo
    estilo.aplicar(panel, "FaceRigPanel")           # hoja de estilo acotada al panel
    estilo.rol(boton, "peligro")                    # papeles de la hoja (ver HOJA)
    tarjeta = estilo.Tarjeta(); tarjeta.capa.addWidget(...)
    boton = estilo.BotonPrincipal("Construir rig")
"""

from facerig.qt import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt

ACENTO = "#c8683c"          # cobre
ACENTO_CLARO = "#e0875a"
ACENTO_OSCURO = "#97481f"
FONDO = "#1d1e20"           # suelo del panel
ELEVADA_ARRIBA = "#313236"  # superficie elevada (degradado de arriba abajo)
ELEVADA_ABAJO = "#25262a"
HUNDIDA = "#17181a"         # superficie hundida (campos, listas, pistas)
FILO_CLARO = "#44464b"      # borde de arriba de lo elevado
FILO_OSCURO = "#0f1011"     # borde de abajo de lo elevado
TEXTO = "#e6e6e8"
TENUE = "#9a9ca2"
APAGADO = "#66686d"
BIEN = "#7fcf98"
AVISO = "#f0b45a"
ERROR = "#ff8a78"

# Color de cada herramienta (para el icono del estante).
COLORES = {"facerig": ACENTO}

HOJA = """
%(raiz)s { background: %(fondo)s; color: %(texto)s; }
%(raiz)s QWidget { color: %(texto)s; }
%(raiz)s QLabel { background: transparent; color: %(texto)s; }
%(raiz)s QLabel[rol="tenue"] { color: %(tenue)s; }
%(raiz)s QLabel[rol="titulo"] { font-size: 13pt; font-weight: 700; color: #f4f4f5; }
%(raiz)s QLabel[rol="grande"] { font-size: 15pt; font-weight: 700; color: #f4f4f5; }
%(raiz)s QLabel[rol="seccion"] { color: %(tenue)s; font-size: 8pt; font-weight: 700; }
%(raiz)s QLabel[rol="aviso"] { color: %(aviso)s; }
%(raiz)s QLabel[rol="bien"] { color: %(bien)s; }
%(raiz)s QLabel[rol="error"] { color: %(error)s; }
%(raiz)s QLabel[rol="acento"] { color: %(acento_claro)s; font-weight: 600; }
%(raiz)s QLabel[rol="chip"] { border-radius: 8px; padding: 1px 8px; font-size: 8.5pt; font-weight: 600; }
%(raiz)s QLabel[rol="paso"] { background: %(acento)s; color: white; border-radius: 10px;
    min-width: 20px; max-width: 20px; min-height: 20px; max-height: 20px; font-weight: 700;
    qproperty-alignment: AlignCenter; }

%(raiz)s QFrame[rol="hundida"] { background: %(hundida)s; border: 1px solid #0b0b0c;
    border-bottom-color: #2a2b2f; border-radius: 9px; }
%(raiz)s QFrame[rol="pista"] { background: %(hundida)s; border: 1px solid #0b0b0c; border-bottom-color: #2a2b2f;
    border-radius: 9px; }
%(raiz)s QFrame[rol="cabecera"] { background: transparent; }
%(raiz)s QFrame[rol="pie"] { background: #18191b; border: none; border-top: 1px solid #0b0b0c; }

%(raiz)s QPushButton { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #393a3f, stop:1 #2a2b2f);
    color: #dcdde0; border: 1px solid %(filo_oscuro)s; border-top-color: %(filo_claro)s; border-radius: 9px;
    padding: 6px 10px; font-weight: 500; }
%(raiz)s QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #414248, stop:1 #303136);
    color: #ffffff; }
%(raiz)s QPushButton:pressed, %(raiz)s QPushButton:checked { background: %(hundida)s; border: 1px solid #0b0b0c;
    border-bottom-color: #2a2b2f; color: #ffffff; }
%(raiz)s QPushButton:disabled { background: #222326; color: %(apagado)s; border-color: #18191b; }
%(raiz)s QPushButton[rol="primario"] { background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
    stop:0 %(acento_claro)s, stop:1 %(acento)s); color: white; font-weight: 600;
    border: 1px solid %(acento_oscuro)s; border-top-color: #f0a47c; }
%(raiz)s QPushButton[rol="primario"]:pressed { background: %(acento_oscuro)s; }
%(raiz)s QPushButton[rol="primario"]:disabled { background: #222326; color: %(apagado)s; border-color: #18191b; }
%(raiz)s QPushButton[rol="peligro"] { color: %(error)s; }
%(raiz)s QPushButton[rol="icono"] { padding: 3px 7px; }
%(raiz)s QPushButton[rol="enlace"] { background: transparent; border: none; color: %(acento_claro)s;
    padding: 2px 0px; text-align: left; }
%(raiz)s QPushButton[rol="enlace"]:hover { color: #ffffff; }
%(raiz)s QPushButton[rol="alternar"]:checked { color: %(acento_claro)s; font-weight: 600; }

%(raiz)s QToolButton { background: transparent; color: %(tenue)s; border: none; border-radius: 7px;
    padding: 5px 10px; font-weight: 600; }
%(raiz)s QToolButton:hover:!checked { color: #ffffff; }
%(raiz)s QToolButton:checked { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3d3e43, stop:1 #2e2f33);
    color: #ffffff; border: 1px solid %(filo_oscuro)s; border-top-color: %(filo_claro)s; }
%(raiz)s QToolButton[rol="pestana"]:checked { color: %(acento_claro)s; }
%(raiz)s QToolButton::menu-button { border: none; background: transparent; width: 16px; }

%(raiz)s QScrollArea, %(raiz)s QScrollArea > QWidget > QWidget, %(raiz)s QStackedWidget { background: transparent; }

%(raiz)s QLineEdit, %(raiz)s QComboBox, %(raiz)s QDoubleSpinBox, %(raiz)s QSpinBox, %(raiz)s QPlainTextEdit {
    background: %(hundida)s; color: %(texto)s; border: 1px solid #0b0b0c; border-bottom-color: #2a2b2f;
    border-radius: 8px; padding: 5px 8px; selection-background-color: %(acento)s; }
%(raiz)s QLineEdit:focus, %(raiz)s QComboBox:focus { border: 1px solid %(acento)s; }
%(raiz)s QComboBox::drop-down { border: none; width: 18px; }
%(raiz)s QComboBox QAbstractItemView { background: #26272a; color: %(texto)s; border: 1px solid #0b0b0c;
    selection-background-color: %(acento)s; }
%(raiz)s QDoubleSpinBox, %(raiz)s QSpinBox { padding: 2px 8px; min-height: 22px; min-width: 56px; }
%(raiz)s QDoubleSpinBox QLineEdit, %(raiz)s QSpinBox QLineEdit { background: transparent; border: none; padding: 0px;
    margin: 0px; min-height: 18px; color: %(texto)s; }
%(raiz)s QDoubleSpinBox::up-button, %(raiz)s QDoubleSpinBox::down-button,
%(raiz)s QSpinBox::up-button, %(raiz)s QSpinBox::down-button { width: 0px; border: none; }

%(raiz)s QListWidget, %(raiz)s QTreeWidget, %(raiz)s QTableWidget { background: %(hundida)s; color: %(texto)s;
    border: 1px solid #0b0b0c; border-bottom-color: #2a2b2f; border-radius: 9px; outline: none; padding: 3px; }
%(raiz)s QTreeWidget::item, %(raiz)s QListWidget::item { padding: 3px 2px; border-radius: 6px; }
%(raiz)s QTableWidget::item:selected, %(raiz)s QTreeWidget::item:selected,
%(raiz)s QListWidget::item:selected { background: #2c2d31; color: #ffffff; border: 1px solid %(acento)s; }
%(raiz)s QHeaderView::section { background: transparent; color: %(tenue)s; border: none; padding: 4px 6px;
    font-weight: 600; }

%(raiz)s QSlider { min-height: 24px; }
%(raiz)s QSlider::groove:horizontal { height: 6px; background: %(hundida)s; border: 1px solid #0b0b0c;
    border-bottom-color: #2a2b2f; border-radius: 4px; }
%(raiz)s QSlider::sub-page:horizontal { background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
    stop:0 %(acento_claro)s, stop:1 %(acento)s); border: 1px solid %(acento_oscuro)s; border-radius: 4px; }
%(raiz)s QSlider::handle:horizontal { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #55565c,
    stop:1 #34353a); border: 1px solid #0b0b0c; border-top-color: #6a6b71; width: 16px; margin: -8px 0;
    border-radius: 5px; }
%(raiz)s QSlider::handle:horizontal:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #64656b,
    stop:1 #3d3e43); }

%(raiz)s QCheckBox, %(raiz)s QRadioButton { color: %(texto)s; spacing: 8px; background: transparent; }
%(raiz)s QCheckBox::indicator { width: 16px; height: 16px; border-radius: 5px; background: %(hundida)s;
    border: 1px solid #0b0b0c; border-bottom-color: #2a2b2f; }
%(raiz)s QCheckBox::indicator:checked { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 %(acento_claro)s,
    stop:1 %(acento)s); border: 1px solid %(acento_oscuro)s; }

%(raiz)s QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
%(raiz)s QScrollBar::handle:vertical { background: #3a3b40; border-radius: 4px; min-height: 30px; }
%(raiz)s QScrollBar::handle:vertical:hover { background: #4a4b50; }
%(raiz)s QScrollBar::add-line, %(raiz)s QScrollBar::sub-line { height: 0; width: 0; }
%(raiz)s QScrollBar::add-page, %(raiz)s QScrollBar::sub-page { background: transparent; }
QMenu%(raiz)s { padding: 4px 0px; }
%(raiz)s QMenu { background: #26272a; color: %(texto)s; border: 1px solid #0b0b0c; }
%(raiz)s QMenu::item:selected { background: %(acento)s; }
%(raiz)s QToolTip { background: #26272a; color: %(texto)s; border: 1px solid #0b0b0c; }
"""


def hoja(nombre_objeto):
    """La hoja de estilo acotada a ``#nombre_objeto``."""
    return HOJA % {"raiz": "#" + nombre_objeto, "fondo": FONDO, "texto": TEXTO, "tenue": TENUE, "apagado": APAGADO,
                   "acento": ACENTO, "acento_claro": ACENTO_CLARO, "acento_oscuro": ACENTO_OSCURO,
                   "hundida": HUNDIDA, "filo_claro": FILO_CLARO, "filo_oscuro": FILO_OSCURO, "bien": BIEN,
                   "aviso": AVISO, "error": ERROR}


def aplicar(widget, nombre_objeto):
    """Da a ``widget`` su nombre de objeto y la hoja de estilo. Devuelve el widget."""
    widget.setObjectName(nombre_objeto)
    widget.setAttribute(Qt.WA_StyledBackground, True)  # que pinte su fondo aunque sea un QWidget
    widget.setStyleSheet(hoja(nombre_objeto))
    return widget


def rol(widget, nombre, **extra):
    """Marca un widget con un papel de la hoja de estilo (y propiedades extra)."""
    widget.setProperty("rol", nombre)
    for clave, valor in extra.items():
        widget.setProperty(clave, valor)
    s = widget.style()
    if s is not None:  # por si la hoja ya estaba puesta: que se vuelva a mirar el papel
        s.unpolish(widget)
        s.polish(widget)
    return widget


def etiqueta(texto, papel=None, ajuste=False):
    e = QtWidgets.QLabel(texto)
    if papel:
        rol(e, papel)
    e.setWordWrap(ajuste)
    return e


def seccion(texto):
    """Título pequeño de sección, en mayúsculas y con algo de aire entre letras."""
    e = etiqueta(texto.upper(), "seccion")
    fuente = e.font()
    fuente.setLetterSpacing(QtGui.QFont.PercentageSpacing, 108)
    e.setFont(fuente)
    return e


def formulario(padre=None):
    """QFormLayout igual en Windows y Mac.

    En macOS Qt deja los campos a su tamaño mínimo (FieldsStayAtSizeHint): las etiquetas
    con ajuste de línea se quedan estrechas y el texto se monta sobre la fila siguiente.
    Si el panel es estrecho, la etiqueta pasa encima de su campo (WrapLongRows) en lugar de pedir barra.
    """
    f = QtWidgets.QFormLayout(padre) if padre is not None else QtWidgets.QFormLayout()
    f.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
    f.setRowWrapPolicy(QtWidgets.QFormLayout.WrapLongRows)
    f.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    f.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
    return f


def hundida(margenes=10, espacio=6):
    """Superficie hundida (QSS) con su capa vertical: para listas de estado y resultados."""
    marco = QtWidgets.QFrame()
    rol(marco, "hundida")
    capa = QtWidgets.QVBoxLayout(marco)
    capa.setContentsMargins(margenes, margenes, margenes, margenes)
    capa.setSpacing(espacio)
    return marco, capa


def tarjeta(margenes=12, espacio=8):
    """Tarjeta elevada (pintada, con sombra) y su capa vertical."""
    t = Tarjeta(margenes, espacio)
    return t, t.capa


def chip(texto, color, fondo_alfa=60):
    """Etiqueta en forma de píldora con el color dado."""
    c = QtGui.QColor(color)
    e = etiqueta(texto, "chip")
    e.setStyleSheet("background: rgba({},{},{},{}); color: {};".format(c.red(), c.green(), c.blue(), fondo_alfa,
                                                                      c.lighter(130).name()))
    return e


def punto(color, lado=10):
    """Círculo de color como QLabel."""
    e = QtWidgets.QLabel()
    e.setFixedSize(lado, lado)
    e.setStyleSheet("background: {}; border-radius: {}px;".format(color, lado // 2))
    return e


def paso(numero, texto):
    """Fila con el círculo numerado y el texto del paso."""
    fila = QtWidgets.QWidget()
    capa = QtWidgets.QHBoxLayout(fila)
    capa.setContentsMargins(0, 0, 0, 0)
    capa.setSpacing(8)
    capa.addWidget(etiqueta(str(numero), "paso"))
    titulo = etiqueta(texto)
    titulo.setStyleSheet("font-weight: 600;")
    capa.addWidget(titulo, 1)
    return fila


def primario(boton):
    """Marca el botón de la acción principal (cobre)."""
    return rol(boton, "primario")


# --- pintado propio --------------------------------------------------------------------------------------

_cache = {}


def _escala(widget):
    try:
        return max(1.0, float(widget.devicePixelRatioF()))
    except AttributeError:  # pragma: no cover
        return 1.0


def _halo(ancho, alto, radio, extension, color, alfa_max, escala):
    """Sombra o brillo difuso alrededor de un rectángulo redondeado, pintado una vez y guardado.

    Qt no desenfoca al pintar: se superponen capas cada vez más grandes y transparentes, que a la
    vista hacen lo mismo. La imagen mide (ancho + 2·extension) × (alto + 2·extension)."""
    clave = (int(ancho), int(alto), int(radio), int(extension), QtGui.QColor(color).name(), int(alfa_max),
             round(escala, 2))
    imagen = _cache.get(clave)
    if imagen is not None:
        return imagen
    w, h = int(ancho + 2 * extension), int(alto + 2 * extension)
    imagen = QtGui.QPixmap(max(1, int(w * escala)), max(1, int(h * escala)))
    imagen.setDevicePixelRatio(escala)
    imagen.fill(Qt.transparent)
    p = QtGui.QPainter(imagen)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    capas = max(1, int(extension))
    c = QtGui.QColor(color)
    for i in range(capas, 0, -1):
        # cuanto más fuera, más transparente (caída suave, casi gaussiana)
        f = 1.0 - float(i) / (capas + 1)
        c.setAlpha(int(alfa_max * f * f / capas * 2.2))
        crecer = i
        r = QtCore.QRectF(extension - crecer, extension - crecer, ancho + 2 * crecer, alto + 2 * crecer)
        p.setBrush(c)
        p.drawRoundedRect(r, radio + crecer, radio + crecer)
    p.end()
    if len(_cache) > 200:  # que no crezca sin fin al redimensionar el panel
        _cache.clear()
    _cache[clave] = imagen
    return imagen


def pintar_elevada(p, rect, radio=12, escala=1.0, sombra=True):
    """Superficie elevada: sombra debajo, degradado de arriba abajo, filo claro arriba y oscuro abajo."""
    rect = QtCore.QRectF(rect)
    if sombra:
        ext = 9
        imagen = _halo(rect.width(), rect.height(), radio, ext, "#000000", 150, escala)
        p.drawPixmap(QtCore.QPointF(rect.x() - ext, rect.y() - ext + 4), imagen)
    grad = QtGui.QLinearGradient(rect.topLeft(), rect.bottomLeft())
    grad.setColorAt(0, QtGui.QColor(ELEVADA_ARRIBA))
    grad.setColorAt(1, QtGui.QColor(ELEVADA_ABAJO))
    p.setPen(QtGui.QPen(QtGui.QColor(FILO_OSCURO), 1))
    p.setBrush(grad)
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radio, radio)
    luz = QtGui.QLinearGradient(rect.topLeft(), QtCore.QPointF(rect.left(), rect.top() + radio))
    luz.setColorAt(0, QtGui.QColor(255, 255, 255, 30))
    luz.setColorAt(1, QtGui.QColor(255, 255, 255, 0))
    p.setPen(QtGui.QPen(QtGui.QBrush(luz), 1))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radio - 1, radio - 1)


def pintar_hundida(p, rect, radio=9, color=HUNDIDA):
    """Superficie hundida: fondo oscuro, sombra interior arriba y filo claro abajo."""
    rect = QtCore.QRectF(rect)
    camino = QtGui.QPainterPath()
    camino.addRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radio, radio)
    p.setPen(Qt.NoPen)
    p.setBrush(QtGui.QColor(color))
    p.drawPath(camino)
    p.save()
    p.setClipPath(camino)
    sombra = QtGui.QLinearGradient(rect.topLeft(), QtCore.QPointF(rect.left(), rect.top() + min(8.0, rect.height())))
    sombra.setColorAt(0, QtGui.QColor(0, 0, 0, 150))
    sombra.setColorAt(1, QtGui.QColor(0, 0, 0, 0))
    p.fillRect(rect, sombra)
    p.restore()
    p.setBrush(Qt.NoBrush)
    filo = QtGui.QLinearGradient(rect.topLeft(), rect.bottomLeft())
    filo.setColorAt(0, QtGui.QColor(0, 0, 0, 200))
    filo.setColorAt(1, QtGui.QColor(255, 255, 255, 22))
    p.setPen(QtGui.QPen(QtGui.QBrush(filo), 1))
    p.drawPath(camino)


def fuente_mayor(fuente, factor, negrita=False):
    """La fuente ``factor`` veces más grande. En Maya la fuente puede venir en píxeles (pointSizeF = -1):
    entonces se agranda en píxeles; si no, el texto saldría con 1 punto (invisible)."""
    f = QtGui.QFont(fuente)
    if f.pointSizeF() > 0:
        f.setPointSizeF(f.pointSizeF() * factor)
    elif f.pixelSize() > 0:
        f.setPixelSize(int(round(f.pixelSize() * factor)))
    f.setBold(negrita or f.bold())
    return f


class Tarjeta(QtWidgets.QWidget):
    """Tarjeta elevada con sombra pintada. Lo de dentro va en ``self.capa``."""

    MARGEN_SOMBRA = (6, 3, 6, 10)  # izquierda, arriba, derecha, abajo: sitio para la sombra

    def __init__(self, margenes=12, espacio=8, parent=None, radio=13):
        super(Tarjeta, self).__init__(parent)
        self.radio = radio
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        izq, arr, der, aba = self.MARGEN_SOMBRA
        self.capa = QtWidgets.QVBoxLayout(self)
        self.capa.setContentsMargins(izq + margenes, arr + margenes, der + margenes, aba + margenes)
        self.capa.setSpacing(espacio)

    def cuerpo(self):
        izq, arr, der, aba = self.MARGEN_SOMBRA
        return QtCore.QRectF(self.rect()).adjusted(izq, arr, -der, -aba)

    def paintEvent(self, _evento):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        pintar_elevada(p, self.cuerpo(), self.radio, _escala(self))
        p.end()


class BotonPrincipal(QtWidgets.QPushButton):
    """El botón de la acción principal del paso: cobre, en relieve y con un brillo suave alrededor.

    Solo uno por paso: el brillo es para guiar la vista a lo siguiente que hay que hacer."""

    BRILLO = 8

    def __init__(self, texto, parent=None):
        super(BotonPrincipal, self).__init__(texto, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(fuente_mayor(self.font(), 1.12, negrita=True))
        self.setMinimumHeight(48 + 2 * self.BRILLO - 8)
        self._encima = False

    def sizeHint(self):
        m = self.fontMetrics()
        ancho = m.horizontalAdvance(self.text()) if hasattr(m, "horizontalAdvance") else m.width(self.text())
        return QtCore.QSize(ancho + 48 + 2 * self.BRILLO, 48 + 2 * self.BRILLO - 8)

    def minimumSizeHint(self):
        return QtCore.QSize(120, self.minimumHeight())

    def enterEvent(self, evento):
        self._encima = True
        self.update()
        super(BotonPrincipal, self).enterEvent(evento)

    def leaveEvent(self, evento):
        self._encima = False
        self.update()
        super(BotonPrincipal, self).leaveEvent(evento)

    def paintEvent(self, _evento):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        b = self.BRILLO
        cuerpo = QtCore.QRectF(self.rect()).adjusted(b, b - 2, -b, -b + 2)
        radio = min(13.0, cuerpo.height() / 2)
        activo = self.isEnabled()
        pulsado = self.isDown()
        if activo:
            alfa = 120 if pulsado else (190 if self._encima else 150)
            halo = _halo(cuerpo.width(), cuerpo.height(), radio, b, ACENTO, alfa, _escala(self))
            p.drawPixmap(QtCore.QPointF(cuerpo.x() - b, cuerpo.y() - b + (1 if pulsado else 2)), halo)
            arriba, abajo = (QtGui.QColor(ACENTO), QtGui.QColor(ACENTO_OSCURO)) if pulsado else \
                (QtGui.QColor(ACENTO_CLARO), QtGui.QColor(ACENTO))
            borde = QtGui.QColor(ACENTO_OSCURO)
        else:
            arriba, abajo, borde = QtGui.QColor("#2b2c30"), QtGui.QColor("#222326"), QtGui.QColor("#18191b")
        grad = QtGui.QLinearGradient(cuerpo.topLeft(), cuerpo.bottomLeft())
        grad.setColorAt(0, arriba)
        grad.setColorAt(1, abajo)
        p.setPen(QtGui.QPen(borde, 1))
        p.setBrush(grad)
        p.drawRoundedRect(cuerpo.adjusted(0.5, 0.5, -0.5, -0.5), radio, radio)
        if activo and not pulsado:  # luz en el filo de arriba
            p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 70), 1))
            p.setBrush(Qt.NoBrush)
            p.drawLine(QtCore.QPointF(cuerpo.left() + radio, cuerpo.top() + 1.5),
                       QtCore.QPointF(cuerpo.right() - radio, cuerpo.top() + 1.5))
        p.setPen(QtGui.QColor("#ffffff") if activo else QtGui.QColor(APAGADO))
        p.setFont(self.font())
        p.drawText(cuerpo.translated(0, 1 if pulsado else 0), Qt.AlignCenter, self.text())
        p.end()


class Interruptor(QtWidgets.QAbstractButton):
    """Interruptor de encendido con su texto a la izquierda. Encendido brilla en cobre."""

    def __init__(self, texto="", parent=None):
        super(Interruptor, self).__init__(parent)
        self.setText(texto)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

    def sizeHint(self):
        m = self.fontMetrics()
        ancho = m.horizontalAdvance(self.text()) if hasattr(m, "horizontalAdvance") else m.width(self.text())
        return QtCore.QSize(ancho + 72, 30)

    def minimumSizeHint(self):
        return QtCore.QSize(64, 30)

    def paintEvent(self, _evento):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        pista = QtCore.QRectF(self.width() - 50, (self.height() - 24) / 2.0, 46, 24)
        encendido = self.isChecked()
        activo = self.isEnabled()
        if encendido and activo:
            halo = _halo(pista.width(), pista.height(), 12, 6, ACENTO, 120, _escala(self))
            p.drawPixmap(QtCore.QPointF(pista.x() - 6, pista.y() - 5), halo)
            grad = QtGui.QLinearGradient(pista.topLeft(), pista.bottomLeft())
            grad.setColorAt(0, QtGui.QColor(ACENTO))
            grad.setColorAt(1, QtGui.QColor(ACENTO_CLARO))
            p.setPen(QtGui.QPen(QtGui.QColor(ACENTO_OSCURO), 1))
            p.setBrush(grad)
            p.drawRoundedRect(pista.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        else:
            pintar_hundida(p, pista, 12)
        bola = QtCore.QRectF(0, 0, 18, 18)
        bola.moveCenter(QtCore.QPointF(pista.right() - 12 if encendido else pista.left() + 12, pista.center().y()))
        grad = QtGui.QLinearGradient(bola.topLeft(), bola.bottomLeft())
        if encendido:
            grad.setColorAt(0, QtGui.QColor("#f4f4f4"))
            grad.setColorAt(1, QtGui.QColor("#bdbdbd"))
        else:
            grad.setColorAt(0, QtGui.QColor("#5a5b60"))
            grad.setColorAt(1, QtGui.QColor("#38393d"))
        p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 160), 1))
        p.setBrush(grad)
        p.drawEllipse(bola)
        p.setPen(QtGui.QColor(TEXTO if activo else APAGADO))
        p.setFont(self.font())
        texto = QtCore.QRectF(0, 0, pista.left() - 8, self.height())
        p.drawText(texto, Qt.AlignVCenter | Qt.AlignLeft, self.text())
        p.end()


class Pasos(QtWidgets.QWidget):
    """Los pasos en fila: círculos unidos por una pista que se llena de cobre hasta el paso actual.

    Los pasos hechos llevan ✓; se puede pulsar en los que están en ``habilitados``."""

    elegido = QtCore.Signal(int)

    def __init__(self, nombres, parent=None):
        super(Pasos, self).__init__(parent)
        self.nombres = list(nombres)
        self.actual = 0
        self.hechos = set()
        self.habilitados = {0}
        self.setMinimumHeight(64)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.setMouseTracking(True)

    def sizeHint(self):
        return QtCore.QSize(300, 64)

    def poner(self, actual, hechos=(), habilitados=None):
        self.actual = int(actual)
        self.hechos = set(hechos)
        self.habilitados = set(habilitados) if habilitados is not None else set(range(len(self.nombres)))
        self.update()

    def _centros(self):
        n = len(self.nombres)
        margen = 36.0
        if n == 1:
            return [QtCore.QPointF(self.width() / 2.0, 20)]
        paso = (self.width() - 2 * margen) / (n - 1)
        return [QtCore.QPointF(margen + i * paso, 20) for i in range(n)]

    def _en(self, pos):
        for i, c in enumerate(self._centros()):
            if abs(pos.x() - c.x()) <= 30 and pos.y() <= 60:
                return i
        return None

    def mouseMoveEvent(self, evento):
        i = self._en(evento.pos())
        self.setCursor(Qt.PointingHandCursor if i is not None and i in self.habilitados else Qt.ArrowCursor)

    def mouseReleaseEvent(self, evento):
        i = self._en(evento.pos())
        if i is not None and i in self.habilitados and evento.button() == Qt.LeftButton:
            self.elegido.emit(i)

    def paintEvent(self, _evento):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        centros = self._centros()
        escala = _escala(self)
        if len(centros) > 1:
            pista = QtCore.QRectF(centros[0].x(), 17, centros[-1].x() - centros[0].x(), 6)
            pintar_hundida(p, pista, 3)
            lleno = QtCore.QRectF(pista)
            lleno.setRight(centros[min(self.actual, len(centros) - 1)].x())
            if lleno.width() > 1:
                p.drawPixmap(QtCore.QPointF(lleno.x() - 5, lleno.y() - 5),
                             _halo(lleno.width(), lleno.height(), 3, 5, ACENTO, 110, escala))
                p.setPen(Qt.NoPen)
                p.setBrush(QtGui.QColor(ACENTO))
                p.drawRoundedRect(lleno, 3, 3)
        fuente = QtGui.QFont(self.font())
        fuente.setBold(True)
        for i, c in enumerate(centros):
            circulo = QtCore.QRectF(c.x() - 16, c.y() - 16, 32, 32)
            actual, hecho = i == self.actual, i in self.hechos
            if actual:
                p.drawPixmap(QtCore.QPointF(circulo.x() - 8, circulo.y() - 7),
                             _halo(32, 32, 16, 8, ACENTO, 200, escala))
                grad = QtGui.QLinearGradient(circulo.topLeft(), circulo.bottomLeft())
                grad.setColorAt(0, QtGui.QColor(ACENTO_CLARO))
                grad.setColorAt(1, QtGui.QColor(ACENTO))
                p.setPen(QtGui.QPen(QtGui.QColor(ACENTO_OSCURO), 1))
                p.setBrush(grad)
                p.drawEllipse(circulo)
                color_texto = QtGui.QColor("#ffffff")
            elif hecho:
                p.setPen(QtGui.QPen(QtGui.QColor(FILO_OSCURO), 1))
                p.setBrush(QtGui.QColor("#6e4029"))
                p.drawEllipse(circulo)
                color_texto = QtGui.QColor("#ffffff")
            else:
                p.drawPixmap(QtCore.QPointF(circulo.x() - 5, circulo.y() - 3), _halo(32, 32, 16, 5, "#000000", 140, escala))
                grad = QtGui.QLinearGradient(circulo.topLeft(), circulo.bottomLeft())
                grad.setColorAt(0, QtGui.QColor("#3a3b40"))
                grad.setColorAt(1, QtGui.QColor("#28292d"))
                p.setPen(QtGui.QPen(QtGui.QColor(FILO_OSCURO), 1))
                p.setBrush(grad)
                p.drawEllipse(circulo)
                color_texto = QtGui.QColor(TENUE if i in self.habilitados else APAGADO)
            p.setFont(fuente)
            p.setPen(color_texto)
            p.drawText(circulo, Qt.AlignCenter, "✓" if hecho and not actual else str(i + 1))
            p.setFont(self.font())
            p.setPen(QtGui.QColor(TEXTO if actual else (TENUE if i in self.habilitados else APAGADO)))
            p.drawText(QtCore.QRectF(c.x() - 50, 40, 100, 20), Qt.AlignHCenter | Qt.AlignTop, self.nombres[i])
        p.end()


class Segmento(QtWidgets.QFrame):
    """Elección entre unas pocas opciones, en una pista hundida (QSS). Emite ``cambiado(valor)``."""

    cambiado = QtCore.Signal(str)

    def __init__(self, opciones, parent=None):
        """``opciones``: lista de (valor, texto)."""
        super(Segmento, self).__init__(parent)
        rol(self, "pista")
        capa = QtWidgets.QHBoxLayout(self)
        capa.setContentsMargins(3, 3, 3, 3)
        capa.setSpacing(2)
        self.grupo = QtWidgets.QButtonGroup(self)
        self.grupo.setExclusive(True)
        self.botones = {}
        for valor, texto in opciones:
            b = QtWidgets.QToolButton()
            b.setText(texto)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumWidth(b.sizeHint().width())
            b.clicked.connect(lambda *_, v=valor: self.cambiado.emit(v))
            self.grupo.addButton(b)
            capa.addWidget(b)
            self.botones[valor] = b
        self.setSizePolicy(QtWidgets.QSizePolicy.Maximum, QtWidgets.QSizePolicy.Fixed)

    def valor(self):
        for v, b in self.botones.items():
            if b.isChecked():
                return v
        return None

    def poner(self, valor):
        b = self.botones.get(valor)
        if b is not None and not b.isChecked():
            b.setChecked(True)
