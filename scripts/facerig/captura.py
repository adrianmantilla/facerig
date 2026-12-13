"""La captura de vídeo: de los valores que da el analizador (``captura_analizar.py``, ~52 formas de MediaPipe con
nombres de ARKit y el giro de la cabeza por fotograma) a los controles de FaceRig. Python puro: no necesita Maya ni
MediaPipe, así se prueba sin nada de eso.

El camino de un fotograma del vídeo a la cara:

1. **calibrar**: cada forma se mide respecto al reposo (el fotograma neutro que se elija: nadie tiene la cara neutra
   en cero) y se reescala para que el máximo siga siendo 1;
2. **espejo**: si el vídeo es un selfie, se cambian izquierda y derecha;
3. **traducir** con la TABLA: cada forma mueve unos canales con un factor (``mouthSmileLeft`` → la comisura
   izquierda arriba y afuera...); la cabeza y la mirada van aparte;
4. **intensidad** por zonas (boca, mandíbula, ojos, cejas, cabeza, mirada) y general;
5. **suavizar** en el tiempo y **remuestrear** a los fotogramas por segundo de la escena.

Izquierda y derecha: en MediaPipe «Left» es la izquierda DE LA PERSONA (como el L_ de FaceRig), comprobado con un
vídeo de la cabeza de FaceRig guiñando el ojo izquierdo.
"""

import json
import math

# forma de MediaPipe → [(canal de FaceRig, factor)]. El valor del canal es la suma de forma × factor.
TABLA = {
    # mandíbula
    "jawOpen": [("C_mandibula_CTRL.translateY", -1.0)],
    "jawLeft": [("C_mandibula_CTRL.translateX", 0.6)],
    "jawRight": [("C_mandibula_CTRL.translateX", -0.6)],
    "jawForward": [("C_mandibula_CTRL.translateZ", 0.6)],
    # boca
    "mouthSmileLeft": [("L_comisura_CTRL.translateY", 1.0), ("L_comisura_CTRL.translateX", 0.35)],
    "mouthSmileRight": [("R_comisura_CTRL.translateY", 1.0), ("R_comisura_CTRL.translateX", 0.35)],
    "mouthFrownLeft": [("L_comisura_CTRL.translateY", -0.9)],
    "mouthFrownRight": [("R_comisura_CTRL.translateY", -0.9)],
    "mouthStretchLeft": [("L_comisura_CTRL.translateX", 0.7)],
    "mouthStretchRight": [("R_comisura_CTRL.translateX", 0.7)],
    "mouthDimpleLeft": [("L_comisura_CTRL.translateZ", -0.4)],
    "mouthDimpleRight": [("R_comisura_CTRL.translateZ", -0.4)],
    "mouthFunnel": [("C_boca_CTRL.fruncir_O", 1.0)],
    "mouthPucker": [("C_boca_CTRL.fruncir_U", 1.0)],
    "mouthPressLeft": [("C_boca_CTRL.labios_apretar", 0.5)],
    "mouthPressRight": [("C_boca_CTRL.labios_apretar", 0.5)],
    "mouthLeft": [("C_boca_entera_CTRL.translateX", 0.8)],
    "mouthRight": [("C_boca_entera_CTRL.translateX", -0.8)],
    "mouthUpperUpLeft": [("L_labio_sup_CTRL.translateY", 0.8)],
    "mouthUpperUpRight": [("R_labio_sup_CTRL.translateY", 0.8)],
    "mouthLowerDownLeft": [("L_labio_inf_CTRL.translateY", -0.8)],
    "mouthLowerDownRight": [("R_labio_inf_CTRL.translateY", -0.8)],
    "mouthShrugUpper": [("C_labio_sup_CTRL.translateY", 0.5)],
    "mouthShrugLower": [("C_menton_CTRL.translateY", 0.8), ("C_labio_inf_CTRL.translateY", 0.4)],
    "mouthRollUpper": [("C_labio_sup_CTRL.translateZ", -0.6)],
    "mouthRollLower": [("C_labio_inf_CTRL.translateZ", -0.6)],
    # mejillas y nariz
    "cheekPuff": [("L_mejilla_CTRL.translateZ", 0.8), ("R_mejilla_CTRL.translateZ", 0.8)],
    "cheekSquintLeft": [("L_mejilla_CTRL.translateY", 0.8)],
    "cheekSquintRight": [("R_mejilla_CTRL.translateY", 0.8)],
    "noseSneerLeft": [("C_nariz_CTRL.translateY", 0.5), ("L_aleta_CTRL.translateX", 0.5)],
    "noseSneerRight": [("C_nariz_CTRL.translateY", 0.5), ("R_aleta_CTRL.translateX", 0.5)],
    # ojos
    "eyeBlinkLeft": [("L_parpado_CTRL.parpadeo", 1.0)],
    "eyeBlinkRight": [("R_parpado_CTRL.parpadeo", 1.0)],
    "eyeSquintLeft": [("L_parpado_CTRL.apretar", 0.6), ("L_parpado_inf_CTRL.translateY", 0.5)],
    "eyeSquintRight": [("R_parpado_CTRL.apretar", 0.6), ("R_parpado_inf_CTRL.translateY", 0.5)],
    "eyeWideLeft": [("L_parpado_CTRL.translateY", 0.6)],
    "eyeWideRight": [("R_parpado_CTRL.translateY", 0.6)],
    # cejas
    "browInnerUp": [("L_ceja_int_CTRL.translateY", 1.0), ("R_ceja_int_CTRL.translateY", 1.0)],
    "browOuterUpLeft": [("L_ceja_CTRL.translateY", 0.8), ("L_ceja_ext_CTRL.translateY", 0.6)],
    "browOuterUpRight": [("R_ceja_CTRL.translateY", 0.8), ("R_ceja_ext_CTRL.translateY", 0.6)],
    "browDownLeft": [("L_ceja_CTRL.translateY", -0.9), ("L_ceja_CTRL.translateX", -0.6)],
    "browDownRight": [("R_ceja_CTRL.translateY", -0.9), ("R_ceja_CTRL.translateX", -0.6)],
}

# la mirada (las formas eyeLook* de los dos ojos) y la cabeza (grados) van aparte
MIRADA_X, MIRADA_Y = "C_mirada_CTRL.translateX", "C_mirada_CTRL.translateY"
MIRADA_FACTOR = 0.5                       # unidades del control de mirada por «mirar del todo a un lado»
CABEZA = (("C_cabeza_CTRL.rotateX", 0, 1.0), ("C_cabeza_CTRL.rotateY", 1, 1.0), ("C_cabeza_CTRL.rotateZ", 2, 1.0))

ZONAS = ("boca", "mandibula", "ojos", "cejas", "cabeza", "mirada")

# MediaPipe se queda corto en algunas formas aunque el gesto sea completo (un ojo cerrado del todo da ~0,4-0,8; unas
# cejas arriba del todo, ~0,3-0,6): se reescalan antes de la tabla. (forma: (desde, hasta)) → 0 en «desde», 1 en
# «hasta». A afinar con vídeos de verdad de cada persona.
RANGOS = {"eyeBlinkLeft": (0.08, 0.5), "eyeBlinkRight": (0.08, 0.5),
          "browOuterUpLeft": (0.0, 0.45), "browOuterUpRight": (0.0, 0.45), "browInnerUp": (0.0, 0.5),
          "browDownLeft": (0.0, 0.5), "browDownRight": (0.0, 0.5)}


def zona_de(canal):
    """La zona de intensidad de un canal."""
    control = canal.split(".")[0]
    if canal.startswith("C_cabeza_CTRL"):
        return "cabeza"
    if "mirada" in control:
        return "mirada"
    if "mandibula" in control or "menton" in control:
        return "mandibula"
    if "parpado" in control:
        return "ojos"
    if "ceja" in control:
        return "cejas"
    return "boca"


def _espejar_nombre(nombre):
    if nombre.endswith("Left"):
        return nombre[:-4] + "Right"
    if nombre.endswith("Right"):
        return nombre[:-5] + "Left"
    if nombre in ("jawLeft", "mouthLeft"):
        return nombre.replace("Left", "Right")
    return nombre


def leer(ruta):
    with open(ruta) as f:
        return json.load(f)


def reposo_auto(datos, percentil=0.1):
    """Un reposo sacado del propio vídeo, sin elegir fotograma: cada forma en su valor bajo habitual (el percentil
    10: lo que la cara tiene siempre, como un ceño de serie) y la cabeza en su giro mediano. Sirve cuando no hay un
    momento con la cara neutra (alguien que habla todo el rato)."""
    caras = [f for f in datos["fotogramas"] if f]
    if not caras:
        return None
    formas = {}
    for nombre in caras[0]["formas"]:
        valores = sorted(f["formas"].get(nombre, 0.0) for f in caras)
        formas[nombre] = valores[int(percentil * (len(valores) - 1))]
    giros = [f["cabeza"] for f in caras if f.get("cabeza")]
    cabeza = [sorted(g[i] for g in giros)[len(giros) // 2] for i in range(3)] if giros else None
    return {"formas": formas, "cabeza": cabeza}


def reposo_en(datos, fotograma):
    """El reposo de la persona: el fotograma ``fotograma`` del vídeo (o el más cercano con cara)."""
    fs = datos["fotogramas"]
    for d in range(len(fs)):
        for i in (fotograma - d, fotograma + d):
            if 0 <= i < len(fs) and fs[i]:
                return fs[i]
    return None


def traducir(fotograma, reposo=None, espejo=False, intensidad=1.0, zonas=None):
    """``{canal: desplazamiento respecto al reposo}`` para un fotograma del analizador (``None`` si no hay cara)."""
    if not fotograma:
        return None
    zonas = zonas or {}
    formas = dict(fotograma["formas"])
    base = reposo["formas"] if reposo else {}
    if espejo:
        formas = {_espejar_nombre(k): v for k, v in formas.items()}
        base = {_espejar_nombre(k): v for k, v in base.items()}
    salida = {}

    def sumar(canal, valor):
        salida[canal] = salida.get(canal, 0.0) + valor

    calibradas = {}
    for nombre, v in formas.items():
        r = base.get(nombre, 0.0)
        x = max(0.0, (v - r) / (1.0 - r)) if r < 0.999 else 0.0
        if nombre in RANGOS:
            desde, hasta = RANGOS[nombre]
            x = min(max((x - desde) / (hasta - desde), 0.0), 1.0)
        calibradas[nombre] = x
    for nombre, destinos in TABLA.items():
        v = calibradas.get(nombre, 0.0)
        if v:
            for canal, factor in destinos:
                sumar(canal, v * factor)
    # mirada: lo que miran los dos ojos (Out del izquierdo e In del derecho = hacia la izquierda de la persona)
    g = lambda n: formas.get(n, 0.0) - base.get(n, 0.0)   # noqa: E731 - sin recortar: puede ir a los dos lados
    x = ((g("eyeLookOutLeft") - g("eyeLookInLeft")) + (g("eyeLookInRight") - g("eyeLookOutRight"))) / 2.0
    y = ((g("eyeLookUpLeft") - g("eyeLookDownLeft")) + (g("eyeLookUpRight") - g("eyeLookDownRight"))) / 2.0
    sumar(MIRADA_X, x * MIRADA_FACTOR)
    sumar(MIRADA_Y, y * MIRADA_FACTOR)
    # cabeza, en grados respecto al reposo
    if fotograma.get("cabeza") and (reposo or {}).get("cabeza"):
        for canal, i, signo in CABEZA:
            d = fotograma["cabeza"][i] - reposo["cabeza"][i]
            if espejo and i in (1, 2):
                d = -d
            sumar(canal, signo * d)
    return {c: v * intensidad * zonas.get(zona_de(c), 1.0) for c, v in salida.items()}


def suavizar(serie, radio):
    """Media móvil (con pesos en triángulo) de ``radio`` fotogramas a cada lado. Los huecos (None) se rellenan con
    el último valor conocido antes de suavizar."""
    lleno, ultimo = [], None
    for v in serie:
        ultimo = v if v is not None else ultimo
        lleno.append(ultimo if ultimo is not None else 0.0)
    if radio <= 0:
        return lleno
    salida = []
    n = len(lleno)
    for i in range(n):
        suma = pesos = 0.0
        for d in range(-radio, radio + 1):
            j = i + d
            if 0 <= j < n:
                w = radio + 1 - abs(d)
                suma += w * lleno[j]
                pesos += w
        salida.append(suma / pesos)
    return salida


def curvas(datos, fps_escena, reposo_fotograma=0, espejo=False, intensidad=1.0, zonas=None, suavizado=1,
           defectos=None):
    """``{canal: [valor por fotograma de la escena]}`` de toda la captura (desde su fotograma 0), con el reposo
    (un fotograma del vídeo, o ``None`` para sacarlo solo: ``reposo_auto``), el espejo, las intensidades y el
    suavizado dados. ``defectos``: el reposo de cada canal en el rig (se suma)."""
    reposo = reposo_auto(datos) if reposo_fotograma is None else reposo_en(datos, reposo_fotograma)
    por_video = [traducir(f, reposo, espejo, intensidad, zonas) for f in datos["fotogramas"]]
    canales = sorted({c for f in por_video if f for c in f})
    fps_video = float(datos.get("fps") or fps_escena)
    total = int(math.floor((len(por_video) - 1) * fps_escena / fps_video)) + 1 if por_video else 0
    defectos = defectos or {}
    salida = {}
    for canal in canales:
        serie = [f.get(canal, 0.0) if f else None for f in por_video]
        serie = suavizar(serie, int(suavizado))
        valores = []
        for k in range(total):
            t = k * fps_video / fps_escena
            i = int(math.floor(t))
            u = t - i
            a = serie[min(i, len(serie) - 1)]
            b = serie[min(i + 1, len(serie) - 1)]
            valores.append(defectos.get(canal, 0.0) + a + (b - a) * u)
        salida[canal] = valores
    return salida
