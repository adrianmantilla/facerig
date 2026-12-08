"""Deja lista una cabeza para FaceRig: lo mismo que «Revisar» + «Arreglar todo» del paso Preparar.

Pensado para cabezas generadas (imagen → 3D) o escaneadas. Reconoce las piezas (cabeza, ojos, dientes,
lengua), revisa la cabeza y hace todos los arreglos que propone, en orden: historial, congelar,
pivote, escala, normales, agujeros y caras sobrantes, simetría, ojos (en espejo, sin atravesar los
párpados y con el párpado cerrado por dentro) e interior de la boca. Las mallas de antes quedan
ocultas en «originales_facerig_GRP».

Desde la terminal (no toca la escena de entrada; guarda una copia):

    /Applications/Autodesk/maya2027/Maya.app/Contents/bin/mayapy -u herramientas/preparar_cabeza.py escena.mb [salida.mb]

Sin salida, guarda «<escena>_preparada.mb» al lado. Dentro de Maya (Script Editor, pestaña Python),
sobre la escena abierta y sin guardar:

    import runpy; runpy.run_path("/ruta/a/facerig/herramientas/preparar_cabeza.py", run_name="__main__")
"""

import os
import sys
import tempfile

try:
    sys.stdout.reconfigure(line_buffering=True)
except AttributeError:
    pass

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(RAIZ, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(RAIZ, "scripts"))


def informe(resultados):
    for r in resultados:
        print("    {:6} {} {}".format(r.estado, r.clave, r.valores or ""))


def preparar():
    from maya import cmds

    from facerig import comprobaciones, malla_maya
    from facerig.ajustes import Ajustes
    from facerig.api import Controlador

    c = Controlador(Ajustes(os.path.join(tempfile.mkdtemp(), "prefs")))
    cmds.select(clear=True)
    piezas = c.detectar()
    print("Piezas:", piezas)
    if "cabeza" not in piezas:
        raise RuntimeError("No encuentro la cabeza.")
    cabeza = piezas["cabeza"]
    antes = (cmds.polyEvaluate(cabeza, vertex=True), cmds.polyEvaluate(cabeza, face=True))
    print("\nAntes ({} vértices, {} caras):".format(*antes))
    resultados = c.revisar()
    informe(resultados)
    print("\nArreglos:", comprobaciones.pendientes(resultados) or "ninguno")
    hechos = c.arreglar_todo()
    print("Hechos:", hechos)
    cabeza = c.mallas()["cabeza"]
    despues = (cmds.polyEvaluate(cabeza, vertex=True), cmds.polyEvaluate(cabeza, face=True))
    print("\nDespués ({} vértices, {} caras):".format(*despues))
    resultados = c.revisar()
    informe(resultados)
    for clave in ("ojo_L", "ojo_R"):
        m = c.mallas().get(clave)
        if malla_maya.es_malla(m):
            centro, radio = malla_maya.centro_y_radio(m)
            print("  {}: centro ({:.3f}, {:.3f}, {:.3f}) radio {:.3f}".format(clave, centro[0], centro[1], centro[2],
                                                                           radio))
    quedan = comprobaciones.pendientes(resultados)
    print("\nQuedan por arreglar:", quedan or "nada")
    return hechos, quedan


def main():
    if len(sys.argv) < 2:
        return preparar()
    import maya.standalone
    maya.standalone.initialize(name="python")
    from maya import cmds
    entrada = os.path.abspath(sys.argv[1])
    salida = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else \
        os.path.splitext(entrada)[0] + "_preparada" + os.path.splitext(entrada)[1]
    if salida == entrada:
        raise RuntimeError("La salida no puede ser la escena de entrada.")
    print("Maya", cmds.about(version=True), "-", cmds.about(operatingSystem=True))
    cmds.file(entrada, open=True, force=True)
    print("Escena:", entrada)
    _, quedan = preparar()
    cmds.file(rename=salida)
    cmds.file(save=True, type="mayaBinary" if salida.lower().endswith(".mb") else "mayaAscii")
    print("Guardada:", salida)
    print("RESULTADO:", "OK" if not quedan else "QUEDAN " + ", ".join(quedan))
    os._exit(0)


if __name__ == "__main__":
    if "maya.standalone" in sys.modules or len(sys.argv) < 2 or not sys.argv[1].lower().endswith((".mb", ".ma")):
        preparar()
    else:
        main()
