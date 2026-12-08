"""Nombres de todo lo que crea FaceRig. No depende de Maya.

Convención: prefijo de lado ``L_`` (izquierda del personaje, +X), ``R_`` (derecha, -X)
o ``C_`` (centro), nombre en español y sufijo según el tipo:
``_guia``, ``_jnt``, ``_CTRL``, ``_OFS`` (grupo de desfase del control), ``_SET``.
"""

LADOS = ("L", "R")
SIGNO = {"L": 1.0, "R": -1.0, "C": 0.0}

GRUPO = "facerig_GRP"
GRUPO_RIG = "facerig_rig_GRP"
GRUPO_CONTROLES = "facerig_controles_GRP"
GRUPO_GUIAS = "facerig_guias_GRP"
GRUPO_REFERENCIA = "facerig_referencia_GRP"
DATOS = "facerig_datos"
BLENDSHAPE = "facerig_formas"
SKIN = "facerig_skin"
CAMARA_CARA = "facerig_caraFrente_cam"
# lo que «Preparar» añade a la cabeza por dentro (caras marcadas con un conjunto) y las copias de lo
# que cambia; fuera de facerig_GRP y sin el patrón facerig_*_SET: quitar el rig no los borra
INTERIOR = {"boca": "interior_boca_SET", "cuenca": "interior_ojos_SET"}
ORIGINALES = "originales_facerig_GRP"
MATERIAL_BOCA = "boca_interior_MAT"


def con_lado(lado, base):
    return "{}_{}".format(lado, base)


def guia(lado, base):
    return "{}_{}_guia".format(lado, base)


def joint(lado, base):
    return "{}_{}_jnt".format(lado, base)


def control(lado, base):
    return "{}_{}_CTRL".format(lado, base)


def desfase(nombre_control):
    return nombre_control + "_OFS"


def conjunto(zona):
    return "facerig_{}_SET".format(zona)


def forma(base, lado="C"):
    """Nombre del blendshape: ``sonrisa_L``, ``fruncir_O``..."""
    return base if lado == "C" else "{}_{}".format(base, lado)


def lado_de(nombre):
    """Lado de un nombre con prefijo (``L_x`` → ``L``) o con sufijo de forma (``x_L`` → ``L``)."""
    if nombre[:2] in ("L_", "R_", "C_"):
        return nombre[0]
    if nombre[-2:] in ("_L", "_R"):
        return nombre[-1]
    return "C"


def espejo(nombre):
    """El nombre del otro lado: ``L_ceja_CTRL`` ↔ ``R_ceja_CTRL``, ``sonrisa_L`` ↔ ``sonrisa_R``."""
    if nombre.startswith("L_"):
        return "R_" + nombre[2:]
    if nombre.startswith("R_"):
        return "L_" + nombre[2:]
    if nombre.endswith("_L"):
        return nombre[:-2] + "_R"
    if nombre.endswith("_R"):
        return nombre[:-2] + "_L"
    return nombre
