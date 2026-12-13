"""Párpados y cejas sin Maya (cuarta ronda): el parpadeo cierra el ojo a velocidad constante desde como lo dejan
los controles y los párpados se juntan justo con él a 1 (el tope del cierre, solo de seguridad)."""

import math
import unittest
from unittest import mock

from facerig import pesos, rig_maya


class _Red(object):
    """Lo de ``maya.cmds`` que usa ``rig_maya._conectar_ojo`` (y lo que cambia el recorrido o el reparto de los
    párpados): los nodos de utilidad se evalúan al leerlos."""

    def __init__(self, nodos=()):
        self.tipos = {n: "transform" for n in nodos}
        self.valores = {}
        self.entradas = {}

    # lo que se llama al construir
    def createNode(self, tipo, name=None, **k):
        self.tipos[name] = tipo
        return name

    def allNodeTypes(self):
        return ["multDL", "addDL"]

    def objExists(self, nombre):
        return nombre.split(".")[0] in self.tipos

    def attributeQuery(self, *a, **k):
        return True

    def aimConstraint(self, *a, **k):
        return ["aim"]

    def setAttr(self, plug, *valor, **k):
        self.valores[plug] = valor[0]

    def connectAttr(self, origen, destino, force=False):
        self.entradas[destino] = origen

    def getAttr(self, plug, **k):
        return self.valor(plug)

    # la evaluación
    def _de(self, nodo, attr, defecto=0.0):
        plug = nodo + "." + attr
        return self.valor(plug) if plug in self.entradas or plug in self.valores else defecto

    def valor(self, plug):
        if plug in self.entradas:
            return self.valor(self.entradas[plug])
        nodo, attr = plug.split(".", 1)
        tipo = self.tipos.get(nodo)
        if tipo == "plusMinusAverage" and attr == "output1D":
            prefijo = nodo + ".input1D["
            indices = sorted({int(x[len(prefijo):-1]) for x in list(self.entradas) + list(self.valores)
                              if x.startswith(prefijo)})
            xs = [self.valor("{}{}]".format(prefijo, k)) for k in indices]
            operacion = self.valores.get(nodo + ".operation", 1)
            if not xs:
                return 0.0
            return sum(xs) if operacion == 1 else xs[0] - sum(xs[1:])
        if tipo in ("multDL", "multDoubleLinear") and attr == "output":
            return self._de(nodo, "input1") * self._de(nodo, "input2")
        if tipo in ("addDL", "addDoubleLinear") and attr == "output":
            return self._de(nodo, "input1") + self._de(nodo, "input2")
        if tipo == "multiplyDivide" and attr.startswith("output"):
            e = attr[-1]
            return self._de(nodo, "input1" + e) * self._de(nodo, "input2" + e, 1.0)
        if tipo == "reverse" and attr.startswith("output"):
            return 1.0 - self._de(nodo, "input" + attr[-1])
        if tipo == "clamp" and attr.startswith("output"):
            e = attr[-1]
            return min(max(self._de(nodo, "input" + e), self._de(nodo, "min" + e)), self._de(nodo, "max" + e))
        return self.valores.get(plug, 0.0)


CTRL, INF, MEJILLA, OJO = "L_parpado_CTRL", "L_parpado_inf_CTRL", "L_mejilla_CTRL", "L_ojo_jnt"
SUP_J, INF_J = pesos.parpado("L", "sup"), pesos.parpado("L", "inf")
P = "frn_L_parpado_"
R = 60.0  # el recorrido de las guías de abajo: el de arriba a +30° y el de abajo a -30° del centro del ojo
ENTRECERRAR = 8.0  # lo que cierra el ojo la forma de entrecerrar a peso 1


def _guias():
    s, c = math.sin(math.radians(R / 2.0)), math.cos(math.radians(R / 2.0))
    return {"L_ojo": (3.0, 10.0, 5.0), "L_parpado_sup": (3.0, 10.0 + s, 5.0 + c),
            "L_parpado_inf": (3.0, 10.0 - s, 5.0 + c)}


def _construir():
    red = _Red((CTRL, INF, MEJILLA, OJO, "C_cabeza_jnt"))
    for attr, v in (("parpadeo", 0.0), ("altura_cierre", 0.3), ("seguimiento", 0.0), ("apretar", 0.0),
                    ("translateY", 0.0)):
        red.valores[CTRL + "." + attr] = v
    with mock.patch.object(rig_maya, "cmds", red), \
            mock.patch.object(rig_maya, "_tipos", {}), \
            mock.patch.object(rig_maya, "_parpados_en_arco", lambda *a, **k: None), \
            mock.patch.object(rig_maya.formas_maya, "existe", lambda *a: False), \
            mock.patch.object(rig_maya.formas_maya, "peso", lambda forma, *a: "bs." + forma):
        rig_maya._conectar_ojo("L", OJO, "C_cabeza_jnt", _guias(), {"entrecerrar_L": ENTRECERRAR})
    # la forma de entrecerrar va con el control del párpado de abajo (``controles.conductores``)
    red.entradas["bs.entrecerrar_L"] = INF + ".translateY"
    return red


def _cierre(red):
    """Lo que se cierra el ojo (en grados del de arriba): lo que giran los dos párpados más lo que cierran las
    formas."""
    k = red.valor(P + "inf_reparto_mdl.input2")
    return red.valor(SUP_J + ".rotateX") - k * red.valor(INF_J + ".rotateX") + ENTRECERRAR * red.valor(
        "bs.entrecerrar_L")


class ParpadeoHastaCerrado(unittest.TestCase):
    """El parpadeo lleva el ojo de como lo dejan los controles a cerrado a velocidad constante: los párpados se
    juntan justo con el parpadeo a 1, con lo que sea que lo cierre o lo abra además (antes, con entrecerrar se
    juntaban a la mitad del parpadeo y se paraban de golpe; con el párpado de arriba subido no se juntaban)."""

    def _barrer(self, red, fijos, pasos=24):
        for plug, v in fijos.items():
            red.valores[plug] = v
        salida = []
        for i in range(pasos + 1):
            red.valores[CTRL + ".parpadeo"] = i / float(pasos)
            salida.append((_cierre(red), red.valor(SUP_J + ".rotateX"), red.valor(INF_J + ".rotateX")))
        return salida

    def _constante_hasta_cerrado(self, barrido, cerrado=R):
        cierres = [c for c, _, _ in barrido]
        self.assertAlmostEqual(cierres[-1], cerrado, places=6)
        pasos = [b - a for a, b in zip(cierres, cierres[1:])]
        for d in pasos:  # cada paso cierra lo mismo: sin tramos muertos ni frenazos
            self.assertAlmostEqual(d, pasos[0], places=6)
        self.assertGreater(pasos[0], 0.0)

    def test_solo(self):
        self._constante_hasta_cerrado(self._barrer(_construir(), {}))

    def test_entrecerrar(self):
        red = _construir()
        barrido = self._barrer(red, {INF + ".translateY": 1.0})
        # con el ojo abierto, entrecerrar ya cierra su parte; con el parpadeo, el resto
        self.assertAlmostEqual(barrido[0][0], 0.3 * R + ENTRECERRAR, places=6)
        self._constante_hasta_cerrado(barrido)
        # los dos párpados, cada uno en su sentido de siempre
        for (_, s0, i0), (_, s1, i1) in zip(barrido, barrido[1:]):
            self.assertGreater(s1, s0)
            self.assertLessEqual(i1, i0 + 1e-9)

    def test_mejilla_y_parpado_bajado_a_mano(self):
        self._constante_hasta_cerrado(self._barrer(_construir(), {MEJILLA + ".translateY": 1.0}))
        self._constante_hasta_cerrado(self._barrer(_construir(), {CTRL + ".translateY": -1.0}))

    def test_parpado_subido_a_mano_tambien_cierra(self):
        # antes quedaban 0,25 del recorrido abiertos con el parpadeo a 1
        self._constante_hasta_cerrado(self._barrer(_construir(), {CTRL + ".translateY": 1.0}))
        self._constante_hasta_cerrado(self._barrer(_construir(), {INF + ".translateY": -1.0}))

    def test_mirada_con_cada_parpado_por_su_cuenta(self):
        red = _construir()
        with mock.patch.object(rig_maya, "cmds", red):
            rig_maya.cambiar_reparto_parpado("L", 50.0, 70.0)  # el de abajo cierra menos por grado
        for rx in (-12.0, 12.0):
            barrido = self._barrer(red, {OJO + ".rotateX": rx, CTRL + ".seguimiento": 1.0})
            self.assertAlmostEqual(barrido[-1][0], 50.0, places=6)
            self.assertTrue(all(c <= 50.0 + 1e-9 for c, _, _ in barrido))

    def test_cerrado_como_con_el_tope(self):
        # con el ojo cerrado, los párpados quedan donde los dejaba el tope: lo de más, repartido como la altura
        red = _construir()
        barrido = self._barrer(red, {INF + ".translateY": 1.0})
        resto = 0.3 * R + ENTRECERRAR
        _, sup, inf = barrido[-1]
        self.assertAlmostEqual(sup, (R - resto) * 0.7, places=6)
        self.assertAlmostEqual(inf, -0.3 * R - 0.3 * R + resto * 0.3, places=6)

    def test_juntos_con_el_parpadeo(self):
        # entrecerrar a la vez que el parpadeo (como en el guiño): el ojo no se pasa y el de arriba no se vuelve
        red = _construir()
        anterior = None
        for i in range(25):
            t = i / 24.0
            red.valores[CTRL + ".parpadeo"] = t
            red.valores[INF + ".translateY"] = t
            c = _cierre(red)
            self.assertLessEqual(c, R + 1e-9)
            sup = red.valor(SUP_J + ".rotateX")
            if anterior is not None:
                self.assertGreaterEqual(sup, anterior - 1e-9)
            anterior = sup
        self.assertAlmostEqual(c, R, places=6)

    def test_lo_que_ya_se_pasa_no_se_cruza(self):
        # con el ojo abierto, entrecerrar, la mejilla y apretar juntos se pasarían: el tope sigue ahí
        red = _construir()
        barrido = self._barrer(red, {INF + ".translateY": 1.0, MEJILLA + ".translateY": 1.0,
                                     CTRL + ".apretar": 1.0})
        for c, _, _ in barrido:
            self.assertLessEqual(c, R + 1e-9)
        self.assertAlmostEqual(barrido[-1][0], R, places=6)

    def test_recorrido_y_reparto_cambiados(self):
        red = _construir()
        with mock.patch.object(rig_maya, "cmds", red):
            rig_maya.cambiar_recorrido_parpado("L", 45.0)
            rig_maya.cambiar_reparto_parpado("L", 45.0, 55.0)
        self._constante_hasta_cerrado(self._barrer(red, {INF + ".translateY": 1.0}), cerrado=45.0)


if __name__ == "__main__":
    unittest.main()
