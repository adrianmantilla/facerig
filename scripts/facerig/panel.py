"""Panel de FaceRig, de la malla al rig animable: Normal (tres pasos) y Avanzado (seis pasos).

Solo habla con el controlador (``api.Controlador`` en Maya, uno falso en las pruebas).
"""

import contextlib
import os

import facerig
from facerig import comprobaciones, estilo, miniaturas, nombres, picker, plantillas
from facerig.errores import ErrorFaceRig
from facerig.i18n import t
from facerig.qt import QtCore, QtGui, QtWidgets, sigue_vivo

Qt = QtCore.Qt
OBJETO = "FaceRigPanel"
PASOS = ("preparar", "guias", "construir", "formas", "ajustar", "probar")
# las caras del panel, en el orden de su QStackedWidget (y de los botones de modo)
VISTAS = ("sencillo", "avanzado", "animar")
PIEZAS = ("cabeza", "ojo_L", "ojo_R", "dientes_sup", "dientes_inf", "lengua")
# las plantillas que se eligen en el panel; «auto» (Automático): la que sugiere la cabeza al colocar las guías
OPCIONES_PLANTILLA = ("auto", "realista", "cartoon")
CONTROL_BOCA = "C_boca_CTRL"
MODULOS = ("mandibula", "ojos", "cejas", "boca", "mejillas", "lengua", "orejas", "piel", "labios_pegajosos",
           "retoque", "cartoon")
ZONAS_POSE = (None, "boca", "ojos", "cejas", "mejillas", "mandibula", "orejas")
COLOR_ESTADO = {"bien": "#5fbf83", "aviso": "#e0a840", "error": "#e05a50"}
# Zonas de los botones del panel de expresiones (None = toda la cara)
ZONAS_PANEL = (None, "cejas", "ojos", "boca", "mejillas", "mandibula")
# Atributos del control de la boca con deslizador en Probar: (atributo, texto)
ATRIBUTOS_BOCA = (("pegajosos", "labios_pegajosos"), ("fruncir_O", "fruncir_o"), ("fruncir_U", "fruncir_u"),
                  ("labios_apretar", "labios_apretar"))
# Atributos de los ojos con deslizador en Probar: (control, atributo, texto, mínimo, máximo) en %; los del
# lado izquierdo mueven también el derecho
ATRIBUTOS_OJOS = (("C_mirada_CTRL", "sigue_cabeza", "mirada_sigue", 0, 100),
                  ("L_parpado_CTRL", "apretar", "apretar_ojos", 0, 100),
                  ("L_mirada_CTRL", "pupila", "pupila", -100, 100),
                  ("L_mirada_CTRL", "tamano_ojo", "tamano_ojo", 50, 180))
COLOR_FORMA = {"partida": "#9c9c9c", "esculpida": "#5fbf83", "espejo": "#8fc0e3", "importada": "#c9a0f0",
               "edicion": "#e0a840"}


def icono_cara(lado, escala=1.0):
    """El símbolo de FaceRig: una cara de línea en cobre (ojos y sonrisa)."""
    imagen = QtGui.QPixmap(int(lado * escala), int(lado * escala))
    imagen.setDevicePixelRatio(escala)
    imagen.fill(Qt.transparent)
    p = QtGui.QPainter(imagen)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    color = QtGui.QColor(estilo.ACENTO_CLARO)
    p.setPen(QtGui.QPen(color, lado * 0.08))
    p.setBrush(Qt.NoBrush)
    m = lado * 0.08
    p.drawEllipse(QtCore.QRectF(m, m, lado - 2 * m, lado - 2 * m))
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    for x in (0.37, 0.63):
        p.drawEllipse(QtCore.QPointF(lado * x, lado * 0.42), lado * 0.065, lado * 0.065)
    camino = QtGui.QPainterPath(QtCore.QPointF(lado * 0.32, lado * 0.62))
    camino.quadTo(QtCore.QPointF(lado * 0.5, lado * 0.8), QtCore.QPointF(lado * 0.68, lado * 0.62))
    p.setPen(QtGui.QPen(color, lado * 0.075, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawPath(camino)
    p.end()
    return imagen


def _boton(texto, accion=None, papel=None, ayuda=None):
    b = QtWidgets.QPushButton(texto)
    if papel:
        estilo.rol(b, papel)
    if ayuda:
        b.setToolTip(ayuda)
    if accion is not None:
        b.clicked.connect(lambda *_: accion())
    return b


def _rejilla(columnas, *widgets):
    """Botones en filas de ``columnas``, para que un panel estrecho no necesite barra horizontal.

    Un elemento (widget, n) ocupa n columnas."""
    w = QtWidgets.QWidget()
    capa = QtWidgets.QGridLayout(w)
    capa.setContentsMargins(0, 0, 0, 0)
    capa.setHorizontalSpacing(6)
    capa.setVerticalSpacing(4)
    fila = columna = 0
    for x in widgets:
        x, ancho = x if isinstance(x, tuple) else (x, 1)
        if columna + ancho > columnas:
            fila, columna = fila + 1, 0
        capa.addWidget(x, fila, columna, 1, ancho)
        columna += ancho
    for c in range(columnas):
        capa.setColumnStretch(c, 1)
    return w


def _nombre_plantilla(p):
    """El nombre de la plantilla ``p`` en el panel («auto»: Automático)."""
    return t("plantilla_auto") if p == "auto" else t("plantilla_" + p)


def _plantilla_elegida(datos):
    """La plantilla que eligió el usuario, o None con «Automático» (la que sugiera la cabeza)."""
    return datos.get("plantilla") if datos.get("plantilla_elegida") else None


def _accesorios(datos):
    """Los accesorios de ``datos`` como texto («PELO, pestañas»), o "" si no hay."""
    return ", ".join(n.split("|")[-1] for n in datos.get("accesorios") or [])


def _fila(*widgets, estirar=True):
    w = QtWidgets.QWidget()
    capa = QtWidgets.QHBoxLayout(w)
    capa.setContentsMargins(0, 0, 0, 0)
    capa.setSpacing(6)
    for x in widgets:
        if isinstance(x, int):
            capa.addStretch(x)
        else:
            capa.addWidget(x)
    if not estirar:
        capa.addStretch(1)
    return w


def _limpiar(capa):
    while capa.count():
        item = capa.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()


class CasillaControles(QtWidgets.QCheckBox):
    """La casilla «Ver controles»: enseña u oculta las curvas de animación de la cara en el visor. Se pone al día
    al enseñarse (otra casilla o el Outliner pueden haberlo cambiado)."""

    def __init__(self, controlador, parent=None):
        super(CasillaControles, self).__init__(t("ver_controles"), parent)
        self.c = controlador
        self.setToolTip(t("ver_controles_ayuda"))
        self.toggled.connect(self._cambiar)
        self.leer()

    def leer(self):
        try:
            visible = self.c.controles_visibles()
        except Exception:
            visible = None
        self.blockSignals(True)
        self.setEnabled(visible is not None)
        self.setChecked(visible is not False)
        self.blockSignals(False)

    def _cambiar(self, visible):
        try:
            self.c.controles_visibles(visible)
        except Exception:
            pass

    def showEvent(self, evento):
        self.leer()
        super(CasillaControles, self).showEvent(evento)


def casilla_controles(controlador):
    return CasillaControles(controlador)


class PanelGrande(QtWidgets.QWidget):
    """El panel de expresiones grande: barra con Simetría, Poner clave al soltar y Poner clave, y la cara
    debajo. Funciona solo (con su controlador) y, si el panel FaceRig está abierto, se enlaza con Probar."""

    def __init__(self, controlador, parent=None):
        super(PanelGrande, self).__init__(parent)
        self.c = controlador
        nombre = OBJETO + "Grande"
        estilo.aplicar(self, nombre)
        capa = QtWidgets.QVBoxLayout(self)
        capa.setContentsMargins(6, 6, 6, 6)
        capa.setSpacing(4)
        self.boton_simetria = _boton(t("simetria"), papel="alternar", ayuda=t("simetria_ayuda"))
        self.boton_simetria.setCheckable(True)
        self.check_clave = QtWidgets.QCheckBox(t("clave_al_soltar"))
        self.check_clave.setToolTip(t("clave_al_soltar_ayuda"))
        self.boton_clave = _boton(t("poner_clave"), self.poner_clave, "primario", t("clave_grande_ayuda"))
        self.check_controles = casilla_controles(controlador)
        capa.addWidget(_fila(self.boton_simetria, self.check_clave, 1))
        capa.addWidget(self.check_controles)
        capa.addWidget(self.boton_clave)
        self.picker = picker.PanelExpresiones(controlador)
        capa.addWidget(self.picker, 1)
        self.mensaje = estilo.etiqueta("", "tenue")
        capa.addWidget(self.mensaje)
        self.boton_simetria.toggled.connect(self._simetria)
        self.check_clave.toggled.connect(self._clave_al_soltar)

    def _simetria(self, activa):
        self.picker.simetria = activa

    def _clave_al_soltar(self, activa):
        self.picker.clave_al_soltar = activa

    def poner_clave(self):
        """Clave en este fotograma a los controles de la zona elegida, o de toda la cara."""
        zona = self.picker.zona
        try:
            n = self.c.poner_clave(None if zona is None else [zona])
        except ErrorFaceRig as error:
            estilo.rol(self.mensaje, "aviso")
            self.mensaje.setText(t(error.clave, **error.valores))
            return None
        except Exception as error:  # que un fallo de Maya no deje el panel colgado
            estilo.rol(self.mensaje, "aviso")
            self.mensaje.setText(t("error_inesperado", error=str(error)))
            return None
        estilo.rol(self.mensaje, "bien")
        self.mensaje.setText(t("claves_puestas", n=n))
        self.picker.leer()
        return n


def nuevo_grande(controlador, parent=None):
    """El panel de expresiones grande, sin ventana: Maya lo mete en su panel acoplable."""
    return PanelGrande(controlador, parent)


class DialogoAuditoria(QtWidgets.QDialog):
    """La auditoría del modelo, en su propia ventana: todo lo que FaceRig mira de la cabeza y sus piezas, con
    su «Arreglar», «Arreglar todo» y «Volver a revisar». Usa el panel para llamar al controlador."""

    def __init__(self, panel, parent=None):
        super(DialogoAuditoria, self).__init__(parent)
        self.panel = panel
        self.setWindowTitle(t("auditoria"))
        estilo.aplicar(self, OBJETO + "Auditoria")
        self.resize(460, 560)
        capa = QtWidgets.QVBoxLayout(self)
        capa.setContentsMargins(14, 12, 14, 12)
        capa.setSpacing(8)
        capa.addWidget(estilo.etiqueta(t("auditoria"), "grande"))
        capa.addWidget(estilo.etiqueta(t("auditoria_texto"), "tenue", ajuste=True))
        self.boton_todo = _boton(t("arreglar_todo"), self.panel._arreglar_todo, "primario")
        capa.addWidget(self.boton_todo)
        area = QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QtWidgets.QFrame.NoFrame)
        interior = QtWidgets.QWidget()
        self.capa_resultados = QtWidgets.QVBoxLayout(interior)
        self.capa_resultados.setSpacing(6)
        self.capa_resultados.addStretch(1)
        area.setWidget(interior)
        capa.addWidget(area, 1)
        self.mensaje = estilo.etiqueta("", None, ajuste=True)
        capa.addWidget(self.mensaje)
        capa.addWidget(_fila(_boton(t("volver_a_revisar"), self.panel._revisar),
                             _boton(t("cerrar"), self.close)))

    def poner(self, resultados):
        _limpiar(self.capa_resultados)
        # primero lo que hay que mirar: errores, avisos y al final lo que está bien
        orden = {"error": 0, "aviso": 1, "bien": 2}
        resultados = sorted(resultados, key=lambda r: orden.get(r.estado, 3))
        self.boton_todo.setVisible(len(comprobaciones.pendientes(resultados)) > 1)
        self.panel._poner_resultados(self.capa_resultados, resultados, self.panel._arreglar)
        self.capa_resultados.addStretch(1)

    def avisar(self, texto, papel="bien"):
        estilo.rol(self.mensaje, papel)
        self.mensaje.setText(texto)


class PanelFaceRig(QtWidgets.QWidget):
    """El panel de FaceRig. Tiene dos caras sobre el mismo rig:

    * **Normal** (``modo`` sencillo, espacio «FaceRig»): tres pasos (Cabeza, Guías, Animar) y un botón
      principal en cada uno; reconocer piezas, revisar, arreglar, colocar guías y comprobar van solos.
    * **Avanzado** (espacio «FaceRig Avanzado»): los seis pasos en pestañas, en cualquier orden, con
      todas las herramientas a la vista.
    """

    def __init__(self, controlador, padre_dialogos=None, parent=None, abrir_grande=None, abrir_pistas=None,
                 cerrar_pistas=None):
        super(PanelFaceRig, self).__init__(parent)
        self.c = controlador
        self.padre_dialogos = padre_dialogos or self
        # En Maya, el panel de expresiones grande va en su propio panel acoplable: lo abre esta función.
        self.abrir_grande = abrir_grande
        # y el editor de pistas del modo Animar, en otro: lo abren y lo cierran estas
        self.abrir_pistas = abrir_pistas
        self.cerrar_pistas = cerrar_pistas
        self.grande = None
        self._ocupado = False
        self.fallo = False
        self.paso_normal = 2  # se queda en el último paso al que se ha llegado
        estilo.aplicar(self, OBJETO)
        self.setMinimumWidth(330)

        capa = QtWidgets.QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        capa.addWidget(self._cabecera())

        self.vistas = QtWidgets.QStackedWidget()
        self.vistas.addWidget(self._vista_normal())
        self.vistas.addWidget(self._vista_avanzada())
        self.vistas.addWidget(self._vista_animar())
        capa.addWidget(self.vistas, 1)

        pie = QtWidgets.QFrame()
        estilo.rol(pie, "pie")
        pie_capa = QtWidgets.QVBoxLayout(pie)
        pie_capa.setContentsMargins(14, 8, 14, 10)
        self.mensaje = estilo.etiqueta("", None, ajuste=True)
        self.mensaje.setTextInteractionFlags(Qt.TextSelectableByMouse)
        pie_capa.addWidget(self.mensaje)
        capa.addWidget(pie)

        # «Clave al soltar» viene apagado: las claves se ponen cuando se pide (botón «Poner clave»)
        self.check_clave.setChecked(False)
        self.selector_modo.cambiado.connect(self.poner_modo)
        self.selector_modo.poner(self._modo())
        self.vistas.setCurrentIndex(VISTAS.index(self._modo()))
        self.ir_a(self._paso_inicial(), guardar=False)
        if self._modo() == "animar":
            self._entrar_animar(abrir=False)
        if self.vistas.currentIndex() == 0:
            self.refrescar()

    # --- utilidades ---------------------------------------------------------------------------------

    def _modo(self):
        return self.c.ajustes["modo"] if self.c.ajustes["modo"] in VISTAS else "sencillo"

    def _cabecera(self):
        marco = QtWidgets.QFrame()
        estilo.rol(marco, "cabecera")
        capa = QtWidgets.QVBoxLayout(marco)
        capa.setContentsMargins(14, 12, 12, 6)
        capa.setSpacing(8)
        fila = QtWidgets.QHBoxLayout()
        fila.setSpacing(8)
        logo = QtWidgets.QLabel()
        logo.setPixmap(icono_cara(22, self.devicePixelRatioF()))
        fila.addWidget(logo)
        titulo = estilo.etiqueta("FaceRig", "titulo")
        titulo.setToolTip("FaceRig " + facerig.__version__)
        fila.addWidget(titulo)
        fila.addStretch(1)
        self.boton_espacio = QtWidgets.QPushButton()
        estilo.rol(self.boton_espacio, "icono")
        self.boton_espacio.clicked.connect(self._alternar_espacio)
        fila.addWidget(self.boton_espacio)
        ayuda = QtWidgets.QPushButton("?")
        estilo.rol(ayuda, "icono")
        ayuda.setToolTip(t("guia_de_uso"))
        ayuda.clicked.connect(self.abrir_guia)
        fila.addWidget(ayuda)
        capa.addLayout(fila)
        self.selector_modo = estilo.Segmento((("sencillo", t("modo_sencillo")), ("avanzado", t("modo_avanzado")),
                                              ("animar", t("modo_animar"))))
        self.selector_modo.setToolTip(t("modo_ayuda"))
        self.selector_modo.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        for b in self.selector_modo.botones.values():
            b.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        capa.addWidget(self.selector_modo)
        return marco

    def _seccion(self, capa, clave):
        marco, interior = estilo.tarjeta()
        interior.addWidget(estilo.seccion(t(clave)))
        capa.addWidget(marco)
        return interior

    def avisar(self, texto, papel="bien"):
        estilo.rol(self.mensaje, papel)
        self.mensaje.setText(texto)
        dialogo = getattr(self, "dialogo_auditoria", None)
        if sigue_vivo(dialogo) and dialogo.isVisible():
            dialogo.avisar(texto, papel)

    def hacer(self, funcion, *args, **kwargs):
        """Llama al controlador y enseña el error (traducido) si lo hay. Devuelve el resultado o None. Todo lo que
        cambia en la escena es un solo paso de la cola de deshacer de Maya (``_bloque_deshacer``): un Ctrl+Z deshace
        la acción entera."""
        if self._ocupado:
            return None
        self._ocupado = True
        self.fallo = False
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            with self._bloque_deshacer(funcion):
                return funcion(*args, **kwargs)
        except ErrorFaceRig as error:
            self.fallo = True
            self.avisar(t(error.clave, **error.valores), "aviso")
        except Exception as error:  # que un fallo de Maya no deje el panel colgado
            self.fallo = True
            self.avisar(t("error_inesperado", error=str(error)), "aviso")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            self._ocupado = False
        return None

    def _bloque_deshacer(self, funcion):
        """El bloque de deshacer del controlador (``bloque_deshacer``) con el nombre de la acción; uno vacío (una
        consulta) no deja nada en la cola."""
        bloque = getattr(self.c, "bloque_deshacer", None)
        if bloque is None:
            return contextlib.nullcontext()
        return bloque(getattr(funcion, "__name__", "accion").strip("_<>") or "accion")

    def _formas_de_antes(self):
        """Antes de quitar el rig: si lo hizo otra versión de FaceRig (``rig_de_otra_version``), al construir otra vez
        sus formas de partida se rehacen con esta y la cara cambia. Pregunta si se conservan las de antes. Devuelve
        True (conservarlas), False (rehacerlas; sin preguntar con un rig de esta versión) o None (no seguir)."""
        if not self.hacer(self.c.rig_de_otra_version):
            return False
        caja = QtWidgets.QMessageBox(self.padre_dialogos)
        caja.setIcon(QtWidgets.QMessageBox.Question)
        caja.setWindowTitle(t("rig_otra_version_titulo"))
        caja.setText(t("rig_otra_version_texto"))
        conservar = caja.addButton(t("rig_otra_version_conservar"), QtWidgets.QMessageBox.AcceptRole)
        rehacer = caja.addButton(t("rig_otra_version_rehacer"), QtWidgets.QMessageBox.DestructiveRole)
        caja.addButton(QtWidgets.QMessageBox.Cancel)
        # por defecto rehacerlas, como antes de preguntar: las que se conservan quedan como esculpidas y no siguen a
        # las guías si se mueven (y casi siempre se vuelve a guías para moverlas)
        caja.setDefaultButton(rehacer)
        caja.exec()
        boton = caja.clickedButton()
        return True if boton is conservar else False if boton is rehacer else None

    def _pregunta(self, clave_titulo, clave_texto, **valores):
        r = QtWidgets.QMessageBox.question(self.padre_dialogos, t(clave_titulo), t(clave_texto, **valores))
        return r == QtWidgets.QMessageBox.Yes

    def _carpeta(self):
        try:
            return self.c.ajustes.datos
        except AttributeError:
            return os.path.expanduser("~")

    def _paso_inicial(self):
        try:
            return max(0, min(int(self.c.paso()), len(PASOS) - 1))
        except Exception:
            return 0

    # --- modo y espacio de trabajo -------------------------------------------------------------------

    def poner_modo(self, modo):
        """Normal (sencillo), Avanzado o Animar. Dentro de un espacio de FaceRig, cambia también de espacio. Animar
        pone en el panel lo de Probar y abre el editor de pistas; al salir de él, se cierra el editor y se quita lo
        que se veía de la línea de tiempo (lo que no se ha creado como animación)."""
        modo = modo if modo in VISTAS else "sencillo"
        antes = self._modo()
        self.c.ajustes["modo"] = modo
        self.selector_modo.poner(modo)
        if antes == "animar" and modo != "animar":
            self._salir_animar()
        self.vistas.setCurrentIndex(VISTAS.index(modo))
        if self.hacer(self.c.modo_activo):
            self.hacer(self.c.entrar_modo, modo)
        if modo == "animar":
            self._entrar_animar(abrir=antes != "animar")
        elif modo == "avanzado":
            self.ir_a(self.c.paso() if self.c.paso() is not None else 0, guardar=False)
        else:
            self.refrescar()

    def _alternar_espacio(self):
        if self.hacer(self.c.modo_activo):
            self.hacer(self.c.salir_modo)
        else:
            self.hacer(self.c.entrar_modo, self._modo())
        self._poner_boton_espacio()

    def _poner_boton_espacio(self):
        activo = bool(self.hacer(self.c.modo_activo))
        self.boton_espacio.setText(t("salir_espacio") if activo else t("entrar_espacio"))
        self.boton_espacio.setToolTip(t("salir_espacio_ayuda") if activo else t("entrar_espacio_ayuda"))

    def abrir_guia(self):
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        ruta = os.path.join(raiz, "GUIA_DE_USO.md")
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(ruta))

    def refrescar(self):
        """Vuelve a leer la escena para lo que se ve."""
        self._poner_boton_espacio()
        if self.vistas.currentIndex() == 0:
            self._refrescar_normal()
            return
        if self.vistas.currentIndex() == VISTAS.index("animar"):
            self._refrescar_probar()
            return
        n = self.paginas.currentIndex()
        (self._refrescar_preparar, self._refrescar_guias, self._refrescar_construir, self._refrescar_formas,
         self._refrescar_ajustar, self._refrescar_probar)[n]()

    def cerrar(self, salir=True):
        """Para lo que se mueve en el panel y, con ``salir``, sale del espacio de FaceRig. Desde el cierre que hace
        Maya (``closeCommand``) va sin ``salir``: Maya puede estar cambiando de espacio y no se le puede cambiar otro
        a la vez; ``interfaz_maya`` sale luego."""
        for pk in (self.picker, self.picker_normal):
            pk.temporizador.stop()
        if salir and self.c.modo_activo():
            self.hacer(self.c.salir_modo)

    # --- Normal: tres pasos ----------------------------------------------------------------------------

    def _vista_normal(self):
        vista = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(vista)
        capa.setContentsMargins(8, 4, 8, 0)
        capa.setSpacing(6)
        self.pasos_normal = estilo.Pasos((t("n_paso_cabeza"), t("n_paso_guias"), t("n_paso_animar")))
        self.pasos_normal.elegido.connect(self._elegir_normal)
        capa.addWidget(self.pasos_normal)
        self.paginas_normal = QtWidgets.QStackedWidget()
        for construir in (self._normal_cabeza, self._normal_guias, self._normal_animar):
            area = QtWidgets.QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QtWidgets.QFrame.NoFrame)
            tarjeta = estilo.Tarjeta(14, 10)
            construir(tarjeta.capa)
            area.setWidget(tarjeta)
            self.paginas_normal.addWidget(area)
        capa.addWidget(self.paginas_normal, 1)
        return vista

    def _cabeza_de_paso(self, capa, numero, titulo, texto):
        capa.addWidget(estilo.seccion(t("n_de", n=numero)))
        capa.addWidget(estilo.etiqueta(titulo, "grande"))
        texto = estilo.etiqueta(texto, "tenue", ajuste=True)
        capa.addWidget(texto)
        return texto

    def _normal_cabeza(self, capa):
        self._cabeza_de_paso(capa, 1, t("n_cabeza_titulo"), t("n_cabeza_texto"))
        capa.addWidget(estilo.seccion(t("n_estilo")))
        self.selector_plantilla = estilo.Segmento([(p, _nombre_plantilla(p)) for p in OPCIONES_PLANTILLA])
        self.selector_plantilla.setToolTip(t("plantilla_ayuda"))
        self.selector_plantilla.cambiado.connect(self._cambiar_plantilla)
        capa.addWidget(self.selector_plantilla)
        self.etiqueta_plantilla = estilo.etiqueta("", "tenue", ajuste=True)
        capa.addWidget(self.etiqueta_plantilla)
        marco, self.capa_estado_cabeza = estilo.hundida(12, 6)
        capa.addWidget(marco)
        capa.addWidget(_boton(t("auditar"), self.auditar, ayuda=t("auditar_ayuda")))
        capa.addStretch(1)
        self.boton_preparar = estilo.BotonPrincipal(t("n_preparar"))
        self.boton_preparar.clicked.connect(self.preparar_normal)
        capa.addWidget(self.boton_preparar)

    def _normal_guias(self, capa):
        self._cabeza_de_paso(capa, 2, t("n_guias_titulo"), t("n_guias_texto"))
        self.interruptor_espejo = estilo.Interruptor(t("n_simetria_guias"))
        self.interruptor_espejo.setChecked(bool(self.c.ajustes["espejo_guias"]))
        self.interruptor_espejo.toggled.connect(self._espejo_guias)
        capa.addWidget(self.interruptor_espejo)
        marco, self.capa_estado_guias = estilo.hundida(12, 6)
        capa.addWidget(marco)
        capa.addStretch(1)
        self.boton_recolocar = _boton(t("n_volver_a_colocar"), self._colocar)
        capa.addWidget(self.boton_recolocar)
        self.boton_construir_normal = estilo.BotonPrincipal(t("n_construir"))
        self.boton_construir_normal.clicked.connect(self.construir_normal)
        capa.addWidget(self.boton_construir_normal)

    def _normal_animar(self, capa):
        capa.addWidget(estilo.seccion(t("n_de", n=3)))
        capa.addWidget(estilo.etiqueta(t("n_animar_titulo"), "grande"))
        self.estado_animar = estilo.etiqueta("", "bien", ajuste=True)
        capa.addWidget(self.estado_animar)
        self.picker_normal = picker.PanelExpresiones(self.c)
        capa.addWidget(self.picker_normal)
        self.interruptor_simetria = estilo.Interruptor(t("simetria"))
        self.interruptor_simetria.setToolTip(t("simetria_ayuda"))
        self.interruptor_simetria.toggled.connect(self._simetria)
        self.interruptor_clave = estilo.Interruptor(t("clave_al_soltar"))
        self.interruptor_clave.setToolTip(t("clave_al_soltar_ayuda"))
        self.interruptor_clave.toggled.connect(self._clave_al_soltar)
        capa.addWidget(self.interruptor_simetria)
        capa.addWidget(self.interruptor_clave)
        self.boton_clave_normal = estilo.BotonPrincipal(t("n_poner_clave"))
        self.boton_clave_normal.clicked.connect(self._clave_normal)
        capa.addWidget(self.boton_clave_normal)
        capa.addWidget(estilo.seccion(t("n_poses")))
        self.lista_poses_normal = QtWidgets.QListWidget()
        self.lista_poses_normal.setViewMode(QtWidgets.QListView.IconMode)
        self.lista_poses_normal.setFlow(QtWidgets.QListView.LeftToRight)
        self.lista_poses_normal.setResizeMode(QtWidgets.QListView.Adjust)
        self.lista_poses_normal.setMovement(QtWidgets.QListView.Static)
        self.lista_poses_normal.setIconSize(QtCore.QSize(32, 32))
        self.lista_poses_normal.setGridSize(QtCore.QSize(74, 62))
        self.lista_poses_normal.setFixedHeight(3 * 62 + 10)  # tres filas: que no la aplaste la tarjeta
        self.lista_poses_normal.setToolTip(t("n_poses_ayuda"))
        self.lista_poses_normal.itemClicked.connect(self._pose_normal)
        capa.addWidget(self.lista_poses_normal)
        capa.addWidget(_fila(_boton(t("n_restablecer"), self._restablecer_normal),
                             _boton(t("panel_grande"), self.abrir_expresiones)))
        enlace = _boton(t("n_a_avanzado"), lambda: self.poner_modo("avanzado"), "enlace")
        capa.addWidget(enlace)

    def _estado_normal(self):
        """El paso de Normal al que se ha llegado: 0 sin guías, 1 con guías, 2 con el rig hecho."""
        if self.hacer(self.c.construido):
            return 2
        if self.hacer(self.c.hay_guias):
            return 1
        return 0

    def ir_normal(self, i):
        i = max(0, min(int(i), 2))
        self.paso_normal = i
        self.paginas_normal.setCurrentIndex(i)
        self.hacer(self.c.poner_paso, (0, 1, 5)[i])
        self._refrescar_normal()

    def _elegir_normal(self, i):
        """Pulsar un paso ya hecho. Volver de Animar a las guías desmonta el rig (las formas se guardan)."""
        if i < 2 and self._estado_normal() == 2:
            if self.hacer(self.c.rig_de_otra_version):  # pregunta si se conservan sus formas (o no sigue)
                de_antes = self._formas_de_antes()
                if de_antes is None:
                    return
            elif self._pregunta("n_volver_titulo", "n_volver_texto"):
                de_antes = False
            else:
                return
            self.hacer(self.c.volver_a_guias, de_antes)
            if self.fallo:
                return
            self.avisar(t("vuelto_a_guias_formas_de_antes") if de_antes else t("vuelto_a_guias"))
        self.ir_normal(i)

    def _refrescar_normal(self):
        llegado = self._estado_normal()
        if self.paso_normal > llegado:
            self.paso_normal = llegado
        if llegado == 2:  # con el rig hecho se anima; para volver, se pulsa el paso
            self.paso_normal = 2
        self.paginas_normal.setCurrentIndex(self.paso_normal)
        self.pasos_normal.poner(self.paso_normal, hechos=range(llegado), habilitados=range(llegado + 1))
        datos = self.hacer(self.c.datos) or {}
        self._poner_plantilla(datos)
        self.selector_plantilla.setEnabled(llegado < 2)  # con guías también: se vuelven a colocar con la nueva
        self.boton_preparar.setText(t("n_preparar_otra_vez") if llegado >= 1 else t("n_preparar"))
        if self.paso_normal == 0 and not self.capa_estado_cabeza.count():
            piezas = [t("pieza_" + k) for k in self.hacer(self.c.piezas_en_escena) or []]  # no las de datos viejos
            filas = [("bien", t("n_estado_piezas", piezas=", ".join(piezas)))] if piezas else \
                [(None, t("n_sin_preparar"))]
            if piezas and _accesorios(datos):
                filas.append(("bien", t("n_estado_accesorios", mallas=_accesorios(datos))))
            self._estado(self.capa_estado_cabeza, filas)
        elif self.paso_normal == 1:
            n = sum(len([c for c in claves if not c.startswith("R_")])
                    for claves in (self.hacer(self.c.guias_por_zona) or {}).values())
            self.interruptor_espejo.blockSignals(True)
            self.interruptor_espejo.setChecked(bool(self.c.ajustes["espejo_guias"]))
            self.interruptor_espejo.blockSignals(False)
            self._estado(self.capa_estado_guias, [("bien", t("n_guias_estado", n=n)), (None, t("n_guias_truco"))])
        elif self.paso_normal == 2:
            avisos = [r for r in (self.hacer(self.c.comprobacion) or []) if r.estado != "bien"]
            estilo.rol(self.estado_animar, "aviso" if avisos else "bien")
            self.estado_animar.setText(t("n_animar_avisos", n=len(avisos)) if avisos else t("n_animar_listo"))
            self._refrescar_poses(self.lista_poses_normal)
            self.picker_normal.olvidar_rangos()
            self.picker_normal.leer()

    def _estado(self, capa, filas):
        """Llena una caja hundida con filas (estado, texto): ✓ bien, ! aviso, × error, nada = texto tenue."""
        _limpiar(capa)
        for estado_, texto in filas:
            marca = {"bien": "\u2713  ", "aviso": "!  ", "error": "\u00d7  "}.get(estado_, "")
            capa.addWidget(estilo.etiqueta(marca + texto, estado_ or "tenue", ajuste=True))

    # avisos de la revisión que se enseñan en Normal: lo que el usuario tiene que saber aunque no pare (los demás se
    # arreglan solos o no cambian nada para él)
    AVISOS_NORMAL = ("chk_otra_cabeza", "chk_centrada", "chk_ojos", "chk_simetria", "chk_restos")

    @classmethod
    def _filas_avisos(cls, antes, despues):
        """Filas de aviso tras preparar (``antes`` y ``despues``: la revisión de antes y de después de los arreglos):
        si se ha llevado a X = 0 (la cabeza se ha movido en la escena) o se ha hecho simétrica (la textura queda en
        espejo) («Arreglar todo» puede no decir lo que ha hecho si al final faltan los labios) y los avisos de
        ``AVISOS_NORMAL`` que quedan."""
        hecho = [a for a in comprobaciones.pendientes(antes) if a not in comprobaciones.pendientes(despues)]
        filas = []
        if "centrar" in hecho:
            sitio = next(r for r in antes if r.clave == "chk_centrada")
            filas.append(("aviso", t("n_aviso_centrar", **sitio.valores)))
        # sin centrar no se ofrece «simetria» (cortaría por X = 0): «Arreglar todo» vuelve a revisar tras centrar y la
        # hace entonces, y solo se ve en que la simetría ha pasado de aviso a bien
        simetria = [next((r.estado for r in lista if r.clave == "chk_simetria"), None) for lista in (antes, despues)]
        if "simetria" in hecho or ("centrar" in hecho and simetria == ["aviso", "bien"]):
            filas.append(("aviso", t("n_aviso_simetria")))
        return filas + [("aviso", t("{}_{}".format(r.clave, r.estado), **r.valores)) for r in despues
                        if r.estado == "aviso" and r.clave in cls.AVISOS_NORMAL]

    def preparar_normal(self):
        """El botón «Preparar cabeza»: piezas, revisión, arreglos seguros y guías, de una vez. Si la revisión da un
        error que impide seguir (la cara no mira hacia +Z, la cabeza va unida al cuerpo...), no se arregla nada: se
        para y lo dice, y la vez siguiente se vuelven a reconocer las piezas (con la cabeza ya girada, por ejemplo, se
        reconocen los ojos). Con guías ya puestas no se arregla nada (como siempre): si la cabeza no está en X = 0 o
        no está recta («centrar»), también se para antes de volver a colocarlas, porque las guías van por X = 0 y las
        del lado derecho y las del centro saldrían fuera de su sitio. Los avisos que conviene saber salen como filas de
        aviso (``_filas_avisos``)."""
        filas = []
        if self.hacer(self.c.hay_guias):
            if not self._pregunta("colocar_guias", "colocar_guias_otra_vez"):
                self.ir_normal(1)
                return
        mallas = (self.hacer(self.c.datos) or {}).get("mallas", {})
        avisos = []  # de «Reconocer piezas», junto a las piezas
        if not mallas.get("cabeza") or getattr(self, "_reconocer_otra_vez", False):
            self._reconocer_otra_vez = False
            self.hacer(self.c.detectar)
            avisos = self.hacer(self.c.avisos_piezas) or []
            mallas = (self.hacer(self.c.datos) or {}).get("mallas", {})
        piezas = [t("pieza_" + k) for k in self.hacer(self.c.piezas_en_escena) or []]
        if not mallas.get("cabeza"):
            self._estado(self.capa_estado_cabeza, [("error", t("ninguna_reconocida"))] + [("aviso", a) for a in avisos])
            self.avisar(t("ninguna_reconocida"), "aviso")
            return
        filas.append(("bien", t("n_estado_piezas", piezas=", ".join(piezas))))
        filas += [("aviso", a) for a in avisos]
        accesorios = _accesorios(self.hacer(self.c.datos) or {})
        if accesorios:
            filas.append(("bien", t("n_estado_accesorios", mallas=accesorios)))
        de_piezas = len(filas)  # las filas de las piezas (y sus avisos y accesorios): cambian si se reconocen otra vez
        sin_labios = None
        resultados = antes = self.hacer(self.c.revisar) or []
        malos = [r for r in resultados if r.estado == "error" and r.arreglo != "labios"]
        pendientes = comprobaciones.pendientes(resultados)
        # con un error que impide seguir no se arregla nada (salvo volver a reconocer las piezas, que puede quitarlo)
        if pendientes and not self.hacer(self.c.hay_guias) and (not malos or "reiniciar" in pendientes):
            hechos = self.hacer(self.c.arreglar_todo)
            if self.fallo:
                sin_labios = self.mensaje.text()  # se separan luego con las guías (antes de construir)
            resultados = self.hacer(self.c.revisar) or []
            # lo que ya no está pendiente se ha hecho (aunque «Arreglar todo» no lo diga porque faltan los labios)
            hechas = [a for a in pendientes if a not in comprobaciones.pendientes(resultados)]
            if "reiniciar" in hechas or "centrar" in hechas:  # las piezas se han vuelto a reconocer
                datos = self.hacer(self.c.datos) or {}
                piezas_ = [("bien", t("n_estado_piezas", piezas=", ".join(
                    t("pieza_" + k) for k in self.hacer(self.c.piezas_en_escena) or [])))]
                piezas_ += [("aviso", a) for a in self.hacer(self.c.avisos_piezas) or []]
                accesorios = _accesorios(datos)
                if accesorios:
                    piezas_.append(("bien", t("n_estado_accesorios", mallas=accesorios)))
                filas[:de_piezas] = piezas_
            if hechos:
                filas.append(("bien", t("n_estado_arreglos", lista=", ".join(t("arreglo_" + h) for h in hechos))))
        malos = [r for r in resultados if r.estado == "error" and r.arreglo != "labios"]
        if malos:
            filas += [("error", t("{}_{}".format(r.clave, r.estado), **r.valores)) for r in malos]
            filas.append((None, t("n_problemas")))
            self._estado(self.capa_estado_cabeza, filas)
            self.avisar(t("revisar_bloquea"), "aviso")
            self._reconocer_otra_vez = True
            return
        # sin centrar, las guías del lado derecho y las del centro saldrían fuera de su sitio: con guías puestas no se
        # arregla, y si «Arreglar todo» no ha podido (una pieza conectada...), lo dice su error (no es de los labios)
        if "centrar" in comprobaciones.pendientes(resultados) and (sin_labios or self.hacer(self.c.hay_guias)):
            sitio = next(r for r in resultados if r.clave == "chk_centrada")
            if sin_labios:
                filas += [("error", sin_labios), ("aviso", t("chk_centrada_aviso", **sitio.valores))]
            else:
                filas.append(("error", t("n_centrar_con_guias", **sitio.valores)))
            filas.append((None, t("n_problemas")))
            self._estado(self.capa_estado_cabeza, filas)
            self.avisar(t("revisar_bloquea"), "aviso")
            return
        filas.append(("bien", t("n_estado_revisada")))
        filas += self._filas_avisos(antes, resultados)
        n = self.hacer(self.c.colocar_guias, _plantilla_elegida(self.hacer(self.c.datos) or {}))
        if not n:
            self._estado(self.capa_estado_cabeza, filas)
            return
        n = self._plantilla_dudosa(n)
        filas.append(("bien", t("guias_colocadas", n=n)))
        filas.append(("bien", self._texto_estado_plantilla(self.hacer(self.c.datos) or {})))
        if sin_labios:
            filas.append(("aviso", t("n_labios_luego")))
        self._estado(self.capa_estado_cabeza, filas)
        self.avisar(t("guias_colocadas", n=n))
        self.ir_normal(1)

    def _plantilla_dudosa(self, n):
        """Tras colocar las guías: si el usuario no eligió la plantilla y la cabeza está en el límite entre realista y
        cartoon, se le pregunta y se vuelven a colocar con su respuesta. Devuelve cuántas guías hay."""
        datos = self.hacer(self.c.datos) or {}
        s = datos.get("sugerencia")
        if not s or not s.get("dudosa") or datos.get("plantilla_elegida"):
            return n
        cartoon = self._pregunta("plantilla_dudosa_titulo", "plantilla_dudosa", **self._valores_sugerencia(s))
        return self.hacer(self.c.colocar_guias, "cartoon" if cartoon else "realista") or n

    @staticmethod
    def _valores_sugerencia(s):
        indice = s.get("indice")
        if indice is None:  # sugerencia guardada antes de haber índice
            indice = round(plantillas.indice_ojo(s["r_D"], s["abertura_D"]), 3)
        return {"sugerida": t("plantilla_" + s["plantilla"]), "r": s["r_D"], "abertura": s["abertura_D"],
                "indice": indice, "limite_r": plantillas.SUGERIR_OJO, "limite_abertura": plantillas.SUGERIR_ABERTURA}

    def _texto_sugerencia(self, s):
        return t("plantilla_sugerida", **self._valores_sugerencia(s))

    @staticmethod
    def _texto_estado_plantilla(datos):
        nombre = t("plantilla_" + (datos.get("plantilla") or "realista"))
        if datos.get("plantilla_elegida"):
            return t("n_estado_plantilla", plantilla=nombre)
        return t("n_estado_plantilla_auto", plantilla=nombre)

    def _texto_plantilla(self, datos):
        """Lo que se ve bajo el selector de la plantilla: con «Automático», qué hará o qué plantilla ha salido; y
        lo que sugiere la cabeza, si ya se ha mirado."""
        s = datos.get("sugerencia")
        partes = []
        if not datos.get("plantilla_elegida"):
            partes.append(self._texto_estado_plantilla(datos) if s else t("plantilla_auto_ayuda"))
        if s:
            partes.append(self._texto_sugerencia(s))
        return " ".join(partes)

    def _poner_plantilla(self, datos=None):
        """El selector de Normal y el de Avanzado con la plantilla de la escena («Automático» si el usuario no ha
        elegido ninguna) y, debajo, lo que sugiere la cabeza. No avisa de cambios: solo enseña."""
        if datos is None:
            datos = self.hacer(self.c.datos) or {}
        valor = _plantilla_elegida(datos) or "auto"
        self.selector_plantilla.poner(valor)
        i = self.combo_plantilla.findData(valor)
        if i >= 0 and i != self.combo_plantilla.currentIndex():
            self.combo_plantilla.blockSignals(True)
            self.combo_plantilla.setCurrentIndex(i)
            self.combo_plantilla.blockSignals(False)
        texto = self._texto_plantilla(datos)
        for etiqueta in (self.etiqueta_plantilla, self.etiqueta_sugerencia):
            etiqueta.setText(texto)
            etiqueta.setVisible(bool(texto))

    def _cambiar_plantilla(self, valor):
        """Elegir plantilla en Normal o en Avanzado («auto»: la que sugiera la cabeza). Sin guías se apunta para
        cuando se coloquen; con guías (y sin rig) se pregunta, como al preparar otra vez, y se vuelven a colocar con
        ella. Si dice que no, o ya hay rig, el selector vuelve a lo que había."""
        datos = self.hacer(self.c.datos) or {}
        if valor == (_plantilla_elegida(datos) or "auto"):
            return
        if self.hacer(self.c.construido):
            self._poner_plantilla(datos)
            return
        elegir = {"plantilla_elegida": False} if valor == "auto" else {"plantilla": valor, "plantilla_elegida": True}
        if not self.hacer(self.c.hay_guias):
            self.hacer(self.c.cambiar, **elegir)
            self._poner_plantilla()
            return
        if not self._pregunta("plantilla_cambiar_titulo", "plantilla_cambiar", plantilla=_nombre_plantilla(valor)):
            self._poner_plantilla(datos)
            return
        if valor == "auto":
            self.hacer(self.c.cambiar, **elegir)
            n = self.hacer(self.c.colocar_guias)
            if n:
                n = self._plantilla_dudosa(n)
        else:
            n = self.hacer(self.c.colocar_guias, valor)
        if n:
            self.avisar(t("guias_colocadas", n=n))
            if self.vistas.currentIndex() == 0 and self.capa_estado_cabeza.count():
                self._estado(self.capa_estado_cabeza, [("bien", t("guias_colocadas", n=n)),
                                                       ("bien", self._texto_estado_plantilla(
                                                           self.hacer(self.c.datos) or {}))])
        self.refrescar()

    def construir_normal(self):
        """El botón «Construir rig»: separa los labios si hace falta (ya con las guías), construye y comprueba."""
        pendientes = comprobaciones.pendientes(self.hacer(self.c.revisar) or [])
        for que in ("labios", "boca"):
            if que in pendientes:
                self.hacer(self.c.arreglar, que)
                if self.fallo:
                    return
        r = self.hacer(self.c.construir)
        if not r:
            return
        self.avisar(t("construido", **r))
        self.ir_normal(2)

    def _espejo_guias(self, activo):
        self.hacer(self.c.espejo_guias, activo)
        self.check_espejo.blockSignals(True)
        self.check_espejo.setChecked(activo)
        self.check_espejo.blockSignals(False)

    def _pose_normal(self, item):
        nombre = item.data(Qt.UserRole)
        if nombre:
            self.hacer(self.c.aplicar_pose, nombre, 1.0, None, self.check_clave.isChecked())
            for pk in self._pickers():
                pk.leer()

    def _clave_normal(self):
        zona = self.picker_normal.zona
        n = self.hacer(self.c.poner_clave, None if zona is None else [zona])
        if n is not None:
            self.avisar(t("claves_puestas", n=n))
            self.picker_normal.leer()

    def _restablecer_normal(self):
        self.hacer(self.c.restablecer, None, self.check_clave.isChecked())
        for pk in self._pickers():
            pk.leer()

    def _refrescar_poses(self, lista):
        actual = lista.currentItem().data(Qt.UserRole) if lista.currentItem() else None
        lista.clear()
        for nombre in self.hacer(self.c.poses) or []:
            texto = t("pose_" + nombre) if not self.c.es_propia(nombre) else nombre
            item = QtWidgets.QListWidgetItem(QtGui.QIcon(miniaturas.pixmap(nombre)), texto)
            item.setData(Qt.UserRole, nombre)
            item.setTextAlignment(Qt.AlignCenter)
            if self.c.es_propia(nombre):
                item.setForeground(QtGui.QBrush(QtGui.QColor(estilo.ACENTO_CLARO)))
            lista.addItem(item)
            if nombre == actual:
                lista.setCurrentItem(item)

    # --- Animar: Probar en el panel y el editor de pistas aparte -----------------------------------------------

    def _vista_animar(self):
        vista = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(vista)
        capa.setContentsMargins(8, 4, 8, 0)
        capa.setSpacing(6)
        capa.addWidget(estilo.etiqueta(t("animar_ayuda"), "tenue", ajuste=True))
        capa.addWidget(_boton(t("abrir_pistas"), self._abrir_pistas, "primario", t("abrir_pistas_ayuda")))
        self.hueco_animar = QtWidgets.QVBoxLayout()
        self.hueco_animar.setContentsMargins(0, 0, 0, 0)
        capa.addLayout(self.hueco_animar, 1)
        return vista

    def _pagina_de_probar(self):
        return self.paginas.widget(PASOS.index("probar"))

    def _entrar_animar(self, abrir=True):
        """Pasa la página de Probar (todos sus ajustes) a la vista de Animar y abre el editor de pistas."""
        pagina = self._pagina_de_probar()
        if pagina is not None and pagina.parent() is not None and self.hueco_animar.indexOf(pagina) < 0:
            self.paginas.removeWidget(pagina)
            self.hueco_animar.addWidget(pagina)
            pagina.show()
        self._refrescar_probar()
        if abrir:
            self._abrir_pistas()

    def _salir_animar(self):
        """Devuelve la página de Probar a su pestaña y cierra el editor de pistas."""
        pagina = self.hueco_animar.itemAt(0).widget() if self.hueco_animar.count() else None
        if pagina is not None:
            self.hueco_animar.removeWidget(pagina)
            self.paginas.insertWidget(PASOS.index("probar"), pagina)
        if self.cerrar_pistas is not None:
            self.hacer(self.cerrar_pistas)

    def _abrir_pistas(self):
        if self.abrir_pistas is not None:
            self.hacer(self.abrir_pistas)

    # --- Avanzado: seis pasos en pestañas --------------------------------------------------------------

    def _vista_avanzada(self):
        vista = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(vista)
        capa.setContentsMargins(8, 4, 8, 0)
        capa.setSpacing(6)
        pista = QtWidgets.QFrame()
        estilo.rol(pista, "pista")
        rejilla = QtWidgets.QGridLayout(pista)
        rejilla.setContentsMargins(3, 3, 3, 3)
        rejilla.setSpacing(2)
        self.botones_paso = []
        self.grupo_pasos = QtWidgets.QButtonGroup(self)
        for i, nombre in enumerate(PASOS):
            b = QtWidgets.QToolButton()
            b.setText(t("paso_" + nombre))
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            estilo.rol(b, "pestana")
            self.grupo_pasos.addButton(b, i)
            rejilla.addWidget(b, i // 3, i % 3)
            self.botones_paso.append(b)
        self.grupo_pasos.idClicked.connect(self.ir_a) if hasattr(self.grupo_pasos, "idClicked") else \
            self.grupo_pasos.buttonClicked[int].connect(self.ir_a)
        capa.addWidget(pista)

        self.ayuda = estilo.etiqueta("", "tenue", ajuste=True)
        self.ayuda.setContentsMargins(6, 2, 6, 0)
        capa.addWidget(self.ayuda)

        self.paginas = QtWidgets.QStackedWidget()
        constructores = (self._pagina_preparar, self._pagina_guias, self._pagina_construir, self._pagina_formas,
                         self._pagina_ajustar, self._pagina_probar)
        for construir in constructores:
            area = QtWidgets.QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QtWidgets.QFrame.NoFrame)
            contenido = QtWidgets.QWidget()
            capa_pagina = QtWidgets.QVBoxLayout(contenido)
            capa_pagina.setContentsMargins(0, 2, 0, 8)
            capa_pagina.setSpacing(2)
            construir(capa_pagina)
            capa_pagina.addStretch(1)
            area.setWidget(contenido)
            self.paginas.addWidget(area)
        capa.addWidget(self.paginas, 1)
        return vista

    def ir_a(self, n, guardar=True):
        """Avanzado: va a la pestaña ``n`` (0 Preparar … 5 Probar)."""
        n = max(0, min(int(n), len(PASOS) - 1))
        self.paginas.setCurrentIndex(n)
        self.botones_paso[n].setChecked(True)
        self.ayuda.setText(t("ayuda_" + PASOS[n]))
        self.mensaje.setText("")
        if guardar:
            self.hacer(self.c.poner_paso, n)
        if self.vistas.currentIndex() == 1:
            self.refrescar()

    # --- 1 · preparar --------------------------------------------------------------------------------

    def _pagina_preparar(self, capa):
        s = self._seccion(capa, "sec_mallas")
        s.addWidget(estilo.etiqueta(t("mallas_ayuda"), "tenue", ajuste=True))
        self.boton_reconocer = _boton(t("reconocer_piezas"), self._detectar, "primario", t("reconocer_piezas_ayuda"))
        s.addWidget(self.boton_reconocer)
        self.campos_malla = {}
        self.botones_piezas = []  # con el rig hecho no se usan, como Construir (los de los accesorios, sí)
        formulario = estilo.formulario()
        for clave in PIEZAS + ("union",):
            campo = QtWidgets.QLineEdit()
            campo.setReadOnly(True)
            campo.setPlaceholderText(t("sin_asignar"))
            usar = _boton(t("usar_seleccion"), lambda k=clave: self._asignar(k), papel="icono")
            quitar = QtWidgets.QToolButton()
            quitar.setText("×")
            quitar.setToolTip(t("quitar"))
            quitar.clicked.connect(lambda *_, k=clave: self._quitar(k))
            self.botones_piezas += [usar, quitar]
            fila = _fila(campo, usar, quitar)
            etiqueta = QtWidgets.QLabel(t("pieza_" + clave))
            formulario.addRow(etiqueta, fila)
            self.campos_malla[clave] = campo
            if clave == "union":
                fila.setToolTip(t("pieza_union_ayuda"))
        self.campo_accesorios = QtWidgets.QLineEdit()
        self.campo_accesorios.setReadOnly(True)
        quitar = QtWidgets.QToolButton()
        quitar.setText("×")
        quitar.setToolTip(t("accesorios_quitar_ayuda"))
        quitar.clicked.connect(lambda *_: self._quitar("accesorios"))
        fila = _fila(self.campo_accesorios, _boton(t("usar_seleccion"), lambda: self._asignar("accesorios"),
                                                   papel="icono", ayuda=t("accesorios_anadir_ayuda")), quitar)
        fila.setToolTip(t("accesorios_ayuda"))
        formulario.addRow(QtWidgets.QLabel(t("pieza_accesorios")), fila)
        s.addLayout(formulario)

        s = self._seccion(capa, "sec_estilo")
        formulario = estilo.formulario()
        self.combo_plantilla = QtWidgets.QComboBox()
        for p in OPCIONES_PLANTILLA:
            self.combo_plantilla.addItem(_nombre_plantilla(p), p)
        self.combo_plantilla.setToolTip(t("plantilla_ayuda"))
        self.combo_plantilla.currentIndexChanged.connect(
            lambda *_: self._cambiar_plantilla(self.combo_plantilla.currentData()))
        formulario.addRow(t("plantilla"), self.combo_plantilla)
        self.etiqueta_sugerencia = estilo.etiqueta("", "tenue", ajuste=True)
        self.etiqueta_sugerencia.setVisible(False)
        formulario.addRow("", self.etiqueta_sugerencia)
        self.combo_boca = QtWidgets.QComboBox()
        for b in ("cerrada", "entreabierta"):
            self.combo_boca.addItem(t("boca_" + b), b)
        self.combo_boca.currentIndexChanged.connect(
            lambda *_: self.hacer(self.c.cambiar, boca=self.combo_boca.currentData()))
        self.combo_boca.setToolTip(t("boca_ayuda"))
        formulario.addRow(t("boca"), self.combo_boca)
        s.addLayout(formulario)

        s = self._seccion(capa, "sec_comprobar")
        s.addWidget(_boton(t("auditar"), self.auditar, "primario", t("auditar_ayuda")))
        self.resumen_auditoria = estilo.etiqueta(t("auditoria_sin_hacer"), "tenue", ajuste=True)
        s.addWidget(self.resumen_auditoria)

    def _refrescar_preparar(self):
        datos = self.hacer(self.c.datos) or {}
        mallas = datos.get("mallas", {})
        for clave, campo in self.campos_malla.items():
            campo.setText(mallas.get(clave, ""))
        # con el rig hecho, las piezas no se cambian: antes hay que volver a guías (el controlador tampoco lo deja)
        construido = bool(self.hacer(self.c.construido))
        for boton in [self.boton_reconocer] + self.botones_piezas:
            boton.setEnabled(not construido)
        self.boton_reconocer.setToolTip(t("rig_construido") if construido else t("reconocer_piezas_ayuda"))
        accesorios = datos.get("accesorios")
        self.campo_accesorios.setText(_accesorios(datos))
        self.campo_accesorios.setPlaceholderText(t("accesorios_al_construir") if accesorios is None
                                                 else t("sin_accesorios"))
        i = self.combo_boca.findData(datos.get("boca"))
        if i >= 0 and i != self.combo_boca.currentIndex():
            self.combo_boca.blockSignals(True)
            self.combo_boca.setCurrentIndex(i)
            self.combo_boca.blockSignals(False)
        self._poner_plantilla(datos)
        self.combo_plantilla.setEnabled(not construido)
        # la boca en reposo es con la que se hizo el rig: cambiarla no haría nada hasta reconstruir
        self.combo_boca.setEnabled(not construido)
        self.combo_boca.setToolTip(t("boca_con_rig") if construido else t("boca_ayuda"))

    def _detectar(self):
        piezas = self.hacer(self.c.detectar)
        if piezas is None:
            return
        avisos = self.hacer(self.c.avisos_piezas) or []  # lo asignado a mano que se queda, las piezas que se vacían
        if piezas:
            texto = t("reconocidas", n=len(piezas), piezas=", ".join(t("pieza_" + k) for k in piezas))
            accesorios = _accesorios(self.hacer(self.c.datos) or {})
            if accesorios:
                texto += " " + t("reconocidos_accesorios", mallas=accesorios)
            self.avisar(" ".join([texto] + avisos), "aviso" if avisos else "bien")
        else:
            self.avisar(" ".join([t("ninguna_reconocida")] + avisos), "aviso")
        self._refrescar_preparar()

    def _asignar(self, clave):
        nombre = self.hacer(self.c.asignar, clave)
        if nombre:
            self.avisar(t("asignada", pieza=t("pieza_" + clave), nombre=nombre))
        self._refrescar_preparar()

    def _quitar(self, clave):
        self.hacer(self.c.quitar, clave)
        self._refrescar_preparar()

    def _poner_resultados(self, destino, resultados, arreglar=None):
        """Una fila por resultado (punto de color y texto); con ``arreglar``, su botón «Arreglar»."""
        for r in resultados:
            fila = QtWidgets.QWidget()
            capa = QtWidgets.QHBoxLayout(fila)
            capa.setContentsMargins(0, 0, 0, 0)
            capa.setSpacing(6)
            capa.addWidget(estilo.punto(COLOR_ESTADO[r.estado], 9), 0, Qt.AlignTop)
            capa.addWidget(estilo.etiqueta(t("{}_{}".format(r.clave, r.estado), **r.valores), None, ajuste=True), 1)
            if arreglar and r.arreglo and r.estado != "bien":
                capa.addWidget(_boton(t("arreglar"), lambda q=r.arreglo: arreglar(q), papel="icono"))
            destino.addWidget(fila)

    def auditar(self):
        """Abre (o trae delante) la ventana de la auditoría del modelo y revisa."""
        dialogo = getattr(self, "dialogo_auditoria", None)
        if not sigue_vivo(dialogo):
            dialogo = DialogoAuditoria(self, self.padre_dialogos)
            self.dialogo_auditoria = dialogo
        dialogo.show()
        dialogo.raise_()
        self._revisar()
        return dialogo

    def _revisar(self):
        resultados = self.hacer(self.c.revisar)
        if resultados is None:
            return
        dialogo = getattr(self, "dialogo_auditoria", None)
        if sigue_vivo(dialogo):
            dialogo.poner(resultados)
        errores = len([r for r in resultados if r.estado == "error"])
        avisos = len([r for r in resultados if r.estado == "aviso"])
        self.resumen_auditoria.setText(t("auditoria_resumen", errores=errores, avisos=avisos))
        estilo.rol(self.resumen_auditoria, "aviso" if errores or avisos else "bien")
        if self.hacer(self.c.construido):  # no propone arreglos (cambiarían la malla del rig)
            self.avisar(t("revisar_con_rig"), "aviso" if errores or avisos else "bien")
        elif errores:
            self.avisar(t("revisar_bloquea"), "aviso")
        else:
            self.avisar(t("revisar_ok"))
        self._refrescar_preparar()

    def _arreglar(self, que):
        self.hacer(self.c.arreglar, que)
        if not self.fallo:
            self._revisar()

    def _arreglar_todo(self):
        hechos = self.hacer(self.c.arreglar_todo)
        if self.fallo:  # lo que sí se arregló cambia la lista; el aviso del fallo se queda a la vista
            texto = self.mensaje.text()
            self._revisar()
            self.avisar(texto, "aviso")
            return
        self._revisar()
        self.avisar(t("arreglado_todo", lista=", ".join(t("arreglo_" + h) for h in hechos or [])))

    # --- 2 · guías -----------------------------------------------------------------------------------

    def _pagina_guias(self, capa):
        s = self._seccion(capa, "sec_colocar")
        s.addWidget(estilo.etiqueta(t("guias_ayuda"), "tenue", ajuste=True))
        s.addWidget(_boton(t("colocar_guias"), self._colocar, "primario"))
        self.check_espejo = QtWidgets.QCheckBox(t("guias_espejo"))
        self.check_espejo.setChecked(bool(self.c.ajustes["espejo_guias"]))
        self.check_espejo.toggled.connect(lambda v: self.hacer(self.c.espejo_guias, v))
        self.check_pegar = QtWidgets.QCheckBox(t("guias_pegar"))
        self.check_pegar.setChecked(bool(self.c.ajustes["pegar_guias"]))
        self.check_pegar.toggled.connect(lambda v: self.hacer(self.c.pegar_guias, v))
        s.addWidget(self.check_espejo)
        s.addWidget(self.check_pegar)

        s = self._seccion(capa, "sec_lista_guias")
        self.arbol_guias = QtWidgets.QTreeWidget()
        self.arbol_guias.setHeaderHidden(True)
        self.arbol_guias.setMinimumHeight(220)
        self.arbol_guias.itemClicked.connect(self._guia_clic)
        s.addWidget(self.arbol_guias)

        s = self._seccion(capa, "sec_guias_archivo")
        self.boton_importar_guias = _boton(t("importar_guias"), self._importar_guias)
        s.addWidget(_fila(_boton(t("exportar_guias"), self._exportar_guias), self.boton_importar_guias, 1))

    def _refrescar_guias(self):
        self.arbol_guias.clear()
        hay = bool(self.hacer(self.c.hay_guias))
        # con el rig hecho no se importan (como no se colocan): cambiarían las guías del rig sin rehacerlo
        construido = bool(self.hacer(self.c.construido))
        self.boton_importar_guias.setEnabled(not construido)
        self.boton_importar_guias.setToolTip(t("rig_construido") if construido else "")
        zonas = self.hacer(self.c.guias_por_zona) or {}
        for zona, claves in zonas.items():
            padre = QtWidgets.QTreeWidgetItem([t("zona_" + zona)])
            padre.setFlags(padre.flags() & ~Qt.ItemIsSelectable)
            for clave in claves:
                if clave.startswith("R_"):
                    continue
                texto = t("guia_" + clave[2:])
                if clave.startswith("L_"):
                    texto += " · " + t("lado_L")
                hijo = QtWidgets.QTreeWidgetItem([texto])
                hijo.setData(0, Qt.UserRole, clave)
                hijo.setDisabled(not hay)
                padre.addChild(hijo)
            self.arbol_guias.addTopLevelItem(padre)
        self.arbol_guias.expandAll()

    def _guia_clic(self, item, _col):
        clave = item.data(0, Qt.UserRole)
        if clave:
            self.hacer(self.c.seleccionar_guia, clave)

    def _colocar(self):
        if self.c.hay_guias() and not self._pregunta("colocar_guias", "colocar_guias_otra_vez"):
            return
        n = self.hacer(self.c.colocar_guias)
        if n:
            n = self._plantilla_dudosa(n)
            self.avisar(t("guias_colocadas", n=n))
        self._refrescar_guias()
        self._refrescar_preparar()

    def _exportar_guias(self):
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self.padre_dialogos, t("exportar_guias"),
                                                        os.path.join(self._carpeta(), "guias.json"), "JSON (*.json)")
        if ruta and self.hacer(self.c.exportar_guias, ruta):
            self.avisar(t("guardado_en", ruta=ruta))

    def _importar_guias(self):
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(self.padre_dialogos, t("importar_guias"), self._carpeta(),
                                                        "JSON (*.json)")
        if ruta and self.hacer(self.c.importar_guias, ruta):
            self.avisar(t("guias_importadas"))
            self._refrescar_guias()

    # --- 3 · construir -------------------------------------------------------------------------------

    def _pagina_construir(self, capa):
        s = self._seccion(capa, "sec_modulos")
        s.addWidget(estilo.etiqueta(t("modulos_ayuda"), "tenue", ajuste=True))
        self.checks_modulo = {}
        rejilla = QtWidgets.QGridLayout()
        for i, m in enumerate(MODULOS):
            ch = QtWidgets.QCheckBox(t("modulo_" + m))
            ch.setToolTip(t("modulo_{}_ayuda".format(m)))
            ch.toggled.connect(lambda *_: self._modulos_cambiados())
            rejilla.addWidget(ch, i, 0)   # una columna: con dos, un panel estrecho necesitaba barra
            self.checks_modulo[m] = ch
        s.addLayout(rejilla)

        s = self._seccion(capa, "sec_construir")
        self.estado_rig = estilo.etiqueta("", "tenue", ajuste=True)
        s.addWidget(self.estado_rig)
        self.boton_construir = _boton(t("construir"), self._construir, "primario")
        s.addWidget(self.boton_construir)
        self.boton_volver = _boton(t("volver_a_guias"), self._volver, ayuda=t("volver_a_guias_ayuda"))
        self.boton_reconstruir = _boton(t("reconstruir"), self._reconstruir, ayuda=t("reconstruir_ayuda"))
        s.addWidget(_fila(self.boton_volver, self.boton_reconstruir))
        borrar = _boton(t("borrar_todo"), self._borrar_todo, "peligro")
        s.addWidget(_fila(borrar, 1))

    def _refrescar_construir(self):
        datos = self.hacer(self.c.datos) or {}
        modulos = datos.get("modulos", [])
        for m, ch in self.checks_modulo.items():
            ch.blockSignals(True)
            ch.setChecked(m in modulos)
            ch.blockSignals(False)
        construido = bool(self.hacer(self.c.construido))
        for ch in self.checks_modulo.values():
            ch.setEnabled(not construido)
        self.boton_construir.setEnabled(not construido)
        self.boton_volver.setEnabled(construido)
        self.boton_reconstruir.setEnabled(construido)
        if construido:
            self.estado_rig.setText(t("rig_construido"))
        elif self.hacer(self.c.hay_guias):
            self.estado_rig.setText(t("rig_listo"))
        else:
            self.estado_rig.setText(t("rig_sin_guias"))

    def _modulos_cambiados(self):
        self.hacer(self.c.poner_modulos, [m for m, ch in self.checks_modulo.items() if ch.isChecked()])

    def _construir(self):
        r = self.hacer(self.c.construir)
        if r:
            self.avisar(t("construido", **r))
        self._refrescar_construir()

    def _volver(self):
        """Volver a guías. Devuelve si se ha hecho."""
        de_antes = self._formas_de_antes()
        if de_antes is None:
            return False
        self.hacer(self.c.volver_a_guias, de_antes)
        if not self.fallo:
            self.avisar(t("vuelto_a_guias_formas_de_antes") if de_antes else t("vuelto_a_guias"))
        self._refrescar_construir()
        return not self.fallo

    def _reconstruir(self):
        de_antes = self._formas_de_antes()
        if de_antes is None:
            return
        r = self.hacer(self.c.reconstruir, de_antes)
        if r:
            self.avisar(t("reconstruido", **r))
        self._refrescar_construir()

    def _borrar_todo(self):
        if self._pregunta("borrar_todo", "borrar_todo_seguro"):
            self.hacer(self.c.borrar_todo)
            if not self.fallo:
                self.avisar(t("borrado_todo"))
            self._refrescar_construir()

    # --- 4 · formas ----------------------------------------------------------------------------------

    def _pagina_formas(self, capa):
        s = self._seccion(capa, "sec_formas")
        s.addWidget(estilo.etiqueta(t("formas_ayuda"), "tenue", ajuste=True))
        self.arbol_formas = QtWidgets.QTreeWidget()
        self.arbol_formas.setColumnCount(2)
        self.arbol_formas.setHeaderLabels([t("forma"), t("estado")])
        self.arbol_formas.setMinimumHeight(240)
        self.arbol_formas.itemSelectionChanged.connect(self._forma_elegida)
        s.addWidget(self.arbol_formas)
        self.boton_ver = _boton(t("ver_forma"), self._ver)
        self.boton_ver.setCheckable(True)
        self.boton_esculpir = _boton(t("esculpir"), self._esculpir, "primario")
        self.boton_terminar = _boton(t("terminar"), self._terminar)
        s.addWidget(_fila(self.boton_ver, self.boton_esculpir, self.boton_terminar))
        self.boton_espejo_forma = _boton(t("espejo_forma"), self._espejo_forma, ayuda=t("espejo_forma_ayuda"))
        self.boton_simetrizar = _boton(t("simetrizar"), self._simetrizar, ayuda=t("simetrizar_ayuda"))
        self.boton_restablecer_forma = _boton(t("restablecer_forma"), self._restablecer_forma)
        s.addWidget(_rejilla(2, (self.boton_espejo_forma, 2), self.boton_simetrizar, self.boton_restablecer_forma))
        s = self._seccion(capa, "sec_formas_archivo")
        s.addWidget(_fila(_boton(t("exportar_formas"), self._exportar_formas),
                          _boton(t("importar_formas"), self._importar_formas), 1))

    def _forma_actual(self):
        items = self.arbol_formas.selectedItems()
        return items[0].data(0, Qt.UserRole) if items else None

    def _refrescar_formas(self):
        actual = self._forma_actual()
        self.arbol_formas.blockSignals(True)
        self.arbol_formas.clear()
        zonas = {}
        for nombre, zona, estado in self.hacer(self.c.formas) or []:
            if zona not in zonas:
                zonas[zona] = QtWidgets.QTreeWidgetItem([t("zona_" + zona), ""])
                zonas[zona].setFlags(zonas[zona].flags() & ~Qt.ItemIsSelectable)
                self.arbol_formas.addTopLevelItem(zonas[zona])
            item = QtWidgets.QTreeWidgetItem([t("forma_" + nombre), t("estado_" + estado)])
            item.setData(0, Qt.UserRole, nombre)
            item.setForeground(1, QtGui.QBrush(QtGui.QColor(COLOR_FORMA.get(estado, "#9c9c9c"))))
            zonas[zona].addChild(item)
            if nombre == actual:
                item.setSelected(True)
        self.arbol_formas.expandAll()
        self.arbol_formas.resizeColumnToContents(0)
        self.arbol_formas.blockSignals(False)
        if not zonas:
            self.avisar(t("formas_sin_rig"), "tenue")
        self._forma_elegida()

    def _forma_elegida(self):
        nombre = self._forma_actual()
        edicion = self.hacer(self.c.en_edicion)
        for b in (self.boton_ver, self.boton_esculpir, self.boton_simetrizar, self.boton_restablecer_forma):
            b.setEnabled(bool(nombre) and not edicion)
        lateral = bool(nombre) and nombre[-2:] in ("_L", "_R")
        self.boton_espejo_forma.setEnabled(lateral and not edicion)
        self.boton_simetrizar.setEnabled(bool(nombre) and not lateral and not edicion)
        self.boton_terminar.setEnabled(bool(edicion))
        self.boton_ver.blockSignals(True)
        self.boton_ver.setChecked(False)
        self.boton_ver.blockSignals(False)

    def _ver(self):
        nombre = self._forma_actual()
        if nombre:
            self.hacer(self.c.ver_forma, nombre, self.boton_ver.isChecked())

    def _esculpir(self):
        nombre = self._forma_actual()
        if not nombre:
            return
        self.hacer(self.c.esculpir, nombre)
        if not self.fallo:
            self.avisar(t("esculpiendo", forma=t("forma_" + nombre)))
        self._refrescar_formas()

    def _terminar(self):
        nombre = self.hacer(self.c.terminar)
        if nombre:
            self.avisar(t("forma_terminada", forma=t("forma_" + nombre)))
        self._refrescar_formas()

    def _espejo_forma(self):
        nombre = self._forma_actual()
        destino = self.hacer(self.c.espejar_forma, nombre) if nombre else None
        if destino:
            self.avisar(t("forma_espejada", origen=t("forma_" + nombre), destino=t("forma_" + destino)))
        self._refrescar_formas()

    def _simetrizar(self):
        nombre = self._forma_actual()
        if nombre:
            self.hacer(self.c.simetrizar_forma, nombre)
            if not self.fallo:
                self.avisar(t("forma_simetrizada", forma=t("forma_" + nombre)))
            self._refrescar_formas()

    def _restablecer_forma(self):
        nombre = self._forma_actual()
        if nombre and self._pregunta("restablecer_forma", "restablecer_forma_seguro", forma=t("forma_" + nombre)):
            self.hacer(self.c.restablecer_forma, nombre)
            if not self.fallo:
                self.avisar(t("forma_restablecida", forma=t("forma_" + nombre)))
            self._refrescar_formas()

    def _exportar_formas(self):
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self.padre_dialogos, t("exportar_formas"),
                                                        os.path.join(self._carpeta(), "formas.json"),
                                                        "JSON (*.json)")
        if ruta:
            n = self.hacer(self.c.exportar_formas, ruta)
            if n:
                self.avisar(t("formas_exportadas", n=n, ruta=ruta))

    def _importar_formas(self):
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(self.padre_dialogos, t("importar_formas"), self._carpeta(),
                                                        "JSON (*.json)")
        if ruta:
            cargadas = self.hacer(self.c.importar_formas, ruta)
            if cargadas is not None:
                self.avisar(t("formas_importadas", n=len(cargadas)))
            self._refrescar_formas()

    # --- 5 · ajustar ---------------------------------------------------------------------------------

    def _pagina_ajustar(self, capa):
        s = self._seccion(capa, "sec_comprobar_rig")
        s.addWidget(estilo.etiqueta(t("comprobar_rig_ayuda"), "tenue", ajuste=True))
        s.addWidget(_boton(t("comprobar_rig"), self._comprobar_rig, "primario"))
        self.capa_comprobacion = QtWidgets.QVBoxLayout()
        self.capa_comprobacion.setSpacing(4)
        s.addLayout(self.capa_comprobacion)

        s = self._seccion(capa, "sec_pesos")
        s.addWidget(estilo.etiqueta(t("pesos_ayuda"), "tenue", ajuste=True))
        self.combo_influencia = QtWidgets.QComboBox()
        s.addWidget(_fila(QtWidgets.QLabel(t("influencia")), self.combo_influencia, 1))
        s.addWidget(_boton(t("pintar_pesos"), lambda: self.hacer(self.c.pintar_pesos,
                                                                  self.combo_influencia.currentData()), "primario"))
        s.addWidget(_rejilla(1, _boton(t("espejo_pesos"), self._espejo_pesos, ayuda=t("espejo_pesos_ayuda")),
                             _boton(t("restablecer_pesos"), self._restablecer_pesos)))

        s = self._seccion(capa, "sec_controles")
        self.deslizador_tamano = QtWidgets.QSlider(Qt.Horizontal)
        self.deslizador_tamano.setRange(30, 300)
        self.deslizador_tamano.setValue(int(round(float(self.c.ajustes["tamano_controles"]) * 100)))
        self.etiqueta_tamano = QtWidgets.QLabel()
        self.deslizador_tamano.valueChanged.connect(
            lambda v: self.etiqueta_tamano.setText("{} %".format(v)))
        self.deslizador_tamano.sliderReleased.connect(
            lambda: self.hacer(self.c.tamano_controles, self.deslizador_tamano.value() / 100.0))
        self.etiqueta_tamano.setText("{} %".format(self.deslizador_tamano.value()))
        s.addWidget(_fila(QtWidgets.QLabel(t("tamano_controles")), self.deslizador_tamano, self.etiqueta_tamano))

        s = self._seccion(capa, "sec_reconstruir")
        s.addWidget(estilo.etiqueta(t("reconstruir_ayuda"), "tenue", ajuste=True))
        s.addWidget(_fila(_boton(t("volver_a_guias"), self._volver_desde_ajustar),
                          _boton(t("reconstruir"), self._reconstruir)))

    def _comprobar_rig(self):
        resultados = self.hacer(self.c.comprobar_rig)
        if resultados is None:
            return
        self._mostrar_comprobacion(resultados)
        if any(r.estado != "bien" for r in resultados):
            self.avisar(t("comprobar_rig_avisos"), "aviso")
        else:
            self.avisar(t("comprobar_rig_ok"))
        self._refrescar_ajustar()

    def _mostrar_comprobacion(self, resultados):
        _limpiar(self.capa_comprobacion)
        self._poner_resultados(self.capa_comprobacion, resultados)

    def _refrescar_ajustar(self):
        self._mostrar_comprobacion(self.hacer(self.c.comprobacion) or [])
        actual = self.combo_influencia.currentData()
        self.combo_influencia.clear()
        for inf in self.hacer(self.c.influencias) or []:
            self.combo_influencia.addItem(inf, inf)
        i = self.combo_influencia.findData(actual)
        if i >= 0:
            self.combo_influencia.setCurrentIndex(i)

    def _espejo_pesos(self):
        r = self.hacer(self.c.espejar_pesos, "L")
        if self.fallo:
            return
        r = r or {}
        if r.get("boca_peor"):  # lo comprueba el controlador antes y después: que no pase sin decirlo
            antes, despues = (r.get("boca") or [None, None])[:2]
            self.avisar(t("pesos_espejados_boca_peor", antes=antes if antes is not None else "-",
                          despues=despues if despues is not None else "-"), "aviso")
        else:
            self.avisar(t("pesos_espejados", n=r.get("vertices", 0)))
        self._refrescar_ajustar()

    def _restablecer_pesos(self):
        if self._pregunta("restablecer_pesos", "restablecer_pesos_seguro"):
            self.hacer(self.c.restablecer_pesos)
            if not self.fallo:
                self.avisar(t("pesos_restablecidos"))

    def _volver_desde_ajustar(self):
        if self._volver():
            self.ir_a(1)

    # --- 6 · probar ----------------------------------------------------------------------------------

    def _pagina_probar(self, capa):
        s = self._seccion(capa, "sec_expresiones")
        zonas = QtWidgets.QWidget()
        fila_zonas = QtWidgets.QGridLayout(zonas)   # en filas de tres, para que no ensanche el paso
        fila_zonas.setContentsMargins(0, 0, 0, 0)
        fila_zonas.setSpacing(3)
        self.grupo_zonas = QtWidgets.QButtonGroup(zonas)
        self.grupo_zonas.setExclusive(True)
        self.botones_zona = {}
        for z in ZONAS_PANEL:
            b = QtWidgets.QToolButton()
            b.setText(t("zona_" + z) if z else t("zona_todo"))
            b.setCheckable(True)
            b.setChecked(z is None)
            estilo.rol(b, "zonabtn")
            b.setToolTip(t("zona_panel_ayuda"))
            b.clicked.connect(lambda *_, z=z: self.elegir_zona(z))
            self.grupo_zonas.addButton(b)
            self.botones_zona[z] = b
            n = len(self.botones_zona) - 1
            fila_zonas.addWidget(b, n // 3, n % 3)
        s.addWidget(zonas)
        self.picker = picker.PanelExpresiones(self.c)
        self.picker.ancho_maximo = 460   # la consola crece con el ancho: así no pasa del alto de la pantalla
        s.addWidget(self.picker)
        leyenda = QtWidgets.QLabel('<span style="color:#ff5a5f">&#9670;</span> {} &nbsp;&nbsp; '
                                   '<span style="color:#ff5a5f">&#9671;</span> {} &nbsp;&nbsp; {}'.format(
                                       t("leyenda_clave"), t("leyenda_animado"), t("leyenda_reposo")))
        leyenda.setWordWrap(True)
        estilo.rol(leyenda, "tenue")
        s.addWidget(leyenda)
        self.boton_simetria = _boton(t("simetria"), papel="alternar", ayuda=t("simetria_ayuda"))
        self.boton_simetria.setCheckable(True)
        self.boton_simetria.toggled.connect(self._simetria)
        self.check_clave = QtWidgets.QCheckBox(t("clave_al_soltar"))
        self.check_clave.setToolTip(t("clave_al_soltar_ayuda"))
        self.check_clave.toggled.connect(self._clave_al_soltar)
        s.addWidget(_rejilla(2, self.boton_simetria, _boton(t("panel_grande"), self.abrir_expresiones)))
        s.addWidget(self.check_clave)
        self.check_controles = casilla_controles(self.c)
        s.addWidget(self.check_controles)
        self.titulo_boca = estilo.etiqueta(t("atributos_boca"))
        s.addWidget(self.titulo_boca)
        self.filas_boca = {}
        for atributo, texto in ATRIBUTOS_BOCA:
            deslizador = QtWidgets.QSlider(Qt.Horizontal)
            deslizador.setRange(0, 100)
            deslizador.setToolTip(t(texto + "_ayuda"))
            etiqueta = QtWidgets.QLabel("0 %")
            etiqueta.setMinimumWidth(40)
            deslizador.valueChanged.connect(lambda v, a=atributo, e=etiqueta: self._atributo_boca(a, e, v))
            nombre = QtWidgets.QLabel(t(texto))
            nombre.setMinimumWidth(112)
            fila = _fila(nombre, deslizador, etiqueta)
            s.addWidget(fila)
            self.filas_boca[atributo] = (fila, deslizador, etiqueta)
        self.fila_pegajosos, self.deslizador_pegajosos, self.etiqueta_pegajosos = self.filas_boca["pegajosos"]
        self.titulo_ojos = estilo.etiqueta(t("atributos_ojos"))
        s.addWidget(self.titulo_ojos)
        self.filas_ojos = {}
        for control, atributo, texto, mn, mx in ATRIBUTOS_OJOS:
            deslizador = QtWidgets.QSlider(Qt.Horizontal)
            deslizador.setRange(mn, mx)
            deslizador.setToolTip(t(texto + "_ayuda"))
            etiqueta = QtWidgets.QLabel("0 %")
            etiqueta.setMinimumWidth(40)
            deslizador.valueChanged.connect(
                lambda v, c=control, a=atributo, e=etiqueta: self._atributo_ojos(c, a, e, v))
            nombre = QtWidgets.QLabel(t(texto))
            nombre.setMinimumWidth(112)
            fila = _fila(nombre, deslizador, etiqueta)
            s.addWidget(fila)
            self.filas_ojos[atributo] = (fila, deslizador, etiqueta, control)

        s = self._seccion(capa, "sec_poses")
        self.combo_zona = QtWidgets.QComboBox()
        for z in ZONAS_POSE:
            self.combo_zona.addItem(t("zona_" + (z or "toda")), z)
        s.addWidget(_fila(QtWidgets.QLabel(t("aplicar_en")), self.combo_zona, 1))
        self.lista_poses = QtWidgets.QListWidget()
        self.lista_poses.setViewMode(QtWidgets.QListView.IconMode)
        self.lista_poses.setFlow(QtWidgets.QListView.LeftToRight)
        self.lista_poses.setResizeMode(QtWidgets.QListView.Adjust)
        self.lista_poses.setMovement(QtWidgets.QListView.Static)
        self.lista_poses.setIconSize(QtCore.QSize(40, 40))
        self.lista_poses.setGridSize(QtCore.QSize(88, 74))
        self.lista_poses.setMinimumHeight(240)
        self.lista_poses.itemDoubleClicked.connect(lambda *_: self._aplicar_pose(1.0))
        s.addWidget(self.lista_poses)
        self.deslizador_pose = QtWidgets.QSlider(Qt.Horizontal)
        self.deslizador_pose.setRange(0, 100)
        self.deslizador_pose.setValue(100)
        self.etiqueta_pose = QtWidgets.QLabel("100 %")
        self.deslizador_pose.sliderPressed.connect(self._empezar_pose)
        self.deslizador_pose.valueChanged.connect(self._mover_pose)
        self.deslizador_pose.sliderReleased.connect(self._soltar_pose)
        s.addWidget(_fila(QtWidgets.QLabel(t("intensidad")), self.deslizador_pose, self.etiqueta_pose))
        s.addWidget(_fila(_boton(t("aplicar_pose"), lambda: self._aplicar_pose(self.deslizador_pose.value() / 100.0),
                                 "primario"),
                          _boton(t("guardar_pose"), self._guardar_pose),
                          _boton(t("borrar_pose"), self._borrar_pose)))

        s = self._seccion(capa, "sec_animar")
        self.combo_zona_clave = QtWidgets.QComboBox()
        for z in ZONAS_POSE:
            self.combo_zona_clave.addItem(t("zona_" + (z or "toda")), z)
        s.addWidget(_fila(QtWidgets.QLabel(t("zona")), self.combo_zona_clave, 1))
        s.addWidget(_rejilla(2, (_boton(t("poner_clave"), self._clave, "primario"), 2),
                             _boton(t("seleccionar_zona"), self._seleccionar),
                             _boton(t("restablecer_zona"), self._restablecer),
                             (_boton(t("espejar_pose"), lambda: self._hecho(self.c.espejar_pose, "pose_espejada")), 2),
                             _boton(t("copiar_izq_der"), lambda: self._hecho(self.c.copiar_lado, "lado_copiado", "L")),
                             _boton(t("copiar_der_izq"), lambda: self._hecho(self.c.copiar_lado, "lado_copiado", "R"))))

        s = self._seccion(capa, "sec_rango")
        s.addWidget(estilo.etiqueta(t("rango_ayuda"), "tenue", ajuste=True))
        s.addWidget(_rejilla(1, _boton(t("crear_rango"), self._rango), _boton(t("quitar_animacion"), self._quitar_anim)))

    def _zonas(self, combo):
        z = combo.currentData()
        return None if z is None else [z]

    def _refrescar_probar(self):
        self._refrescar_poses(self.lista_poses)
        self.picker.olvidar_rangos()
        alguno = False
        for atributo, (fila, deslizador, etiqueta) in self.filas_boca.items():
            hay = bool(self.hacer(self.c.existe_control, CONTROL_BOCA, atributo))
            fila.setVisible(hay)
            alguno = alguno or hay
            if hay:
                v = int(round(100 * (self.hacer(self.c.valor, CONTROL_BOCA, atributo) or 0.0)))
                deslizador.blockSignals(True)
                deslizador.setValue(v)
                deslizador.blockSignals(False)
                etiqueta.setText("{} %".format(v))
        self.titulo_boca.setVisible(alguno)
        alguno = False
        for atributo, (fila, deslizador, etiqueta, control) in self.filas_ojos.items():
            hay = bool(self.hacer(self.c.existe_control, control, atributo))
            fila.setVisible(hay)
            alguno = alguno or hay
            if hay:
                v = int(round(100 * (self.hacer(self.c.valor, control, atributo) or 0.0)))
                deslizador.blockSignals(True)
                deslizador.setValue(v)
                deslizador.blockSignals(False)
                etiqueta.setText("{} %".format(v))
        self.titulo_ojos.setVisible(alguno)

    def _atributo_ojos(self, control, atributo, etiqueta, v):
        etiqueta.setText("{} %".format(v))
        for c in [control] + ([nombres.espejo(control)] if control.startswith("L_") else []):
            self.hacer(self.c.poner_valor, c, atributo, v / 100.0)

    def _atributo_boca(self, atributo, etiqueta, v):
        etiqueta.setText("{} %".format(v))
        self.hacer(self.c.poner_valor, CONTROL_BOCA, atributo, v / 100.0)

    def _pegajosos(self, v):
        self.deslizador_pegajosos.setValue(v)

    def _grande(self):
        return self.grande if sigue_vivo(self.grande) else None

    def _pickers(self):
        return [self.picker, self.picker_normal] + ([self.grande.picker] if self._grande() is not None else [])

    def usar_grande(self, grande):
        """Enlaza el panel de expresiones grande, esté donde esté, con la simetría, la clave al soltar y la
        zona de Probar (en los dos sentidos). Devuelve el panel grande."""
        if grande is not self.grande:
            grande.boton_simetria.toggled.connect(self.boton_simetria.setChecked)
            grande.check_clave.toggled.connect(self.check_clave.setChecked)
            grande.boton_clave.clicked.connect(lambda *_: self.picker.leer())
        self.grande = grande
        grande.boton_simetria.setChecked(self.boton_simetria.isChecked())
        grande.check_clave.setChecked(self.check_clave.isChecked())
        grande.picker.poner_zona(self.picker.zona)
        grande.picker.olvidar_rangos()
        for pk in (grande.picker,):
            pk.simetria = self.boton_simetria.isChecked()
            pk.clave_al_soltar = self.check_clave.isChecked()
        return grande

    def _simetria(self, activa):
        for pk in self._pickers():
            pk.simetria = activa
        for w in (self.boton_simetria, self.interruptor_simetria) + \
                ((self.grande.boton_simetria,) if self._grande() is not None else ()):
            if w.isChecked() != activa:
                w.setChecked(activa)

    def _clave_al_soltar(self, activa):
        for pk in self._pickers():
            pk.clave_al_soltar = activa
        for w in (self.check_clave, self.interruptor_clave) + \
                ((self.grande.check_clave,) if self._grande() is not None else ()):
            if w.isChecked() != activa:
                w.setChecked(activa)

    def elegir_zona(self, zona):
        """Trabaja solo una zona: apaga el resto en el panel y la pone en Poses y Animar."""
        if zona in self.botones_zona and not self.botones_zona[zona].isChecked():
            self.botones_zona[zona].setChecked(True)
        for pk in self._pickers():
            pk.poner_zona(zona)
        for combo in (self.combo_zona, self.combo_zona_clave):
            i = 0 if zona is None else combo.findData(zona)
            if i >= 0:
                combo.setCurrentIndex(i)

    def _pose_actual(self):
        item = self.lista_poses.currentItem()
        if item is None:
            self.avisar(t("elige_pose"), "aviso")
            return None
        return item.data(Qt.UserRole)

    def _aplicar_pose(self, porcentaje):
        nombre = self._pose_actual()
        if nombre:
            self.hacer(self.c.aplicar_pose, nombre, porcentaje, self._zonas(self.combo_zona), self.check_clave.isChecked())
            self.picker.leer()

    def _empezar_pose(self):
        nombre = self._pose_actual()
        if nombre:
            self.hacer(self.c.empezar_pose, nombre, self._zonas(self.combo_zona))

    def _mover_pose(self, valor):
        self.etiqueta_pose.setText("{} %".format(valor))
        if self.deslizador_pose.isSliderDown():
            self.c.mover_pose(valor / 100.0)

    def _soltar_pose(self):
        self.hacer(self.c.terminar_pose, self.check_clave.isChecked())
        self.picker.leer()

    def _guardar_pose(self):
        nombre, ok = QtWidgets.QInputDialog.getText(self.padre_dialogos, t("guardar_pose"), t("nombre_pose"))
        nombre = (nombre or "").strip()
        if ok and nombre:
            n = self.hacer(self.c.guardar_pose, nombre)
            if n:
                self.avisar(t("pose_guardada", nombre=nombre, n=n))
            self._refrescar_probar()

    def _borrar_pose(self):
        nombre = self._pose_actual()
        if not nombre:
            return
        if not self.c.es_propia(nombre):
            self.avisar(t("pose_incluida"), "aviso")
            return
        if self._pregunta("borrar_pose", "borrar_pose_seguro", nombre=nombre):
            self.hacer(self.c.borrar_pose, nombre)
            self._refrescar_probar()

    def _hecho(self, funcion, clave, *args):
        self.hacer(funcion, *args)
        if not self.fallo:
            self.avisar(t(clave))
        self.picker.leer()

    def _clave(self):
        n = self.hacer(self.c.poner_clave, self._zonas(self.combo_zona_clave))
        if n is not None:
            self.avisar(t("claves_puestas", n=n))

    def _seleccionar(self):
        ctrls = self.hacer(self.c.seleccionar, self._zonas(self.combo_zona_clave))
        if ctrls is not None:
            self.avisar(t("seleccionados", n=len(ctrls)))

    def _restablecer(self):
        self.hacer(self.c.restablecer, self._zonas(self.combo_zona_clave), self.check_clave.isChecked())
        self.picker.leer()

    def _rango(self):
        r = self.hacer(self.c.animacion_rango)
        if r:
            self.avisar(t("rango_creado", inicio=r[0], fin=r[1]))

    def _quitar_anim(self):
        if self._pregunta("quitar_animacion", "quitar_animacion_seguro"):
            self.hacer(self.c.quitar_animacion)
            if not self.fallo:
                self.avisar(t("animacion_quitada"))
            self.picker.leer()

    def abrir_expresiones(self):
        """Panel de expresiones grande. En Maya va en un panel acoplable propio (``abrir_grande``) que se
        puede encajar en cualquier sitio del espacio de trabajo; sin Maya, en una ventana."""
        if self.abrir_grande is not None:
            grande = self.abrir_grande()
            if sigue_vivo(grande):
                self.usar_grande(grande)
            return grande
        ventana = getattr(self, "_ventana_expresiones", None)
        if not sigue_vivo(ventana):
            ventana = QtWidgets.QDialog(self.padre_dialogos)
            ventana.setWindowTitle(t("panel_expresiones"))
            estilo.aplicar(ventana, OBJETO + "Expresiones")
            capa = QtWidgets.QVBoxLayout(ventana)
            capa.setContentsMargins(0, 0, 0, 0)
            ventana.grande = nuevo_grande(self.c)
            capa.addWidget(ventana.grande)
            self._ventana_expresiones = ventana
        self.usar_grande(ventana.grande)
        ventana.show()
        ventana.raise_()
        return ventana
