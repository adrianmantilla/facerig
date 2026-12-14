"""El editor de pistas del modo Animar: una línea de tiempo con pistas (toda la cara o una zona, parpadeo y audio)
a la que se arrastran expresiones de la biblioteca y archivos de sonido.

* Arrastrar un bloque lo mueve (también a otra pista del mismo tipo); arrastrar sus bordes lo estira o lo comprime.
* Dos bloques de pistas distintas que se solapan hacen la transición solos durante el solape.
* Nada de esto pone claves: se ve en el visor (vista previa) y «Crear animación» lo pasa a claves en una capa aparte.
  Borrar un bloque lo quita también de lo que se ve.
* Un clic en un bloque abre sus opciones. Cmd/Ctrl + clic o una caja arrastrada eligen varios (se mueven, se
  estiran en el tiempo y se cambian juntos). Mayús + clic cambia la expresión por la siguiente de su familia y
  Alt + rueda sobre un bloque cambia su intensidad. Soltar una expresión encima de un bloque la reemplaza.
* La voz se analiza al soltarla: lip sync (con el texto de la frase, mejor) y acentos.
* Pista de vida, marcadores en la regla (doble clic), secuencias
  guardadas, y exportar e importar la línea.
* Atajos: Supr borra, C corta en el cursor de tiempo, Ctrl+D duplica, Ctrl+Z / Ctrl+Mayús+Z deshacen y rehacen,
  + y - acercan y alejan, M pone un marcador, [ y ] saltan entre marcadores, espacio reproduce.

La parte de Maya va en un «fondo» (``FondoMaya``): así el editor se puede probar sin Maya con uno falso.
"""

import json
import math
import os

from facerig import captura_proceso, estilo, miniaturas, pistas, poses
from facerig.i18n import t
from facerig.qt import QtCore, QtGui, QtWidgets, posicion_local, sigue_vivo
import functools
import traceback

Qt = QtCore.Qt
MIME_POSE = "application/x-facerig-pose"
MIME_SECUENCIA = "application/x-facerig-secuencia"
ROL_TIPO = Qt.UserRole + 1   # en la biblioteca: «pose» o «secuencia»
ROL_GRUPO = Qt.UserRole + 2  # en la biblioteca: la pestaña («emociones», «boca», «propias», «secuencias»)


def _sin_tildes(texto):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
CABECERA = 128         # ancho de la columna con el nombre de cada pista
REGLA = 24             # alto de la regla de fotogramas
POSE_A_MANO = "a_mano"  # el nombre de pose de los bloques de la pista «A mano»
ALTO_PISTA = {"expresion": 46, "parpadeo": 30, "audio": 52, "vida": 30, "captura": 40}
BORDE = 6              # píxeles en los que se agarra el borde de un bloque para estirarlo
IMAN = 6               # píxeles a los que un borde se pega a otro, al cursor o a un fotograma entero
COLORES = {None: "#c8683c", "boca": "#d0794f", "ojos": "#4f8fd0", "cejas": "#8f6fd0", "mejillas": "#4fb08f",
           "mandibula": "#b0904f", "parpadeo": "#5a9fd8", "audio": "#6f8f6f", "vida": "#7fae5a", "captura": "#c05a8a",
           "propios": "#d6a13c", "suma": "#a77fd0"}


def protegido(metodo):
    """Para lo que llama Qt (ratón, soltar, atajos, menús): un fallo no sale callado al Script Editor ni deja la
    cara sin animar; se enseña en el editor (aviso rojo) y se apunta para el diagnóstico."""
    @functools.wraps(metodo)
    def envoltura(self, *args, **kwargs):
        try:
            return metodo(self, *args, **kwargs)
        except Exception:  # noqa: BLE001 - se enseña, no se esconde
            editor = getattr(self, "editor", self)
            texto = traceback.format_exc()
            if hasattr(editor, "avisar_error"):
                editor.avisar_error(texto)
            else:
                print(texto)
            return None
    return envoltura


class AvisoUnaLinea(QtWidgets.QLabel):
    """El aviso de abajo: siempre en una sola línea. Si el texto no cabe se corta con «…» y entero se ve al pasar
    el ratón por encima (``text()`` sigue dando el texto entero)."""

    def __init__(self, texto=""):
        super(AvisoUnaLinea, self).__init__()
        self._entero = ""
        self.setWordWrap(False)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self.setText(texto)

    def text(self):
        return self._entero

    def setText(self, texto):
        self._entero = texto or ""
        self._cortar()

    def resizeEvent(self, evento):
        super(AvisoUnaLinea, self).resizeEvent(evento)
        self._cortar()

    def _cortar(self):
        ancho = max(self.width() - 4, 40)
        visible = self.fontMetrics().elidedText(self._entero, QtCore.Qt.ElideRight, ancho)
        QtWidgets.QLabel.setText(self, visible)
        self.setToolTip(self._entero if visible != self._entero else "")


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

    def es_propia(self, nombre):
        return self.c.es_propia(nombre)

    def fps(self):
        return self.pm.fps()

    def leer(self):
        linea = self.pm.leer()
        linea["escala_mirada"] = self.pm.escala_mirada()
        return linea

    def canales_editor(self):
        return self._datos()

    def guardar_pose(self, nombre, valores):
        self.c.biblioteca.anadir(nombre, valores)

    def _ruta_secuencias(self):
        return os.path.join(os.path.dirname(self.c.ajustes.ruta_poses), "secuencias_pistas.json")

    def secuencias(self):
        try:
            with open(self._ruta_secuencias(), encoding="utf-8") as f:
                datos = json.load(f)
            return datos if isinstance(datos, dict) else {}
        except (OSError, ValueError):
            return {}

    def guardar_secuencia(self, nombre, datos):
        todas = self.secuencias()
        todas[nombre] = datos
        self._escribir_secuencias(todas)

    def borrar_secuencia(self, nombre):
        todas = self.secuencias()
        todas.pop(nombre, None)
        self._escribir_secuencias(todas)

    def _escribir_secuencias(self, todas):
        ruta = self._ruta_secuencias()
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(todas, f, ensure_ascii=False, indent=1)

    def guardar(self, linea):
        self.pm.guardar(linea)

    def _datos(self):
        # los canales del rig se guardan, pero se vuelven a leer si ya no están (otra escena, el rig rehecho)
        if self._canales is not None:
            from maya import cmds
            lista = self._canales[0]
            if not lista or not cmds.objExists(lista[0]) or not cmds.objExists(lista[-1]):
                self._canales = None
        if self._canales is None:
            self._canales = self.pm.canales()
        return self._canales

    def diagnostico(self, linea):
        from maya import cmds
        import facerig
        lineas = ["FaceRig: " + os.path.dirname(os.path.abspath(facerig.__file__))]
        try:
            cabeza = os.path.join(os.path.dirname(os.path.abspath(facerig.__file__)), "..", "..", ".git", "HEAD")
            with open(cabeza) as f:
                lineas.append("rama: " + f.read().strip())
        except OSError:
            pass
        lineas.append("escena: " + (cmds.file(query=True, sceneName=True) or "(sin guardar)"))
        lineas.append("curvas de la vista previa: {} · capas: {}".format(len(self.pm.curvas_previa()),
                                                                         cmds.ls(type="animLayer")))
        lista = self._datos()[0]
        lineas.append("canales del rig: {}".format(len(lista)))
        for plug in ("C_mandibula_CTRL.translateY", "L_comisura_CTRL.translateY"):
            if cmds.objExists(plug):
                lineas.append("{}: {:.4f} · entrada: {}".format(plug, cmds.getAttr(plug), cmds.listConnections(
                    plug, source=True, destination=False)))
        try:
            lineas.append("cached playback: {} · evaluación: {}".format(
                cmds.evaluator(query=True, name="cache", enable=True), cmds.evaluationManager(query=True, mode=True)))
        except RuntimeError:
            pass
        return lineas

    def olvidar(self):
        """Olvida lo que sabía de la escena (al abrir otra)."""
        self._canales = None
        self._ajenos = None

    def vigilar_escena(self, al_cambiar):
        """Llama a ``al_cambiar`` cada vez que se abre una escena o se empieza una nueva. Devuelve con qué dejar de
        vigilar."""
        import maya.api.OpenMaya as om

        def aviso(*_):
            try:
                al_cambiar()
            except Exception as error:  # noqa: BLE001 - desde un aviso de Maya: que se vea, sin romper nada
                print("FaceRig (pistas): " + str(error))
        ids = [om.MSceneMessage.addCallback(m, aviso) for m in (om.MSceneMessage.kAfterOpen,
                                                                   om.MSceneMessage.kAfterNew)]

        def dejar():
            for i in ids:
                try:
                    om.MMessage.removeCallback(i)
                except RuntimeError:
                    pass
            del ids[:]
        return dejar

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

    def movidos(self, linea, t_, tolerancia=2e-3):
        """``{canal: valor}`` de los canales que lleva la vista previa y que se han movido a mano en el visor (con
        los tiradores, el picker o el Channel Box): ya no dan lo que calcula la línea en ``t_``. Sin esto, al
        cambiar de fotograma la vista previa los devolvía a su sitio y parecía que los controles no animaban."""
        from maya import cmds
        previos = self.pm.curvas_previa()
        if not previos:
            return {}
        lista, defectos, limites = self._datos()
        claves = [k for k in lista if k in previos]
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

    def controles_visibles(self, visible=None):
        return self.c.controles_visibles(visible)

    def vista_previa(self, linea):
        self.pm.vista_previa(linea, self._datos())
        self._ajenos = None
        self.pm.poner_audio(linea)
        self.pm.refrescar_visor()

    def quitar_vista_previa(self):
        self.pm.quitar_vista_previa()
        self._canales = None

    def crear_animacion(self, linea):
        self._canales = None
        return self.pm.crear_animacion(linea)

    def capas(self):
        return self.pm.capas()

    def capa_al_dia(self, capa):
        return self.pm.capa_al_dia(capa)

    def actualizar_animacion(self, linea, capa, forzar=False):
        self._canales = None
        capa = self.pm.actualizar_animacion(linea, capa, forzar)
        self.pm.refrescar_visor()
        return capa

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

    def poner_bucle(self, a, z):
        return self.pm.poner_bucle(a, z)

    def carpeta_escena(self):
        from maya import cmds
        escena = cmds.file(query=True, sceneName=True)
        return os.path.dirname(escena) if escena else None

    def quitar_bucle(self, antes):
        self.pm.quitar_bucle(antes)

    def playblast(self, ruta, tramo):
        return self.pm.playblast_tiradores(ruta, tramo)

    def ruta_video(self):
        return self.pm.ruta_video()


def _nombre_bloque(b):
    if b["tipo"] in ("parpadeo", "vida"):
        return t("pista_" + b["tipo"])
    if b["tipo"] == "captura":
        return os.path.basename(b.get("video") or b.get("datos") or "")
    return os.path.basename(b.get("ruta", ""))


def _texto_pista(p):
    if p["nombre"]:
        return p["nombre"]
    if p["tipo"] == "vida":
        return t("pista_vida")
    if p["tipo"] == "captura":
        return t("pista_captura")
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
        self.seleccion = None      # id del bloque elegido (el último)
        self.seleccionados = set()  # todos los elegidos
        self._arrastre = None
        self._caja = None          # la caja de selección mientras se arrastra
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

    def marcador_en(self, pos):
        if pos.y() >= REGLA:
            return None
        for m in self.linea.get("marcadores", []):
            if abs(pos.x() - self.x_de(m["t"])) <= 6 and pos.x() >= CABECERA:
                return m
        return None

    def iman(self, f, ignorar=None):
        """El fotograma ``f`` pegado a un borde de otro bloque, a un marcador o al cursor si queda a menos de IMAN
        píxeles; si no, al fotograma entero."""
        cerca = [self.editor.tiempo] + [m["t"] for m in self.linea.get("marcadores", [])]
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
        if self._caja is not None:
            p.setPen(QtGui.QPen(QtGui.QColor(estilo.ACENTO_CLARO), 1, Qt.DashLine))
            relleno = QtGui.QColor(estilo.ACENTO)
            relleno.setAlpha(40)
            p.setBrush(relleno)
            p.drawRect(self._caja.normalized())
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
        for m in self.linea.get("marcadores", []):
            x = self.x_de(m["t"])
            if x < CABECERA or x > ancho:
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(estilo.AVISO))
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x - 5, 0), QtCore.QPointF(x + 5, 0),
                                           QtCore.QPointF(x, 9)]))
            if m["nombre"]:
                p.setPen(QtGui.QColor(estilo.AVISO))
                p.drawText(QtCore.QPointF(x + 6, 9), m["nombre"])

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
        if pista["tipo"] == "expresion" and pista.get("modo", "normal") != "normal":
            clave = pista["modo"]
        color = QtGui.QColor(COLORES.get(clave, estilo.ACENTO))
        apagado = pista.get("silencio")
        if apagado:
            color.setAlpha(90)
        p.save()
        p.setClipRect(QtCore.QRectF(CABECERA, REGLA, self.width() - CABECERA, self.height() - REGLA))
        p.setPen(QtGui.QPen(QtGui.QColor(estilo.TEXTO), 2) if b["id"] in self.seleccionados else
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
            if icono is not None and r.width() > 60 and not pista.get("solapes"):
                lado = r.height() - 8
                p.drawPixmap(QtCore.QRectF(r.left() + 4, r.top() + 4, lado, lado), icono, QtCore.QRectF(icono.rect()))
                x_texto += lado + 4
            texto = self.editor.texto_pose(b["pose"])
            if pista.get("solapes"):  # lip sync y acentos: bloques cortos, solo la letra
                texto = b["pose"][4:] if b["pose"].startswith("vis_") else "!"
            elif b.get("intensidad", 1.0) != 1.0:
                texto += " · {:.0f} %".format(100 * b["intensidad"])
            if b.get("espejo"):
                texto += " · ⇋"
            if b.get("retocada"):
                texto += " · ✎"
            p.setPen(QtGui.QColor(estilo.TEXTO))
            p.drawText(QtCore.QRectF(x_texto, r.top(), r.right() - x_texto - 4, r.height()),
                       Qt.AlignVCenter | Qt.AlignLeft, texto)
        elif b["tipo"] == "vida":
            p.setPen(QtGui.QColor(estilo.TEXTO))
            texto = t("pista_vida")
            if b.get("intensidad", 1.0) != 1.0:
                texto += " · {:.0f} %".format(100 * b["intensidad"])
            p.drawText(r.adjusted(6, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, texto)
        elif b["tipo"] == "captura":
            p.setPen(QtGui.QColor(estilo.TEXTO))
            texto = "● " + _nombre_bloque(b)
            if not os.path.isfile(b.get("datos") or ""):
                texto += " · " + t("pistas_captura_falta")
            elif b.get("intensidad", 1.0) != 1.0:
                texto += " · {:.0f} %".format(100 * b["intensidad"])
            p.drawText(r.adjusted(6, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, texto)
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

    @protegido
    def mousePressEvent(self, e):
        pos = posicion_local(e)
        self.setFocus()
        mods = e.modifiers()
        if pos.y() < REGLA:
            m = self.marcador_en(pos)
            if m is not None:
                if e.button() == Qt.RightButton:
                    self.editor.menu_marcador(m, self.mapToGlobal(QtCore.QPointF(pos).toPoint()))
                    return
                self._arrastre = {"modo": "marcador", "id": m["id"], "x0": pos.x(), "t0": m["t"],
                                  "antes": pistas.a_texto(self.linea), "movido": False}
                return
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
        sumar = bool(mods & (Qt.ControlModifier | Qt.MetaModifier))
        if cosa is None:
            if e.button() == Qt.LeftButton and pos.x() >= CABECERA:
                # caja de selección
                self._arrastre = {"modo": "caja", "x0": pos.x(), "y0": pos.y(),
                                  "base": set(self.seleccionados) if sumar else set()}
            if not sumar:
                self.elegir(None)
            return
        p, b, parte = cosa
        if sumar:
            self.elegir(b["id"], alternar=True)
            return
        if mods & Qt.ShiftModifier and b["tipo"] == "expresion":
            self.elegir(b["id"])
            self.editor.variante(b)
            return
        if b["id"] not in self.seleccionados:
            self.elegir(b["id"])
        else:
            self.seleccion = b["id"]
        if e.button() == Qt.RightButton:
            self.editor.menu_bloque(b, self.mapToGlobal(QtCore.QPointF(pos).toPoint()))
            return
        grupo = sorted(self.seleccionados) if len(self.seleccionados) > 1 else [b["id"]]
        self._arrastre = {"modo": parte, "id": b["id"], "x0": pos.x(), "inicio": b["inicio"], "fin": pistas.fin(b),
                          "antes": pistas.a_texto(self.linea), "movido": False, "grupo": grupo}

    @protegido
    def mouseMoveEvent(self, e):
        pos = posicion_local(e)
        a = self._arrastre
        if a is None:
            if pos.y() < REGLA and pos.x() >= CABECERA:
                self.setCursor(Qt.SizeHorCursor if self.marcador_en(pos) else Qt.ArrowCursor)
                return
            cosa = self.bloque_en(pos)
            self.setCursor(Qt.SizeHorCursor if cosa and cosa[2] != "cuerpo" else
                           (Qt.OpenHandCursor if cosa else Qt.ArrowCursor))
            return
        if a["modo"] == "tiempo":
            self.editor.poner_tiempo(max(self.f_de(pos.x()), 0.0))
            return
        if a["modo"] == "caja":
            self._caja = QtCore.QRectF(QtCore.QPointF(a["x0"], a["y0"]), QtCore.QPointF(pos))
            dentro = set(a["base"])
            caja = self._caja.normalized()
            for pista_, y, alto in self.filas():
                for b in pista_["bloques"]:
                    if caja.intersects(self.rect_bloque(b, y, alto)):
                        dentro.add(b["id"])
            self.seleccionados = dentro
            self.seleccion = max(dentro) if dentro else None
            self.seleccion_cambiada.emit()
            self.update()
            return
        df = (pos.x() - a["x0"]) / self.escala
        if not a["movido"] and abs(pos.x() - a["x0"]) < 3:
            return
        a["movido"] = True
        if a["modo"] == "marcador":
            pistas.mover_marcador(self.linea, a["id"], self.iman(a["t0"] + df))
            self.update()
            return
        if len(a.get("grupo", ())) > 1:
            # varios: se mueven o se estiran juntos, siempre desde como estaban al empezar
            self.editor.linea = pistas.de_texto(a["antes"], self.linea["fps"])
            grupo = a["grupo"]
            bloques = [pistas.bloque(self.linea, i)[1] for i in grupo]
            ini = min(b["inicio"] for b in bloques)
            fin_ = max(pistas.fin(b) for b in bloques)
            if a["modo"] == "cuerpo":
                pistas.mover_varios(self.linea, grupo, round(df))
            elif fin_ - ini > 0:
                if a["modo"] == "fin":
                    pistas.escalar(self.linea, grupo, ini, max(fin_ - ini + df, 1.0) / (fin_ - ini))
                else:
                    pistas.escalar(self.linea, grupo, fin_, max(fin_ - ini - df, 1.0) / (fin_ - ini))
            self.editor.al_cambiar(guardar=False)
            return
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

    @protegido
    def mouseReleaseEvent(self, e):
        a, self._arrastre = self._arrastre, None
        if a and a["modo"] == "caja":
            self._caja = None
            self.update()
            return
        if a and a["modo"] == "marcador":
            if a["movido"]:
                self.editor.apuntar_deshacer(a["antes"])
                self.editor.al_cambiar()
            else:
                self.editor.poner_tiempo(a["t0"])
            return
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

    @protegido
    def mouseDoubleClickEvent(self, e):
        pos = posicion_local(e)
        if pos.y() < REGLA and pos.x() >= CABECERA:
            self.editor.anadir_marcador(self.iman(self.f_de(pos.x())))
            return
        cosa = self.bloque_en(pos)
        if cosa is not None and cosa[1]["tipo"] == "expresion":
            self.editor.poner_tiempo(cosa[1]["inicio"] + cosa[1]["duracion"] / 2.0)

    @protegido
    def wheelEvent(self, e):
        """Rueda: arriba y abajo entre pistas; a los lados (o con Mayús), por el tiempo; con Cmd/Ctrl o Alt, zoom
        (en el Mac, Alt vuelve horizontal la rueda: se mira el eje que traiga)."""
        d = e.angleDelta()
        if not d.x() and not d.y():
            d = e.pixelDelta()
        mods = e.modifiers()
        sobre = self.bloque_en(posicion_local(e)) if mods & Qt.AltModifier and \
            not mods & (Qt.ControlModifier | Qt.MetaModifier) else None
        if sobre is not None and sobre[1]["tipo"] != "audio":
            # Alt + rueda sobre un bloque: su intensidad (y la de los elegidos con él)
            v = d.y() if abs(d.y()) >= abs(d.x()) else d.x()
            if v:
                self.editor.subir_intensidad(sobre[1], 0.05 if v > 0 else -0.05)
        elif mods & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier):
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

    def elegir(self, bloque_id, alternar=False):
        """Elige un bloque (None: ninguno). Con ``alternar``, lo añade o lo quita de los elegidos."""
        if alternar and bloque_id is not None:
            if bloque_id in self.seleccionados:
                self.seleccionados.discard(bloque_id)
                self.seleccion = max(self.seleccionados) if self.seleccionados else None
            else:
                self.seleccionados.add(bloque_id)
                self.seleccion = bloque_id
        else:
            self.seleccionados = {bloque_id} if bloque_id is not None else set()
            self.seleccion = bloque_id
        self.seleccion_cambiada.emit()
        self.update()

    # --- soltar expresiones y sonido -------------------------------------------------------------------------

    def dragEnterEvent(self, e):
        m = e.mimeData()
        if m.hasFormat(MIME_POSE) or m.hasFormat(MIME_SECUENCIA) or \
                any(self.editor.es_audio(u.toLocalFile()) or captura_proceso.es_video(u.toLocalFile())
                    for u in m.urls()):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        e.acceptProposedAction()

    @protegido
    def dropEvent(self, e):
        pos = posicion_local(e)
        f = max(self.iman(self.f_de(pos.x())), 0.0)
        fila = self.fila_en(pos.y())
        m = e.mimeData()
        if m.hasFormat(MIME_POSE):
            nombre = bytes(m.data(MIME_POSE)).decode("utf-8")
            encima = self.bloque_en(pos)
            if encima is not None and encima[1]["tipo"] == "expresion":
                self.editor.reemplazar(encima[1], nombre)  # soltada encima de un bloque: lo reemplaza
            else:
                self.editor.soltar_pose(nombre, f, fila[0]["id"] if fila else None)
        elif m.hasFormat(MIME_SECUENCIA):
            self.editor.soltar_secuencia(bytes(m.data(MIME_SECUENCIA)).decode("utf-8"), f)
        else:
            for u in m.urls():
                ruta = u.toLocalFile()
                if self.editor.es_audio(ruta):
                    self.editor.soltar_audio(ruta, f)
                elif captura_proceso.es_video(ruta):
                    self.editor.soltar_video(ruta, f)
        e.acceptProposedAction()


class Pestanas(QtWidgets.QWidget):
    """Unas pestañas pequeñas (botones de una sola elección) que pasan a una segunda fila si no caben."""
    currentChanged = QtCore.Signal(int)

    def __init__(self, textos, parent=None):
        super(Pestanas, self).__init__(parent)
        self._botones = []
        self._grupo = QtWidgets.QButtonGroup(self)
        self._grupo.setExclusive(True)
        for i, texto in enumerate(textos):
            b = QtWidgets.QToolButton(self)
            b.setText(texto)
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setProperty("rol", "pestana")
            b.setStyleSheet("QToolButton { padding: 2px 7px; }")
            self._grupo.addButton(b, i)
            self._botones.append(b)
        self._botones[0].setChecked(True)
        self._grupo.idClicked.connect(self.currentChanged.emit)

    def currentIndex(self):
        return max(self._grupo.checkedId(), 0)

    def setCurrentIndex(self, i):
        self._botones[i].setChecked(True)
        self.currentChanged.emit(i)

    def count(self):
        return len(self._botones)

    def _colocar(self, ancho):
        x = y = 0
        alto = 0
        for b in self._botones:
            h = b.sizeHint()
            if x and x + h.width() > ancho:
                x, y = 0, y + alto + 2
            b.setGeometry(x, y, h.width(), h.height())
            x += h.width() + 2
            alto = max(alto, h.height())
        return y + alto

    def resizeEvent(self, evento):
        super(Pestanas, self).resizeEvent(evento)
        alto = self._colocar(self.width())
        if alto != self.height():
            self.setFixedHeight(alto)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, ancho):
        return self._colocar(ancho)

    def sizeHint(self):
        return QtCore.QSize(120, self._botones[0].sizeHint().height())

    def minimumSizeHint(self):
        return QtCore.QSize(60, self._botones[0].sizeHint().height())


class ListaPoses(QtWidgets.QListWidget):
    """La biblioteca de expresiones, de la que se arrastran a las pistas."""

    def __init__(self, parent=None):
        super(ListaPoses, self).__init__(parent)
        self.setViewMode(QtWidgets.QListView.IconMode)
        self.setResizeMode(QtWidgets.QListView.Adjust)
        self.setMovement(QtWidgets.QListView.Static)
        # compacta: iconos pequeños y nombres en letra pequeña; las columnas que quepan en el ancho
        self.setIconSize(QtCore.QSize(30, 30))
        self.setGridSize(QtCore.QSize(self.CELDA, 54))
        self.setTextElideMode(Qt.ElideRight)
        self.setSpacing(0)
        fuente = self.font()
        fuente.setPointSizeF(max(fuente.pointSizeF() - 2.0, 8.0))
        self.setFont(fuente)
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragOnly)

    CELDA = 66   # ancho mínimo de cada expresión: caben tantas columnas como den de sí

    def resizeEvent(self, evento):
        # QListView guarda sitio para la barra de desplazamiento aunque no se vea: si no se resta, la última
        # columna pasa a otra fila
        barra = self.style().pixelMetric(QtWidgets.QStyle.PM_ScrollBarExtent)
        ancho = self.viewport().width() - barra - 4
        columnas = max(ancho // self.CELDA, 1)
        celda = QtCore.QSize(ancho // columnas, self.gridSize().height())
        if celda != self.gridSize():
            self.setGridSize(celda)
        super(ListaPoses, self).resizeEvent(evento)

    def mimeTypes(self):
        return [MIME_POSE, MIME_SECUENCIA]

    def mimeData(self, items):
        datos = QtCore.QMimeData()
        if items:
            tipo = MIME_SECUENCIA if items[0].data(ROL_TIPO) == "secuencia" else MIME_POSE
            datos.setData(tipo, QtCore.QByteArray(items[0].data(Qt.UserRole).encode("utf-8")))
        return datos


class EditorPistas(QtWidgets.QWidget):
    """El editor entero: biblioteca, barra, pistas y las propiedades del bloque elegido."""

    def __init__(self, fondo, parent=None):
        super(EditorPistas, self).__init__(parent)
        self.fondo = fondo
        self.linea = fondo.leer()
        self.tiempo = 1.0
        self._deshacer, self._rehacer = [], []
        self._iconos, self._picos, self._analisis = {}, {}, {}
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
        self.buscador = QtWidgets.QLineEdit()
        self.buscador.setPlaceholderText(t("pistas_buscar"))
        self.buscador.setClearButtonEnabled(True)
        self.buscador.textChanged.connect(lambda _t: self.filtrar_poses())
        capa_izq.addWidget(self.buscador)
        self.grupos = Pestanas((t("pistas_grupo_todas"), t("pistas_grupo_emociones"), t("pistas_grupo_boca"),
                                t("pistas_grupo_propias"), t("pistas_grupo_secuencias")))   # en el orden de GRUPOS
        self.grupos.currentChanged.connect(lambda _i: self.filtrar_poses())
        capa_izq.addWidget(self.grupos)
        self.lista = ListaPoses()
        self.lista.itemDoubleClicked.connect(self._doble_clic_lista)
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(self._menu_lista)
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
        division.setSizes([250, 700])
        izquierda.setMinimumWidth(236)   # tres columnas de expresiones
        capa.addWidget(division, 1)
        fila_aviso = QtWidgets.QHBoxLayout()
        fila_aviso.setContentsMargins(0, 0, 0, 0)
        self.aviso = AvisoUnaLinea(t("pistas_ayuda_corta"))
        estilo.rol(self.aviso, "tenue")
        fila_aviso.addWidget(self.aviso, 1)
        ayuda = QtWidgets.QToolButton()
        ayuda.setText("?")
        ayuda.setAutoRaise(True)
        ayuda.setToolTip(t("pistas_ayuda"))
        ayuda.clicked.connect(lambda: QtWidgets.QToolTip.showText(QtGui.QCursor.pos(), t("pistas_ayuda"), ayuda))
        fila_aviso.addWidget(ayuda)
        capa.addLayout(fila_aviso)
        self._errores = []   # los últimos fallos, para el diagnóstico
        self._bucle = None   # el rango de Maya de antes del bucle (para dejarlo como estaba)
        self.banda_error = QtWidgets.QFrame()
        self.banda_error.setStyleSheet("QFrame { background: #5a1f1f; border: 1px solid #c0504d; border-radius: 4px; }"
                                       " QLabel { color: #ffd9d6; border: none; }")
        fila_error = QtWidgets.QHBoxLayout(self.banda_error)
        fila_error.setContentsMargins(8, 3, 4, 3)
        self.texto_error = QtWidgets.QLabel()
        self.texto_error.setWordWrap(True)
        fila_error.addWidget(self.texto_error, 1)
        diag = QtWidgets.QPushButton(t("pistas_diagnostico"))
        diag.clicked.connect(self.mostrar_diagnostico)
        fila_error.addWidget(diag)
        cerrar = QtWidgets.QToolButton()
        cerrar.setText("×")
        cerrar.clicked.connect(self.banda_error.hide)
        fila_error.addWidget(cerrar)
        self.banda_error.hide()
        capa.addWidget(self.banda_error)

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
        self._leer_opciones()
        self._dejar_de_vigilar = None
        if hasattr(fondo, "vigilar_escena"):
            try:
                self._dejar_de_vigilar = fondo.vigilar_escena(self.cambio_de_escena)
            except Exception:  # sin Maya (pruebas)
                self._dejar_de_vigilar = None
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
        menu.addAction(t("pista_vida"), lambda: self.cambiar(lambda l: pistas.anadir_pista(l, "vida")))
        menu.addAction(t("pista_audio"), lambda: self.cambiar(lambda l: pistas.anadir_pista(l, "audio")))
        menu.addSeparator()
        menu.addAction(t("pistas_captura_video") + "…", lambda: self._seguro(self._elegir_video))
        anadir.setMenu(menu)
        fila.addWidget(anadir)
        auto = QtWidgets.QToolButton()
        auto.setText(t("pistas_automatico"))
        auto.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        menu = QtWidgets.QMenu(auto)
        menu.addAction(t("pistas_lipsync"), lambda: self.lipsync(pedir=True)).setToolTip(t("pistas_lipsync_ayuda"))
        menu.addAction(t("pistas_acentos"), self.acentos)
        menu.addSeparator()
        menu.addAction(t("pistas_parpadeo_auto"), self.parpadeo_automatico).setToolTip(t("pistas_parpadeo_ayuda"))
        menu.addAction(t("pistas_vida_auto"), self.vida_automatica)
        menu.setToolTipsVisible(True)
        auto.setMenu(menu)
        fila.addWidget(auto)
        opciones = QtWidgets.QToolButton()
        opciones.setText(t("pistas_linea"))
        opciones.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        # el menú se rehace cada vez que se abre, con las opciones de la línea de ese momento (guardar sus
        # acciones daba «already deleted» en Maya al cambiar de espacio de trabajo)
        self.menu_linea = QtWidgets.QMenu(opciones)
        self.menu_linea.aboutToShow.connect(self._llenar_menu_linea)
        self._llenar_menu_linea()
        opciones.setMenu(self.menu_linea)
        fila.addWidget(opciones)
        for texto, accion, ayuda in ((t("pistas_rango"), lambda: self.fondo.poner_rango(self.linea),
                                      t("pistas_rango_ayuda")),):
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
        self.retocar.toggled.connect(lambda v: self._decir(t("pistas_retocar_ayuda") if v else t("pistas_ayuda_corta")))
        fila.addWidget(self.retocar)
        from facerig.panel import CasillaControles
        self.ver_controles = CasillaControles(self.fondo)
        fila.addWidget(self.ver_controles)
        fila.addStretch(1)
        self.boton_borrar_todo = QtWidgets.QPushButton(t("pistas_borrar_todo"))
        self.boton_borrar_todo.setToolTip(t("pistas_borrar_todo_ayuda"))
        self.boton_borrar_todo.clicked.connect(self.borrar_todo)
        fila.addWidget(self.boton_borrar_todo)
        self.boton_quitar = QtWidgets.QPushButton(t("pistas_quitar_capa"))
        self.boton_quitar.setToolTip(t("pistas_quitar_capa_ayuda"))
        self.boton_quitar.clicked.connect(self.quitar_capa)
        fila.addWidget(self.boton_quitar)
        crear = self.boton_crear = QtWidgets.QPushButton(t("pistas_crear"))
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
                              ("-", lambda: self.zoom(0.8)), ("Space", self.fondo.reproducir),
                              ("M", lambda: self.anadir_marcador(self.tiempo)),
                              ("[", lambda: self.saltar_marcador(False)), ("]", lambda: self.saltar_marcador(True)),
                              ("Ctrl+C", self.copiar), ("Ctrl+V", self.pegar), ("L", self.bucle)):
            atajo = QtGui.QShortcut(QtGui.QKeySequence(tecla), self) if hasattr(QtGui, "QShortcut") else \
                QtWidgets.QShortcut(QtGui.QKeySequence(tecla), self)
            atajo.setContext(Qt.WidgetWithChildrenShortcut)
            atajo.activated.connect(lambda a=accion: self._seguro(a))

    @protegido
    def _seguro(self, accion):
        return accion()

    # --- lo que viene del fondo ------------------------------------------------------------------------------

    def refrescar_poses(self):
        self.lista.clear()
        for nombre in self.fondo.poses():
            item = QtWidgets.QListWidgetItem(QtGui.QIcon(self.icono(nombre) or QtGui.QPixmap()), self.texto_pose(nombre))
            item.setData(Qt.UserRole, nombre)
            item.setData(ROL_TIPO, "pose")
            item.setData(ROL_GRUPO, self.grupo_de(nombre))
            item.setToolTip(self.texto_pose(nombre))
            item.setTextAlignment(Qt.AlignCenter)
            self.lista.addItem(item)
        for nombre in sorted(self._secuencias()):
            item = QtWidgets.QListWidgetItem(QtGui.QIcon(self.icono(None) or QtGui.QPixmap()), "▶ " + nombre)
            item.setData(Qt.UserRole, nombre)
            item.setData(ROL_TIPO, "secuencia")
            item.setData(ROL_GRUPO, "secuencias")
            item.setTextAlignment(Qt.AlignCenter)
            item.setForeground(QtGui.QBrush(QtGui.QColor(estilo.AVISO)))
            item.setToolTip(t("pistas_secuencia_ayuda"))
            self.lista.addItem(item)
        self.filtrar_poses()

    GRUPOS = ("todas", "emociones", "boca", "propias", "secuencias")

    def grupo_de(self, nombre):
        """El grupo de la lista de una expresión: «boca» (visemas), «propias» (Mis poses) o «emociones»."""
        if nombre in poses.VISEMAS:
            return "boca"
        try:
            if self.fondo.es_propia(nombre):
                return "propias"
        except Exception:  # noqa: BLE001 - un fondo sin biblioteca propia
            pass
        return "emociones"

    def filtrar_poses(self):
        """Enseña solo las de la pestaña elegida que encajan con lo escrito en el buscador (sin mirar tildes)."""
        try:
            grupo = self.GRUPOS[max(self.grupos.currentIndex(), 0)]
            texto = _sin_tildes(self.buscador.text().strip())
        except RuntimeError:  # la pestaña o el buscador borrados por Maya: se ve todo
            grupo, texto = "todas", ""
        for i in range(self.lista.count()):
            item = self.lista.item(i)
            visible = (grupo == "todas" or item.data(ROL_GRUPO) == grupo) and (
                not texto or texto in _sin_tildes(item.text()) or texto in _sin_tildes(item.data(Qt.UserRole) or ""))
            item.setHidden(not visible)

    def _secuencias(self):
        try:
            return self.fondo.secuencias()
        except Exception:
            return {}

    def _doble_clic_lista(self, item):
        if item.data(ROL_TIPO) == "secuencia":
            self.soltar_secuencia(item.data(Qt.UserRole), self.tiempo)
        else:
            self.soltar_pose(item.data(Qt.UserRole), self.tiempo, None)

    def _menu_lista(self, pos):
        item = self.lista.itemAt(pos)
        if item is None:
            return
        menu = QtWidgets.QMenu(self)
        nombre = item.data(Qt.UserRole)
        if item.data(ROL_TIPO) == "secuencia":
            menu.addAction(t("pistas_borrar_secuencia"), lambda: (self.fondo.borrar_secuencia(nombre),
                                                                  self.refrescar_poses()))
        else:
            menu.addAction(t("pistas_poner_cursor"), lambda: self.soltar_pose(nombre, self.tiempo, None))
        menu.popup(self.lista.mapToGlobal(pos))
        self._menu = menu

    def icono(self, nombre):
        if nombre not in self._iconos:
            try:
                self._iconos[nombre] = miniaturas.pixmap(nombre)
            except Exception:
                self._iconos[nombre] = None
        return self._iconos[nombre]

    def texto_pose(self, nombre):
        if nombre == POSE_A_MANO:
            return t("pose_a_mano")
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
        try:
            retocar = self.retocar.isChecked()
        except RuntimeError:  # la casilla borrada por dentro (Maya)
            return
        if retocar and self._mirar_retoques():
            return
        self._mirar_mano()

    def _mirar_mano(self):
        """Lo movido a mano en el visor (fuera de «Retocar» en un bloque) se guarda en la pista «A mano» (modo suma,
        solo lo que se mueve), en un bloque en ese fotograma: así se queda al cambiar de fotograma, se ve en las
        pistas y se puede mover, alargar o borrar como cualquier bloque."""
        if self._temporizador.isActive() or self.vista._arrastre is not None or \
                QtWidgets.QApplication.mouseButtons() != Qt.NoButton:
            return False
        movidos = getattr(self.fondo, "movidos", None)
        if movidos is None:
            return False
        try:
            deseados = movidos(self.linea, self.tiempo)
        except Exception:
            return False
        if not deseados:
            return False
        t_, defectos, fps = self.tiempo, self.fondo.defectos(), self.linea["fps"]

        def hacer(l):
            p = pistas.pista_a_mano(l, t("pistas_a_mano"))
            b = next((x for x in p["bloques"] if x["inicio"] <= t_ <= pistas.fin(x)), None)
            if b is None:
                b = pistas.anadir_expresion(l, p["id"], POSE_A_MANO, {}, t_ - fps / 4.0, fps / 2.0)
            for k in deseados:
                b["valores"].setdefault(k, defectos.get(k, 0.0))
            b.pop("_valores", None)
            pistas.retocar(l, b["id"], t_, deseados, defectos)
            return b
        b = self.cambiar(hacer)
        self.vista.elegir(b["id"])
        self._decir(t("pistas_a_mano_hecho").format(len(deseados), int(t_)))
        return True

    def _mirar_retoques(self):
        """Con «Retocar con los tiradores»: si se ha movido algún control de la zona del bloque elegido (con el
        cursor dentro de él), la pose del bloque se cambia para que la cara quede así en ese fotograma. Espera a
        que se suelte el ratón y a que la vista previa esté al día."""
        b = self._elegido()
        if b is None or b["tipo"] != "expresion" or not b["inicio"] <= self.tiempo <= pistas.fin(b):
            return False
        if self._temporizador.isActive() or self.vista._arrastre is not None or \
                QtWidgets.QApplication.mouseButtons() != Qt.NoButton:
            return True
        try:
            deseados = self.fondo.retoques(self.linea, b["id"], self.tiempo)
        except Exception:
            return True
        if deseados:
            t_, defectos = self.tiempo, self.fondo.defectos()
            hechos = self.cambiar(lambda l: pistas.retocar(l, b["id"], t_, deseados, defectos))
            if hechos:
                self._decir(t("pistas_retocada").format(self.texto_pose(b["pose"]), len(hechos)))
        return True

    def poner_tiempo(self, f):
        self.tiempo = float(round(f))
        self.fondo.poner_tiempo(self.tiempo)
        self.vista.update()

    # --- cambios y deshacer ----------------------------------------------------------------------------------

    def _decir(self, texto):
        """El aviso de abajo (si la etiqueta sigue viva: Maya a veces borra trozos de la ventana)."""
        try:
            if sigue_vivo(self.aviso):
                self.aviso.setText(texto)
        except RuntimeError:
            pass

    def avisar_error(self, texto):
        """Un fallo: al Script Editor, a la lista del diagnóstico y a la banda roja del editor."""
        print("FaceRig (pistas): " + texto)
        self._errores = (getattr(self, "_errores", []) + [texto])[-20:]
        ultima = [x for x in texto.strip().splitlines() if x.strip()][-1:] or [texto]
        if "already deleted" in texto:  # Maya ha borrado por dentro un trozo de la ventana: la cara sigue animándose
            mensaje = t("pistas_ventana_rota")
        else:
            mensaje = t("pistas_error").format(ultima[0][:200])
        try:
            if sigue_vivo(self.texto_error) and sigue_vivo(self.banda_error):
                self.texto_error.setText(mensaje)
                self.banda_error.show()
        except (RuntimeError, AttributeError):
            pass

    def diagnostico(self):
        """Un informe de texto para pegar: el estado del editor, de la escena y los últimos fallos."""
        lineas = ["FaceRig · diagnóstico del editor de pistas"]
        try:
            lineas.append("bloques: {} · pistas: {} · tiempo: {}".format(
                sum(len(p["bloques"]) for p in self.linea["pistas"]), len(self.linea["pistas"]), self.tiempo))
        except Exception as error:  # noqa: BLE001
            lineas.append("línea: " + repr(error))
        if hasattr(self.fondo, "diagnostico"):
            try:
                lineas.extend(self.fondo.diagnostico(self.linea))
            except Exception as error:  # noqa: BLE001
                lineas.append("escena: " + repr(error))
        lineas.append("fallos: {}".format(len(getattr(self, "_errores", []))))
        for x in getattr(self, "_errores", [])[-3:]:
            lineas.append("---")
            lineas.append(x.strip())
        return "\n".join(lineas)

    @protegido
    def mostrar_diagnostico(self):
        texto = self.diagnostico()
        QtWidgets.QApplication.clipboard().setText(texto)
        caja = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, t("pistas_diagnostico"),
                                     t("pistas_diagnostico_copiado"), QtWidgets.QMessageBox.Ok, self)
        caja.setDetailedText(texto)
        caja.setModal(False)
        caja.show()
        self._caja_diagnostico = caja
        return texto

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
        self._guardar = guardar or getattr(self, "_guardar", False)
        self._temporizador.start()  # antes que nada: que un fallo de la ventana no deje la cara sin animar
        try:
            self.vista.seleccionados = {i for i in self.vista.seleccionados if self._existe(i)}
            self.vista.updateGeometry()
            self.vista.poner_desp(self.vista.desp_y)
            self._leer_propiedades()
            self._leer_opciones()
        except Exception:  # noqa: BLE001 - un trozo de la ventana borrado por dentro (Maya), u otro fallo
            self.avisar_error(traceback.format_exc())

    def _existe(self, bloque_id):
        try:
            pistas.bloque(self.linea, bloque_id)
            return True
        except KeyError:
            return False

    OPCIONES = ("mirada", "variar", "lipsync", "fundir")

    def opcion(self, nombre):
        """Las opciones de la línea del menú «Línea»: «mirada» (se adelanta), «variar» y «lipsync» (al soltar)."""
        if nombre == "mirada":
            return self.linea.get("mirada_adelanto", pistas.MIRADA_ADELANTO) > 0
        if nombre == "variar":
            return bool(self.linea.get("variar", True))
        if nombre == "fundir":
            return bool(self.linea.get("fundir", True))
        return bool(self.linea.get("lipsync_al_soltar", True))

    def poner_opcion(self, nombre, valor):
        if nombre == "mirada":
            self.cambiar(lambda l: l.__setitem__("mirada_adelanto", pistas.MIRADA_ADELANTO if valor else 0.0))
        elif nombre == "variar":
            self.cambiar(lambda l: l.__setitem__("variar", bool(valor)))
        elif nombre == "fundir":
            self.cambiar(lambda l: l.__setitem__("fundir", bool(valor)))
        else:
            self.cambiar(lambda l: l.__setitem__("lipsync_al_soltar", bool(valor)))

    def _llenar_menu_linea(self):
        menu = self.menu_linea
        if not sigue_vivo(menu):
            return
        menu.clear()
        menu.addAction(t("pistas_marcador"), lambda: self.anadir_marcador(self.tiempo))
        menu.addSeparator()
        for nombre, texto in (("mirada", t("pistas_mirada")), ("variar", t("pistas_variar")),
                              ("fundir", t("pistas_fundir")), ("lipsync", t("pistas_lipsync_soltar"))):
            accion = menu.addAction(texto)
            accion.setCheckable(True)
            accion.setChecked(self.opcion(nombre))
            accion.toggled.connect(lambda v, n=nombre: self.poner_opcion(n, v))
        menu.addSeparator()
        accion = menu.addAction(t("pistas_bucle") + "\tL")
        accion.setCheckable(True)
        accion.setChecked(getattr(self, "_bucle", None) is not None)
        accion.toggled.connect(lambda _v: self.bucle())
        menu.addAction(t("pistas_playblast") + "…", self.playblast)
        menu.addSeparator()
        menu.addAction(t("pistas_copiar") + "\tCtrl+C", self.copiar)
        menu.addAction(t("pistas_pegar") + "\tCtrl+V", self.pegar)
        menu.addSeparator()
        menu.addAction(t("pistas_exportar"), self._exportar)
        menu.addAction(t("pistas_importar"), self._importar)
        menu.addSeparator()
        menu.addAction(t("pistas_diagnostico") + "…", self.mostrar_diagnostico)

    def _leer_opciones(self):
        pass  # el menú «Línea» lee las opciones al abrirse

    def _aplicar(self):
        """Lleva la línea a Maya: a la capa de animación si hay una (y nadie ha tocado sus claves a mano), o a la
        vista previa si no. Y la guarda en la escena."""
        try:
            capas = self.fondo.capas()
            if capas:
                capa = capas[-1]
                if self.fondo.capa_al_dia(capa):
                    self.fondo.actualizar_animacion(self.linea, capa)
                    self._capa_suelta = None
                elif getattr(self, "_capa_suelta", None) != capa:
                    self._capa_suelta = capa
                    self._decir(t("pistas_capa_suelta").format(capa))
            else:
                self._capa_suelta = None
                self.fondo.vista_previa(self.linea)
            if getattr(self, "_guardar", True):
                self.fondo.guardar(self.linea)
            self._guardar = False
        except Exception:  # noqa: BLE001 - que un fallo de Maya no rompa el editor, pero que se vea
            self.avisar_error(traceback.format_exc())
        try:
            self._leer_capa()
        except RuntimeError:
            pass

    def _leer_capa(self):
        try:
            self._leer_capa_sin_proteger()
        except RuntimeError:  # un botón borrado por dentro (Maya): no impide nada más
            pass

    def _leer_capa_sin_proteger(self):
        capas = self.fondo.capas()
        self.boton_quitar.setEnabled(bool(capas))
        suelta = bool(capas) and not self.fondo.capa_al_dia(capas[-1])
        self.boton_crear.setText(t("pistas_actualizar") if suelta else t("pistas_crear"))
        self.boton_crear.setToolTip(t("pistas_actualizar_ayuda") if suelta else
                                    (t("pistas_crear_sigue") if capas else t("pistas_crear_ayuda")))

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
            # si cae en un hueco más corto que la expresión, se ajusta a él (no salta lejos ni pisa al siguiente)
            dura = pistas.duracion_que_cabe(pistas.pista(l, pid), float(f), l["fps"])
            return pistas.anadir_expresion(l, pid, nombre, valores, f, dura)
        b = self.cambiar(hacer)
        self.vista.elegir(b["id"])
        return b

    # --- captura de vídeo ------------------------------------------------------------------------------------

    def _elegir_video(self):
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(self, t("pistas_captura_video"), "",
                                                        "Vídeo (*.mov *.mp4 *.m4v *.avi *.mkv *.webm)")
        if ruta:
            return self.soltar_video(ruta, self.tiempo)
        return None

    def _con_progreso(self, titulo, trabajo):
        """Hace ``trabajo(avisar)`` con una ventana de progreso que se puede cancelar."""
        dialogo = QtWidgets.QProgressDialog(titulo, t("pistas_captura_cancelar"), 0, 0, self)
        dialogo.setWindowTitle("FaceRig")
        dialogo.setWindowModality(Qt.WindowModal)
        dialogo.setMinimumDuration(0)
        dialogo.show()

        def avisar(texto, hecho, total):
            dialogo.setLabelText(texto + ("  {} / {}".format(hecho, total) if total > 3 else ""))
            dialogo.setMaximum(max(total, 0))
            dialogo.setValue(min(hecho, total))
            QtWidgets.QApplication.processEvents()
            return not dialogo.wasCanceled()
        try:
            return trabajo(avisar)
        finally:
            dialogo.close()

    def instalar_captura(self):
        """Instala la captura de vídeo tras preguntar (lo que descarga y dónde). Devuelve True si queda lista."""
        if captura_proceso.instalado():
            return True
        if not self.confirmar(t("pistas_captura_instalar"), t("pistas_captura_instalar_pregunta").format(
                captura_proceso.TAMANO_INSTALACION, captura_proceso.carpeta()), si=t("pistas_captura_instalar")):
            return False
        hecho, motivo = self._con_progreso(t("pistas_captura_instalar"), captura_proceso.instalar)
        if not hecho:
            self.avisar_error(t("pistas_captura_no_instalada").format(motivo))
        return hecho

    @protegido
    def soltar_video(self, ruta, f):
        """Analiza el vídeo (instalando la captura la primera vez) y pone su bloque de Captura en ``f``."""
        if not self.instalar_captura():
            return None
        carpeta = getattr(self.fondo, "carpeta_escena", lambda: None)()
        salida = captura_proceso.salida_para(ruta, carpeta)
        hecho, motivo = self._con_progreso(t("pistas_captura_analizando"),
                                           lambda avisar: captura_proceso.analizar(ruta, salida, avisar))
        if not hecho:
            if motivo != "cancelado":
                self.avisar_error(t("pistas_captura_error").format(motivo))
            return None
        b = self.poner_captura(salida, f, ruta)
        sonido = captura_proceso.extraer_sonido(ruta, os.path.splitext(salida)[0] + ".wav")
        if sonido and self.es_audio(sonido):
            self.soltar_audio(sonido, b["inicio"])
        return b

    def poner_captura(self, datos, f, video=""):
        """Pone un bloque de Captura con un análisis ya hecho (``datos``: su JSON)."""
        from facerig import captura
        leido = captura.leer(datos)
        fps_video = float(leido.get("fps") or self.linea["fps"])
        dura = max(len(leido["fotogramas"]) - 1, 1) * self.linea["fps"] / fps_video
        caras = sum(1 for x in leido["fotogramas"] if x)

        def hacer(l):
            p = next((x for x in l["pistas"] if x["tipo"] == "captura"), None) or pistas.anadir_pista(l, "captura")
            return pistas.anadir_captura(l, p["id"], datos, f, dura, video)
        b = self.cambiar(hacer)
        self.vista.elegir(b["id"])
        self._decir(t("pistas_captura_hecha").format(caras, len(leido["fotogramas"])))
        return b

    def soltar_audio(self, ruta, f):
        dura = self.fondo.duracion_audio(ruta)
        b = self.cambiar(lambda l: pistas.anadir_audio(l, self._pista_de("audio")["id"], ruta, f, dura))
        self.vista.elegir(b["id"])
        if self.linea.get("lipsync_al_soltar", True):
            self.lipsync(b)
        return b

    def reemplazar(self, b, nombre):
        valores = self.fondo.pose(nombre)
        self.cambiar(lambda l: pistas.reemplazar(l, b["id"], nombre, valores))
        self.vista.elegir(b["id"])

    def familia(self, nombre):
        """Las expresiones de la familia de ``nombre`` (visemas, emociones de serie o «Mis poses»), en orden."""
        todas = list(self.fondo.poses())
        if nombre.startswith("vis_"):
            return [n for n in todas if n.startswith("vis_")]
        if nombre in poses.INCLUIDAS:
            return [n for n in todas if n in poses.INCLUIDAS and not n.startswith("vis_")]
        return [n for n in todas if n not in poses.INCLUIDAS]

    def variante(self, b, paso=1):
        """Cambia la expresión del bloque por la siguiente de su familia."""
        familia = self.familia(b["pose"])
        if len(familia) < 2:
            return
        i = familia.index(b["pose"]) if b["pose"] in familia else -1
        siguiente = familia[(i + paso) % len(familia)]
        self.reemplazar(b, siguiente)
        self._decir(t("pistas_variante").format(self.texto_pose(siguiente)))

    def subir_intensidad(self, b, delta):
        ids = self._ids_para(b)

        def hacer(l):
            for i in ids:
                x = pistas.bloque(l, i)[1]
                if x["tipo"] != "audio":
                    pistas.poner(l, i, intensidad=round(x.get("intensidad", 1.0) + delta, 2))
        self.cambiar(hacer)
        self._decir(t("pistas_intensidad_ahora").format(
            100 * pistas.bloque(self.linea, b["id"])[1].get("intensidad", 1.0)))

    def _ids_para(self, b):
        """Los bloques a los que afecta una acción sobre ``b``: todos los elegidos si ``b`` es uno de ellos."""
        if b is not None and b["id"] in self.vista.seleccionados and len(self.vista.seleccionados) > 1:
            return sorted(self.vista.seleccionados)
        return [b["id"]] if b is not None else []

    # --- voz ---

    def _audio(self, b=None):
        if b is not None and b["tipo"] == "audio":
            return b
        elegido = self._elegido()
        if elegido is not None and elegido["tipo"] == "audio":
            return elegido
        return next((x for p in self.linea["pistas"] if p["tipo"] == "audio" for x in p["bloques"]), None)

    def analisis(self, ruta):
        if ruta not in self._analisis:
            from facerig import voz
            muestras, sr = voz.leer(ruta)
            self._analisis[ruta] = voz.analizar(muestras, sr, self.linea["fps"])
        return self._analisis[ruta]

    @protegido
    def lipsync(self, b=None, texto=None, pedir=False):
        """Pone las bocas de la voz ``b`` (o la elegida, o la primera) en la pista de lip sync. Con ``pedir``,
        pregunta antes el texto de la frase (mejor resultado; vacío: solo el sonido)."""
        from facerig import voz
        a = self._audio(b)
        if a is None:
            self._decir(t("pistas_sin_voz"))
            return None
        if pedir:
            texto = self.pedir_texto(t("pistas_lipsync"), t("pistas_lipsync_texto"), a.get("texto", ""), largo=True)
            if texto is None:
                return None
        try:
            analisis = self.analisis(a["ruta"])
            eventos = voz.visemas_texto(analisis, texto) if texto else voz.visemas_audio(analisis)
        except Exception as error:
            self._decir(t("pistas_voz_error").format(error))
            return None
        eventos = voz.desplazar(eventos, a["inicio"])

        def hacer(l):
            pistas.bloque(l, a["id"])[1]["texto"] = texto or ""
            return pistas.poner_visemas(l, eventos, t("pistas_pista_lipsync"), a["inicio"], pistas.fin(a))
        self.cambiar(hacer)
        self._decir(t("pistas_lipsync_hecho").format(len(eventos)))
        return eventos

    @protegido
    def acentos(self, b=None):
        from facerig import voz
        a = self._audio(b)
        if a is None:
            self._decir(t("pistas_sin_voz"))
            return None
        try:
            eventos = voz.desplazar(voz.acentos(self.analisis(a["ruta"])), a["inicio"])
        except Exception as error:
            self._decir(t("pistas_voz_error").format(error))
            return None
        self.cambiar(lambda l: pistas.poner_acentos(l, eventos, t("pistas_pista_acentos"), a["inicio"],
                                                     pistas.fin(a)))
        self._decir(t("pistas_acentos_hecho").format(len(eventos)))
        return eventos

    @protegido
    def vida_automatica(self):
        r = pistas.rango(self.linea) or (1.0, 1.0 + 10 * self.linea["fps"])
        self.cambiar(lambda l: pistas.vida_automatica(l, self._pista_de("vida")["id"], r[0], r[1]))

    # --- marcadores ---

    def anadir_marcador(self, f):
        n = len(self.linea.get("marcadores", [])) + 1
        self.cambiar(lambda l: pistas.anadir_marcador(l, f, t("pistas_marca").format(n)))
        self.vista.update()

    def saltar_marcador(self, adelante=True):
        f = pistas.marcador_vecino(self.linea, self.tiempo, adelante)
        if f is not None:
            self.poner_tiempo(f)

    def menu_marcador(self, m, donde):
        menu = QtWidgets.QMenu(self)
        menu.addAction(t("pistas_renombrar"), lambda: self._renombrar_marcador(m))
        menu.addAction(t("pistas_quitar_marcador"), lambda: self.cambiar(
            lambda l: pistas.quitar_marcador(l, m["id"])))
        self._menu = menu
        menu.popup(donde)

    def _renombrar_marcador(self, m):
        nombre = self.pedir_texto(t("pistas_renombrar"), t("pistas_nombre"), m["nombre"])
        if nombre is not None:
            self.cambiar(lambda l: pistas.renombrar_marcador(l, m["id"], nombre))

    # --- biblioteca y secuencias ---

    def pedir_texto(self, titulo, etiqueta, defecto="", largo=False):
        """Pide un texto (None si se cancela). Las pruebas lo cambian por uno que no pregunta."""
        if largo:
            texto, ok = QtWidgets.QInputDialog.getMultiLineText(self, titulo, etiqueta, defecto)
        else:
            texto, ok = QtWidgets.QInputDialog.getText(self, titulo, etiqueta, text=defecto)
        return texto if ok else None

    @protegido
    def guardar_en_biblioteca(self, b):
        from facerig.pistas import _valores
        nombre = self.pedir_texto(t("pistas_guardar_pose"), t("pistas_nombre"), self.texto_pose(b["pose"]))
        if not nombre:
            return None
        self.fondo.guardar_pose(nombre, _valores(b))
        self.refrescar_poses()

        def hacer(l):
            x = pistas.bloque(l, b["id"])[1]
            x["pose"], x["valores"], x["espejo"] = nombre, dict(_valores(x)), False
            x.pop("_valores", None)
            x.pop("retocada", None)
        self.cambiar(hacer)
        self._decir(t("pistas_pose_guardada").format(nombre))
        return nombre

    @protegido
    def guardar_secuencia(self):
        ids = sorted(self.vista.seleccionados)
        if not ids:
            return None
        nombre = self.pedir_texto(t("pistas_guardar_secuencia"), t("pistas_nombre"), "")
        if not nombre:
            return None
        self.fondo.guardar_secuencia(nombre, pistas.copiar(self.linea, ids))
        self.refrescar_poses()
        self._decir(t("pistas_secuencia_guardada").format(nombre, len(ids)))
        return nombre

    def soltar_secuencia(self, nombre, f):
        datos = self._secuencias().get(nombre)
        if not datos:
            return []
        nuevos = self.cambiar(lambda l: pistas.pegar(l, datos, f))
        self.vista.seleccionados = {b["id"] for b in nuevos}
        self.vista.seleccion = nuevos[-1]["id"] if nuevos else None
        self.vista.update()
        return nuevos

    # --- exportar e importar ---

    def exportar_a(self, ruta):
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(pistas.a_texto(self.linea))

    def importar_de(self, ruta):
        with open(ruta, encoding="utf-8") as f:
            texto = f.read()
        nueva = pistas.de_texto(texto, self.linea["fps"])
        if not nueva.get("pistas"):
            return False

        def hacer(l):
            l.clear()
            l.update(nueva)
            l["escala_mirada"] = self.linea.get("escala_mirada", nueva.get("escala_mirada", 1.0))
        escala = self.linea.get("escala_mirada")
        self.cambiar(hacer)
        if escala is not None:
            self.linea["escala_mirada"] = escala
        self.vista.elegir(None)
        return True

    def _exportar(self):
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, t("pistas_exportar"), "linea.facerig.json",
                                                        "FaceRig (*.json)")
        if ruta:
            self.exportar_a(ruta)
            self._decir(t("pistas_exportada").format(ruta))

    def _importar(self):
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(self, t("pistas_importar"), "", "FaceRig (*.json)")
        if ruta:
            ok = self.importar_de(ruta)
            self._decir(t("pistas_importada").format(ruta) if ok else t("pistas_importar_mal"))

    @protegido
    def parpadeo_automatico(self):
        r = pistas.rango(self.linea) or (1.0, 1.0 + 10 * self.linea["fps"])
        semilla = len(self._deshacer) + 1
        nuevos = self.cambiar(lambda l: pistas.parpadeos_automaticos(l, self._pista_de("parpadeo")["id"], r[0], r[1],
                                                                      semilla))
        self._decir(t("pistas_parpadeos_puestos").format(len(nuevos or [])))
        return nuevos

    def _elegido(self):
        if self.vista.seleccion is None:
            return None
        try:
            return pistas.bloque(self.linea, self.vista.seleccion)[1]
        except KeyError:
            self.vista.seleccion = None
            return None

    def confirmar(self, titulo, texto, si=None):
        """Pregunta sí o no. Las pruebas lo cambian por uno que no pregunta."""
        caja = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Warning, titulo, texto,
                                     QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel, self)
        caja.setDefaultButton(QtWidgets.QMessageBox.Cancel)
        caja.button(QtWidgets.QMessageBox.Yes).setText(si or t("pistas_borrar_todo_si"))
        return caja.exec() == QtWidgets.QMessageBox.Yes

    @protegido
    def borrar_todo(self):
        """Vacía la línea (bloques, pistas añadidas y marcadores) tras preguntar. Se puede deshacer."""
        bloques = sum(len(p["bloques"]) for p in self.linea["pistas"])
        if not bloques and not self.linea.get("marcadores") and len(self.linea["pistas"]) <= 3 \
                and not self.fondo.capas():
            return False
        if not self.confirmar(t("pistas_borrar_todo"), t("pistas_borrar_todo_pregunta").format(bloques)):
            return False
        opciones = {k: self.linea[k] for k in ("escala_mirada", "mirada_adelanto", "variar", "lipsync_al_soltar", "fundir")
                    if k in self.linea}

        def hacer(l):
            nueva = pistas.nueva(l["fps"])
            nueva["siguiente"] = max(l.get("siguiente", 1), nueva["siguiente"])
            l.clear()
            l.update(nueva)
            l.update(opciones)
        self.cambiar(hacer)
        # y fuera de la línea: las capas de «Crear animación» (aunque tengan claves a mano) y la vista previa
        self._temporizador.stop()
        for capa in self.fondo.capas():
            self.fondo.quitar_capa(capa)
        self._aplicar()
        self.vista.elegir(None)
        self._decir(t("pistas_borrado_todo"))
        return True

    def borrar(self):
        b = self._elegido()
        ids = self._ids_para(b) if b is not None else sorted(self.vista.seleccionados)
        if ids:
            self.cambiar(lambda l: pistas.borrar(l, ids))
            self.vista.elegir(None)

    def cortar(self):
        """Corta en el cursor de tiempo el bloque elegido o, si no hay, los que pasan por él."""
        b = self._elegido()
        ids = self._ids_para(b) if b is not None else [x["id"] for p in self.linea["pistas"] for x in p["bloques"]
                                                       if x["inicio"] < self.tiempo < pistas.fin(x)]
        if ids:
            self.cambiar(lambda l: [pistas.cortar(l, i, self.tiempo) for i in ids])

    PORTAPAPELES = "facerig-pistas:"

    def copiar(self):
        """Copia los bloques elegidos al portapapeles del sistema (se pueden pegar en otra escena)."""
        b = self._elegido()
        if b is None:
            return None
        datos = pistas.copiar(self.linea, self._ids_para(b))
        texto = self.PORTAPAPELES + json.dumps(datos, ensure_ascii=False)
        QtWidgets.QApplication.clipboard().setText(texto)
        self._decir(t("pistas_copiados").format(len(datos["bloques"])))
        return datos

    @protegido
    def pegar(self, f=None):
        """Pega en el cursor de tiempo lo copiado con «Copiar» (de esta escena o de otra)."""
        texto = QtWidgets.QApplication.clipboard().text() or ""
        if not texto.startswith(self.PORTAPAPELES):
            self._decir(t("pistas_nada_que_pegar"))
            return []
        datos = json.loads(texto[len(self.PORTAPAPELES):])
        f = self.tiempo if f is None else f
        nuevos = self.cambiar(lambda l: pistas.pegar(l, datos, f))
        if nuevos:
            self.vista.seleccionados = {x["id"] for x in nuevos}
            self.vista.seleccion = nuevos[-1]["id"]
            self.vista.update()
        self._decir(t("pistas_pegados").format(len(nuevos)))
        return nuevos

    def _tramo_bucle(self):
        """El tramo del bucle: el de los bloques elegidos, o entre los marcadores que rodean al cursor, o la línea."""
        b = self._elegido()
        if b is not None:
            elegidos = [pistas.bloque(self.linea, i)[1] for i in self._ids_para(b)]
            return min(x["inicio"] for x in elegidos), max(pistas.fin(x) for x in elegidos)
        antes = pistas.marcador_vecino(self.linea, self.tiempo + 2e-6, False)
        despues = pistas.marcador_vecino(self.linea, self.tiempo, True)
        if antes is not None and despues is not None:
            return antes, despues
        return pistas.rango(self.linea)

    @protegido
    def bucle(self):
        """Activa o quita el bucle de reproducción en el tramo elegido (y deja el rango de Maya como estaba)."""
        if getattr(self, "_bucle", None) is not None:
            self.fondo.quitar_bucle(self._bucle)
            self._bucle = None
            self._decir(t("pistas_bucle_quitado"))
            return None
        tramo = self._tramo_bucle()
        if not tramo or tramo[1] - tramo[0] < 1:
            self._decir(t("pistas_vacia"))
            return None
        self._bucle = self.fondo.poner_bucle(*tramo)
        self._decir(t("pistas_bucle_puesto").format(*tramo))
        return tramo

    @protegido
    def playblast(self, ruta=None):
        """Un playblast con los tiradores (curvas) a la vista, del tramo de la línea."""
        if ruta is None:
            ruta = self.pedir_ruta_video()
            if not ruta:
                return None
        hecho = self.fondo.playblast(ruta, pistas.rango(self.linea))
        if hecho:
            self._decir(t("pistas_playblast_hecho").format(hecho))
        return hecho

    def pedir_ruta_video(self):
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, t("pistas_playblast"), self.fondo.ruta_video(),
                                                        "Vídeo (*.mov *.avi *.mp4)")
        return ruta

    def duplicar(self):
        b = self._elegido()
        if b is None:
            return
        ids = self._ids_para(b)
        if len(ids) > 1:
            # varios: se copian juntos detrás del último
            datos = pistas.copiar(self.linea, ids)
            final = max(pistas.fin(pistas.bloque(self.linea, i)[1]) for i in ids)
            nuevos = self.cambiar(lambda l: pistas.pegar(l, datos, final))
            self.vista.seleccionados = {x["id"] for x in nuevos}
            self.vista.seleccion = nuevos[-1]["id"]
            self.vista.update()
            return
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
        if not hasattr(self, "barra_v") or not (sigue_vivo(self.barra_v) and sigue_vivo(self.barra_h)):
            return  # aún no están, o Maya las ha borrado por dentro: las barras no son imprescindibles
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

    @protegido
    def crear_animacion(self):
        if pistas.rango(self.linea) is None:
            self._decir(t("pistas_vacia"))
            return None
        capas = self.fondo.capas()
        if capas:
            # ya hay capa: se rehace con la línea (aunque tenga claves tocadas a mano: lo ha pedido)
            capa = self.fondo.actualizar_animacion(self.linea, capas[-1], forzar=True)
            self._capa_suelta = None
            self._decir(t("pistas_actualizada").format(capa))
        else:
            capa = self.fondo.crear_animacion(self.linea)
            self._decir(t("pistas_creada").format(capa))
        self._leer_capa()
        return capa

    @protegido
    def quitar_capa(self):
        capas = self.fondo.capas()
        if capas:
            self.fondo.quitar_capa(capas[-1])
            self._decir(t("pistas_capa_quitada").format(capas[-1]))
        self._aplicar()

    def menu_pista(self, p, donde):
        menu = QtWidgets.QMenu(self)
        menu.addAction(t("pistas_quitar_pista"), lambda: self.cambiar(lambda l: pistas.quitar_pista(l, p["id"])))
        if p["tipo"] == "parpadeo":
            menu.addAction(t("pistas_parpadeo_auto"), self.parpadeo_automatico)
        if p["tipo"] == "vida":
            menu.addAction(t("pistas_vida_auto"), self.vida_automatica)
        self._menu = menu
        menu.popup(donde)

    def _opciones_captura(self, b, rejilla, fila):
        """Lo propio de un bloque de captura en su menú: intensidad por zonas, suavizado, espejo y reposo."""
        from facerig import captura
        bid = b["id"]
        nombres = {"boca": t("zona_boca"), "mandibula": t("zona_mandibula"), "ojos": t("zona_ojos"),
                   "cejas": t("zona_cejas"), "cabeza": t("pistas_captura_cabeza"),
                   "mirada": t("pistas_captura_mirada")}
        for zona in captura.ZONAS:
            caja_z = QtWidgets.QSpinBox()
            caja_z.setRange(0, 300)
            caja_z.setSingleStep(10)
            caja_z.setSuffix(" %")
            caja_z.setValue(int(round(100 * (b.get("zonas") or {}).get(zona, 1.0))))
            caja_z.editingFinished.connect(lambda c=caja_z, z=zona: self.cambiar(
                lambda l: pistas.poner(l, bid, zonas={z: c.value() / 100.0})))
            rejilla.addWidget(QtWidgets.QLabel(nombres[zona]), fila, 0)
            rejilla.addWidget(caja_z, fila, 1)
            fila += 1
        suave = QtWidgets.QSpinBox()
        suave.setRange(0, 6)
        suave.setValue(int(b.get("suavizado", 1)))
        suave.editingFinished.connect(lambda: self.cambiar(lambda l: pistas.poner(l, bid, suavizado=suave.value())))
        rejilla.addWidget(QtWidgets.QLabel(t("pistas_captura_suavizado")), fila, 0)
        rejilla.addWidget(suave, fila, 1)
        fila += 1
        espejo = QtWidgets.QCheckBox(t("pistas_espejo"))
        espejo.setChecked(bool(b.get("espejo")))
        espejo.toggled.connect(lambda v: self.cambiar(lambda l: pistas.poner(l, bid, espejo=v)))
        rejilla.addWidget(espejo, fila, 0, 1, 3)
        fila += 1
        reposo = QtWidgets.QPushButton(t("pistas_captura_reposo_aqui"))
        reposo.setToolTip(t("pistas_captura_reposo_ayuda"))
        reposo.clicked.connect(lambda: self.cambiar(lambda l: pistas.poner(
            l, bid, reposo=max(int(round((self.tiempo - b["inicio"] + b.get("desfase", 0.0))
                                         * self._fps_video(b) / self.linea["fps"])), 0))))
        auto = QtWidgets.QPushButton(t("pistas_captura_reposo_auto"))
        auto.setEnabled(b.get("reposo") is not None)
        auto.clicked.connect(lambda: self.cambiar(lambda l: pistas.poner(l, bid, reposo=None)))
        rejilla.addWidget(reposo, fila, 0, 1, 2)
        rejilla.addWidget(auto, fila, 2)
        fila += 1
        return fila

    def _fps_video(self, b):
        from facerig import captura
        try:
            return float(captura.leer(b["datos"]).get("fps") or self.linea["fps"])
        except (OSError, ValueError):
            return float(self.linea["fps"])

    def _deslizador_mezcla(self, rejilla, fila, ids, cajas):
        """«Mezcla»: cuánto del bloque es transición (entrada + salida, en % de su duración). Mantiene la proporción
        entre entrada y salida; con 0 % la expresión entra y sale de golpe."""
        b = pistas.bloque(self.linea, ids[0])[1]
        deslizador = QtWidgets.QSlider(Qt.Horizontal)
        deslizador.setRange(0, 100)
        deslizador.setValue(int(round(pistas.mezcla(b) * 100)))
        deslizador.setMinimumWidth(150)
        deslizador.setToolTip(t("pistas_mezcla_ayuda"))
        valor = QtWidgets.QLabel("{} %".format(deslizador.value()))
        antes = {"texto": None}

        def aplicar(l, v):
            for i in ids:
                pistas.poner_mezcla(l, i, v / 100.0)

        def mover(v):
            valor.setText("{} %".format(v))
            if deslizador.isSliderDown():
                if antes["texto"] is None:
                    antes["texto"] = pistas.a_texto(self.linea)
                aplicar(self.linea, v)
                self.al_cambiar(guardar=False)
            else:
                self.cambiar(lambda l: aplicar(l, v))
            x = pistas.bloque(self.linea, ids[0])[1]
            for k, caja in cajas.items():
                caja.blockSignals(True)
                caja.setValue(x[k])
                caja.blockSignals(False)

        def soltar():
            if antes["texto"] is not None:
                self.apuntar_deshacer(antes["texto"])
                antes["texto"] = None
            self.al_cambiar()
        deslizador.valueChanged.connect(mover)
        deslizador.sliderReleased.connect(soltar)
        rejilla.addWidget(QtWidgets.QLabel(t("pistas_mezcla")), fila, 0)
        rejilla.addWidget(deslizador, fila, 1)
        rejilla.addWidget(valor, fila, 2)
        return fila + 1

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
        ids = self._ids_para(b)
        if len(ids) > 1:
            self.vista.seleccionados = set(ids)
        self.vista.seleccion = bid
        nombre = self.texto_pose(b["pose"]) if b["tipo"] == "expresion" else (
            _nombre_bloque(b))
        if len(ids) > 1:
            nombre = t("pistas_varios").format(len(ids))
        titulo = estilo.etiqueta(nombre, "grande")
        titulo.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        rejilla.addWidget(titulo, 0, 0, 1, 3)
        rejilla.setVerticalSpacing(6)
        fila = 1
        if b["tipo"] in ("expresion", "parpadeo", "vida", "captura"):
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
                    for i in ids:
                        if pistas.bloque(self.linea, i)[1]["tipo"] != "audio":
                            pistas.poner(self.linea, i, intensidad=v / 100.0)
                    self.al_cambiar(guardar=False)
                else:
                    self.cambiar(lambda l: [pistas.poner(l, i, intensidad=v / 100.0) for i in ids
                                            if pistas.bloque(l, i)[1]["tipo"] != "audio"])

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
        cajas_mezcla = {}
        if b["tipo"] in ("expresion", "vida"):
            fila = self._deslizador_mezcla(rejilla, fila, [i for i in ids
                                                          if pistas.bloque(self.linea, i)[1]["tipo"] == b["tipo"]],
                                           cajas_mezcla)
        duracion = QtWidgets.QDoubleSpinBox()
        duracion.setRange(pistas.DURACION_MINIMA, 99999.0)
        duracion.setDecimals(0)
        duracion.setSuffix(" f")
        duracion.setValue(b["duracion"])
        duracion.setEnabled(b["tipo"] != "audio" and len(ids) == 1)
        duracion.editingFinished.connect(lambda: self.cambiar(
            lambda l: pistas.estirar(l, bid, "fin", pistas.bloque(l, bid)[1]["inicio"] + duracion.value())))
        rejilla.addWidget(QtWidgets.QLabel(t("pistas_duracion")), fila, 0)
        rejilla.addWidget(duracion, fila, 1)
        fila += 1
        if b["tipo"] == "expresion" and len(ids) == 1:
            for texto, clave in ((t("pistas_entrada"), "entrada"), (t("pistas_salida"), "salida")):
                caja_n = QtWidgets.QDoubleSpinBox()
                caja_n.setRange(0.0, 9999.0)
                caja_n.setDecimals(0)
                caja_n.setSuffix(" f")
                caja_n.setValue(b[clave])
                cajas_mezcla[clave] = caja_n
                caja_n.editingFinished.connect(lambda c=caja_n, k=clave: self.cambiar(
                    lambda l: pistas.poner(l, bid, **{k: c.value()})))
                rejilla.addWidget(QtWidgets.QLabel(texto), fila, 0)
                rejilla.addWidget(caja_n, fila, 1)
                fila += 1
            espejo = QtWidgets.QCheckBox(t("pistas_espejo"))
            espejo.setChecked(bool(b.get("espejo")))
            espejo.toggled.connect(lambda v: self.cambiar(lambda l: pistas.poner(l, bid, espejo=v)))
            rejilla.addWidget(espejo, fila, 0, 1, 3)
            fila += 1
        if b["tipo"] == "captura" and len(ids) == 1:
            fila = self._opciones_captura(b, rejilla, fila)
        rejilla.setRowStretch(fila, 1)  # si Maya le da más alto, el hueco va abajo, no encima del título
        accion = QtWidgets.QWidgetAction(menu)
        accion.setDefaultWidget(caja)
        menu.addAction(accion)
        menu.addSeparator()
        menu.addAction(t("pistas_ir"), lambda: self.poner_tiempo(b["inicio"]))
        menu.addAction(t("pistas_cortar"), self.cortar).setToolTip(t("pistas_cortar_ayuda"))
        menu.addAction(t("pistas_duplicar"), self.duplicar)
        menu.setToolTipsVisible(True)
        if b["tipo"] == "expresion" and b.get("retocada"):
            menu.addAction(t("pistas_restaurar"), lambda: self.cambiar(
                lambda l: pistas.restaurar_pose(l, bid, self.fondo.pose(b["pose"]))))
        if b["tipo"] == "expresion" and len(ids) == 1:
            menu.addAction(t("pistas_siguiente_variante"), lambda: self.variante(b))
            menu.addAction(t("pistas_guardar_pose"), lambda: self.guardar_en_biblioteca(b))
        if b["tipo"] == "audio":
            menu.addAction(t("pistas_lipsync"), lambda: self.lipsync(b, pedir=True))
            menu.addAction(t("pistas_acentos"), lambda: self.acentos(b))
        if len(ids) > 1:
            menu.addAction(t("pistas_guardar_secuencia"), self.guardar_secuencia)
        menu.addSeparator()
        menu.addAction(t("pistas_borrar"), self.borrar)
        self._menu = menu
        menu.popup(donde)
        return menu

    # --- propiedades del bloque elegido ----------------------------------------------------------------------

    def _leer_propiedades(self):
        b = self._elegido()
        hay = b is not None and b["tipo"] in ("expresion", "parpadeo", "vida")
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
                _nombre_bloque(b))
            if len(self.vista.seleccionados) > 1:
                nombre = t("pistas_varios").format(len(self.vista.seleccionados))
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

    def cambio_de_escena(self):
        """Se ha abierto otra escena (o una nueva): la línea, los canales del rig y el deshacer eran de la anterior.
        Se lee la línea de la escena nueva y se pone su vista previa (sin guardar nada encima)."""
        if self._temporizador.isActive():
            self._temporizador.stop()  # lo pendiente era de la escena anterior: no se aplica a esta
        if hasattr(self.fondo, "olvidar"):
            self.fondo.olvidar()
        self.linea = self.fondo.leer()
        self._deshacer, self._rehacer = [], []
        self._picos, self._analisis = {}, {}
        self._capa_suelta = None
        self.vista.seleccionados, self.vista.seleccion = set(), None
        self.refrescar_poses()
        self.al_cambiar(guardar=False)
        self._temporizador.stop()
        self._guardar = False
        self._aplicar()
        self._decir(t("pistas_escena_nueva"))

    def cerrar(self):
        """Para los relojes y quita la vista previa (al salir del modo Animar)."""
        if getattr(self, "_dejar_de_vigilar", None):
            try:
                self._dejar_de_vigilar()
            except Exception:
                pass
            self._dejar_de_vigilar = None
        self._reloj.stop()
        if getattr(self, "_bucle", None) is not None:
            try:
                self.fondo.quitar_bucle(self._bucle)
            except Exception:  # noqa: BLE001
                pass
            self._bucle = None
        if self._temporizador.isActive():
            self._temporizador.stop()
            self._aplicar()
        self.fondo.quitar_vista_previa()
