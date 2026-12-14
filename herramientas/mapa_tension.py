"""Mapa de tensión de la piel en cada pose: rojo donde se encoge, azul donde se estira (herramienta de desarrollo).

    mayapy -u herramientas/mapa_tension.py escena.mb carpeta [--pose alegria,tristeza...] [--vista tres_cuartos_L]
        [--tam 600] [--rango 0.25] [--nombre etiqueta]

Para cada pose escribe ``<etiqueta>_<pose>.png`` con dos imágenes juntas: la cara sombreada y su mapa de tensión
(por vértice, la media de cuánto cambia el largo de sus aristas respecto al reposo, en logaritmo: 0,1 ≈ 10 %).
Sirve para ver hasta dónde llega un gesto por la cara (la «reactividad»).
"""

import math
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "scripts"))
sys.path.insert(0, AQUI)


def tension(reposo, pose, caras):
    """Un número por punto: media de log(largo en reposo / largo en la pose) de sus aristas (positivo: encoge)."""
    suma = [0.0] * len(reposo)
    cuenta = [0] * len(reposo)
    vistas = set()
    for cara in caras:
        n = len(cara)
        for k in range(n):
            a, b = cara[k], cara[(k + 1) % n]
            clave = (a, b) if a < b else (b, a)
            if clave in vistas:
                continue
            vistas.add(clave)
            l0 = math.dist(reposo[a], reposo[b])
            l1 = math.dist(pose[a], pose[b])
            if l0 < 1e-9 or l1 < 1e-9:
                continue
            v = math.log(l0 / l1)
            for i in (a, b):
                suma[i] += v
                cuenta[i] += 1
    return [s / c if c else float("nan") for s, c in zip(suma, cuenta)]


def main(argv):
    escena, carpeta = argv[:2]
    opcion = lambda n, d: argv[argv.index(n) + 1] if n in argv else d   # noqa: E731
    import numpy as np
    import maya.standalone
    maya.standalone.initialize()
    from maya import cmds
    import render_cara
    cmds.file(escena, open=True, force=True)
    try:
        from facerig import pistas_maya
        pistas_maya.quitar_vista_previa()
    except Exception:
        pass
    c = render_cara._controlador()
    vista = opcion("--vista", "tres_cuartos_L")
    tam = int(opcion("--tam", "600"))
    rango = float(opcion("--rango", "0.25"))
    etiqueta = opcion("--nombre", os.path.splitext(os.path.basename(escena))[0])
    os.makedirs(carpeta, exist_ok=True)
    render_cara.poner_pose(c, "")
    reposo = render_cara.piezas_escena(c, con_interior=True, otras=False)
    cabeza0 = next(p for p in reposo if p.get("pieza") == "cabeza")
    encuadre = render_cara.encuadre_de(reposo, vista)
    for pose in opcion("--pose", "alegria").split(","):
        render_cara.poner_pose(c, pose)
        piezas = render_cara.piezas_escena(c, con_interior=True, otras=False)
        cabeza = next(p for p in piezas if p.get("pieza") == "cabeza")
        valores = tension([tuple(x) for x in cabeza0["puntos"]], [tuple(x) for x in cabeza["puntos"]],
                          cabeza["caras"])
        img = render_cara.dibujar(piezas, vista, tam=tam, encuadre=encuadre, leyenda=pose)
        mapa = [dict(p) for p in piezas]
        for p in mapa:
            if p.get("pieza") == "cabeza":
                p["valores"] = valores
        img2 = render_cara.dibujar(mapa, vista, tam=tam, encuadre=encuadre, rango=(-rango, rango),
                                   leyenda="tensión: rojo encoge, azul estira")
        render_cara.guardar_png(np.concatenate([img, img2], axis=1),
                                os.path.join(carpeta, "{}_{}.png".format(etiqueta, pose)))
    print("RESULTADO: OK")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main(sys.argv[1:])
