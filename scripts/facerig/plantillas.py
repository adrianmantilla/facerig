"""Guías de la cara y su colocación automática. No depende de Maya.

Convención de ejes: Y arriba, la cara mira a +Z y la izquierda del personaje es +X.
Las guías se nombran ``L_ceja_med``, ``C_nariz``... Solo se colocan a mano las del lado
izquierdo y las del centro; las del lado derecho son su espejo.

``estimar(rasgos, plantilla)`` coloca todas las guías a partir de lo que se sabe de la
malla (caja de la cabeza, ojos, bordes de párpados y boca, punta de la nariz, lengua).
Lo que no se sabe se deduce con las proporciones de la plantilla (realista o cartoon).
"""

import math
from collections import namedtuple

from facerig import nombres

# base, lado ("L" = tiene pareja R, "C" = centro), zona, va sobre la piel
Guia = namedtuple("Guia", "base lado zona superficie")

GUIAS = (
    Guia("ojo", "L", "ojos", False),
    Guia("parpado_sup", "L", "ojos", True),
    Guia("parpado_inf", "L", "ojos", True),
    Guia("ceja_int", "L", "cejas", True),
    Guia("ceja_med", "L", "cejas", True),
    Guia("ceja_ext", "L", "cejas", True),
    Guia("nariz", "C", "nariz", True),
    Guia("aleta", "L", "nariz", True),
    Guia("labio_sup", "C", "boca", True),
    Guia("labio_inf", "C", "boca", True),
    Guia("comisura", "L", "boca", True),
    Guia("mejilla", "L", "mejillas", True),
    Guia("mandibula", "L", "mandibula", False),
    Guia("menton", "C", "mandibula", True),
    Guia("cuello", "C", "mandibula", False),
    Guia("lengua_raiz", "C", "lengua", False),
    Guia("lengua_punta", "C", "lengua", False),
    Guia("oreja", "L", "orejas", False),        # raíz de la oreja (donde se une a la cabeza)
    Guia("oreja_punta", "L", "orejas", False),  # punta de arriba de la oreja
)

ZONAS = ("ojos", "cejas", "nariz", "boca", "mejillas", "mandibula", "lengua", "orejas")

PLANTILLAS = {
    # proporciones respecto a D (distancia vertical ojo-boca) y r (radio del ojo). D_cabeza, comisura, menton y
    # nariz solo cuentan si no se encuentran en la malla la boca, el mentón o la nariz; ceja_alto es la altura de la
    # ceja sobre el párpado y lo menos que sube (``altura_ceja``)
    "realista": {"D_cabeza": 0.21, "ceja_alto": 0.13, "comisura": 0.36, "labio": 0.09, "menton": 0.62,
                 "mejilla": 0.48, "nariz": 0.42, "aleta": 0.17},
    # labio, mejilla y aleta, como la realista: con los de antes (0,10, 0,5 y 0,2), en las cuatro cabezas cartoon (N2,
    # N3, O3, O4) fruncir en U y el visema U empeoraban hasta 0,7 frente a la realista (N2 4,96 -> 5,68) y la risa de
    # O4 0,9 (7,46 -> 8,32); lo que ganaban (hasta 0,28 en los controles de los labios y 0,44 en la risa de O3) queda
    # como con la realista. ceja_alto, también como la realista: con 0,09 las cejas caían en el pliegue del párpado
    # (ver ``arco_ceja``)
    "cartoon": {"D_cabeza": 0.20, "ceja_alto": 0.13, "comisura": 0.42, "labio": 0.09, "menton": 0.55,
                "mejilla": 0.48, "nariz": 0.45, "aleta": 0.17},
}


def todas(con_lengua=True, con_orejas=True):
    """Nombres de todas las guías (los dos lados), en orden."""
    salida = []
    for g in GUIAS:
        if (g.zona == "lengua" and not con_lengua) or (g.zona == "orejas" and not con_orejas):
            continue
        if g.lado == "C":
            salida.append(nombres.con_lado("C", g.base))
        else:
            salida.extend(nombres.con_lado(lado, g.base) for lado in nombres.LADOS)
    return salida


def editables(con_lengua=True, con_orejas=True):
    """Las guías que mueve el usuario: centro e izquierda (la derecha va en espejo)."""
    return [n for n in todas(con_lengua, con_orejas) if not n.startswith("R_")]


def definicion(nombre):
    base = nombre[2:]
    for g in GUIAS:
        if g.base == base:
            return g
    raise KeyError(nombre)


def por_zona(con_lengua=True, con_orejas=True):
    salida = {z: [] for z in ZONAS}
    for n in todas(con_lengua, con_orejas):
        salida[definicion(n).zona].append(n)
    if not con_lengua:
        salida.pop("lengua")
    if not con_orejas:
        salida.pop("orejas")
    return salida


def espejar(p):
    return (-p[0], p[1], p[2])


def completar_espejo(posiciones):
    """Rellena (o corrige) las guías R con el espejo de las L y pone las C en X = 0."""
    salida = dict(posiciones)
    for n, p in posiciones.items():
        if n.startswith("L_"):
            salida[nombres.espejo(n)] = espejar(p)
        elif n.startswith("C_"):
            salida[n] = (0.0, p[1], p[2])
    return salida


def _mezcla(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


# Cejas (``arco_ceja``). Cada guía va por la plantilla (y = borde del párpado + ceja_alto D), salvo que ahí caiga en el
# pliegue del párpado, a menos de ``altura_ceja`` sobre el borde del párpado de su columna o hundida en la cuenca:
# entonces va al arco de la ceja de su columna de la cara vista de frente (lo que más sale hacia delante por encima
# del ojo). Solo por la plantilla caían en el pliegue del párpado en las cabezas cartoon (con ceja_alto 0,09 D:
# 0,10-0,13 D por debajo del arco y hundidas en la cuenca al pegarlas a la piel; con 0,13 D, la de fuera aún en el
# pliegue), y subir la ceja arrastraba el párpado de arriba (en las cuatro cabezas cartoon, 0,02-0,05 D de media y
# hasta 0,07 D con la cartoon; 0,009-0,014 D con la realista; ahora 0,0013 D como mucho). Donde la
# plantilla ya iba bien no se mueven: subirlas siempre al arco empeoraba la rabia de CHICO_REALISTA y
# CABEZA_HUMANA_HOMBRE (dos caras al revés más en el entrecejo, nota +0,5 y +1,2), y empezar desde ``altura_ceja``
# en vez de ceja_alto, fruncir con las cejas abajo en CABEZA_3D_C (1,62 -> 2,41).
# Por guía: x respecto al centro del ojo (en radios), y respecto a la altura de la ceja (en D) y z delante del ojo (en
# radios; las que no van al arco se pegan luego a la piel desde delante)
_CEJA = {"L_ceja_int": ("int", -0.8, -0.05, 1.0), "L_ceja_med": ("med", 0.05, 0.03, 1.0),
         "L_ceja_ext": ("ext", 0.95, -0.04, 0.5)}
CEJA_SOBRE_PARPADO = 0.6    # en radios del ojo: la ceja queda al menos así de alta sobre el borde del párpado de arriba
CEJA_BUSCAR = 0.4           # en D: el arco se busca hasta esto por encima de lo más bajo que puede ir
CEJA_PENDIENTE = 0.3        # la frente que aún sale hacia delante menos que esto por unidad de altura ya no es el arco
CEJA_PLIEGUE = 0.04         # en D: un pliegue del párpado (la piel baja al menos esto y vuelve a subir) queda debajo
CEJA_PLIEGUE_HASTA = 0.3    # en D sobre el borde del párpado: más arriba ya no hay pliegue del párpado
# en D: la ceja de la plantilla vale si ahí la piel sale como mucho esto menos que el arco. En las cabezas de prueba
# (como en el panel) las que se quedan están como mucho 0,049 D detrás (la de dentro de CHICO_REALISTA) y las que
# suben, al menos 0,063 (la de dentro de CHICO_CARTOON): a medio camino. Se mide de frente, así que depende de lo
# derecha que esté la cabeza: inclinada 4° hacia delante o hacia atrás, lo que queda detrás la de dentro y la de en
# medio cambia hasta 0,07 D (la de fuera, 0,01); la de dentro cambia de lado en CHICO_REALISTA, CHICO_CARTOON,
# CHICA_CARTOON, CABEZA_HUMANA_HOMBRE, CABEZA_3D_DEMO y CABEZA_3D_C, y la de en medio en CHICA_CARTOON y CABEZA_3D_C.
# Construidas inclinadas 4° hacia atrás, CHICO_REALISTA y CABEZA_HUMANA_HOMBRE suben la de dentro al arco y quedan
# peor que con la de la plantilla al subir las cejas (sorpresa 0,89 -> 1,27) o al bajarlas (rabia 5,2 -> 6,6)
CEJA_HUNDIDA = 0.055
PERFIL_CEJA = (-0.1, 1.0, 0.01)  # perfiles que mide ``guias_maya.rasgos``: de y_ojo - 0,1 D a y_ojo + 1 D, cada 0,01 D


def x_cejas(ojo, r):
    """``[(nombre, x)]`` de las guías de la ceja izquierda (de dentro a fuera), con el ojo izquierdo ``(ojo, r)``."""
    return [(n, ojo[0] + _CEJA[n][1] * r) for n in ("L_ceja_int", "L_ceja_med", "L_ceja_ext")]


def altura_ceja(prop, D, r):
    """Lo menos que sube la ceja sobre el borde del párpado de arriba: ``ceja_alto`` D de la plantilla o
    ``CEJA_SOBRE_PARPADO`` radios del ojo, lo que sea más (con ojos grandes, el párpado es más alto)."""
    return max(prop["ceja_alto"] * D, CEJA_SOBRE_PARPADO * r)


def base_perfil_ceja(ojo, parpados):
    """Y desde la que se cuentan las de ``PERFIL_CEJA``: la del centro del ojo ``ojo`` o, si queda más abajo, la del
    borde del párpado de arriba (``parpados``: ``{"sup": p, ...}`` del ojo izquierdo, o None). Sin mallas de ojos, el
    ojo de la caja (``ojo_de_caja``) puede caer muy por encima del párpado que sí se encontró en la malla (en
    CHICA_CARTOON y CABEZA_3D_C sin sus ojos, 0,36 D): desde él, el perfil empezaría por encima de lo más bajo que
    puede ir la ceja y no se vería el arco (``arco_ceja``)."""
    if parpados and parpados.get("sup"):
        return min(ojo[1], parpados["sup"][1])
    return ojo[1]


def borde_columna_sin_abertura(nombre, borde_alto, D):
    """Y del borde del párpado de arriba en la columna de la guía de ceja ``nombre`` cuando no hay abertura del ojo:
    el de arriba (``borde_alto``) bajado lo que baja la ceja de la plantilla en esa columna (la de dentro y la de
    fuera; la de en medio, no). Con el de arriba, lo más bajo que pueden ir la de dentro y la de fuera queda por
    encima de la plantilla y se iban siempre al arco: sin sus ojos, en las ocho cabezas de prueba, la de dentro
    0,06-0,14 D más alta que con ellos; así, como mucho 0,04 D."""
    return borde_alto + min(_CEJA[nombre][2], 0.0) * D


def borde_columna(abertura, x, por_defecto):
    """Y del borde del párpado de arriba en la columna ``x`` de la abertura vista de frente (fuera de ella, el de la
    esquina más cercana); sin abertura, ``por_defecto``."""
    if not abertura or not abertura.get("columnas"):
        return por_defecto
    return abertura["columnas"][_columna(abertura, x)][0]


def arco_ceja(perfil, borde, y_min, D, y_propia=None):
    """Arco de la ceja en una columna de la cara vista de frente: ``(y, z)``, o None si no hay piel o si la ceja ya
    está bien en ``y_propia``.

    ``perfil``: ``[(y, z)]`` de abajo arriba, con la z de la piel que se ve de frente en cada y (None si no se ve).
    Se busca entre ``y_min`` (lo más bajo que puede ir la ceja: ``borde`` del párpado + ``altura_ceja``) y
    ``CEJA_BUSCAR`` D más arriba el punto que más sale hacia delante, contando la subida de la frente solo mientras
    sale más de ``CEJA_PENDIENTE`` por unidad de altura (en una frente recta o que aún avanza, se queda en el arco y
    no sube por ella). Si por encima del borde hay un pliegue (la piel del párpado sale, baja al menos
    ``CEJA_PLIEGUE`` D y vuelve a subir otro tanto), se busca por encima de su fondo: lo de debajo es el párpado.
    Con ``y_propia`` (la altura de la ceja por proporciones), la ceja no se mueve si ahí ya está bien: por encima de
    lo más bajo que puede ir y del pliegue, y con la piel saliendo como mucho ``CEJA_HUNDIDA`` D menos que en el arco
    (no hundida en la cuenca). Así no cambian las cabezas en las que las proporciones ya funcionaban.
    Un perfil que empieza por encima de ``y_min`` no dice dónde está el arco (no se ha medido lo de debajo): None.
    """
    if not perfil or perfil[0][0] > y_min:
        return None
    hasta = y_min + CEJA_BUSCAR * D
    puntos = [(y, z) for y, z in perfil if z is not None and borde <= y]
    if not puntos:
        return None
    desde = y_min
    for i, (y, z) in enumerate(puntos):
        if y > borde + CEJA_PLIEGUE_HASTA * D or y > hasta:
            break
        antes = max(q for _, q in puntos[:i + 1])
        despues = max([q for p, q in puntos[i:] if p <= hasta] + [z])
        if antes - z >= CEJA_PLIEGUE * D and despues - z >= CEJA_PLIEGUE * D and y > desde:
            desde = y
            hasta = max(hasta, desde + CEJA_BUSCAR * D)
    mejor = None
    for y, z in puntos:
        if desde <= y <= hasta:
            v = z - CEJA_PENDIENTE * (y - desde)
            if mejor is None or v > mejor[0]:
                mejor = (v, y, z)
    if mejor is None:
        return None
    if y_propia is not None and desde <= y_propia <= hasta:
        z = _z_perfil(puntos, y_propia)
        if z is not None and z >= mejor[2] - CEJA_HUNDIDA * D:
            return None
    return (mejor[1], mejor[2])


def _z_perfil(puntos, y):
    """Z de la piel en ``y`` entre los puntos ``[(y, z)]`` del perfil (de abajo arriba) que la rodean; None si ``y``
    se sale de ellos o cae en un hueco sin piel de más de dos pasos."""
    for (ya, za), (yb, zb) in zip(puntos, puntos[1:]):
        if ya <= y <= yb:
            if yb - ya > 2.5 * (puntos[1][0] - puntos[0][0]):
                return None
            return za if yb == ya else za + (zb - za) * (y - ya) / (yb - ya)
    return None


def ojo_izquierdo(ojos, caja):
    """El ojo izquierdo ``(centro, radio)`` de los ojos medidos (``{"L": (centro, radio)}``; con solo el derecho, su
    espejo; sin ninguno, por la caja de la cabeza), con la X positiva."""
    if "L" in ojos:
        ojo, r = ojos["L"]
    elif "R" in ojos:
        ojo, r = espejar(ojos["R"][0]), ojos["R"][1]
    else:
        ojo, r = ojo_de_caja(caja)
    return (abs(ojo[0]), ojo[1], ojo[2]), r


def ojo_de_caja(caja):
    """Ojo izquierdo ``(centro, radio)`` por las proporciones de la caja de la cabeza, cuando no hay mallas de ojos."""
    (x0, y0, z0), (x1, y1, z1) = caja
    ancho, alto, fondo = x1 - x0, y1 - y0, z1 - z0
    return (0.17 * ancho, y0 + 0.62 * alto, z1 - 0.12 * fondo), 0.07 * ancho


def estimar(rasgos, plantilla="realista"):
    """Coloca todas las guías. Devuelve ``(posiciones, exactas)``.

    ``rasgos`` (todo opcional salvo ``caja``):
        caja: ((xmin, ymin, zmin), (xmax, ymax, zmax)) de la cabeza
        ojos: {"L": (centro, radio)} — solo hace falta un lado
        parpados: {"L": {"sup": p, "inf": p}} — puntos del borde del párpado
        boca: {"izq": p, "der": p, "arriba": p, "abajo": p} — borde de los labios (boca entreabierta)
        nariz: p — punta de la nariz
        lengua: caja de la lengua
        lengua_puntos: vértices de la lengua — raíz y punta en el medio de sus cortes (ver ``lengua_por_cortes``)
        oreja: {"raiz": p, "punta": p, ...} — oreja izquierda (ver ``buscar_oreja``)
        menton: p — punto del mentón en el perfil (ver ``buscar_menton``)
        y_boca: altura de la línea entre los labios si no hay ``boca`` (labios unidos)
    ``caja`` debe ser la de la cabeza: si la malla trae cuello largo u hombros, mejor recortada por
    debajo del mentón (ver ``caja_cabeza``).
    ``exactas`` son las guías sacadas de la propia malla: no hace falta pegarlas a la piel.
    """
    prop = PLANTILLAS.get(plantilla, PLANTILLAS["realista"])
    (x0, y0, z0), (x1, y1, z1) = rasgos["caja"]
    ancho, alto, fondo = x1 - x0, y1 - y0, z1 - z0
    zc = (z0 + z1) / 2.0
    exactas = set()

    ojos = rasgos.get("ojos") or {}
    ojo, r = ojo_izquierdo(ojos, rasgos["caja"])

    boca = rasgos.get("boca")
    if boca:
        izq = boca["izq"] if boca["izq"][0] >= boca["der"][0] else boca["der"]
        y_boca = (boca["arriba"][1] + boca["abajo"][1]) / 2.0
        z_boca = max(boca["arriba"][2], boca["abajo"][2])
    else:  # sin borde de los labios: donde se encontró la línea entre ellos (o por proporciones)
        y_boca = rasgos["y_boca"] if rasgos.get("y_boca") is not None else ojo[1] - prop["D_cabeza"] * alto
        z_boca = z1 - 0.05 * fondo
    D = max(ojo[1] - y_boca, 1e-3)

    pos = {"L_ojo": ojo}
    if ojos:
        exactas.add("L_ojo")

    parpados = (rasgos.get("parpados") or {}).get("L")
    if parpados:
        pos["L_parpado_sup"] = parpados["sup"]
        pos["L_parpado_inf"] = parpados["inf"]
        exactas.update(("L_parpado_sup", "L_parpado_inf"))
        borde_alto = parpados["sup"][1]
    else:
        pos["L_parpado_sup"] = (ojo[0], ojo[1] + 0.9 * r, ojo[2] + 0.45 * r)
        pos["L_parpado_inf"] = (ojo[0], ojo[1] - 0.9 * r, ojo[2] + 0.45 * r)
        borde_alto = ojo[1] + r

    # cejas: por la plantilla (ceja_alto D sobre el párpado), salvo que ahí caigan en el pliegue del párpado, más bajas
    # que ``altura_ceja`` sobre el borde del párpado de su columna o hundidas: entonces, en el arco de la ceja de la
    # propia cabeza (``arco_ceja``). Sin perfiles de la cabeza, a ``altura_ceja`` (lo mínimo). Sin abertura del ojo
    # (sin mallas de ojos) no se sabe dónde está el borde del párpado en cada columna: el de arriba, bajado lo que
    # baja la ceja de la plantilla (``borde_columna_sin_abertura``)
    perfiles = rasgos.get("perfiles_ceja") or {}
    for nombre, x in x_cejas(ojo, r):
        _, _, fy, fz = _CEJA[nombre]
        z = ojo[2] + fz * r
        if not perfiles.get(nombre):
            pos[nombre] = (x, borde_alto + altura_ceja(prop, D, r) + fy * D, z)
            continue
        pos[nombre] = (x, borde_alto + (prop["ceja_alto"] + fy) * D, z)
        borde = borde_columna(rasgos.get("abertura"), x, borde_columna_sin_abertura(nombre, borde_alto, D))
        arco = arco_ceja(perfiles[nombre], borde, borde + altura_ceja(prop, D, r), D, pos[nombre][1])
        if arco is not None:
            pos[nombre] = (x, arco[0], arco[1])
            exactas.add(nombre)

    nariz = rasgos.get("nariz")
    if nariz:
        pos["C_nariz"] = (0.0, nariz[1], nariz[2])
        exactas.add("C_nariz")
    else:
        pos["C_nariz"] = (0.0, y_boca + prop["nariz"] * D, z1)
    pos["L_aleta"] = (prop["aleta"] * D, pos["C_nariz"][1] - 0.1 * D, pos["C_nariz"][2] - 0.15 * D)

    if boca:
        pos["C_labio_sup"] = (0.0, boca["arriba"][1] + prop["labio"] * D * 0.6, z_boca)
        pos["C_labio_inf"] = (0.0, boca["abajo"][1] - prop["labio"] * D * 0.8, z_boca)
        pos["L_comisura"] = izq
        exactas.add("L_comisura")
    else:
        pos["C_labio_sup"] = (0.0, y_boca + prop["labio"] * D, z_boca)
        pos["C_labio_inf"] = (0.0, y_boca - prop["labio"] * D, z_boca)
        pos["L_comisura"] = (prop["comisura"] * D, y_boca, z_boca - 0.1 * D)

    pos["L_mejilla"] = (ojo[0] + 0.15 * r, y_boca + prop["mejilla"] * D, ojo[2])
    x_pivote = min(0.36 * ancho, x1 * 0.85)
    oreja = rasgos.get("oreja")
    if oreja:  # delante de la oreja y por dentro de la piel
        x_pivote = min(x_pivote, 0.85 * abs(oreja["raiz"][0]))
    pivote = (x_pivote, ojo[1] - 0.35 * D, zc + 0.05 * fondo)
    pos["L_mandibula"] = pivote
    menton = rasgos.get("menton")
    if menton:
        pos["C_menton"] = (0.0, menton[1], menton[2])
        exactas.add("C_menton")
    else:
        pos["C_menton"] = (0.0, y_boca - prop["menton"] * D, z_boca)
    pos["C_cuello"] = (0.0, pivote[1] - 0.6 * D, pivote[2] - 0.1 * D)

    lengua = rasgos.get("lengua")
    cortes = lengua_por_cortes(rasgos["lengua_puntos"]) if rasgos.get("lengua_puntos") else None
    if cortes:
        pos["C_lengua_raiz"], pos["C_lengua_punta"] = cortes
        exactas.update(("C_lengua_raiz", "C_lengua_punta"))
    elif lengua:
        (lx0, ly0, lz0), (lx1, ly1, lz1) = lengua
        largo = lz1 - lz0
        y_l = (ly0 + ly1) / 2.0
        pos["C_lengua_raiz"] = (0.0, y_l, lz0 + LENGUA_RAIZ * largo)
        pos["C_lengua_punta"] = (0.0, y_l, lz1 - LENGUA_PUNTA * largo)
        exactas.update(("C_lengua_raiz", "C_lengua_punta"))
    else:
        pos["C_lengua_raiz"] = (0.0, y_boca - 0.05 * D, z_boca - 0.9 * D)
        pos["C_lengua_punta"] = (0.0, y_boca - 0.05 * D, z_boca - 0.2 * D)

    if oreja:
        pos["L_oreja"], pos["L_oreja_punta"] = tuple(oreja["raiz"]), tuple(oreja["punta"])
    else:  # a los lados de la cabeza, entre el ojo y la boca, algo por detrás del centro
        raiz = (0.97 * x1, ojo[1] - 0.45 * D, zc - 0.08 * fondo)
        pos["L_oreja"] = raiz
        pos["L_oreja_punta"] = (raiz[0] + 0.12 * D, raiz[1] + 0.75 * D, raiz[2] - 0.15 * D)
    exactas.update(("L_oreja", "L_oreja_punta"))  # van fuera de la cara: no se proyectan desde delante

    pos = completar_espejo(pos)
    exactas.update(nombres.espejo(n) for n in list(exactas))
    return pos, exactas


def buscar_menton(puntos, y_boca, D):
    """Mentón en el perfil central de la malla: ``(0, y, z)`` o None.

    Recorre de la boca hacia abajo lo más adelantado de cada franja cerca de X = 0 (franjas que se
    solapan, para que en una malla poco densa ninguna se quede sin piel de delante). La barbilla es
    lo más adelantado entre 0,3 y 0,7 D por debajo de la boca; su borde de abajo, lo último que sigue
    delante (a menos de 0,12 D de ella) antes de que la piel se vaya hacia atrás, al cuello, en dos
    franjas seguidas. La guía va en la piel de delante, 0,075 D por encima de ese borde.
    """
    paso, medio = 0.025, 0.03
    franjas, vertice = {}, {}
    for p in puntos:
        if abs(p[0]) > 0.06 * D:
            continue
        k = (y_boca - p[1]) / D
        if not 0.2 - medio <= k <= 1.3 + medio:
            continue
        for b in range(int((k - medio) / paso) + 1, int((k + medio) / paso) + 1):
            if p[2] > franjas.get(b, -1e30):
                franjas[b] = p[2]
                vertice[b] = p
    barbilla = [(z, b) for b, z in franjas.items() if 0.3 <= b * paso <= 0.7]
    if not barbilla:
        return None
    z_b, b_b = max(barbilla)
    ultimo, detras = None, 0
    for b in range(b_b, int(1.3 / paso) + 1):
        z = franjas.get(b)
        if z is None:
            continue
        if z < z_b - 0.25 * D:
            detras += 1
            if detras == 2:
                break
            continue
        detras = 0
        if z >= z_b - 0.12 * D:
            ultimo = b
    else:
        return None  # la piel no se va hacia atrás: no se ve dónde acaba la barbilla
    # la guía va en la cara de delante de la barbilla, algo por encima de donde se dobla hacia el cuello
    p = vertice.get(ultimo - 3) or vertice[ultimo]
    return (0.0, p[1], p[2])


# Lengua (``lengua_por_cortes``): raíz y punta, en fracciones del largo desde atrás y desde delante
LENGUA_RAIZ = 0.12
LENGUA_PUNTA = 0.06
LENGUA_FRANJA = 0.04     # media franja de Z del corte, en fracciones del largo
LENGUA_CENTRO = 0.2      # del corte solo cuenta lo de cerca del centro, en fracciones del ancho


def lengua_por_cortes(puntos):
    """Raíz y punta de la lengua (``(raiz, punta)``, en X = 0) a la altura del medio de su corte, o None.

    La lengua baja y se afina hacia la punta, así que el centro de su caja queda por encima de la punta (fuera de
    la lengua). Cada guía va a la Z de siempre (la raíz a ``LENGUA_RAIZ`` del largo desde atrás, la punta a
    ``LENGUA_PUNTA`` desde delante) y a la altura del medio del corte de la lengua en esa Z: (mín + máx) / 2 de la
    Y de los vértices a menos de ``LENGUA_FRANJA`` del largo de esa Z y a menos de ``LENGUA_CENTRO`` del ancho del
    centro de la lengua en X (los bordes de los lados son más bajos).
    """
    if len(puntos) < 4:
        return None
    z0, z1 = min(p[2] for p in puntos), max(p[2] for p in puntos)
    x0, x1 = min(p[0] for p in puntos), max(p[0] for p in puntos)
    largo, ancho, xc = z1 - z0, x1 - x0, (x0 + x1) / 2.0
    if largo <= 0.0:
        return None
    salida = []
    for zt in (z0 + LENGUA_RAIZ * largo, z1 - LENGUA_PUNTA * largo):
        ys = [p[1] for p in puntos if abs(p[2] - zt) < LENGUA_FRANJA * largo and abs(p[0] - xc) < LENGUA_CENTRO * ancho]
        if not ys:  # malla poco densa: el corte entero
            ys = [p[1] for p in puntos if abs(p[2] - zt) < 2.5 * LENGUA_FRANJA * largo]
        if not ys:
            return None
        salida.append((0.0, (min(ys) + max(ys)) / 2.0, zt))
    return tuple(salida)


def caja_cabeza(puntos, y_corte):
    """Caja de los puntos por encima de ``y_corte`` (la cabeza sin el cuello largo ni los hombros)."""
    sel = [p for p in puntos if p[1] >= y_corte]
    if len(sel) < 10:
        return None
    return (tuple(min(p[k] for p in sel) for k in range(3)), tuple(max(p[k] for p in sel) for k in range(3)))


# Oreja vista de lado (``buscar_oreja``): cada celda de la rejilla es un rayo que entra desde +X hacia -X
OREJA_GROSOR = 0.3       # en D: lo más gruesa que es la aleta de la oreja (primer corte - segundo)
OREJA_HUECO = 0.02       # en D: hueco mínimo entre la aleta y el cráneo (segundo corte - tercero)
OREJA_SOBRESALE = 0.08   # en D: lo que sale del contorno de la cabeza, a su altura, la parte pegada de la oreja
OREJA_CONTORNO = 0.8     # en D: el contorno de cada fila se ajusta hasta esta distancia en Z del centro de la oreja
OREJA_PEGADA = 0.1       # en D: lo pegado que sobresale cuenta hasta esta distancia de la aleta (lóbulo, trago)
OREJA_CELDAS = 6         # menos celdas no son una oreja
# en D: la raíz va en la base de la oreja, así de fuera del cráneo; es lo que los pesos de la oreja le dejan al cráneo
# (pesos.pesos_oreja no coge nada por dentro de la raíz - 0,06 D): con la raíz en el mismo cráneo, girar la oreja
# arrastra la piel de detrás y de encima (CHICO_CARTOON, poses de las orejas: picos 336 -> 812; con 0,06 D, 208)
OREJA_BASE = 0.06
_VECINAS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def buscar_oreja(rejilla, D, x_min=0.0, z_max=None):
    """Oreja izquierda vista de lado: ``{"raiz": p, "punta": p, "baja": p, "delante": z, "detras": z}`` o None.

    ``rejilla``: ``{"y": [...], "z": [...], "x": [[cortes, ...], ...]}``: para cada fila (Y) y columna (Z), las X de
    los cortes con la piel de un rayo que entra desde +X hacia -X, de fuera hacia dentro. Solo cuentan las celdas
    cuyo primer corte queda por fuera de ``x_min`` y, con ``z_max``, las que quedan por detrás (delante está la
    cara: párpados, labios y nariz también dan rayos que chocan, salen y vuelven a chocar).

    Una celda es de la oreja si su rayo choca, sale y vuelve a chocar (la aleta, separada del cráneo; el tercer
    corte es el cráneo) o si su primer corte sale más de ``OREJA_SOBRESALE`` del contorno de la cabeza medido a SU
    altura (la parte pegada, o una oreja pegada del todo). El contorno de cada fila es una parábola x(z) ajustada a
    la piel de esa fila sin lo que sobresale, con el cráneo detrás de la aleta. Comparar cada fila con su contorno
    deja fuera el cráneo, que por encima de la oreja es más ancho. La oreja es el trozo de celdas vecinas que sale
    de la aleta (sin aleta, el mayor trozo de lo que sobresale). La punta es su celda más alta y la parte baja, la
    más baja; la raíz, el cráneo a media altura de la oreja y en el medio de su Z.
    """
    ys, zs, cortes = rejilla["y"], rejilla["z"], rejilla["x"]
    primero, craneo = {}, {}
    for i in range(len(ys)):
        for j in range(len(zs)):
            xs = cortes[i][j]
            if not xs or xs[0] <= x_min or (z_max is not None and zs[j] > z_max):
                continue
            primero[(i, j)] = xs[0]
            if len(xs) >= 3 and xs[0] - xs[1] < OREJA_GROSOR * D and xs[1] - xs[2] > OREJA_HUECO * D \
                    and xs[2] > 0.0:
                craneo[(i, j)] = xs[2]
    nucleo = _mayor_trozo(set(craneo))
    if len(nucleo) < OREJA_CELDAS:
        nucleo = set()
    if nucleo:
        z_centro = sum(zs[j] for _, j in nucleo) / float(len(nucleo))
    elif primero:
        z_centro = zs[max(primero, key=lambda c: primero[c])[1]]  # sin aleta: alrededor de lo que más sale
    else:
        return None
    # contorno de cada fila sin la oreja, y lo que sale de él
    contornos, sobresale = {}, set()
    for i in range(len(ys)):
        fila = []
        for j in range(len(zs)):
            if abs(zs[j] - z_centro) > OREJA_CONTORNO * D:
                continue
            if (i, j) in nucleo:
                fila.append((zs[j], craneo[(i, j)]))
            elif (i, j) in primero:
                fila.append((zs[j], primero[(i, j)]))
        coef = _contorno_fila(fila, D)
        if coef is None:
            continue
        contornos[i] = coef
        for j in range(len(zs)):
            x = primero.get((i, j))
            if x is not None and (i, j) not in nucleo and abs(zs[j] - z_centro) <= OREJA_CONTORNO * D \
                    and x - _parabola_en(coef, zs[j]) > OREJA_SOBRESALE * D:
                sobresale.add((i, j))
    if nucleo:
        # lo pegado cuenta junto a la aleta: el lóbulo, poco más abajo, y el trago, poco más adelante (más allá ya es
        # el cuello o la mandíbula, que también salen del contorno de su fila)
        y_bajo = min(ys[i] for i, _ in nucleo) - OREJA_PEGADA * D
        z_delante = max(zs[j] for _, j in nucleo) + OREJA_PEGADA * D
        z_detras = min(zs[j] for _, j in nucleo) - OREJA_PEGADA * D
        pegada = {(i, j) for i, j in sobresale if ys[i] >= y_bajo and z_detras <= zs[j] <= z_delante}
        oreja = _trozo_desde(nucleo, nucleo | pegada)
    else:
        oreja = _mayor_trozo(sobresale)
        if len(oreja) < OREJA_CELDAS:
            return None

    def punto(c):
        return (primero[c], ys[c[0]], zs[c[1]])

    arriba = max(oreja, key=lambda c: (c[0], primero[c]))
    abajo = min(oreja, key=lambda c: (c[0], -primero[c]))
    # de delante a detrás, la aleta (el trago, pegado, no cuenta: la articulación de la mandíbula está delante de él)
    delante = max(zs[j] for _, j in (nucleo or oreja))
    detras = min(zs[j] for _, j in (nucleo or oreja))
    # raíz: a media altura y en el medio de la oreja; X del cráneo tras la aleta en la franja del medio (o del
    # contorno de esa fila, si la oreja está pegada) y OREJA_BASE por fuera
    y_raiz = (ys[arriba[0]] + ys[abajo[0]]) / 2.0
    z_raiz = (delante + detras) / 2.0
    alto = ys[arriba[0]] - ys[abajo[0]]
    medio = [craneo[c] for c in nucleo if abs(ys[c[0]] - y_raiz) <= 0.25 * alto] or [craneo[c] for c in nucleo]
    i_raiz = min(contornos, key=lambda i: abs(ys[i] - y_raiz)) if contornos else None
    if medio:
        x_raiz = sum(medio) / float(len(medio)) + OREJA_BASE * D
    elif i_raiz is not None:
        x_raiz = _parabola_en(contornos[i_raiz], z_raiz) + OREJA_BASE * D
    else:  # sin cráneo ni contorno: lo más dentro de la oreja
        x_raiz = min(primero[c] for c in oreja)
    return {"raiz": (x_raiz, y_raiz, z_raiz), "punta": punto(arriba), "baja": punto(abajo), "delante": delante,
            "detras": detras}


def _mayor_trozo(celdas):
    """El mayor grupo de celdas (i, j) vecinas entre sí (también en diagonal)."""
    quedan, mayor = set(celdas), set()
    while quedan:
        trozo = _trozo_desde({quedan.pop()}, celdas)
        quedan -= trozo
        if len(trozo) > len(mayor) or (len(trozo) == len(mayor) and min(trozo) < min(mayor)):
            mayor = trozo
    return mayor


def _trozo_desde(semillas, permitidas):
    """Las celdas de ``permitidas`` a las que se llega desde ``semillas`` pasando de vecina en vecina."""
    trozo, pila = set(semillas), list(semillas)
    while pila:
        i, j = pila.pop()
        for di, dj in _VECINAS:
            c = (i + di, j + dj)
            if c in permitidas and c not in trozo:
                trozo.add(c)
                pila.append(c)
    return trozo


def _contorno_fila(fila, D):
    """Parábola x(z) del contorno de una fila sin lo que sobresale: se ajusta, se quita lo que queda más de 0,02 D
    por fuera y se vuelve a ajustar. None con menos de 5 puntos o si la parábola no se puede ajustar."""
    usar = list(fila)
    for _ in range(6):
        if len(usar) < 5:
            return None
        coef = _parabola(usar)
        if coef is None:
            return None
        quedan = [(z, x) for z, x in usar if x - _parabola_en(coef, z) <= 0.02 * D]
        if len(quedan) == len(usar):
            return coef
        usar = quedan
    return coef


def _parabola(puntos):
    """Mínimos cuadrados de x = a + b·(z - z0) + c·(z - z0)²: ``(a, b, c, z0)`` o None."""
    z0 = sum(z for z, _ in puntos) / float(len(puntos))
    s = [[0.0] * 3 for _ in range(3)]
    t = [0.0] * 3
    for z, x in puntos:
        u = z - z0
        fila = (1.0, u, u * u)
        for i in range(3):
            t[i] += fila[i] * x
            for j in range(3):
                s[i][j] += fila[i] * fila[j]
    try:
        a, b, c = _resolver3(s, t)
    except ZeroDivisionError:
        return None
    return a, b, c, z0


def _parabola_en(coef, z):
    a, b, c, z0 = coef
    u = z - z0
    return a + b * u + c * u * u


def _resolver3(m, v):
    """Sistema 3×3 por Gauss con pivote."""
    m = [list(f) + [v[i]] for i, f in enumerate(m)]
    for c in range(3):
        piv = max(range(c, 3), key=lambda f: abs(m[f][c]))
        if abs(m[piv][c]) < 1e-12:
            raise ZeroDivisionError
        m[c], m[piv] = m[piv], m[c]
        for f in range(3):
            if f != c:
                k = m[f][c] / m[c][c]
                m[f] = [m[f][j] - k * m[c][j] for j in range(4)]
    return [m[i][3] / m[i][i] for i in range(3)]


# Abertura del ojo vista de frente (``abertura_ojo``) y párpados sacados de ella
PARPADO_CUADRA = 0.15       # en radios del ojo: el bucle del párpado cuadra con la abertura si su Y queda tan cerca


def abertura_ojo(rejilla):
    """Abertura del ojo vista de frente: ``{"x_min", "x_max", "ancho", "columnas"}`` o None si no se ve el ojo.

    ``rejilla``: ``{"x": [...], "y": [...], "visible": [[...]], "z_piel": [[...]]}``: para cada fila (Y) y columna (X)
    de rayos desde delante, si el ojo se ve antes que la piel y la Z de la piel (None si el rayo no la toca). El
    ancho va de la primera a la última columna en la que se ve algo del ojo (las dos esquinas). ``columnas[j]`` es
    ``(y de arriba, y de abajo, z del párpado de arriba, z del de abajo)`` de lo que se ve en la columna ``j``: la Z
    es la de la piel justo por encima y por debajo de lo que se ve (el borde de cada párpado), o None.
    """
    xs, ys, vis = rejilla["x"], rejilla["y"], rejilla["visible"]
    zp = rejilla.get("z_piel")
    columnas = {}
    for j in range(len(xs)):
        filas = [i for i in range(len(ys)) if vis[i][j]]
        if not filas:
            continue
        arriba, abajo = max(filas), min(filas)
        z_arriba = zp[arriba + 1][j] if zp and arriba + 1 < len(ys) else None
        z_abajo = zp[abajo - 1][j] if zp and abajo > 0 else None
        columnas[j] = (ys[arriba], ys[abajo], z_arriba, z_abajo)
    if not columnas:
        return None
    x_min, x_max = xs[min(columnas)], xs[max(columnas)]
    return {"x_min": x_min, "x_max": x_max, "ancho": x_max - x_min, "columnas": columnas, "x": list(xs)}


def _columna(abertura, x):
    """La columna de la abertura (con ojo a la vista) más cercana a ``x``."""
    xs = abertura["x"]
    return min(abertura["columnas"], key=lambda j: abs(xs[j] - x))


def parpados_cuadran(parpados, abertura, r):
    """¿El borde del párpado elegido coincide con la abertura que se ve de frente? Lo de arriba del bucle y lo de
    abajo, a menos de ``PARPADO_CUADRA`` radios en Y del borde de la abertura en su misma X."""
    for cual, k in (("sup", 0), ("inf", 1)):
        p = parpados[cual]
        if abs(p[1] - abertura["columnas"][_columna(abertura, p[0])][k]) > PARPADO_CUADRA * r:
            return False
    return True


def parpados_de_abertura(abertura, ojo):
    """Guías de los párpados (``{"sup": p, "inf": p}``) sacadas de la abertura que se ve de frente: el borde de
    arriba y el de abajo en la columna del centro del ojo, en la piel del borde de cada párpado (o, si no se sabe
    su Z, delante del centro del ojo). None si no hay abertura."""
    if not abertura:
        return None
    j = _columna(abertura, ojo[0])
    y_sup, y_inf, z_sup, z_inf = abertura["columnas"][j]
    x = abertura["x"][j]
    return {"sup": (x, y_sup, z_sup if z_sup is not None else ojo[2]),
            "inf": (x, y_inf, z_inf if z_inf is not None else ojo[2])}


# Plantilla que sugiere la cabeza (``sugerir_plantilla``): cartoon si los ojos son grandes respecto a D, con el radio
# del ojo y el ancho de su abertura vista de frente juntos en un índice (la media geométrica de los dos, cada uno
# respecto a su valor en el límite): 1 en el límite. Con las dos medidas por separado, cada una con su límite, una
# cabeza que pasaba por poco una de ellas quedaba en el aire. Medidas como en el panel (con «Arreglar todo» antes):
# CHICO REALISTA 0,163 y 0,302 D (índice 0,872), CABEZA_HUMANA_HOMBRE 0,188 y 0,320 (0,965), CHICO_CARTOON 0,200
# y 0,360 (1,055), DEMO 0,232 y 0,360 (1,137), CHICA_CARTOON 0,243 y 0,389 (1,207), CABEZA_3D_C 0,277 y 0,429 (1,355).
SUGERIR_OJO = 0.192         # radio del ojo / D en el límite
SUGERIR_ABERTURA = 0.337    # ancho de la abertura del ojo vista de frente / D en el límite
# Si el logaritmo del índice queda más cerca de 0 que SUGERIR_DUDA, se pregunta. Ruido de la medida (la misma cabeza
# escalada, movida o inclinada, con «Arreglar todo» como en el panel): escalarla o moverla no cambia el índice (menos
# de 1e-6); inclinarla 4° hacia delante o hacia atrás lo cambia hasta 0,031 en CHICO_REALISTA, CHICO_CARTOON y
# CABEZA_HUMANA_HOMBRE y más en las de ojos más grandes: 0,037 en CABEZA_3D_DEMO, 0,041 en CHICA_CARTOON y 0,060 en
# CABEZA_3D_C (hacia atrás; la D es vertical: cambia con la inclinación, el ojo no). La duda es más ancha que el ruido
# de las dos que quedan cerca del límite, así que inclinadas así no pasan de una respuesta a la otra sin dudar; el de
# CABEZA_3D_C no, pero queda lejos (0,30). El límite deja a CHICO_CARTOON fuera de la duda (0,054) y a
# CABEZA_HUMANA_HOMBRE dentro (-0,035, que sigue saliendo realista): de las dos, la de menos margen es la que pregunta.
SUGERIR_DUDA = 0.042


def indice_ojo(r_D, abertura_D):
    """Índice de ojo grande (``sugerir_plantilla``): 1 en el límite entre realista y cartoon; más, cartoon."""
    return math.sqrt((r_D / SUGERIR_OJO) * (abertura_D / SUGERIR_ABERTURA))


def sugerir_plantilla(radio_ojo, abertura, D):
    """Plantilla que parece la cabeza: ``{"plantilla", "r_D", "abertura_D", "indice", "dudosa"}`` o None sin ojo,
    sin abertura o sin D.

    Cartoon si el índice de ojo grande (``indice_ojo``: radio del ojo / D y ancho de la abertura del ojo vista de
    frente, de esquina a esquina, / D) es al menos 1; si no, realista. Es dudosa (mejor preguntar) si su logaritmo
    queda a menos de ``SUGERIR_DUDA`` de 0: más cerca del límite que el ruido de la medida.
    """
    if not radio_ojo or not abertura or not D or D <= 0.0:
        return None
    r_D, a_D = radio_ojo / D, abertura / D
    indice = indice_ojo(r_D, a_D)
    margen = math.log(indice)
    return {"plantilla": "cartoon" if margen >= 0.0 else "realista", "r_D": round(r_D, 3),
            "abertura_D": round(a_D, 3), "indice": round(indice, 3), "dudosa": abs(margen) < SUGERIR_DUDA}


def medidas(pos):
    """Distancias de referencia sacadas de las guías: D (ojo-boca), centro de la boca, ancho de boca."""
    y_boca = (pos["C_labio_sup"][1] + pos["C_labio_inf"][1]) / 2.0
    ojo = pos["L_ojo"]
    D = max(ojo[1] - y_boca, 1e-3)
    return {"D": D, "y_boca": y_boca, "z_boca": max(pos["C_labio_sup"][2], pos["C_labio_inf"][2]),
            "ancho_boca": abs(pos["L_comisura"][0]) * 2.0, "radio_ojo": max(
                abs(pos["L_parpado_sup"][1] - ojo[1]), abs(pos["L_parpado_inf"][1] - ojo[1]), 1e-3)}
