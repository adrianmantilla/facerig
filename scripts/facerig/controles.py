"""Controles de la cara: dónde van, cómo son, qué mueven. No depende de Maya.

Cada control cuelga de un grupo de desfase (``_OFS``) colocado en su sitio y escalado a la
«unidad» del control, así que sus canales trabajan siempre en el rango -1..1 sea cual sea
el tamaño de la cabeza. Los controles del lado derecho no se escalan en negativo: «hacia
fuera» es +X en el izquierdo y -X en el derecho.

``CONDUCTORES`` dice qué canales de qué controles mueven cada blendshape. El peso de cada
forma es la suma de sus conductores, recortada a 0..1.
"""

from facerig import nombres

TX, TY, TZ = "translateX", "translateY", "translateZ"

ZONAS = ("cabeza", "mandibula", "ojos", "cejas", "boca", "mejillas", "lengua")

# Visemas y fruncidos que van como atributos del control de la boca
ATRIBUTOS_BOCA = ("fruncir_O", "fruncir_U", "vis_A", "vis_E", "vis_O", "vis_M", "vis_F")

# Colores RGB por lado (costumbre de Maya: izquierda azul, derecha rojo, centro amarillo)
COLORES = {"L": (0.25, 0.55, 0.95), "R": (0.95, 0.3, 0.28), "C": (0.95, 0.8, 0.2)}

ANGULO_MANDIBULA = 25.0       # grados con el control a -1
AVANCE_APERTURA = 0.3         # en D: al abrir, la mandíbula también se adelanta (el cóndilo resbala)
ANGULO_LATERAL = 10.0
ADELANTE_MANDIBULA = 0.12     # en D


# Labios pegajosos: atributos del control de la boca (cuánto se pegan y a qué apertura se despega el centro)
PEGAJOSOS = (("pegajosos", 0.0, 1.0, 0.0), ("despegar", 0.1, 1.0, 0.5))


def con_labios_pegajosos(modulos):
    return all(m in modulos for m in ("labios_pegajosos", "boca", "mandibula"))


def en_piel(d):
    """¿Este control va pegado a la piel? (los de la cara; no la cabeza, la mirada ni la lengua)"""
    return (d["sigue"] in ("cabeza", "medio", "mandibula") and d["zona"] not in ("cabeza", "lengua")
            and not d["nombre"].endswith("mirada_CTRL"))


def _desplazado(p, d, D):
    return (p[0] + d[0] * D, p[1] + d[1] * D, p[2] + d[2] * D)


def definir(pos, med, modulos, cerrar_labios=False, n_lengua=4):
    """Lista de controles para un rig. Cada uno es un diccionario con:

    nombre, lado, zona, tipo (forma de la curva), posicion (mundo), unidad (escala del _OFS),
    tamano (ancho, alto en unidades de mundo), sigue (cabeza | mandibula | medio | mirada | None),
    canales {canal: (min, max)} y atributos [(nombre, min, max, defecto)].
    """
    D = med["D"]
    u = 0.12 * D
    salida = []

    def nuevo(nombre, lado, zona, tipo, posicion, tamano, sigue="cabeza", unidad=u, canales=None, atributos=()):
        salida.append({"nombre": nombre, "lado": lado, "zona": zona, "tipo": tipo, "posicion": posicion,
                       "tamano": tamano, "sigue": sigue, "unidad": unidad, "canales": dict(canales or {}),
                       "atributos": list(atributos)})

    def por_lados(base, zona, tipo, guia, desplazar, tamano, **kw):
        for lado in nombres.LADOS:
            p = pos[nombres.con_lado(lado, guia)]
            d = (desplazar[0] * nombres.SIGNO[lado], desplazar[1], desplazar[2])
            nuevo(nombres.control(lado, base), lado, zona, tipo, _desplazado(p, d, D), tamano, **kw)

    cuello = pos["C_cuello"]
    nuevo("C_cabeza_CTRL", "C", "cabeza", "circulo_y", cuello, (1.6 * D, 1.6 * D), sigue=None, unidad=1.0)

    if "mandibula" in modulos:
        nuevo("C_mandibula_CTRL", "C", "mandibula", "arco_u", _desplazado(pos["C_menton"], (0, -0.12, 0.18), D),
              (0.55 * D, 0.2 * D), unidad=0.25 * D,
              canales={TY: (-1.0, 0.2), TX: (-1.0, 1.0), TZ: (-1.0, 1.0)})

    if "ojos" in modulos:
        ojo = pos["L_ojo"]
        delante = ojo[2] + 2.5 * D
        nuevo("C_mirada_CTRL", "C", "ojos", "capsula", (0.0, ojo[1], delante),
              (2.0 * ojo[0] + 1.4 * med["radio_ojo"], 1.4 * med["radio_ojo"]), unidad=1.0)
        for lado in nombres.LADOS:
            o = pos[nombres.con_lado(lado, "ojo")]
            nuevo(nombres.control(lado, "mirada"), lado, "ojos", "circulo", (o[0], o[1], delante),
                  (0.9 * med["radio_ojo"], 0.9 * med["radio_ojo"]), sigue="mirada", unidad=1.0)
        por_lados("parpado", "ojos", "arco", "parpado_sup", (0.0, 0.12, 0.1), (0.35 * D, 0.1 * D),
                  canales={TY: (-1.0, 1.0)},
                  atributos=[("parpadeo", 0.0, 1.0, 0.0), ("altura_cierre", 0.0, 1.0, 0.3),
                             ("seguimiento", 0.0, 1.0, 0.3)])

    if "cejas" in modulos:
        por_lados("ceja", "cejas", "rect", "ceja_med", (0.0, 0.14, 0.12), (0.55 * D, 0.14 * D),
                  canales={TY: (-1.0, 1.0), TX: (-1.0, 1.0)})
        for sub in ("ceja_int", "ceja_med", "ceja_ext"):
            por_lados(sub, "cejas", "circulo", sub, (0.0, 0.0, 0.08), (0.09 * D, 0.09 * D),
                      canales={TY: (-1.0, 1.0)})

    if "boca" in modulos:
        por_lados("comisura", "boca", "circulo", "comisura", (0.03, 0.0, 0.1), (0.11 * D, 0.11 * D), sigue="medio",
                  canales={TX: (-1.0, 1.0), TY: (-1.0, 1.0)})
        nuevo("C_labio_sup_CTRL", "C", "boca", "flecha_arriba", _desplazado(pos["C_labio_sup"], (0, 0.03, 0.12), D),
              (0.14 * D, 0.08 * D), canales={TY: (-1.0, 1.0)})
        nuevo("C_labio_inf_CTRL", "C", "boca", "flecha_abajo", _desplazado(pos["C_labio_inf"], (0, -0.03, 0.12), D),
              (0.14 * D, 0.08 * D), sigue="mandibula", canales={TY: (-1.0, 1.0)})
        atributos = [(a, 0.0, 1.0, 0.0) for a in ATRIBUTOS_BOCA]
        if cerrar_labios:
            atributos.append(("cerrar_labios", 0.0, 1.0, 1.0))
        if con_labios_pegajosos(modulos):
            atributos.extend(PEGAJOSOS)
        nuevo("C_boca_CTRL", "C", "boca", "rombo", (0.0, med["y_boca"], med["z_boca"] + 0.45 * D),
              (0.12 * D, 0.12 * D), sigue="medio", atributos=atributos)

    if "mejillas" in modulos:
        por_lados("mejilla", "mejillas", "circulo", "mejilla", (0.03, 0.0, 0.1), (0.14 * D, 0.14 * D),
                  canales={TY: (-1.0, 1.0), TZ: (-0.2, 1.0)})
        nuevo("C_nariz_CTRL", "C", "mejillas", "triangulo", _desplazado(pos["C_nariz"], (0, -0.05, 0.12), D),
              (0.12 * D, 0.1 * D), canales={TY: (0.0, 1.0), TX: (-1.0, 1.0)})

    if "lengua" in modulos:
        for i in range(n_lengua):
            nuevo("C_lengua{:02d}_CTRL".format(i + 1), "C", "lengua", "circulo_z", None,
                  (0.35 * D * (1.0 - 0.15 * i), 0.2 * D * (1.0 - 0.15 * i)), sigue="lengua", unidad=1.0)
    return salida


def conductores(formas_presentes):
    """``{forma: [(control, canal, factor)]}`` para las formas del rig."""
    tabla = {}
    for lado in nombres.LADOS:
        s = nombres.SIGNO[lado]
        c = lambda base: nombres.control(lado, base)  # noqa: E731
        f = lambda base: nombres.forma(base, lado)    # noqa: E731
        tabla[f("sonrisa")] = [(c("comisura"), TY, 1.0)]
        tabla[f("tristeza")] = [(c("comisura"), TY, -1.0)]
        tabla[f("estirar")] = [(c("comisura"), TX, s)]
        tabla[f("mejilla_arriba")] = [(c("mejilla"), TY, 1.0), (c("comisura"), TY, 0.5)]
        tabla[f("hinchar")] = [(c("mejilla"), TZ, 1.0)]
        tabla[f("arrugar_nariz")] = [("C_nariz_CTRL", TY, 1.0), ("C_nariz_CTRL", TX, 0.5 * s)]
        for zona in ("int", "med", "ext"):
            tabla[f("ceja_{}_subir".format(zona))] = [(c("ceja"), TY, 1.0), (c("ceja_" + zona), TY, 1.0)]
        tabla[f("ceja_bajar")] = [(c("ceja"), TY, -1.0), (c("ceja_int"), TY, -0.35), (c("ceja_med"), TY, -0.35),
                                  (c("ceja_ext"), TY, -0.35)]
        tabla[f("ceja_juntar")] = [(c("ceja"), TX, -s)]
    for a in ATRIBUTOS_BOCA:
        tabla[a] = [("C_boca_CTRL", a, 1.0)]
    tabla["cerrar_labios"] = [("C_boca_CTRL", "cerrar_labios", 1.0)]
    tabla["labio_sup_arriba"] = [("C_labio_sup_CTRL", TY, 1.0)]
    tabla["labio_sup_abajo"] = [("C_labio_sup_CTRL", TY, -1.0)]
    tabla["labio_inf_arriba"] = [("C_labio_inf_CTRL", TY, 1.0)]
    tabla["labio_inf_abajo"] = [("C_labio_inf_CTRL", TY, -1.0)]
    tabla["boca_abierta_corr"] = [("C_mandibula_CTRL", TY, -1.0)]
    return {k: v for k, v in tabla.items() if k in formas_presentes}


def zona_de_control(nombre, definidos):
    for d in definidos:
        if d["nombre"] == nombre:
            return d["zona"]
    return None


def puntos_curva(tipo, ancho, alto):
    """CVs de la curva de un control en su plano local XY (mira a +Z). Devuelve (puntos, grado, cerrada)."""
    import math
    a, b = ancho / 2.0, alto / 2.0
    if tipo in ("circulo", "circulo_y", "circulo_z"):
        pts = [(a * math.cos(2 * math.pi * i / 8), b * math.sin(2 * math.pi * i / 8), 0.0) for i in range(8)]
        if tipo == "circulo_y":
            pts = [(x, 0.0, y) for x, y, _ in pts]
        return pts, 3, True
    if tipo == "rect":
        return [(-a, -b, 0), (a, -b, 0), (a, b, 0), (-a, b, 0), (-a, -b, 0)], 1, False
    if tipo == "capsula":
        pts = []
        for i in range(7):
            t = math.pi / 2 + math.pi * i / 6
            pts.append((-a + b + b * math.cos(t), b * math.sin(t), 0.0))
        for i in range(7):
            t = -math.pi / 2 + math.pi * i / 6
            pts.append((a - b + b * math.cos(t), b * math.sin(t), 0.0))
        pts.append(pts[0])
        return pts, 1, False
    if tipo in ("arco", "arco_u"):
        signo = 1.0 if tipo == "arco" else -1.0  # arco: ∩ ; arco_u: ∪
        return [(a * math.cos(math.pi + math.pi * i / 8), signo * (b * math.sin(math.pi * i / 8) - 0.5 * b), 0.0)
                for i in range(9)], 1, False
    if tipo == "rombo":
        return [(0, b, 0), (a, 0, 0), (0, -b, 0), (-a, 0, 0), (0, b, 0)], 1, False
    if tipo == "triangulo":
        return [(-a, b, 0), (a, b, 0), (0, -b, 0), (-a, b, 0)], 1, False
    if tipo == "flecha_arriba":
        return [(-a, -b, 0), (0, b, 0), (a, -b, 0)], 1, False
    if tipo == "flecha_abajo":
        return [(-a, b, 0), (0, -b, 0), (a, b, 0)], 1, False
    raise ValueError(tipo)
