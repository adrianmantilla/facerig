"""Ronda 4, grupo «labios»: que los labios se muevan con suavidad.

* Labios pegajosos: cada franja se despega a lo largo de una ventana centrada en k·despegar, de k·despegar de ancho
  y nunca de menos de ``rig_maya.DESPEGUE_MINIMO`` (antes, [0,6·k, k]·despegar: la franja caía casi entera en uno o
  dos pasos de 24 y el labio de arriba saltaba); «Cerrar labios» sigue al centro con su propia ventana, más ancha.
* «Cerrar labios» se suelta al abrir la mandíbula a lo largo de ``formas.SUELTA_MINIMA`` como poco (con un hueco del
  modelo pequeño se soltaba en 4 pasos y el labio de arriba daba un tirón).

La red de nodos se comprueba sin Maya: ``GrafoFalso`` hace de ``cmds`` (crea, conecta y pone valores) y calcula lo
que darían los nodos (multDL, clamp, plusMinusAverage, reverse y remapValue con la curva suave de dos puntos)."""

import unittest
from unittest import mock

from facerig import controles, formas, rig_maya

PASOS = 24


def suave(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


class GrafoFalso(object):
    """Lo justo de ``maya.cmds`` para las redes de nodos de ``rig_maya``: nodos con sus atributos, conexiones y
    lo que calcula cada uno."""

    def __init__(self):
        self.tipos = {}
        self.valores = {}
        self.entradas = {}

    # --- cmds ---
    def allNodeTypes(self):
        return ["multDL", "addDL"]

    def createNode(self, tipo, name=None):
        assert name not in self.tipos, "nodo repetido: " + name
        self.tipos[name] = tipo
        return name

    def objExists(self, nombre):
        return nombre.split(".")[0] in self.tipos or nombre in self.valores

    def setAttr(self, atributo, valor):
        self.valores[atributo] = valor

    def connectAttr(self, origen, destino, force=False):
        assert force or destino not in self.entradas, "ya conectado: " + destino
        self.entradas[destino] = origen

    # --- lo que calcula ---
    def valor(self, atributo, por_defecto=0.0):
        if atributo in self.entradas:
            return self.salida(self.entradas[atributo])
        return self.valores.get(atributo, por_defecto)

    def salida(self, atributo):
        nodo, canal = atributo.split(".", 1)
        tipo = self.tipos.get(nodo)
        v = lambda a, d=0.0: self.valor(nodo + "." + a, d)  # noqa: E731
        if tipo is None:  # un atributo de un control
            return self.valores[atributo]
        if tipo in ("multDL", "multDoubleLinear"):
            return v("input1") * v("input2", 1.0)
        if tipo in ("addDL", "addDoubleLinear"):
            return v("input1") + v("input2")
        if tipo == "clamp":
            c = canal[-1]
            return min(max(v("input" + c), v("min" + c)), v("max" + c))
        if tipo == "reverse":
            return 1.0 - v("input" + canal[-1])
        if tipo == "plusMinusAverage":
            n = 1 + max(int(a.split("[")[1].split("]")[0]) for a in list(self.entradas) + list(self.valores)
                        if a.startswith(nodo + ".input1D["))
            xs = [v("input1D[{}]".format(k)) for k in range(n)]
            op = v("operation", 1)
            if op == 2:
                return xs[0] - sum(xs[1:])
            if op == 3:
                return sum(xs) / len(xs)
            return sum(xs)
        if tipo == "remapValue":
            a, b = v("inputMin"), v("inputMax", 1.0)
            t = (v("inputValue") - a) / (b - a) if b != a else (1.0 if v("inputValue") >= b else 0.0)
            for j in (0, 1):  # los dos puntos de la curva, suaves (es lo que pone rig_maya)
                assert self.valores.get("{}.value[{}].value_Interp".format(nodo, j)) == 2
            return v("outputMin") + (v("outputMax", 1.0) - v("outputMin")) * suave(t)
        raise AssertionError("nodo sin calcular: {} ({})".format(nodo, tipo))


class Red(unittest.TestCase):
    """La red de los labios pegajosos y de «Cerrar labios», hecha con ``GrafoFalso``."""

    def _red(self, suelta=0.165):
        g = GrafoFalso()
        for atributo, valor in (("C_mandibula_CTRL.translateY", 0.0), ("C_boca_CTRL.pegajosos", 1.0),
                                ("C_boca_CTRL.despegar", 0.5), ("C_boca_CTRL.cerrar_labios", 1.0)):
            g.valores[atributo] = valor
        with mock.patch.object(rig_maya, "cmds", g), mock.patch.object(rig_maya, "_tipos", {}):
            rig_maya._conectar_forma("bs", "cerrar_labios", [("C_boca_CTRL", "cerrar_labios", 1.0)], suelta)
            rig_maya._conectar_pegajosos("bs")
        return g

    def _barrido(self, g, despegar, pegajosos=1.0):
        """Los pesos de las franjas y de «Cerrar labios» al abrir la mandíbula de 0 a 1 en PASOS pasos."""
        g.valores["C_boca_CTRL.despegar"] = despegar
        g.valores["C_boca_CTRL.pegajosos"] = pegajosos
        filas = []
        for t in range(PASOS + 1):
            g.valores["C_mandibula_CTRL.translateY"] = -t / float(PASOS)
            fila = {"cerrar_labios": g.valor("bs.cerrar_labios")}
            for b in range(1, formas.N_PEGAR + 1):
                fila[b] = g.valor("bs." + formas.nombre_pegar(b))
            filas.append(fila)
        return filas

    def test_franjas_como_ventana_despegue(self):
        g = self._red()
        for despegar in (0.1, 0.3, 0.5, 1.0):
            filas = self._barrido(g, despegar)
            for b in range(1, formas.N_PEGAR + 1):
                desde, hasta = rig_maya.ventana_despegue(rig_maya.franja_despegue(b), despegar)
                for t, fila in enumerate(filas):
                    a = t / float(PASOS)
                    esperado = a / formas.APERTURA_PEGAR * (1.0 - suave((a - desde) / (hasta - desde)))
                    self.assertAlmostEqual(fila[b], esperado, places=9)

    def test_ventana_centrada_y_con_ancho_minimo(self):
        self.assertEqual(rig_maya.ventana_despegue(1.0, 0.5), (0.25, 0.75))  # [0,5·k, 1,5·k]·despegar
        for k in (1.0, 0.3):
            for despegar in (0.1, 0.2, 0.5, 1.0):
                desde, hasta = rig_maya.ventana_despegue(k, despegar)
                self.assertAlmostEqual((desde + hasta) / 2.0, k * despegar)
                self.assertGreaterEqual(hasta - desde, rig_maya.DESPEGUE_MINIMO - 1e-12)
                self.assertGreaterEqual(hasta - desde, k * despegar - 1e-12)

    def test_ninguna_franja_cae_de_golpe(self):
        """Cada franja se despega en 4 pasos de 24 como poco y en ningún paso pierde más de 0,6 de su pico (antes,
        la 3 pasaba de 0,24 a 0,03 en un paso, el 84 %, y con «despegar» al mínimo, la del centro el 76 %)."""
        g = self._red()
        for despegar in (controles.PEGAJOSOS[1][1], 0.25, 0.5, 1.0):
            filas = self._barrido(g, despegar)
            for b in range(1, formas.N_PEGAR + 1):
                w = [f[b] for f in filas]
                pico = max(w)
                if pico < 0.1:  # (con «despegar» al mínimo, las de fuera casi no pegan: 0,05)
                    continue
                caida = max(w[t] - w[t + 1] for t in range(PASOS))
                self.assertLess(caida, 0.6 * pico, (despegar, b, w))
                desde, hasta = rig_maya.ventana_despegue(rig_maya.franja_despegue(b), despegar)
                self.assertGreaterEqual((hasta - desde) * PASOS, 4.0)

    def test_cerrar_labios_sigue_al_centro_sin_golpe(self):
        """Con los labios pegajosos, «Cerrar labios» sigue puesto mientras el centro sigue pegado, y se suelta con su
        propia ventana: con «despegar» al mínimo, nunca más de 0,25 en un paso (antes caía casi de 1 a 0 en uno)."""
        g = self._red(suelta=0.165)
        sueltos = self._barrido(g, 0.5, pegajosos=0.0)
        for despegar in (controles.PEGAJOSOS[1][1], 0.25, 0.5):
            w = [f["cerrar_labios"] for f in self._barrido(g, despegar)]
            self.assertAlmostEqual(w[0], 1.0)
            self.assertLess(max(w[t] - w[t + 1] for t in range(PASOS)), 0.25, (despegar, w))
            self.assertTrue(all(a >= b["cerrar_labios"] - 1e-12 for a, b in zip(w, sueltos)))  # pega más, no menos
        w = [f["cerrar_labios"] for f in self._barrido(g, 0.5)]
        a = int(0.5 * PASOS)  # con despegar 0,5 el centro sigue a medias en 0,5 de apertura: «Cerrar labios» también
        self.assertGreater(w[a], 0.4)
        self.assertAlmostEqual(w[-1], 0.0)

    def test_cerrar_labios_se_suelta_en_suelta_minima(self):
        """Sin labios pegajosos, «Cerrar labios» se suelta a lo largo de max(apertura_suelta, SUELTA_MINIMA)."""
        for suelta in (0.165, 0.33, 0.6):
            g = self._red(suelta=suelta)
            w = [f["cerrar_labios"] for f in self._barrido(g, 0.5, pegajosos=0.0)]
            ancho = max(suelta, formas.SUELTA_MINIMA)
            for t, x in enumerate(w):
                self.assertAlmostEqual(x, 1.0 - suave(t / float(PASOS) / ancho), places=9)
            # el labio de arriba no se suelta en menos de ~10 pasos: ningún paso de más de 0,16
            self.assertLess(max(w[t] - w[t + 1] for t in range(PASOS)), 0.16)


if __name__ == "__main__":
    unittest.main()
