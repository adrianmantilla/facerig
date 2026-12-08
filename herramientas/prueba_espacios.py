"""Prueba de los espacios «FaceRig» y «FaceRig Avanzado» elegidos desde el menú de espacios de Maya (herramienta de
desarrollo).

Repite lo que hace el usuario con el plugin abierto: abrir el panel, elegir otro espacio en el menú de Maya, volver,
cerrar el panel con su botón… Cada paso sale de la cola de eventos de Maya (como un clic) y se apunta en
«registro.txt» ANTES de hacerlo: si Maya se cuelga, el registro dice en qué paso.

Mac, con preferencias limpias:

    export FACERIG_SALIDA="$HOME/Documents/3d_MODELS/CARAPLUGIN/pruebas_espacios"
    MAYA_APP_DIR="$(mktemp -d)" /Applications/Autodesk/maya2027/Maya.app/Contents/MacOS/Maya \\
        -command 'python("import runpy; runpy.run_path(\\"<carpeta>/herramientas/prueba_espacios.py\\")")'

Variables opcionales:
    FACERIG_INICIO     espacio de Maya en el que empieza (por defecto «Rigging» si existe; «Maya Classic» si no)
    FACERIG_MENU_MEL   orden MEL del menú de espacios de Maya, con %s en lugar del nombre (por defecto la de
                       Windows > Workspaces en Maya 2027, buildViewMenu.mel:
                       evalDeferred("workspaceLayoutManager -setCurrent \"%s\""))
    FACERIG_ESCENA     escena que se abre antes de empezar
    FACERIG_NO_CERRAR  "1" para dejar Maya abierto al terminar
"""

import os
import sys
import traceback

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))

SALIDA = os.environ.get("FACERIG_SALIDA") or os.path.join(os.path.expanduser("~"), "facerig_prueba_espacios")
ESCENA = os.environ.get("FACERIG_ESCENA")
ORDEN_MENU = os.environ.get("FACERIG_MENU_MEL") or 'evalDeferred("workspaceLayoutManager -setCurrent \\"%s\\"")'
ESPERA = 1500  # ms entre pasos: lo que tarda una persona en ir al menú
lineas = []
fallos = []


def log(texto):
    lineas.append(texto)
    print(texto)
    try:
        os.makedirs(SALIDA, exist_ok=True)
        with open(os.path.join(SALIDA, "registro.txt"), "a" if len(lineas) > 1 else "w", encoding="utf-8") as f:
            f.write(texto + "\n")
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        pass


def comprobar(condicion, texto):
    log(("  ok    " if condicion else "  FALLO ") + texto)
    if not condicion:
        fallos.append(texto)


def _espiar(modulo, nombre):
    """Apunta en el registro cada vez que Maya (o FaceRig) llama a ``modulo.nombre``."""
    original = getattr(modulo, nombre)

    def espia(*args, **kwargs):
        log("    · {}.{}{}".format(modulo.__name__.split(".")[-1], nombre, args or ""))
        return original(*args, **kwargs)

    setattr(modulo, nombre, espia)


def main():
    from maya import cmds, mel
    from facerig.qt import QtCore
    import facerig.espacio_maya as espacio_maya
    import facerig.interfaz_maya as interfaz_maya
    from facerig import nombres

    for nombre in ("restaurar", "al_cerrar", "restaurar_expresiones", "al_cerrar_expresiones"):
        _espiar(interfaz_maya, nombre)
    for nombre in ("_elegir", "salir"):
        _espiar(espacio_maya, nombre)

    interfaz_maya.iniciar()
    if ESCENA:
        cmds.file(ESCENA, open=True, force=True)

    espacios = espacio_maya._espacios()
    inicio = os.environ.get("FACERIG_INICIO") or ("Rigging" if "Rigging" in espacios else "Maya Classic")
    partida = espacio_maya.base() or "Maya Classic"
    log("Maya {} · espacios: {} · de partida: {}".format(cmds.about(version=True), espacios, partida))
    log("orden del menú: " + ORDEN_MENU)
    eventos = [e for e in (cmds.scriptJob(listEvents=True) or []) if "orkspace" in e or "ayout" in e]
    log("eventos de scriptJob con «workspace» o «layout»: {}".format(eventos))
    for evento in eventos:  # ¿avisa alguno al cambiar de espacio de trabajo?
        cmds.scriptJob(event=[evento, lambda e=evento: log("    · evento " + e)])

    def menu(nombre):
        """Lo que hace el menú de espacios de Maya al elegir ``nombre``."""
        mel.eval(ORDEN_MENU % nombre)

    def resumen():
        p = interfaz_maya.panel()
        return "espacio={} activo={} modo={} ajuste={} panel={} vista={} grande={}".format(
            espacio_maya.espacio_actual(), espacio_maya.activo(), espacio_maya.modo_actual(),
            interfaz_maya.ajustes()["modo"], p is not None, p.vistas.currentIndex() if p is not None else "-",
            interfaz_maya.grande() is not None)

    def ventanas():
        """Las ventanas sueltas que se ven (paneles flotantes de Maya y ventanas de Qt), con cuántos widgets llevan
        dentro: una ventana vacía lleva muy pocos. Devuelve (texto, [ventanas vacías])."""
        from maya import OpenMayaUI as omui
        from facerig.qt import QtCore as _QtCore, QtWidgets, shiboken
        Qt = _QtCore.Qt
        principal = interfaz_maya.ventana_maya()
        partes, vacias, vistas = [], [], set()
        for control in cmds.lsUI(type="workspaceControl") or []:
            try:
                if not (cmds.workspaceControl(control, query=True, visible=True)
                        and cmds.workspaceControl(control, query=True, floating=True)):
                    continue
            except RuntimeError:
                continue
            puntero = omui.MQtUtil.findControl(control)
            hijos = -1
            if puntero:
                widget = shiboken.wrapInstance(int(puntero), QtWidgets.QWidget)
                hijos = len(widget.findChildren(QtWidgets.QWidget))
                vistas.add(widget.window())
            partes.append("{}({})".format(control, hijos))
            if hijos < 10:
                vacias.append(control)
        for w in QtWidgets.QApplication.topLevelWidgets():
            if not w.isVisible() or w is principal or w in vistas:
                continue
            if w.windowType() in (Qt.ToolTip, Qt.Popup) or w.inherits("QMenu"):
                continue
            hijos = len(w.findChildren(QtWidgets.QWidget))
            nombre = "[{} «{}» {} {}x{}]({})".format(type(w).__name__, w.windowTitle(), w.objectName(), w.width(),
                                                    w.height(), hijos)
            partes.append(nombre)
            if hijos < 10:
                vacias.append(nombre)
        return ", ".join(partes) or "ninguna", vacias

    def panel_visible():
        return (interfaz_maya.panel() is not None and cmds.workspaceControl(interfaz_maya.CONTROL, exists=True)
                and cmds.workspaceControl(interfaz_maya.CONTROL, query=True, visible=True))

    # --- pasos: (texto, lo que se hace, lo que se comprueba después) --------------------------------------------

    def a_inicio():
        if inicio in espacio_maya._espacios() and espacio_maya.espacio_actual() != inicio:
            menu(inicio)

    def ver_inicio():
        comprobar(espacio_maya.espacio_actual() == inicio, "empieza en «{}»".format(espacio_maya.espacio_actual()))

    def ver_normal(texto):
        def ver():
            comprobar(espacio_maya.espacio_actual() == "FaceRig", texto + ": espacio «FaceRig»")
            comprobar(espacio_maya.activo() and espacio_maya.modo_actual() == "sencillo", texto + ": modo Normal")
            comprobar(panel_visible(), texto + ": panel abierto")
            comprobar(interfaz_maya.panel() is not None and interfaz_maya.panel().vistas.currentIndex() == 0,
                      texto + ": el panel enseña la vista Normal")
            comprobar(not cmds.workspaceControl(interfaz_maya.CONTROL_EXPRESIONES, exists=True)
                      or not cmds.workspaceControl(interfaz_maya.CONTROL_EXPRESIONES, query=True, visible=True),
                      texto + ": sin panel de expresiones")
        return ver

    def ver_avanzado(texto):
        def ver():
            comprobar(espacio_maya.espacio_actual() == "FaceRig Avanzado", texto + ": espacio «FaceRig Avanzado»")
            comprobar(espacio_maya.activo() and espacio_maya.modo_actual() == "avanzado", texto + ": modo Avanzado")
            comprobar(interfaz_maya.ajustes()["modo"] == "avanzado", texto + ": el ajuste queda en Avanzado")
            comprobar(panel_visible(), texto + ": panel abierto")
            comprobar(interfaz_maya.panel() is not None and interfaz_maya.panel().vistas.currentIndex() == 1,
                      texto + ": el panel enseña la vista Avanzada")
            comprobar(interfaz_maya.grande() is not None, texto + ": panel de expresiones abierto")
        return ver

    def ver_fuera(texto, espacio):
        def ver():
            esperado = espacio() if callable(espacio) else espacio
            comprobar(espacio_maya.espacio_actual() == esperado,
                      "{}: espacio «{}» ({})".format(texto, esperado, espacio_maya.espacio_actual()))
            comprobar(not espacio_maya.activo(), texto + ": fuera del modo FaceRig")
            comprobar(not panel_visible(), texto + ": panel cerrado")
            comprobar(not cmds.objExists(nombres.CAMARA_CARA), texto + ": sin la cámara frontal de FaceRig")
            abiertos = [c for c in (interfaz_maya.CONTROL, interfaz_maya.CONTROL_EXPRESIONES)
                        if cmds.workspaceControl(c, exists=True) and cmds.workspaceControl(c, query=True, visible=True)]
            comprobar(not abiertos, "{}: ningún panel de FaceRig en este espacio {}".format(texto, abiertos or ""))
        return ver

    def huerfanos():
        """Lo que deja Maya al abrir un espacio del usuario guardado con una versión anterior de FaceRig: los dos
        paneles de FaceRig sueltos y sin la orden que los llena. FaceRig los quita cuando Maya termina."""
        for control in (interfaz_maya.CONTROL, interfaz_maya.CONTROL_EXPRESIONES):
            if not cmds.workspaceControl(control, exists=True):
                cmds.workspaceControl(control, label=control, floating=True, initialWidth=300, initialHeight=300)
        texto_ventanas, vacias = ventanas()
        log("  con los huérfanos: " + texto_ventanas)
        comprobar(len(vacias) >= 2, "la prueba ve las dos ventanas vacías ({})".format(vacias))
        interfaz_maya._mirar_espacio_luego()

    def ver_sin_huerfanos():
        for control in (interfaz_maya.CONTROL, interfaz_maya.CONTROL_EXPRESIONES):
            comprobar(not cmds.workspaceControl(control, exists=True), "huérfanos: quitado " + control)
        comprobar(not espacio_maya.activo() and espacio_maya.espacio_actual() == partida,
                  "huérfanos: sigue fuera de FaceRig en «{}»".format(espacio_maya.espacio_actual()))

    def espacios_con_facerig():
        """Espacios del usuario (no de FaceRig) que Maya ha guardado con paneles de FaceRig dentro."""
        carpeta = os.path.join(cmds.internalVar(userPrefDir=True), "workspaces")
        sucios = []
        for archivo in sorted(os.listdir(carpeta)) if os.path.isdir(carpeta) else []:
            if archivo.startswith("FaceRig") or not archivo.endswith(".json"):
                continue
            with open(os.path.join(carpeta, archivo), encoding="utf-8", errors="replace") as f:
                if "FaceRig" in f.read():
                    sucios.append(archivo)
        return carpeta, sucios

    def cerrar_panel():
        cmds.workspaceControl(interfaz_maya.CONTROL, edit=True, close=True)

    pasos = [
        ("ir al espacio «{}»".format(inicio), a_inicio, ver_inicio),
        ("abrir FaceRig (menú FaceRig > Panel)", lambda: interfaz_maya.mostrar(), ver_normal("abrir")),
        # el botón Avanzado crea el espacio «FaceRig Avanzado»: desde aquí ya sale en el menú de Maya
        ("botón Avanzado del panel", lambda: interfaz_maya.panel().poner_modo("avanzado"),
         ver_avanzado("botón Avanzado")),
        ("botón Normal del panel", lambda: interfaz_maya.panel().poner_modo("sencillo"),
         ver_normal("botón Normal")),
        ("menú de Maya: «FaceRig Avanzado» con el panel abierto", lambda: menu("FaceRig Avanzado"),
         ver_avanzado("menú → Avanzado")),
        ("menú de Maya: «FaceRig»", lambda: menu("FaceRig"), ver_normal("menú → Normal")),
        ("menú de Maya: «FaceRig Avanzado» otra vez", lambda: menu("FaceRig Avanzado"),
         ver_avanzado("menú → Avanzado otra vez")),
        ("menú de Maya: «{}»".format(inicio), lambda: menu(inicio), ver_fuera("menú → " + inicio, inicio)),
        ("menú de Maya: «FaceRig Avanzado» con el panel cerrado", lambda: menu("FaceRig Avanzado"),
         ver_avanzado("menú → Avanzado desde fuera")),
        # se entró desde el menú de Maya: FaceRig no sabe de qué espacio venía y vuelve al de partida
        ("cerrar el panel con su botón", cerrar_panel, ver_fuera("cerrar el panel", partida)),
        ("botón del estante (entrar)", lambda: interfaz_maya.alternar(), ver_avanzado("estante")),
        ("menú de Maya: «{}»".format(partida), lambda: menu(partida), ver_fuera("menú → " + partida, partida)),
        ("botón del estante (entrar) y Normal", lambda: (interfaz_maya.alternar(),
                                                         interfaz_maya.panel().poner_modo("sencillo")),
         ver_normal("estante y Normal")),
        ("botón del estante (salir)", lambda: interfaz_maya.alternar(), ver_fuera("estante (salir)", partida)),
        ("ventanas vacías de otra versión en «{}»".format(partida), huerfanos, ver_sin_huerfanos),
        ("botón del estante (entrar) tras los huérfanos", lambda: interfaz_maya.alternar(),
         ver_normal("estante tras huérfanos")),
        ("botón del estante (salir)", lambda: interfaz_maya.alternar(), ver_fuera("estante (salir) 2", partida)),
    ]

    def hacer(n):
        if n >= len(pasos):
            terminar()
            return
        texto, accion, ver = pasos[n]
        log("")
        log("→ {}. {}".format(n + 1, texto))
        log("  antes: " + resumen())
        try:
            accion()
        except Exception:
            log(traceback.format_exc())
            fallos.append("excepción en el paso {}".format(n + 1))

        def despues():
            # tras lo que Maya y FaceRig hayan dejado para cuando estén libres (evalDeferred)
            cmds.evalDeferred(comprobar_paso, lowestPriority=True)

        def comprobar_paso():
            log("  después: " + resumen())
            try:
                texto_ventanas, vacias = ventanas()
                log("  ventanas sueltas: " + texto_ventanas)
                comprobar(not vacias, "paso {}: ninguna ventana suelta vacía {}".format(n + 1, vacias or ""))
            except Exception:
                log(traceback.format_exc())
            try:
                ver()
            except Exception:
                log(traceback.format_exc())
                fallos.append("excepción al comprobar el paso {}".format(n + 1))
            QtCore.QTimer.singleShot(ESPERA, lambda: hacer(n + 1))

        QtCore.QTimer.singleShot(ESPERA, despues)

    def terminar():
        log("")
        log("Maya sigue vivo al final.")
        try:
            carpeta, sucios = espacios_con_facerig()
            log("espacios guardados en {}: {}".format(carpeta, sorted(os.listdir(carpeta))
                                                     if os.path.isdir(carpeta) else "ninguno"))
            comprobar(not sucios, "ningún espacio del usuario guardado con paneles de FaceRig {}".format(sucios or ""))
        except Exception:
            log(traceback.format_exc())
        try:
            interfaz_maya.detener()
        except Exception:
            log(traceback.format_exc())
        log("RESULTADO: OK" if not fallos else "RESULTADO: {} fallos\n - {}".format(len(fallos),
                                                                                   "\n - ".join(fallos)))
        if os.environ.get("FACERIG_NO_CERRAR") != "1":
            cmds.quit(force=True)

    QtCore.QTimer.singleShot(ESPERA, lambda: hacer(0))


def _lanzar():
    from maya import cmds

    def arrancar():
        try:
            main()
        except Exception:
            log(traceback.format_exc())
            log("RESULTADO: excepción al empezar")

    cmds.evalDeferred(arrancar, lowestPriority=True)


_lanzar()
