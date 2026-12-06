"""Biblioteca de poses de la cara. No depende de Maya.

Una pose es un diccionario ``{"control.canal": valor}`` con los canales en su rango -1..1
(o 0..1 en los atributos). Lo que no aparece en la pose vale su valor por defecto.
Las poses incluidas se escriben solo para el lado izquierdo y el centro con ``simetrica``.
"""

import json
import os

from facerig import nombres

TX, TY, TZ = "translateX", "translateY", "translateZ"


def zona(control):
    """Zona de un control por su nombre."""
    base = control[2:].replace("_CTRL", "")
    if base.startswith("lengua"):
        return "lengua"
    return {"cabeza": "cabeza", "mandibula": "mandibula", "mirada": "ojos", "parpado": "ojos",
            "ceja": "cejas", "ceja_int": "cejas", "ceja_med": "cejas", "ceja_ext": "cejas",
            "comisura": "boca", "labio_sup": "boca", "labio_inf": "boca", "boca": "boca",
            "mejilla": "mejillas", "nariz": "mejillas"}.get(base)


def simetrica(valores):
    """Añade a una pose el lado derecho: mismo valor, con translateX cambiado de signo."""
    salida = dict(valores)
    for clave, v in valores.items():
        control, canal = clave.split(".")
        if control.startswith("L_"):
            salida[nombres.espejo(control) + "." + canal] = -v if canal == TX else v
    return salida


def espejar(valores):
    """La pose del otro lado: se cambian L y R y se invierte translateX (también en los de centro)."""
    salida = {}
    for clave, v in valores.items():
        control, canal = clave.split(".")
        salida[nombres.espejo(control) + "." + canal] = -v if canal == TX else v
    return salida


def _p(**valores):
    return {k.replace("__", "."): v for k, v in valores.items()}


_EMOCIONES = {
    "alegria": _p(L_comisura_CTRL__translateY=0.9, L_comisura_CTRL__translateX=0.3,
                  L_mejilla_CTRL__translateY=0.6, L_ceja_CTRL__translateY=0.2,
                  L_parpado_CTRL__parpadeo=0.15, C_mandibula_CTRL__translateY=-0.15),
    "sorpresa": _p(L_ceja_CTRL__translateY=1.0, L_ceja_int_CTRL__translateY=0.3,
                   C_mandibula_CTRL__translateY=-0.6, L_parpado_CTRL__translateY=0.5, C_boca_CTRL__fruncir_O=0.3),
    "tristeza": _p(L_comisura_CTRL__translateY=-0.8, L_ceja_int_CTRL__translateY=0.8,
                   L_ceja_CTRL__translateY=-0.2, L_ceja_CTRL__translateX=-0.3, C_labio_inf_CTRL__translateY=0.2,
                   L_parpado_CTRL__parpadeo=0.2),
    "enfado": _p(L_ceja_CTRL__translateY=-0.9, L_ceja_CTRL__translateX=-0.6, C_nariz_CTRL__translateY=0.5,
                 L_comisura_CTRL__translateY=-0.3, L_comisura_CTRL__translateX=0.2,
                 C_labio_sup_CTRL__translateY=0.3, L_parpado_CTRL__parpadeo=0.15),
    "miedo": _p(L_ceja_int_CTRL__translateY=1.0, L_ceja_CTRL__translateY=0.5, L_ceja_CTRL__translateX=-0.4,
                L_comisura_CTRL__translateX=0.8, L_comisura_CTRL__translateY=-0.3,
                C_mandibula_CTRL__translateY=-0.2, L_parpado_CTRL__translateY=0.6),
    "asco": _p(C_nariz_CTRL__translateY=0.9, C_labio_sup_CTRL__translateY=0.8, L_ceja_CTRL__translateY=-0.4,
               L_comisura_CTRL__translateY=-0.4, L_mejilla_CTRL__translateY=0.5),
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
INCLUIDAS.update({"vis_" + k: simetrica(v) for k, v in _VISEMAS.items()})
EMOCIONES = tuple(_EMOCIONES)
VISEMAS = tuple("vis_" + k for k in _VISEMAS)


def aplicar(pose, porcentaje, canales, defectos, zonas=None):
    """Valores que hay que poner para ver ``pose`` al ``porcentaje`` (0..1).

    ``canales`` son los canales que existen en el rig (``"control.canal"``) y ``defectos`` su
    valor de reposo. Si se dan ``zonas``, solo se tocan los controles de esas zonas.
    """
    salida = {}
    for clave in canales:
        control = clave.split(".")[0]
        if zonas is not None and zona(control) not in zonas:
            continue
        reposo = defectos.get(clave, 0.0)
        objetivo = pose.get(clave, reposo)
        salida[clave] = reposo + (objetivo - reposo) * porcentaje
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
