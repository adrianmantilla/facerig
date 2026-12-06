"""Errores de FaceRig con texto traducible. No depende de Maya."""


class ErrorFaceRig(Exception):
    """Error con un texto traducible: ``clave`` en i18n y sus ``valores``."""

    def __init__(self, clave, **valores):
        Exception.__init__(self, clave)
        self.clave = clave
        self.valores = valores
