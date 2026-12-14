"""Instalador de FaceRig, para Mac y Windows y para Maya 2025, 2026 y 2027.

Arrastra este archivo desde el explorador de archivos hasta el visor de Maya.
Crea el módulo «facerig.mod» en tu carpeta de Maya apuntando a esta carpeta,
carga el plugin y lo marca para que se cargue siempre. El módulo vale para todas
las versiones de Maya del ordenador: las demás cargan FaceRig solas la primera
vez que se abren (``scripts/userSetup.py``).

Después mira si cada versión de Maya tiene numpy (Maya 2025 y 2026 no lo traen)
y, si falta, lo instala para el usuario, sin permisos de administrador; necesita
internet. Sin numpy todo funciona igual: solo el análisis de la voz va más lento.
Al final enseña un informe y ofrece instalar la captura de vídeo (unos 330 MB).

Para desinstalar, borra ese archivo .mod (la ruta se muestra en el Script Editor
al instalar).

No muevas la carpeta del plugin después de instalar; si lo haces, vuelve a
arrastrar este archivo.
"""

import os
import sys

PLUGIN = "facerig_plugin"
# optionVar (de cada versión de Maya): FaceRig ya se cargó aquí una vez; ver scripts/userSetup.py
PRIMERA_VEZ = "FaceRigCargadoUnaVez"


def _raiz():
    return os.path.dirname(os.path.abspath(__file__))


def contenido_mod(raiz, version):
    raiz = raiz.replace("\\", "/")
    return ("+ FaceRig {version} {raiz}\n"
            "scripts: scripts\n"
            "plug-ins: plug-ins\n").format(version=version, raiz=raiz)


def _version(raiz):
    ruta = os.path.join(raiz, "scripts", "facerig", "__init__.py")
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            if linea.startswith("__version__"):
                return linea.split("=")[1].strip().strip("\"'")
    return "0.0.0"


def instalar():
    from maya import cmds

    raiz = _raiz()
    print("FaceRig | instalando desde " + raiz)
    version = _version(raiz)
    carpeta_modulos = os.path.join(cmds.internalVar(userAppDir=True), "modules")
    os.makedirs(carpeta_modulos, exist_ok=True)
    ruta_mod = os.path.join(carpeta_modulos, "facerig.mod")
    with open(ruta_mod, "w", encoding="utf-8") as f:
        f.write(contenido_mod(raiz, version))
    print("FaceRig | módulo escrito en " + ruta_mod)

    # Para esta sesión, sin reiniciar Maya. Se quitan del path otras copias
    # del plugin que se hubieran instalado antes en esta misma sesión.
    scripts = os.path.join(raiz, "scripts")
    sys.path[:] = [p for p in sys.path
                   if os.path.normpath(p) == os.path.normpath(scripts)
                   or not os.path.isfile(os.path.join(p, "facerig", "__init__.py"))]
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    for nombre in [m for m in sys.modules if m == "facerig" or m.startswith("facerig.")]:
        del sys.modules[nombre]

    ruta_plugin = os.path.join(raiz, "plug-ins", PLUGIN + ".py")
    if cmds.pluginInfo(PLUGIN, query=True, loaded=True):
        cmds.unloadPlugin(PLUGIN, force=True)
    cmds.loadPlugin(ruta_plugin)
    cmds.pluginInfo(PLUGIN, edit=True, autoload=True)

    # esta versión ya está: que userSetup.py no vuelva a cargarlo a la fuerza
    cmds.optionVar(intValue=(PRIMERA_VEZ, 1))

    informe = _versiones_y_numpy(cmds)
    _final(cmds, version, informe)


def _avisos(cmds, titulo):
    """Una barra de progreso de Maya; devuelve ``avisar(texto)`` (False si se ha pulsado Esc) y ``cerrar()``."""
    cmds.progressWindow(title=titulo, status="", isInterruptable=True, progress=0, maxValue=100)

    def avisar(texto, hecho=None, total=None):
        cambios = {"status": (texto or "")[:90]}
        if hecho is not None and total:
            cambios["progress"] = int(100 * hecho / float(total))
        cmds.progressWindow(edit=True, **cambios)
        return not cmds.progressWindow(query=True, isCancelled=True)

    return avisar, lambda: cmds.progressWindow(endProgress=True)


def _versiones_y_numpy(cmds):
    """Busca las versiones de Maya, mira si tienen numpy y se lo instala a las que no. Devuelve las líneas del
    informe."""
    import site

    from facerig import instalacion
    from facerig.i18n import t

    esta = int(cmds.about(majorVersion=True))
    mayapy_esta = instalacion.mayapy_de_esta()
    lineas = []
    avisar, cerrar = _avisos(cmds, "FaceRig")
    try:
        avisar(t("instalar_buscando"))
        versiones = instalacion.mayas(extra=[mayapy_esta] if mayapy_esta else ())
        if not any(v == esta for v, _ in versiones):
            versiones.append((esta, mayapy_esta))
        for v, mayapy in versiones:
            nombre = str(v) + (" " + t("instalar_esta") if v == esta else "")
            avisar(t("instalar_mirando_numpy", version=v))
            if v == esta:
                try:
                    import numpy  # noqa: F401
                    tiene = True
                except ImportError:
                    tiene = False
            else:
                tiene = instalacion.version_numpy(mayapy) is not None
            if tiene:
                lineas.append(t("instalar_linea_ok", version=nombre))
                continue
            if not mayapy:
                lineas.append(t("instalar_linea_sin_numpy", version=nombre, motivo=t("instalar_sin_mayapy")))
                continue
            texto = t("instalar_numpy_progreso", version=v)
            ok, motivo = instalacion.instalar_numpy(mayapy, lambda linea: avisar(texto + "  " + linea[-50:]))
            if ok and v == esta:
                # pip deja numpy en la carpeta del usuario, que Python solo añade al arrancar si ya existía
                carpeta = site.getusersitepackages()
                if os.path.isdir(carpeta) and carpeta not in sys.path:
                    sys.path.append(carpeta)
            if ok:
                lineas.append(t("instalar_linea_numpy_nuevo", version=nombre))
            else:
                lineas.append(t("instalar_linea_sin_numpy", version=nombre, motivo=motivo))
            print("FaceRig | Maya {}: numpy {}".format(v, "instalado" if ok else "no instalado: " + motivo))
    finally:
        cerrar()
    return lineas


def _final(cmds, version, informe):
    from facerig import captura_proceso
    from facerig.i18n import t

    captura = captura_proceso.instalado()
    aviso_captura = (t("instalar_captura_si") if captura
                     else t("instalar_captura_no", tamano=captura_proceso.TAMANO_INSTALACION))
    texto = t("instalado_texto", version=version) + "\n\n" + "\n".join(informe) + "\n\n" + aviso_captura
    for linea in informe:
        print("FaceRig | " + linea)
    botones = [t("boton_aceptar")] if captura else [t("boton_instalar_captura"), t("boton_aceptar")]
    respuesta = cmds.confirmDialog(title=t("instalado_titulo"), message=texto, button=botones,
                                   defaultButton=botones[-1], cancelButton=botones[-1], dismissString=botones[-1])
    if captura or respuesta != t("boton_instalar_captura"):
        return
    avisar, cerrar = _avisos(cmds, t("boton_instalar_captura"))
    try:
        ok, motivo = captura_proceso.instalar(avisar)
    finally:
        cerrar()
    cmds.confirmDialog(title=t("boton_instalar_captura"),
                       message=t("instalar_captura_ok") if ok else t("instalar_captura_error", motivo=motivo),
                       button=[t("boton_aceptar")])


def onMayaDroppedPythonFile(*_):
    """Maya llama a esta función al soltar el archivo en el visor."""
    try:
        instalar()
    except Exception as error:
        from maya import cmds
        cmds.confirmDialog(title="FaceRig", message="No se pudo instalar FaceRig: {}".format(error),
                           button=["OK"])
        raise
    finally:
        # Maya guarda el archivo soltado como módulo «instalar»: si luego se
        # suelta el instalar.py de otra carpeta en la misma sesión, reutilizaría
        # este y apuntaría a la carpeta antigua. Se olvida al terminar.
        sys.modules.pop(__name__, None)
