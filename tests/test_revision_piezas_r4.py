"""Revisión de la ronda 4 (piezas): lo que se busca lejos del eje con la mandíbula a un lado (``deteccion._boca``) no
toma por la lengua, en una cabeza sin lengua, lo que hay en la boca apartado del eje: un cigarrillo en la comisura o
una pastilla. La mandíbula a un lado explica que falte la arcada de abajo o una lengua que ya se había visto y no
cabía; nada más.

Con las mallas de prueba de ``test_piezas`` y ``test_piezas_r3``, sin Maya.
"""

import unittest

from test_piezas import COMPLETA, MORDIDA, Caja, Elipsoide, escena_completa
from test_piezas_r3 import BISAGRA, D, Movida, _escena, _giro

SIN_LENGUA = {k: v for k, v in COMPLETA.items() if k != "lengua"}


def _sin_lengua():
    esc = escena_completa()
    del esc.mallas[COMPLETA["lengua"]]
    return esc


def _pastilla(dx):
    """Plana, más honda que ancha y ancha como una lengua pequeña (con forma de lengua por su caja), dentro de la boca
    a ``dx`` (en D) del eje."""
    return Elipsoide((dx * D, MORDIDA - 0.8, 5.0), (0.8, 0.3, 1.2))


def _cigarrillo(dx, grados=20.0, largo=0.7, dentro=0.7):
    """Delgado, metido entre los labios a ``dx`` (en D) del eje, con ``dentro`` de su largo dentro de la boca y girado
    hacia fuera ``grados`` alrededor de los labios (lo de dentro, hacia el eje)."""
    x, labios = dx * D, 10.1
    palo = Caja((x - 0.28, MORDIDA - 0.3, labios - dentro * largo * D),
                (x + 0.28, MORDIDA + 0.26, labios + (1.0 - dentro) * largo * D))
    return Movida(palo, _giro("y", grados), (x, MORDIDA, labios))


class LoApartadoDelEjeSinLengua(unittest.TestCase):
    def test_una_pastilla(self):
        """En la cabeza de siempre, sin lengua, una pastilla apartada del eje más de lo que se mira de ordinario
        (EJE_BOCA) y menos de lo que se mira con la mandíbula a un lado (EJE_MANDIBULA) no es la lengua: se tomaba por
        ella porque, sin lengua, siempre se buscaba con la mandíbula a un lado."""
        for dx in (0.2, 0.3, 0.38):
            esc = _sin_lengua()
            esc.mallas["pSphere9"] = _pastilla(dx)
            self.assertEqual(esc.reconocer().piezas, SIN_LENGUA, dx)

    def test_un_cigarrillo_en_la_comisura(self):
        for dx in (0.2, 0.25, 0.3):
            esc = _sin_lengua()
            esc.mallas["pCylinder1"] = _cigarrillo(dx)
            self.assertEqual(esc.reconocer().piezas, SIN_LENGUA, dx)

    def test_sin_la_arcada_de_abajo(self):
        """Sin los dientes de abajo (ni lengua), lo que se busca lejos del eje tiene que traer la arcada de abajo: la
        pastilla sola no es la lengua."""
        esc = _sin_lengua()
        del esc.mallas[COMPLETA["dientes_inf"]]
        esc.mallas["pSphere9"] = _pastilla(0.3)
        piezas = esc.reconocer().piezas
        self.assertEqual(piezas, {k: v for k, v in SIN_LENGUA.items() if k != "dientes_inf"})

    def test_con_la_mandibula_a_un_lado_sigue(self):
        """Lo que sí explica la mandíbula a un lado sigue saliendo: los dientes de abajo y la lengua movidos 0,25 D y
        girados 8°, también con una pastilla en la boca (la lengua de verdad es mayor)."""
        for con_pastilla in (False, True):
            esc, piezas = _escena(False)
            for p in ("dientes_inf", "lengua"):
                esc.mallas[piezas[p]] = Movida(esc.mallas[piezas[p]], _giro("y", 8.0), BISAGRA, (0.25 * D, 0.0, 0.0))
            if con_pastilla:
                esc.mallas["pSphere9"] = _pastilla(-0.3)
            self.assertEqual(esc.reconocer().piezas, piezas, con_pastilla)

    def test_cerca_del_eje_como_siempre(self):
        """Lo que queda tan cerca del eje como una lengua se mira como siempre (como en v3): sin lengua, una pastilla
        en el eje es la lengua."""
        esc = _sin_lengua()
        esc.mallas["pSphere9"] = _pastilla(0.0)
        self.assertEqual(esc.reconocer().piezas, dict(SIN_LENGUA, lengua="pSphere9"))


if __name__ == "__main__":
    unittest.main()
