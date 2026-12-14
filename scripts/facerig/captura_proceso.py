"""Instalar y lanzar el analizador de la captura de vídeo (``captura_analizar.py``) con su propio Python, fuera de
Maya. Sin Qt ni Maya: el editor pasa una función ``avisar(texto, hecho, total)`` que enseña el progreso y devuelve
False para cancelar.

La instalación vive en una carpeta de FaceRig del usuario (``carpeta()``): un Python aparte con MediaPipe (~320 MB)
y el modelo de cara de Google (~4 MB). Maya no cambia.
"""

import os
import subprocess
import sys

MODELO_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/"
              "face_landmarker.task")
VIDEO = (".mov", ".mp4", ".m4v", ".avi", ".mkv", ".webm")
TAMANO_INSTALACION = "unos 330 MB"

# Descarga del modelo con los certificados de ``certifi`` (que pip instala con MediaPipe): el Python de python.org en
# Mac no usa los del sistema hasta que se ejecuta su «Install Certificates.command», y la descarga fallaba con
# CERTIFICATE_VERIFY_FAILED.
DESCARGAR = """
import shutil, ssl, sys, urllib.request
try:
    import certifi
    contexto = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    contexto = ssl.create_default_context()
with urllib.request.urlopen(sys.argv[1], context=contexto, timeout=120) as r, open(sys.argv[2], "wb") as f:
    shutil.copyfileobj(r, f)
"""


def entorno():
    """El entorno para el Python de la captura, sin lo que Maya pone para el suyo: el PYTHONPATH de Maya mete sus
    paquetes (y sus certificados) en el otro Python, y la descarga del modelo fallaba con CERTIFICATE_VERIFY_FAILED."""
    fuera = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "PYTHONNOUSERSITE", "SSL_CERT_FILE",
             "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "__PYVENV_LAUNCHER__")
    return {k: v for k, v in os.environ.items() if k not in fuera}


def carpeta():
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "FaceRig", "captura")


def python():
    sub = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    return os.path.join(carpeta(), "python", *sub)


def modelo():
    return os.path.join(carpeta(), "face_landmarker.task")


def analizador():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "captura_analizar.py")


def es_video(ruta):
    return bool(ruta) and os.path.splitext(ruta)[1].lower() in VIDEO and os.path.isfile(ruta)


def instalado():
    return os.path.isfile(python()) and os.path.isfile(modelo())


def pythons_de_maya(ejecutable=None):
    """Los Python que trae el propio Maya, para no depender de que el ordenador tenga uno instalado. En Mac el
    ``mayapy`` es un lanzador que no sirve para crear entornos: vale el Python de dentro de Maya.app. En Windows y
    Linux, ``mayapy`` es el intérprete."""
    ejecutable = ejecutable or sys.executable
    rutas = []
    carpeta_ = os.path.dirname(ejecutable)
    contents = os.path.dirname(carpeta_)  # Mac: Maya.app/Contents/MacOS/Maya o Contents/bin/mayapy
    marco = os.path.join(contents, "Frameworks", "Python.framework", "Versions", "Current", "bin")
    rutas += [os.path.join(marco, "python3")]
    rutas += [os.path.join(carpeta_, "mayapy.exe"), os.path.join(carpeta_, "mayapy"),
              os.path.join(contents, "bin", "mayapy")]
    return [r for r in rutas if os.path.isfile(r)]


def _python_del_sistema():
    """Un Python 3.9-3.13 para crear el entorno: el que trae Maya (siempre está) y, si ese no vale, los habituales
    del sistema."""
    rutas = []
    if sys.platform == "darwin":
        rutas += [r for r in pythons_de_maya() if not r.endswith("mayapy")]
    else:
        rutas += pythons_de_maya()
    candidatos = ["python3.12", "python3.11", "python3.13", "python3.10", "python3", "python"]
    for c in candidatos:
        for carpeta_ in os.environ.get("PATH", "").split(os.pathsep) + ["/usr/local/bin", "/opt/homebrew/bin",
                                                                       "/Library/Frameworks/Python.framework/"
                                                                       "Versions/Current/bin"]:
            r = os.path.join(carpeta_, c)
            # /usr/bin/python3 de Mac, sin las herramientas de Xcode, abre un aviso para instalarlas
            if os.path.isfile(r) and r not in rutas and r != "/usr/bin/python3":
                rutas.append(r)
    for r in rutas:
        try:
            v = subprocess.run([r, "-c", "import sys, venv; print(sys.version_info[0], sys.version_info[1])"],
                               capture_output=True, text=True, timeout=30, env=entorno()).stdout.split()
        except (OSError, subprocess.SubprocessError):
            continue
        if len(v) == 2 and v[0] == "3" and 9 <= int(v[1]) <= 13:
            return r
    return None


def _correr(orden, avisar, texto, hecho, total):
    """Lanza ``orden`` y va avisando; devuelve (código, últimas líneas). Si ``avisar`` devuelve False, la para."""
    proceso = subprocess.Popen(orden, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                               env=entorno())
    ultimas = []
    for linea in proceso.stdout:
        linea = linea.rstrip()
        ultimas = (ultimas + [linea])[-15:]
        if avisar(texto, hecho, total) is False:
            proceso.kill()
            proceso.wait()
            return None, ultimas
    return proceso.wait(), ultimas


def instalar(avisar=lambda *a: True):
    """Crea el Python de la captura e instala MediaPipe y el modelo. Devuelve (True, "") o (False, motivo)."""
    os.makedirs(carpeta(), exist_ok=True)
    base = _python_del_sistema()
    if base is None:
        return False, "no se encontró el Python de Maya ni otro Python 3.9-3.13 para crear el de la captura"
    pasos = [
        ("Creando el Python de la captura…", [base, "-m", "venv", os.path.join(carpeta(), "python")]),
        ("Descargando MediaPipe (" + TAMANO_INSTALACION + ")…", [python(), "-m", "pip", "install", "--upgrade",
                                                                 "pip", "mediapipe", "certifi"]),
        ("Descargando el modelo de cara…", [python(), "-c", DESCARGAR, MODELO_URL, modelo()]),
    ]
    for i, (texto, orden) in enumerate(pasos):
        if avisar(texto, i, len(pasos)) is False:
            return False, "cancelado"
        codigo, ultimas = _correr(orden, avisar, texto, i, len(pasos))
        if codigo is None:
            return False, "cancelado"
        if codigo != 0:
            return False, texto + "\n" + "\n".join(ultimas[-6:])
    avisar("Listo", len(pasos), len(pasos))
    return (True, "") if instalado() else (False, "la instalación terminó sin el Python o sin el modelo")


def salida_para(video, carpeta_escena=None):
    """Dónde guardar el análisis de ``video``: en ``facerig_captura`` junto a la escena o, sin escena guardada, en
    la carpeta de la captura."""
    base = os.path.join(carpeta_escena, "facerig_captura") if carpeta_escena else os.path.join(carpeta(), "datos")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, os.path.splitext(os.path.basename(video))[0] + ".json")


def analizar(video, salida, avisar=lambda *a: True):
    """Analiza ``video`` y deja el JSON en ``salida``. Devuelve (True, "") o (False, motivo)."""
    if not instalado():
        return False, "la captura de vídeo no está instalada"
    proceso = subprocess.Popen([python(), analizador(), video, salida, "--modelo", modelo()],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=entorno())
    error = ""
    for linea in proceso.stdout:
        linea = linea.strip()
        if linea.startswith("progreso "):
            hecho, total = (int(x) for x in linea.split()[1].split("/"))
            if avisar("Analizando vídeo…", hecho, total) is False:
                proceso.kill()
                proceso.wait()
                return False, "cancelado"
        elif linea.startswith("error "):
            error = linea[6:]
    codigo = proceso.wait()
    if codigo != 0 or not os.path.isfile(salida):
        return False, error or "el analizador terminó con el código {}".format(codigo)
    return True, ""


def extraer_sonido(video, salida):
    """Saca el sonido del vídeo a un WAV (para la pista de Voz). En el Mac con ``afconvert`` (viene con el sistema);
    en otros sistemas, con ffmpeg si está. Devuelve la ruta, o None si el vídeo no tiene sonido o no se puede."""
    import shutil
    ordenes = []
    if shutil.which("afconvert"):
        ordenes.append(["afconvert", "-f", "WAVE", "-d", "LEI16", video, salida])
    if shutil.which("ffmpeg"):
        ordenes.append(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vn", "-acodec", "pcm_s16le", salida])
    for orden in ordenes:
        try:
            if subprocess.run(orden, capture_output=True, timeout=300).returncode == 0 and \
                    os.path.isfile(salida) and os.path.getsize(salida) > 1000:
                return salida
        except (OSError, subprocess.SubprocessError):
            pass
    return None
