"""Lo que hace el instalador (``instalar.py``) aparte de escribir el módulo: buscar las versiones de Maya del
ordenador, mirar si cada una tiene numpy e instalárselo si falta. Sin Maya: se puede probar fuera.

El módulo ``facerig.mod`` va en la carpeta ``modules`` común a todas las versiones, así que FaceRig queda instalado
en todas a la vez. Lo que cambia de una a otra es su Python: Maya 2027 trae numpy y Maya 2025 y 2026 no. numpy solo
hace más rápido el análisis de la voz (``voz.py`` funciona sin él), y se instala con ``mayapy -m pip install --user``,
que no pide permisos de administrador pero sí internet.
"""

import glob
import os
import re
import subprocess
import sys

# versiones de Maya con las que funciona FaceRig (Python 3 y PySide6)
VERSION_MINIMA = 2025
NUMPY = "numpy"


def _sin_consola():
    """En Windows, que los ``mayapy`` lanzados no abran una ventana negra."""
    return {"creationflags": 0x08000000} if os.name == "nt" else {}  # CREATE_NO_WINDOW


def raices():
    """Los patrones donde suelen estar los ``mayapy`` de cada sistema."""
    if sys.platform == "darwin":
        return ["/Applications/Autodesk/maya*/Maya.app/Contents/bin/mayapy"]
    if os.name == "nt":
        bases = {os.environ.get(v) for v in ("ProgramFiles", "ProgramW6432")} | {"C:/Program Files"}
        return [os.path.join(b, "Autodesk", "Maya*", "bin", "mayapy.exe") for b in sorted(b for b in bases if b)]
    return ["/usr/autodesk/maya*/bin/mayapy"]


def version_de(ruta):
    """El año de la versión de Maya en la ruta de su ``mayapy`` (``.../maya2026/...`` → 2026), o None."""
    for parte in reversed(re.split(r"[\\/]", ruta)):
        m = re.match(r"(?i)maya(\d{4})", parte)
        if m:
            return int(m.group(1))
    return None


def mayapy_de_esta(ejecutable=None):
    """El ``mayapy`` del Maya que está abierto (``sys.executable`` es el propio Maya), o None."""
    ejecutable = ejecutable or sys.executable
    carpeta = os.path.dirname(ejecutable)
    candidatos = [os.path.join(carpeta, "mayapy.exe"), os.path.join(carpeta, "mayapy"),
                  os.path.join(os.path.dirname(carpeta), "bin", "mayapy")]
    if os.path.basename(ejecutable).lower().startswith("mayapy"):
        candidatos.insert(0, ejecutable)
    return next((c for c in candidatos if os.path.isfile(c)), None)


def mayas(patrones=None, extra=()):
    """``[(version, mayapy)]`` de las versiones de Maya del ordenador que valen para FaceRig, de la más nueva a la
    más vieja. ``extra``: otros ``mayapy`` que añadir (el del Maya abierto, aunque esté en otro sitio)."""
    encontrados = {}
    for patron in patrones or raices():
        for ruta in glob.glob(patron):
            v = version_de(ruta)
            if v and v >= VERSION_MINIMA and os.path.isfile(ruta):
                encontrados.setdefault(v, ruta)
    for ruta in extra:
        v = version_de(ruta or "")
        if v and v >= VERSION_MINIMA and os.path.isfile(ruta):
            encontrados.setdefault(v, ruta)
    return sorted(encontrados.items(), reverse=True)


def version_numpy(mayapy):
    """La versión de numpy que ve ese ``mayapy``, o None si no lo tiene."""
    try:
        r = subprocess.run([mayapy, "-c", "import numpy; print(numpy.__version__)"], capture_output=True,
                           text=True, timeout=180, **_sin_consola())
    except (OSError, subprocess.SubprocessError):
        return None
    lineas = [l.strip() for l in r.stdout.splitlines() if l.strip()]
    return lineas[-1] if r.returncode == 0 and lineas else None


def instalar_numpy(mayapy, avisar=lambda texto: True):
    """``mayapy -m pip install --user numpy``. ``avisar(línea)`` se llama con cada línea de pip y si devuelve False
    lo para. Devuelve ``(True, "")`` o ``(False, motivo)``."""
    orden = [mayapy, "-m", "pip", "install", "--user", "--disable-pip-version-check", "--no-input", NUMPY]
    try:
        proceso = subprocess.Popen(orden, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                                   **_sin_consola())
    except OSError as error:
        return False, str(error)
    ultimas = []
    for linea in proceso.stdout:
        linea = linea.rstrip()
        if linea:
            ultimas = (ultimas + [linea])[-8:]
        if avisar(linea) is False:
            proceso.kill()
            proceso.wait()
            return False, "cancelado"
    if proceso.wait() != 0:
        return False, motivo_pip(ultimas)
    return True, ""


def motivo_pip(lineas):
    """Un motivo corto y entendible de por qué pip no pudo."""
    texto = "\n".join(lineas).lower()
    if any(p in texto for p in ("connection", "network", "resolve", "timed out", "no matching distribution",
                                "could not fetch")):
        return "sin conexión a internet o la red lo bloquea"
    if "permission" in texto or "access is denied" in texto or "denied" in texto:
        return "sin permiso para escribir en la carpeta del usuario"
    return lineas[-1] if lineas else "pip no pudo"


def ruta_usuario(mayapy):
    """La carpeta ``site-packages`` del usuario de ese ``mayapy`` (donde pip deja numpy con ``--user``)."""
    try:
        r = subprocess.run([mayapy, "-c", "import site; print(site.getusersitepackages())"], capture_output=True,
                           text=True, timeout=180, **_sin_consola())
    except (OSError, subprocess.SubprocessError):
        return None
    lineas = [l.strip() for l in r.stdout.splitlines() if l.strip()]
    return lineas[-1] if r.returncode == 0 and lineas else None
