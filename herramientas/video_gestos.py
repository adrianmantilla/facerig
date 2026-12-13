"""Hace un vídeo de prueba para la captura: la cabeza de una escena con rig haciendo gestos CONOCIDOS en fotogramas
conocidos (con la línea de tiempo de FaceRig y el pintor de render_cara). Sirve para comprobar que el analizador y la
tabla de traducción devuelven lo mismo que se puso.

    mayapy -u herramientas/video_gestos.py escena_con_rig.mb carpeta_salida [--tam 480]

Escribe los PNG en ``carpeta_salida/fotogramas`` y ``gestos.json`` con el guion: para cada gesto, su nombre, sus
fotogramas y los controles que mueve (lo que la captura debería devolver). El vídeo lo monta después el Python de la
captura (que tiene OpenCV): ``python video_gestos.py --montar carpeta_salida``.
"""

import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "scripts"))
sys.path.insert(0, AQUI)

FPS = 24
# (nombre, inicio, duración, valores): los gestos, con reposo entre medias
GUION = [
    ("boca_abierta", 12, 24, {"C_mandibula_CTRL.translateY": -1.0}),
    ("sonrisa", 48, 24, "alegria"),
    ("ceja_arriba", 84, 24, {"L_ceja_CTRL.translateY": 1.0, "R_ceja_CTRL.translateY": 1.0}),
    ("guino_L", 120, 24, {"L_parpado_CTRL.parpadeo": 1.0}),
    ("sorpresa", 156, 24, "sorpresa"),
    ("cabeza_gira", 192, 24, {"C_cabeza_CTRL.rotateY": 20.0}),
]
FINAL = 228


def montar(carpeta):
    import glob
    import cv2
    pngs = sorted(glob.glob(os.path.join(carpeta, "fotogramas", "*.png")))
    primera = cv2.imread(pngs[0])
    alto, ancho = primera.shape[:2]
    ruta = os.path.join(carpeta, "gestos.mp4")
    video = cv2.VideoWriter(ruta, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (ancho, alto))
    for p in pngs:
        video.write(cv2.imread(p))
    video.release()
    print("vídeo:", ruta, len(pngs), "fotogramas")


def main(argv):
    if argv[0] == "--montar":
        return montar(argv[1])
    escena, carpeta = argv[0], argv[1]
    tam = int(argv[argv.index("--tam") + 1]) if "--tam" in argv else 480
    import maya.standalone
    maya.standalone.initialize()
    from maya import cmds
    import render_cara
    from facerig import pistas, pistas_maya
    cmds.file(escena, open=True, force=True)
    c = render_cara._controlador()
    linea = pistas.nueva(FPS)
    linea["variar"] = False
    linea["mirada_adelanto"] = 0.0
    pid = linea["pistas"][0]["id"]
    suma = pistas.anadir_pista(linea, "expresion", modo="propios")["id"]
    guion = []
    for nombre, inicio, dura, valores in GUION:
        if isinstance(valores, str):
            v = c.biblioteca.pose(valores)
            pistas.anadir_expresion(linea, pid, valores, v, inicio, dura)
        else:
            v = valores
            pistas.anadir_expresion(linea, suma, nombre, v, inicio, dura)
        guion.append({"nombre": nombre, "inicio": inicio, "duracion": dura, "valores": v})
    pistas_maya.vista_previa(linea)
    salida = os.path.join(carpeta, "fotogramas")
    os.makedirs(salida, exist_ok=True)
    cmds.currentTime(0)
    reposo = render_cara.piezas_escena(c, con_interior=False, otras=False)
    encuadre = render_cara.encuadre_de(reposo, "frente")
    for f in range(FINAL):
        cmds.currentTime(f)
        piezas = render_cara.piezas_escena(c, con_interior=False, otras=False)
        img = render_cara.dibujar(piezas, "frente", tam=tam, encuadre=encuadre)
        render_cara.guardar_png(img, os.path.join(salida, "f{:04d}.png".format(f)))
    with open(os.path.join(carpeta, "gestos.json"), "w") as fh:
        json.dump({"fps": FPS, "final": FINAL, "gestos": guion}, fh, indent=1)
    print("RESULTADO: OK", FINAL, "fotogramas")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main(sys.argv[1:])
