"""Aplica una captura (el JSON del analizador) a la cabeza de una escena con rig y dibuja cada fotograma, para verla
al lado del vídeo original. Herramienta de desarrollo.

    mayapy -u herramientas/demo_captura.py escena.mb captura.json carpeta [--reposo N|auto] [--suavizado 1] [--tam 480]

Escribe ``carpeta/f0000.png...``. Quita la vista previa de las pistas de la escena (no guarda nada).
"""

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "scripts"))
sys.path.insert(0, AQUI)


def main(argv):
    escena, ruta, carpeta = argv[:3]
    opcion = lambda n, d: type(d)(argv[argv.index(n) + 1]) if n in argv else d   # noqa: E731
    import maya.standalone
    maya.standalone.initialize()
    from maya import cmds
    import render_cara
    from facerig import animacion_maya, captura, pistas_maya
    cmds.file(escena, open=True, force=True)
    pistas_maya.quitar_vista_previa()
    c = render_cara._controlador()
    c.restablecer()
    datos = captura.leer(ruta)
    canales = [k for k in animacion_maya.todos_los_canales()]
    reposo = argv[argv.index("--reposo") + 1] if "--reposo" in argv else "auto"
    curvas = captura.curvas(datos, 24.0, reposo_fotograma=None if reposo == "auto" else int(reposo),
                            suavizado=opcion("--suavizado", 1),
                            defectos=animacion_maya.defectos(canales))
    curvas = {k: v for k, v in curvas.items() if k in set(canales)}
    os.makedirs(carpeta, exist_ok=True)
    reposo = render_cara.piezas_escena(c, con_interior=False, otras=False)
    encuadre = render_cara.encuadre_de(reposo, "frente")
    total = len(next(iter(curvas.values())))
    for f in range(total):
        for canal, valores in curvas.items():
            try:
                cmds.setAttr(canal, valores[f])
            except RuntimeError:
                pass
        piezas = render_cara.piezas_escena(c, con_interior=False, otras=False)
        img = render_cara.dibujar(piezas, "frente", tam=opcion("--tam", 480), encuadre=encuadre)
        render_cara.guardar_png(img, os.path.join(carpeta, "f{:04d}.png".format(f)))
    print("RESULTADO: OK", total, "fotogramas")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main(sys.argv[1:])
