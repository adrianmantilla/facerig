"""Lectura de ICT FaceKit (https://github.com/USC-ICT/ICT-FaceKit, licencia MIT, (c) 2020 USC Institute for
Creative Technologies) para el prototipo de formas transferidas (herramienta de desarrollo, sin Maya).

La cabeza de ICT: 26719 vértices en centímetros, Y arriba, mirando a +Z; la izquierda del personaje (``_L``) en +X,
como FaceRig. Cada forma de expresión es la misma malla (``<forma>.obj``) con un movimiento.
"""

import os

# partes de la malla de ICT (vértices y caras, del README de ICT FaceKit; los finales, incluidos)
PIEL = ((0, 14061), (0, 14033))            # cara, cabeza y cuello, boca por dentro y cuencas de los ojos
OJO_L = ((21451, 23020), (21496, 23093))
OJO_R = ((23021, 24590), (23094, 24691))
DIENTES_SUP = ((17039, 19246), (17006, 19249))
DIENTES_INF = ((19247, 21450), (19250, 21495))
PARTES = {"SM_CABEZA": PIEL, "SM_OJO_IZQ": OJO_L, "SM_OJO_DCH": OJO_R, "SM_DIENTES_SUP": DIENTES_SUP,
          "SM_DIENTES_INF": DIENTES_INF}

# forma de FaceRig <- formas de ICT que la hacen (sumadas). Solo piel que mueven formas (no huesos): ni la mandíbula
# ni los párpados ni la mirada, que en FaceRig son huesos.
MAPA = {
    "ceja_int_subir_{l}": ("browInnerUp_{l}",),
    "ceja_ext_subir_{l}": ("browOuterUp_{l}",),
    "ceja_bajar_{l}": ("browDown_{l}",),
    "mejilla_arriba_{l}": ("cheekSquint_{l}",),
    "hinchar_{l}": ("cheekPuff_{l}",),
    "arrugar_nariz_{l}": ("noseSneer_{l}",),
    "sonrisa_{l}": ("mouthSmile_{l}",),
    "tristeza_{l}": ("mouthFrown_{l}",),
    "estirar_{l}": ("mouthStretch_{l}",),
    "labio_sup_tramo_arriba_{l}": ("mouthUpperUp_{l}",),
    "labio_inf_tramo_abajo_{l}": ("mouthLowerDown_{l}",),
    "fruncir_O": ("mouthFunnel",),
    "fruncir_U": ("mouthPucker",),
    "labios_apretar": ("mouthPress_L", "mouthPress_R"),
    "menton_arriba": ("mouthShrugLower",),
}


def mapa():
    """``{forma de FaceRig: (formas de ICT)}`` con los lados puestos."""
    salida = {}
    for f, ict in MAPA.items():
        if "{l}" in f:
            for l in ("L", "R"):
                salida[f.format(l=l)] = tuple(x.format(l=l) for x in ict)
        else:
            salida[f] = ict
    return salida


def leer_obj(ruta, con_caras=False):
    puntos, caras = [], []
    with open(ruta) as f:
        for linea in f:
            if linea.startswith("v "):
                x, y, z = linea.split()[1:4]
                puntos.append((float(x), float(y), float(z)))
            elif con_caras and linea.startswith("f "):
                caras.append([int(t.split("/")[0]) - 1 for t in linea.split()[1:]])
    return (puntos, caras) if con_caras else puntos


def neutra(carpeta):
    return leer_obj(os.path.join(carpeta, "generic_neutral_mesh.obj"), con_caras=True)


def deltas(carpeta, forma, neutra_puntos, rango=PIEL[0]):
    """``{vértice de ICT: (dx, dy, dz)}`` de una forma, solo en la piel."""
    p = leer_obj(os.path.join(carpeta, forma + ".obj"))
    a, b = rango
    salida = {}
    for i in range(a, b + 1):
        d = (p[i][0] - neutra_puntos[i][0], p[i][1] - neutra_puntos[i][1], p[i][2] - neutra_puntos[i][2])
        if abs(d[0]) + abs(d[1]) + abs(d[2]) > 1e-6:
            salida[i] = d
    return salida
