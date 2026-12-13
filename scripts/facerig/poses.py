"""Biblioteca de poses de la cara. No depende de Maya.

Una pose es un diccionario ``{"control.canal": valor}`` con los canales en su rango -1..1
(o 0..1 en los atributos). Lo que no aparece en la pose vale su valor por defecto.
Las poses incluidas se escriben solo para el lado izquierdo y el centro con ``simetrica``, salvo las
asimétricas (guiño, media sonrisa...), que llevan los dos lados.
"""

import json
import os

from facerig import nombres

TX, TY, TZ = "translateX", "translateY", "translateZ"

# Canales que cambian de signo en el espejo (plano X = 0): mover en X y girar en Y o en Z.
INVERTIDOS = (TX, "rotateY", "rotateZ")


def en_espejo(canal, valor):
    return -valor if canal in INVERTIDOS else valor


_ZONAS = {"cabeza": "cabeza", "estirar": "cabeza", "mandibula": "mandibula", "menton": "mandibula",
          "cuello": "mandibula", "mirada": "ojos", "parpado": "ojos", "parpado_inf": "ojos",
          "ceja": "cejas", "ceja_int": "cejas", "ceja_med": "cejas", "ceja_ext": "cejas",
          "comisura": "boca", "labio_sup": "boca", "labio_inf": "boca", "boca": "boca", "boca_entera": "boca",
          "mejilla": "mejillas", "nariz": "mejillas", "punta_nariz": "mejillas", "aleta": "mejillas", "oreja": "orejas",
          "oreja_punta": "orejas"}


def zona(control):
    """Zona de un control por su nombre."""
    base = control[2:].replace("_CTRL", "")
    if base.startswith("lengua"):
        return "lengua"
    if base.startswith("retoque_"):  # capa de retoque: la zona de su sitio
        sitio = base[len("retoque_"):]
        return "cejas" if sitio.startswith("ceja") else "boca"
    return _ZONAS.get(base)


def simetrica(valores):
    """Añade a una pose el lado derecho: mismo valor, en espejo (translateX y los giros en Y y Z al revés)."""
    salida = dict(valores)
    for clave, v in valores.items():
        control, canal = clave.split(".")
        if control.startswith("L_"):
            salida[nombres.espejo(control) + "." + canal] = en_espejo(canal, v)
    return salida


def espejar(valores):
    """La pose del otro lado: se cambian L y R y se invierten X y los giros en Y y Z (también en el centro)."""
    salida = {}
    for clave, v in valores.items():
        control, canal = clave.split(".")
        salida[nombres.espejo(control) + "." + canal] = en_espejo(canal, v)
    return salida


def _p(**valores):
    return {k.replace("__", "."): v for k, v in valores.items()}


_EMOCIONES = {
    "alegria": _p(L_comisura_CTRL__translateY=0.9, L_comisura_CTRL__translateX=0.3,
                  L_mejilla_CTRL__translateY=0.6, L_ceja_CTRL__translateY=0.2,
                  L_parpado_CTRL__parpadeo=0.15, C_mandibula_CTRL__translateY=-0.15,
                  L_parpado_inf_CTRL__translateY=0.35),
    "sorpresa": _p(L_ceja_CTRL__translateY=1.0, L_ceja_int_CTRL__translateY=0.3,
                   C_mandibula_CTRL__translateY=-0.5, L_parpado_CTRL__translateY=0.4, C_boca_CTRL__fruncir_O=0.2,
                   L_parpado_inf_CTRL__translateY=-0.3),
    "tristeza": _p(L_comisura_CTRL__translateY=-0.8, L_ceja_int_CTRL__translateY=0.8,
                   L_ceja_CTRL__translateY=-0.2, L_ceja_CTRL__translateX=-0.3, C_labio_inf_CTRL__translateY=0.2,
                   L_parpado_CTRL__parpadeo=0.2, C_menton_CTRL__translateY=0.5),
    "enfado": _p(L_ceja_CTRL__translateY=-0.9, L_ceja_CTRL__translateX=-0.6, C_nariz_CTRL__translateY=0.5,
                 L_comisura_CTRL__translateY=-0.3, L_comisura_CTRL__translateX=0.2,
                 C_labio_sup_CTRL__translateY=0.3, L_parpado_CTRL__parpadeo=0.15,
                 L_parpado_inf_CTRL__translateY=0.5, L_aleta_CTRL__translateX=0.6),
    "miedo": _p(L_ceja_int_CTRL__translateY=1.0, L_ceja_CTRL__translateY=0.5, L_ceja_CTRL__translateX=-0.4,
                L_comisura_CTRL__translateX=0.8, L_comisura_CTRL__translateY=-0.3,
                C_mandibula_CTRL__translateY=-0.2, L_parpado_CTRL__translateY=0.6, L_cuello_CTRL__translateY=-0.7),
    "asco": _p(C_nariz_CTRL__translateY=0.9, C_labio_sup_CTRL__translateY=0.8, L_ceja_CTRL__translateY=-0.4,
               L_comisura_CTRL__translateY=-0.4, L_mejilla_CTRL__translateY=0.5,
               L_parpado_inf_CTRL__translateY=0.3, L_aleta_CTRL__translateX=0.4),
}

# Más emociones (de hojas de expresiones de personajes): risa con los ojos apretados, gritos, dientes, puchero...
# En la risa el labio de abajo baja (-0,4): se ven los dientes de abajo de lado a lado (con -0,2, en el centro los
# tapaba y solo se veían a los lados)
_EMOCIONES.update({
    "risa": _p(L_comisura_CTRL__translateY=1.0, L_comisura_CTRL__translateX=0.4, L_mejilla_CTRL__translateY=0.9,
               L_parpado_CTRL__apretar=0.7, L_parpado_inf_CTRL__translateY=0.4, L_ceja_CTRL__translateY=0.3,
               L_ceja_int_CTRL__translateY=0.4, C_mandibula_CTRL__translateY=-0.45, C_labio_sup_CTRL__translateY=0.4,
               C_labio_inf_CTRL__translateY=-0.4, L_aleta_CTRL__translateX=0.3),
    "grito": _p(C_mandibula_CTRL__translateY=-0.9, L_comisura_CTRL__translateX=0.6, L_comisura_CTRL__translateY=-0.2,
                L_ceja_CTRL__translateY=-0.6, L_ceja_CTRL__translateX=-0.7, L_ceja_CTRL__rotateZ=15.0,
                L_parpado_CTRL__translateY=0.3, C_labio_sup_CTRL__translateY=0.6, C_labio_inf_CTRL__translateY=-0.4,
                C_nariz_CTRL__translateY=0.4, L_cuello_CTRL__translateY=-0.8, C_boca_CTRL__vis_A=0.3,
                L_aleta_CTRL__translateX=0.6),
    "terror": _p(L_ceja_CTRL__translateY=0.9, L_ceja_int_CTRL__translateY=1.0, L_ceja_CTRL__translateX=-0.5,
                 L_parpado_CTRL__translateY=1.0, L_parpado_inf_CTRL__translateY=-0.4, C_mandibula_CTRL__translateY=-0.7,
                 L_comisura_CTRL__translateX=0.9, L_comisura_CTRL__translateY=-0.5, L_cuello_CTRL__translateY=-1.0,
                 C_labio_sup_CTRL__translateY=0.3, C_labio_inf_CTRL__translateY=-0.5),
    "rabia": _p(L_comisura_CTRL__translateX=0.8, L_comisura_CTRL__translateY=-0.3, C_labio_sup_CTRL__translateY=1.0,
                C_labio_inf_CTRL__translateY=-1.0, L_labio_sup_CTRL__translateY=0.6, L_labio_inf_CTRL__translateY=-0.6,
                L_ceja_CTRL__translateY=-0.9, L_ceja_CTRL__translateX=-0.8, L_ceja_CTRL__rotateZ=20.0,
                L_ceja_int_CTRL__translateY=-0.6, C_nariz_CTRL__translateY=0.8, L_parpado_CTRL__apretar=0.4,
                L_parpado_inf_CTRL__translateY=0.6, L_mejilla_CTRL__translateY=0.5, L_aleta_CTRL__translateX=0.8,
                L_cuello_CTRL__translateY=-0.6),
    "mueca": _p(L_comisura_CTRL__translateX=1.0, L_comisura_CTRL__translateY=-0.2, C_labio_sup_CTRL__translateY=0.5,
                C_labio_inf_CTRL__translateY=-0.6, L_labio_sup_CTRL__translateY=0.3, L_labio_inf_CTRL__translateY=-0.4,
                L_ceja_int_CTRL__translateY=0.7, L_ceja_CTRL__translateX=-0.3, L_parpado_CTRL__apretar=0.5,
                L_cuello_CTRL__translateY=-0.7, C_mandibula_CTRL__translateY=-0.05),
    "puchero": _p(C_menton_CTRL__translateY=1.0, C_labio_inf_CTRL__translateZ=0.8, C_labio_inf_CTRL__translateY=0.4,
                  C_labio_sup_CTRL__translateZ=0.3, L_comisura_CTRL__translateY=-0.7, L_comisura_CTRL__translateZ=0.2,
                  L_ceja_int_CTRL__translateY=0.7, L_ceja_CTRL__translateX=-0.3),
    "llanto": _p(L_ceja_int_CTRL__translateY=1.0, L_ceja_CTRL__translateY=-0.2, L_ceja_CTRL__translateX=-0.5,
                 L_ceja_CTRL__rotateZ=-10.0, L_parpado_CTRL__apretar=0.5, L_parpado_inf_CTRL__translateY=0.3,
                 L_comisura_CTRL__translateY=-0.9, L_comisura_CTRL__translateX=0.6, C_mandibula_CTRL__translateY=-0.35,
                 C_labio_inf_CTRL__translateY=-0.4, C_labio_sup_CTRL__translateY=0.3, C_menton_CTRL__translateY=0.4,
                 L_cuello_CTRL__translateY=-0.5, L_mejilla_CTRL__translateY=0.3, C_nariz_CTRL__translateY=0.3),
    "aburrimiento": _p(L_parpado_CTRL__translateY=-0.6, L_parpado_inf_CTRL__translateY=0.1,
                       L_ceja_CTRL__translateY=-0.1, L_comisura_CTRL__translateY=-0.3, C_boca_CTRL__labios_apretar=0.2,
                       C_menton_CTRL__translateY=0.2),
    "concentracion": _p(L_ceja_CTRL__translateY=-0.5, L_ceja_CTRL__translateX=-0.6, L_ceja_CTRL__rotateZ=8.0,
                        L_ceja_int_CTRL__translateY=-0.3, L_parpado_CTRL__translateY=-0.3,
                        L_parpado_inf_CTRL__translateY=0.4, C_boca_CTRL__labios_apretar=0.8,
                        L_comisura_CTRL__translateZ=-0.3, L_comisura_CTRL__translateY=-0.2, C_menton_CTRL__translateY=0.3,
                        L_aleta_CTRL__translateX=0.3),
    "verguenza": _p(L_comisura_CTRL__translateY=0.5, L_comisura_CTRL__translateZ=-0.4, L_ceja_int_CTRL__translateY=0.6,
                    L_ceja_CTRL__translateX=-0.3, L_parpado_CTRL__translateY=-0.3, L_mejilla_CTRL__translateY=0.3,
                    C_boca_CTRL__labios_apretar=0.4),
})

# Poses de un solo lado (guiño, media sonrisa...): se escriben con los dos lados y no se completan en
# espejo. «Espejar pose» las pasa al otro lado.
_ASIMETRICAS = {
    "guino": _p(L_parpado_CTRL__parpadeo=1.0, L_parpado_CTRL__apretar=0.6, L_mejilla_CTRL__translateY=0.6,
                L_parpado_inf_CTRL__translateY=0.4, L_comisura_CTRL__translateY=0.7, L_comisura_CTRL__translateZ=-0.3,
                R_comisura_CTRL__translateY=0.4, L_ceja_CTRL__translateY=-0.3, R_ceja_CTRL__translateY=0.2,
                C_boca_entera_CTRL__rotateZ=6.0),
    "picardia": _p(L_comisura_CTRL__translateY=0.8, L_comisura_CTRL__translateX=0.3, L_comisura_CTRL__translateZ=-0.5,
                   R_comisura_CTRL__translateY=-0.1, C_boca_entera_CTRL__translateX=0.25, C_boca_entera_CTRL__rotateZ=8.0,
                   L_mejilla_CTRL__translateY=0.4, L_parpado_inf_CTRL__translateY=0.4, L_parpado_CTRL__translateY=-0.2,
                   R_parpado_CTRL__translateY=-0.2, L_ceja_CTRL__translateY=-0.2, R_ceja_CTRL__translateY=0.4),
    "duda": _p(L_ceja_CTRL__translateY=0.8, L_ceja_med_CTRL__translateY=0.5, L_ceja_CTRL__rotateZ=10.0,
               R_ceja_CTRL__translateY=-0.6, R_ceja_CTRL__translateX=0.4, R_parpado_CTRL__translateY=-0.3,
               R_parpado_inf_CTRL__translateY=0.4, C_boca_entera_CTRL__translateX=-0.3, R_comisura_CTRL__translateZ=-0.4,
               R_comisura_CTRL__translateY=0.2, L_comisura_CTRL__translateY=-0.2, C_boca_CTRL__labios_apretar=0.4),
    "desprecio": _p(L_comisura_CTRL__translateZ=-0.8, L_comisura_CTRL__translateY=0.35, L_labio_sup_CTRL__translateY=0.3,
                    C_nariz_CTRL__translateX=0.3, C_nariz_CTRL__translateY=0.2, L_parpado_CTRL__translateY=-0.25,
                    R_parpado_CTRL__translateY=-0.25, L_ceja_CTRL__translateY=-0.1, R_ceja_CTRL__translateY=0.2),
}

_VISEMAS = {
    "A": _p(C_mandibula_CTRL__translateY=-0.5, C_boca_CTRL__vis_A=1.0),
    "E": _p(C_mandibula_CTRL__translateY=-0.2, C_boca_CTRL__vis_E=1.0),
    "O": _p(C_mandibula_CTRL__translateY=-0.35, C_boca_CTRL__vis_O=1.0),
    "U": _p(C_mandibula_CTRL__translateY=-0.1, C_boca_CTRL__fruncir_U=1.0),
    "M": _p(C_boca_CTRL__vis_M=1.0),
    "F": _p(C_mandibula_CTRL__translateY=-0.05, C_boca_CTRL__vis_F=1.0),
}

INCLUIDAS = {k: simetrica(v) for k, v in _EMOCIONES.items()}
INCLUIDAS.update({k: dict(v) for k, v in _ASIMETRICAS.items()})
INCLUIDAS.update({"vis_" + k: simetrica(v) for k, v in _VISEMAS.items()})
EMOCIONES = tuple(_EMOCIONES) + tuple(_ASIMETRICAS)
ASIMETRICAS = tuple(_ASIMETRICAS)
VISEMAS = tuple("vis_" + k for k in _VISEMAS)


# Controles que una pose no toca si no los nombra (cabeza, mirada, lengua, orejas y la capa de retoque se
# animan aparte).
LIBRES = ("cabeza", "lengua", "orejas")


def libre(control):
    return zona(control) in LIBRES or "mirada" in control or "_retoque_" in control


def aplicar(pose, porcentaje, canales, defectos, zonas=None, base=None):
    """Valores que hay que poner para ver ``pose`` al ``porcentaje`` (0..1).

    ``canales`` son los canales que existen en el rig (``"control.canal"``) y ``defectos`` su
    valor de reposo. Si se dan ``zonas``, solo se tocan los controles de esas zonas.
    ``base`` son los valores de partida (los actuales al empezar a arrastrar el deslizador);
    sin ``base`` se parte del reposo. La cabeza, la mirada y la lengua solo cambian si la pose
    las nombra.
    """
    salida = {}
    for clave in canales:
        control = clave.split(".")[0]
        if zonas is not None and zona(control) not in zonas:
            continue
        if clave not in pose and libre(control):
            continue
        reposo = defectos.get(clave, 0.0)
        inicio = reposo if base is None else base.get(clave, reposo)
        objetivo = pose.get(clave, reposo)
        salida[clave] = inicio + (objetivo - inicio) * porcentaje
    return salida


def copiar_lado(valores, desde="L"):
    """Copia los valores de un lado en el otro (con translateX cambiado de signo). El centro no cambia."""
    salida = dict(valores)
    prefijo = desde + "_"
    for clave, v in valores.items():
        control, canal = clave.split(".")
        if control.startswith(prefijo):
            destino = nombres.espejo(control) + "." + canal
            if destino in valores:
                salida[destino] = en_espejo(canal, v)
    return salida


def diferencias(valores, defectos):
    """Solo los canales que no están en reposo (para guardar una pose)."""
    return {k: round(v, 4) for k, v in valores.items() if abs(v - defectos.get(k, 0.0)) > 1e-4}


class Biblioteca(object):
    """Poses incluidas más «Mis poses» (guardadas en un JSON en la carpeta de preferencias)."""

    def __init__(self, ruta):
        self.ruta = ruta
        self.propias = {}
        self.cargar()

    def cargar(self):
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            if isinstance(datos, dict):
                self.propias = {k: dict(v) for k, v in datos.items() if isinstance(v, dict)}
        except (OSError, ValueError):
            self.propias = {}

    def guardar(self):
        carpeta = os.path.dirname(self.ruta)
        if carpeta:
            os.makedirs(carpeta, exist_ok=True)
        temporal = self.ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as f:
            json.dump(self.propias, f, ensure_ascii=False, indent=1)
        os.replace(temporal, self.ruta)

    def nombres(self):
        return list(INCLUIDAS) + sorted(self.propias)

    def pose(self, nombre):
        if nombre in self.propias:
            return self.propias[nombre]
        return INCLUIDAS[nombre]

    def anadir(self, nombre, valores):
        self.propias[nombre] = dict(valores)
        self.guardar()

    def borrar(self, nombre):
        self.propias.pop(nombre, None)
        self.guardar()

    def es_propia(self, nombre):
        return nombre in self.propias


# Animación de rango: poses seguidas en la línea de tiempo para revisar cómo deforma la cara.
RANGO = (
    ("neutra", {}),
    ("abrir_boca", {"C_mandibula_CTRL.translateY": -1.0}),
    ("neutra", {}),
    ("parpadeo", simetrica({"L_parpado_CTRL.parpadeo": 1.0})),
    ("neutra", {}),
    ("alegria", INCLUIDAS["alegria"]),
    ("neutra", {}),
    ("sorpresa", INCLUIDAS["sorpresa"]),
    ("neutra", {}),
    ("enfado", INCLUIDAS["enfado"]),
    ("neutra", {}),
    ("risa", INCLUIDAS["risa"]),
    ("guino", INCLUIDAS["guino"]),
    ("neutra", {}),
    ("vis_O", INCLUIDAS["vis_O"]),
    ("vis_M", INCLUIDAS["vis_M"]),
    ("neutra", {}),
)


def fotogramas_rango(inicio, paso=10):
    """``[(fotograma, nombre, pose)]`` de la animación de rango empezando en ``inicio``."""
    return [(inicio + i * paso, nombre, pose) for i, (nombre, pose) in enumerate(RANGO)]
