"""Desinstalador de FaceRig, para Mac, Windows y Linux y para cualquier versión de Maya.

Arrastra este archivo desde el explorador de archivos hasta el visor de Maya (como
``instalar.py``). Borra todo lo que FaceRig deja fuera de su carpeta, en todas las
versiones de Maya del ordenador:

- el módulo ``facerig.mod`` (y cualquier otro .mod que apunte a FaceRig);
- la carga automática del plugin, sus órdenes del Editor de atajos, sus botones de
  estantería, sus espacios de trabajo y sus opciones guardadas;
- sus ajustes (carpeta ``facerig`` de las preferencias de Maya);
- el Python de la captura de vídeo con MediaPipe (unos 330 MB);
- si quieres, el numpy que el instalador puso en las versiones que no lo traen
  (solo el de la carpeta del usuario: el que viene con Maya no se toca);
- si quieres, la carpeta del plugin.

Las escenas rigueadas no se tocan. Para quitar el rig de una escena, usa antes
*Borrar FaceRig de la escena* en el panel.

También se puede ejecutar fuera de Maya, con Maya cerrado:
``mayapy desinstalar.py`` (o cualquier Python 3), y pregunta en la terminal.

No importa nada de FaceRig: funciona aunque el plugin esté roto o a medio borrar.
"""

import glob
import os
import re
import shutil
import subprocess
import sys

PLUGIN = "facerig_plugin"
ESPACIOS = ("FaceRig", "FaceRig Avanzado")
ESPACIO_MAYA = "Maya Classic"
PREFIJOS_OPCIONES = ("facerig_", "FaceRig")


# --- dónde está cada cosa ----------------------------------------------------------------------------------

def carpetas_maya(cmds=None):
    """Las carpetas de preferencias de Maya del usuario (la que tiene ``modules`` y una carpeta por versión)."""
    rutas = []
    if cmds is not None:
        try:
            rutas.append(cmds.internalVar(userAppDir=True))
        except Exception:  # noqa: BLE001
            pass
    if os.environ.get("MAYA_APP_DIR"):
        rutas.append(os.environ["MAYA_APP_DIR"])
    casa = os.path.expanduser("~")
    if sys.platform == "darwin":
        rutas.append(os.path.join(casa, "Library", "Preferences", "Autodesk", "maya"))
    elif os.name == "nt":
        perfil = os.environ.get("USERPROFILE", casa)
        documentos = [os.path.join(perfil, "Documents"), os.path.join(casa, "Documents")]
        documentos += glob.glob(os.path.join(perfil, "OneDrive*", "Documents"))
        documentos += glob.glob(os.path.join(perfil, "OneDrive*", "Documentos"))
        rutas += [os.path.join(d, "maya") for d in documentos]
    else:
        rutas.append(os.path.join(casa, "maya"))
    vistas, salida = set(), []
    for r in rutas:
        r = os.path.normpath(r)
        if os.path.isdir(r) and os.path.normcase(r) not in vistas:
            vistas.add(os.path.normcase(r))
            salida.append(r)
    return salida


def carpeta_captura():
    """La carpeta de datos de FaceRig del usuario (el Python de la captura, el modelo de cara...)."""
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "FaceRig")


def mayapys():
    """Los ``mayapy`` de las versiones de Maya instaladas."""
    if sys.platform == "darwin":
        patrones = ["/Applications/Autodesk/maya*/Maya.app/Contents/bin/mayapy"]
    elif os.name == "nt":
        bases = {os.environ.get(v) for v in ("ProgramFiles", "ProgramW6432")} | {"C:/Program Files"}
        patrones = [os.path.join(b, "Autodesk", "Maya*", "bin", "mayapy.exe") for b in sorted(x for x in bases if x)]
    else:
        patrones = ["/usr/autodesk/maya*/bin/mayapy"]
    return sorted({r for p in patrones for r in glob.glob(p) if os.path.isfile(r)})


def _es_de_facerig(texto):
    return "facerig" in texto.lower()


# --- módulos -----------------------------------------------------------------------------------------------

def mods_de_facerig(carpetas):
    """Los ``.mod`` que cargan FaceRig, en ``modules`` y en ``<versión>/modules``. Devuelve ``[(ruta, carpeta del
    plugin)]``."""
    salida = []
    for base in carpetas:
        for ruta in glob.glob(os.path.join(base, "modules", "*.mod")) + glob.glob(os.path.join(base, "*", "modules",
                                                                                               "*.mod")):
            try:
                with open(ruta, encoding="utf-8", errors="replace") as f:
                    lineas = f.read().splitlines()
            except OSError:
                continue
            for linea in lineas:
                partes = linea.split(None, 3)
                if len(partes) >= 4 and partes[0] in "+-" and partes[1].lower() == "facerig":
                    salida.append((ruta, partes[3].strip()))
                    break
    return salida


# --- preferencias de cada versión (con esa versión de Maya cerrada) ----------------------------------------

def _leer(ruta):
    with open(ruta, encoding="utf-8", errors="surrogateescape") as f:
        return f.read()


def _escribir(ruta, texto):
    with open(ruta, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(texto)


def _bloques_mel(texto, orden):
    """Parte ``texto`` en bloques que empiezan por ``orden`` (``runTimeCommand``, ``shelfButton``...)."""
    return re.split(r"(?=^[ \t]*{}\b)".format(orden), texto, flags=re.M)


def limpiar_version(carpeta):
    """Quita FaceRig de las preferencias de una versión de Maya (``.../maya/2025``). Devuelve lo que ha hecho."""
    hecho = []
    prefs = os.path.join(carpeta, "prefs")
    ruta = os.path.join(prefs, "pluginPrefs.mel")
    if os.path.isfile(ruta):
        texto = _leer(ruta)
        nuevo = "".join(l for l in texto.splitlines(True) if PLUGIN not in l)
        if nuevo != texto:
            _escribir(ruta, nuevo)
            hecho.append("carga automática")
    ruta = os.path.join(prefs, "userRunTimeCommands.mel")
    if os.path.isfile(ruta):
        bloques = _bloques_mel(_leer(ruta), "runTimeCommand")
        fuera = [b for b in bloques[1:] if _es_de_facerig(b)]
        if fuera:
            _escribir(ruta, "".join(b for b in bloques if b not in fuera))
            hecho.append("{} órdenes de atajos".format(len(fuera)))
    ruta = os.path.join(prefs, "userPrefs.mel")
    if os.path.isfile(ruta):
        texto = _leer(ruta)
        nuevo = re.sub(r'("workspaceLayoutToLoadOnStartup" )"FaceRig[^"]*"', r'\1"{}"'.format(ESPACIO_MAYA), texto)
        nuevo = "".join(l for l in nuevo.splitlines(True)
                        if not re.match(r'\s*-\w+ "(facerig_|FaceRig)[A-Za-z0-9_]*"', l))
        nuevo = nuevo.replace("|facerig_caraFrente_cam", "front")
        if nuevo != texto:
            _escribir(ruta, nuevo)
            hecho.append("opciones guardadas")
    for ruta in glob.glob(os.path.join(prefs, "workspaces", "FaceRig*.json")):
        os.remove(ruta)
        hecho.append("espacio de trabajo " + os.path.splitext(os.path.basename(ruta))[0])
    for ruta in glob.glob(os.path.join(prefs, "shelves", "shelf_*.mel")):
        bloques = _bloques_mel(_leer(ruta), "shelfButton")
        fuera = [b for b in bloques[1:] if _es_de_facerig(b)]
        if fuera:
            # el último botón de la estantería lleva el cierre de la función: se conserva
            limpios = []
            for b in bloques:
                if b in fuera:
                    cola = re.search(r"\n\s*\}\s*$", b)
                    if cola:
                        limpios.append(cola.group(0).lstrip("\n") + "\n")
                    continue
                limpios.append(b)
            _escribir(ruta, "".join(limpios))
            hecho.append("botón de estantería")
    return hecho


def versiones(carpetas):
    """Las carpetas de cada versión de Maya (``2025``, ``2026-x64``...) que tienen preferencias."""
    salida = []
    for base in carpetas:
        for ruta in sorted(glob.glob(os.path.join(base, "*"))):
            if os.path.isdir(os.path.join(ruta, "prefs")) and re.match(r"\d{4}", os.path.basename(ruta)):
                salida.append(ruta)
    return salida


# --- numpy del usuario ---------------------------------------------------------------------------------------

def _sin_consola():
    return {"creationflags": 0x08000000} if os.name == "nt" else {}


def numpy_del_usuario(mayapy):
    """Dónde tiene ese ``mayapy`` su numpy si está en la carpeta del usuario (la que usa el instalador); None si no
    lo tiene o es el que viene con Maya."""
    codigo = ("import os, site\ntry:\n import numpy\nexcept ImportError:\n print('')\nelse:\n"
              " u = os.path.normcase(os.path.realpath(site.getusersitepackages()))\n"
              " n = os.path.normcase(os.path.realpath(numpy.__file__))\n print(n if n.startswith(u) else '')\n")
    try:
        r = subprocess.run([mayapy, "-c", codigo], capture_output=True, text=True, timeout=180, **_sin_consola())
    except (OSError, subprocess.SubprocessError):
        return None
    lineas = [l.strip() for l in r.stdout.splitlines() if l.strip()]
    return lineas[-1] if lineas else None


def quitar_numpy(mayapy):
    """``pip uninstall numpy`` en ese ``mayapy``, solo si su numpy está en la carpeta del usuario."""
    if not numpy_del_usuario(mayapy):
        return False
    r = subprocess.run([mayapy, "-m", "pip", "uninstall", "-y", "numpy"], capture_output=True, text=True,
                       timeout=600, **_sin_consola())
    return r.returncode == 0


# --- en la sesión de Maya abierta ------------------------------------------------------------------------------

def limpiar_sesion(cmds):
    """Lo que hay que quitar en el Maya abierto, para que al cerrarlo no vuelva a guardar las preferencias con
    FaceRig dentro."""
    hecho = []
    try:
        from maya import mel
    except ImportError:  # pragma: no cover
        mel = None
    # el espacio de trabajo: si se está usando uno de FaceRig, se pasa a uno de Maya
    try:
        actual = cmds.workspaceLayoutManager(query=True, current=True)
        espacios = [os.path.splitext(e)[0] for e in (cmds.workspaceLayoutManager(listLayouts=True) or [])]
        if actual in ESPACIOS:
            for otro in (ESPACIO_MAYA, "General", "Maya Classic", "Modeling - Standard"):
                if otro in espacios:  # con un nombre que no existe, Maya 2027 se cuelga
                    cmds.workspaceLayoutManager(setCurrent=otro)
                    break
        for nombre in ESPACIOS:
            if nombre in espacios and nombre != cmds.workspaceLayoutManager(query=True, current=True):
                cmds.workspaceLayoutManager(delete=nombre)
                hecho.append("espacio de trabajo " + nombre)
    except Exception:  # noqa: BLE001
        pass
    for control in ("FaceRigWorkspaceControl", "FaceRigExpresionesWorkspaceControl", "FaceRigPistasWorkspaceControl"):
        try:
            if cmds.workspaceControl(control, exists=True):
                cmds.deleteUI(control)
        except Exception:  # noqa: BLE001
            pass
    # el plugin
    try:
        if cmds.pluginInfo(PLUGIN, query=True, registered=True):
            cmds.pluginInfo(PLUGIN, edit=True, autoload=False)
        if cmds.pluginInfo(PLUGIN, query=True, loaded=True):
            cmds.unloadPlugin(PLUGIN, force=True)
            hecho.append("plugin descargado")
    except Exception:  # noqa: BLE001
        pass
    # órdenes del Editor de atajos
    try:
        for nombre in cmds.runTimeCommand(query=True, userCommandArray=True) or []:
            categoria = cmds.runTimeCommand(nombre, query=True, category=True) or ""
            if nombre.startswith("FaceRig") or "FaceRig" in categoria:
                cmds.runTimeCommand(nombre, edit=True, delete=True)
                hecho.append("orden " + nombre)
    except Exception:  # noqa: BLE001
        pass
    # botones de estantería
    try:
        estanterias = mel.eval("$facerigTmp = $gShelfTopLevel") if mel else None
        for pestana in cmds.tabLayout(estanterias, query=True, childArray=True) or []:
            for boton in cmds.shelfLayout(pestana, query=True, childArray=True) or []:
                if cmds.objectTypeUI(boton) != "shelfButton":
                    continue
                texto = (cmds.shelfButton(boton, query=True, command=True) or "") + \
                        (cmds.shelfButton(boton, query=True, label=True) or "")
                if _es_de_facerig(texto):
                    cmds.deleteUI(boton)
                    hecho.append("botón de estantería")
        if mel:
            mel.eval("saveAllShelves $gShelfTopLevel")
    except Exception:  # noqa: BLE001
        pass
    # opciones guardadas
    for nombre in cmds.optionVar(list=True) or []:
        if nombre.startswith(PREFIJOS_OPCIONES):
            cmds.optionVar(remove=nombre)
    try:
        if (cmds.optionVar(query="workspaceLayoutToLoadOnStartup") or "") in ESPACIOS:
            cmds.optionVar(stringValue=("workspaceLayoutToLoadOnStartup", ESPACIO_MAYA))
    except Exception:  # noqa: BLE001
        pass
    # que el código de FaceRig ya no se pueda importar en esta sesión
    for nombre in [m for m in sys.modules if m == "facerig" or m.startswith("facerig.")]:
        del sys.modules[nombre]
    sys.path[:] = [p for p in sys.path if not os.path.isfile(os.path.join(p, "facerig", "__init__.py"))]
    try:
        cmds.savePrefs(general=True, hotkeys=True, shelves=True, uiLayout=True)
    except Exception:  # noqa: BLE001
        pass
    return hecho


# --- todo junto ----------------------------------------------------------------------------------------------

def desinstalar(cmds=None, numpy=False, carpeta_plugin=False, version_abierta=None, avisar=print):
    """Quita FaceRig del ordenador. ``cmds``: el de Maya, si se ejecuta dentro (se limpia también la sesión).
    ``numpy``: quitar el numpy que puso el instalador. ``carpeta_plugin``: borrar también la carpeta del plugin.
    Devuelve las líneas del informe."""
    informe = []
    carpetas = carpetas_maya(cmds)
    plugins = []
    if cmds is not None:
        hecho = limpiar_sesion(cmds)
        if hecho:
            informe.append("Este Maya: " + ", ".join(sorted(set(hecho))))
    for ruta, carpeta in mods_de_facerig(carpetas):
        plugins.append(carpeta)
        os.remove(ruta)
        informe.append("Módulo borrado: " + ruta)
    for carpeta in versiones(carpetas):
        hecho = limpiar_version(carpeta)
        if hecho:
            aviso = ""
            if version_abierta and os.path.basename(carpeta).startswith(str(version_abierta)):
                aviso = " (la abierta: ya limpia en la sesión)"
            informe.append("Maya {}{}: {}".format(os.path.basename(carpeta), aviso, ", ".join(hecho)))
    for base in carpetas:
        ajustes = os.path.join(base, "facerig")
        if os.path.isdir(ajustes):
            shutil.rmtree(ajustes, ignore_errors=True)
            informe.append("Ajustes borrados: " + ajustes)
    datos = carpeta_captura()
    if os.path.isdir(datos):
        avisar("Borrando la captura de vídeo…")
        shutil.rmtree(datos, ignore_errors=True)
        informe.append("Captura de vídeo borrada: " + datos)
    if numpy:
        for mayapy in mayapys():
            avisar("Mirando numpy en " + mayapy)
            if quitar_numpy(mayapy):
                informe.append("numpy quitado de " + mayapy)
    if carpeta_plugin:
        for carpeta in sorted(set(plugins)):
            if os.path.isfile(os.path.join(carpeta, "scripts", "facerig", "__init__.py")):
                shutil.rmtree(carpeta, ignore_errors=True)
                informe.append("Carpeta del plugin borrada: " + carpeta)
    if not informe:
        informe.append("No había nada de FaceRig en este ordenador.")
    return informe


def _carpeta_propia():
    return os.path.dirname(os.path.abspath(__file__))


def onMayaDroppedPythonFile(*_):
    """Maya llama a esta función al soltar el archivo en el visor."""
    from maya import cmds
    try:
        aceptar, cancelar = "Desinstalar", "Cancelar"
        r = cmds.confirmDialog(
            title="Desinstalar FaceRig",
            message=("Se va a quitar FaceRig de todas las versiones de Maya de este ordenador: el módulo, la carga "
                     "automática, los atajos, los espacios de trabajo, los ajustes y la captura de vídeo.\n\n"
                     "Las escenas no se tocan.\n\n"
                     "Si tienes otra versión de Maya abierta, ciérrala antes."),
            button=[aceptar, cancelar], defaultButton=cancelar, cancelButton=cancelar, dismissString=cancelar)
        if r != aceptar:
            return
        si, no = "Sí", "No"
        numpy = cmds.confirmDialog(
            title="Desinstalar FaceRig",
            message=("¿Quitar también numpy?\n\nEl instalador lo pone en Maya 2025 y 2026, que no lo traen. Solo se "
                     "quita el de tu carpeta de usuario (el que trae Maya no se toca). Di que no si lo usa otro "
                     "plugin."), button=[si, no], defaultButton=no, cancelButton=no, dismissString=no) == si
        carpeta = cmds.confirmDialog(
            title="Desinstalar FaceRig",
            message="¿Borrar también la carpeta del plugin?\n\n" + _carpeta_propia(),
            button=[si, no], defaultButton=no, cancelButton=no, dismissString=no) == si
        cmds.progressWindow(title="Desinstalar FaceRig", status="Desinstalando…", isInterruptable=False)
        try:
            informe = desinstalar(cmds, numpy=numpy, carpeta_plugin=carpeta,
                                  version_abierta=int(cmds.about(majorVersion=True)),
                                  avisar=lambda t: cmds.progressWindow(edit=True, status=t[:80]))
        finally:
            cmds.progressWindow(endProgress=True)
        for linea in informe:
            print("FaceRig | " + linea)
        cmds.confirmDialog(title="FaceRig desinstalado",
                           message="\n".join(informe) + "\n\nReinicia Maya para terminar.", button=["Aceptar"])
    except Exception as error:
        cmds.confirmDialog(title="FaceRig", message="No se pudo desinstalar FaceRig: {}".format(error),
                           button=["OK"])
        raise
    finally:
        sys.modules.pop(__name__, None)


def _en_terminal():
    print(__doc__.split("\n\n")[0])
    print("\nCierra todas las versiones de Maya antes de seguir.")
    if input("¿Desinstalar FaceRig de este ordenador? [s/N] ").strip().lower() not in ("s", "si", "sí", "y", "yes"):
        return
    numpy = input("¿Quitar también el numpy de tu usuario que puso el instalador? [s/N] ").strip().lower() in (
        "s", "si", "sí", "y", "yes")
    carpeta = input("¿Borrar también la carpeta del plugin ({})? [s/N] ".format(_carpeta_propia())).strip().lower() in (
        "s", "si", "sí", "y", "yes")
    for linea in desinstalar(numpy=numpy, carpeta_plugin=carpeta):
        print("- " + linea)


if __name__ == "__main__":
    _en_terminal()
