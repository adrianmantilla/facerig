"""El analizador de la captura de vídeo. NO se ejecuta dentro de Maya: lo lanza FaceRig con su propio Python (el
que tiene MediaPipe), así Maya no necesita ninguna librería nueva.

    python captura_analizar.py vídeo.mov salida.json --modelo face_landmarker.task [--fps 24]

Lee el vídeo fotograma a fotograma y guarda, para cada fotograma del vídeo:

* ``formas``: los ~52 valores de MediaPipe (de 0 a 1, nombres como en ARKit: «jawOpen», «mouthSmileLeft»...);
* ``cabeza``: el giro de la cabeza en grados (``[x, y, z]``: arriba/abajo, izquierda/derecha, inclinación);

o ``null`` si en ese fotograma no se ve una cara. Va escribiendo «progreso N/M» por la salida para que FaceRig enseñe
una barra. El JSON lleva también los fotogramas por segundo del vídeo, su tamaño y la versión del analizador.
"""

import argparse
import json
import math
import os
import sys

VERSION = 1


def _angulos(matriz):
    """Grados ``[x, y, z]`` de la matriz de giro de la cabeza (4x4 de MediaPipe, en filas)."""
    r = [[matriz[i][j] for j in range(3)] for i in range(3)]
    sy = math.sqrt(r[0][0] ** 2 + r[1][0] ** 2)
    if sy > 1e-6:
        x = math.atan2(r[2][1], r[2][2])
        y = math.atan2(-r[2][0], sy)
        z = math.atan2(r[1][0], r[0][0])
    else:
        x, y, z = math.atan2(-r[1][2], r[1][1]), math.atan2(-r[2][0], sy), 0.0
    return [round(math.degrees(v), 3) for v in (x, y, z)]


def analizar(ruta, modelo, avisar=None):
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    video = cv2.VideoCapture(ruta)
    if not video.isOpened():
        raise RuntimeError("no se puede abrir el vídeo: " + ruta)
    fps = video.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(video.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    opciones = vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=modelo), running_mode=vision.RunningMode.VIDEO, num_faces=1,
        output_face_blendshapes=True, output_facial_transformation_matrixes=True)
    fotogramas = []
    ancho = alto = 0
    with vision.FaceLandmarker.create_from_options(opciones) as detector:
        n = 0
        while True:
            hay, imagen = video.read()
            if not hay:
                break
            alto, ancho = imagen.shape[:2]
            rgb = cv2.cvtColor(imagen, cv2.COLOR_BGR2RGB)
            ms = int(round(1000.0 * n / fps))
            r = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ms)
            if r.face_blendshapes:
                formas = {c.category_name: round(float(c.score), 4) for c in r.face_blendshapes[0]
                          if c.category_name != "_neutral"}
                cabeza = _angulos(r.facial_transformation_matrixes[0]) if r.facial_transformation_matrixes else None
                fotogramas.append({"formas": formas, "cabeza": cabeza})
            else:
                fotogramas.append(None)
            n += 1
            if avisar and (n % 10 == 0 or n == total):
                avisar(n, max(total, n))
    video.release()
    return {"version": VERSION, "video": os.path.abspath(ruta), "fps": fps, "ancho": ancho, "alto": alto,
            "fotogramas": fotogramas}


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("video")
    a.add_argument("salida")
    a.add_argument("--modelo", required=True)
    args = a.parse_args(argv)

    def avisar(n, total):
        print("progreso {}/{}".format(n, total), flush=True)
    datos = analizar(args.video, args.modelo, avisar)
    temporal = args.salida + ".parcial"
    with open(temporal, "w") as f:
        json.dump(datos, f)
    os.replace(temporal, args.salida)
    caras = sum(1 for x in datos["fotogramas"] if x)
    print("hecho {} fotogramas, {} con cara".format(len(datos["fotogramas"]), caras), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - FaceRig lee esta línea y la enseña
        print("error " + str(error), flush=True)
        sys.exit(1)
