"""Comprobaciones de la malla de la cabeza y lectura de sus rasgos. No depende de Maya.

La parte de Maya (``malla_maya.datos``) reúne los números y los bordes abiertos; aquí se
deciden los avisos y se reconocen la boca (borde de los labios) y los párpados.
"""

import math
from collections import namedtuple

Resultado = namedtuple("Resultado", "clave estado valores arreglo")
BIEN, AVISO, ERROR = "bien", "aviso", "error"


def _r(clave, estado, arreglo=None, **valores):
    return Resultado(clave, estado, valores, arreglo)


# Un borde con menos puntos es un agujero de la malla, no un párpado ni la boca
MIN_PUNTOS_BORDE = 8
# Agujeros que se pueden tapar sin más: bordes sin reconocer de hasta tantos puntos
MAX_PUNTOS_AGUJERO = 30
# Un ojo con un radio mayor que esta parte del ancho de la cabeza no es creíble (lo normal es 0,07-0,10)
MAX_RADIO_OJO = 0.2
# Dientes o lengua más anchos que esta parte de la cabeza no son creíbles
MAX_PIEZA_BOCA = 0.6
# La comisura está hundida si el borde de la boca queda tan por detrás de la piel (en anchos de boca)
COMISURA_HUNDIDA = 0.15
# La boca está a la altura de los dientes si su borde llega a tan poco del hueco entre los incisivos (en D)
CERCA_DIENTES = 0.1
# Un borde que no llega a esa altura solo puede ser la boca si es al menos así de ancho (en D): una boca de verdad
# mide 0,5-0,7 D; un desgarro o un agujero pequeño, mucho menos
ANCHO_BOCA = 0.3

# --- sitio y giro de la cabeza, por su plano de simetría (``reparar.plano_propio``) ---
# vértices con pareja exacta en espejo para que la topología cuente como simétrica
SIMETRIA_MINIMA = 0.98
# girada o inclinada más que esto (grados): no se endereza sola, es un error
GIRO_MAXIMO = 10.0
# centrada y recta: su plano de simetría a menos de tanto de X = 0 (en anchos) y girado menos de tanto (grados). Solo
# así se propone «simetria» (cortar en X = 0 y reflejar), nunca para arreglar de paso una cabeza movida
CENTRADA_X = 0.02
CENTRADA_GIRO = 2.0
# ... y aunque lo esté, si llevarla a su plano le da más vértices con pareja exacta que esto (fracción), se centra
MEJORA_CENTRAR = 0.05
# unos ojos sin reconocer (``ojos_sueltos``) solo dicen hacia dónde mira la cara si quedan así de lejos del centro de
# la cabeza a lo hondo (en fondos de su caja): unos pendientes, a la altura de las orejas, no dicen nada
FONDO_OJOS = 0.2
# sin ojos, la cara mira hacia atrás si detrás del centro hay al menos tantos bordes grandes (párpados, boca) y delante
# ninguno
BORDES_DETRAS = 2
# vistos de lado, los ojos quedan en las cabezas de prueba 25-45° por encima de la horizontal que pasa por el centro de
# su caja (en medio, ELEVACION_OJOS), y la caja es más alta que honda (1,34-1,39 veces). Tumbada (girada unos 90° en X,
# como al traerla de un programa con la Z hacia arriba), los ojos salen por debajo de -20° (boca abajo) o por encima de
# 100° (boca arriba) y la caja, más honda que alta: no mira hacia +Z (el plano de simetría no lo ve: sigue siendo X = 0)
ELEVACION_OJOS = 35.0
ELEVACION_TUMBADA = (-20.0, 100.0)


def _medir(pts):
    n = float(len(pts))
    c = (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n)
    ancho = max(p[0] for p in pts) - min(p[0] for p in pts)
    alto = max(p[1] for p in pts) - min(p[1] for p in pts)
    return c, ancho, alto


def _rodea(pts, x, y):
    """El bucle, visto de frente, rodea el punto (x, y)."""
    dentro = False
    n = len(pts)
    for k in range(n):
        (xa, ya), (xb, yb) = pts[k][:2], pts[(k + 1) % n][:2]
        if (ya > y) != (yb > y) and x < xa + (y - ya) * (xb - xa) / (yb - ya):
            dentro = not dentro
    return dentro


def _frente(puntos, caja):
    """``(x, y) -> z`` de lo más adelantado de la cabeza cerca de la línea media a esa altura (o None)."""
    (x0, y0, _), (x1, y1, _) = caja
    paso = max((y1 - y0) / 60.0, 1e-6)
    franja = 0.08 * (x1 - x0)
    tabla = {}
    for x, y, z in puntos:
        if abs(x) <= franja:
            k = int(math.floor(y / paso))
            if z > tabla.get(k, -1e30):
                tabla[k] = z

    def z_en(y):
        k = int(math.floor(y / paso))
        zs = [tabla[j] for j in (k - 1, k, k + 1) if j in tabla]
        return max(zs) if zs else None
    return z_en


def reconocer_bordes(bordes, caja, ojos=None, puntos=None, y_dientes=None):
    """Reconoce entre los bordes abiertos la boca, los párpados y el cuello.

    ``bordes`` es una lista de listas de puntos (un bucle cada una).
    Devuelve ``{"boca": {...} | None, "parpados": {"L": {...}, "R": {...}}, "cuello": puntos | None,
    "agujeros": [puntos], "indices": {...}}``; ``indices`` dice la posición en ``bordes`` de cada cosa
    (``"boca"``, ``"cuello"``, ``"L"``, ``"R"`` y las listas ``"agujeros"`` y ``"protegidos"``). Los agujeros son
    los bordes pequeños que no son nada de lo anterior (mallas generadas o escaneadas suelen traerlos); no cuentan
    para la boca ni los párpados.

    Con ``puntos`` (los de la cabeza), la boca tiene que estar delante, en la cara: un agujero metido
    dentro de la cabeza no es el borde de los labios aunque esté a su altura.

    Con ``y_dientes`` (la altura del hueco entre los incisivos) y los ojos, la boca es el borde que llega a esa
    altura (con ``CERCA_DIENTES`` D de holgura) si lo hay y, si no, uno lejos de ella solo si es tan ancho como una
    boca (``ANCHO_BOCA``): un desgarro pequeño en la barbilla no es la boca. Los demás bordes del centro de la cara
    que llegan a esa altura (de al menos ``MIN_PUNTOS_BORDE`` puntos) no son agujeros que tapar, son
    ``"protegidos"`` (pueden ser la boca entreabierta).
    """
    (x0, y0, z0), (x1, y1, z1) = caja
    ancho = max(x1 - x0, 1e-6)
    zc = (z0 + z1) / 2.0
    salida = {"boca": None, "parpados": {}, "cuello": None, "agujeros": []}
    indices = {"agujeros": [], "protegidos": []}
    info = []
    for i, pts in enumerate(bordes):
        if len(pts) < 3:
            continue
        c, ancho_b, alto_b = _medir(pts)
        info.append((c, pts, ancho_b, alto_b, i))
    usados = []
    grandes = [b for b in info if len(b[1]) >= MIN_PUNTOS_BORDE]
    centrales = [b for b in grandes if abs(b[0][0]) < 0.06 * ancho]
    laterales = [b for b in grandes if abs(b[0][0]) >= 0.06 * ancho]
    # cuello: el central más bajo y que llega hacia atrás
    if centrales:
        cuello = min(centrales, key=lambda b: b[0][1])
        if min(p[2] for p in cuello[1]) < zc:
            salida["cuello"] = cuello[1]
            indices["cuello"] = cuello[4]
            usados.append(cuello)
            centrales = [b for b in centrales if b is not cuello]
    y_ojos = None
    if ojos:
        y_ojos = sum(c[1] for c, _ in ojos.values()) / len(ojos)
    # boca: el borde central más ancho por delante y por debajo de los ojos
    candidatas = [b for b in centrales if b[0][2] > zc and (y_ojos is None or b[0][1] < y_ojos)]
    if puntos is not None and candidatas:
        z_en = _frente(puntos, caja)
        fondo = max(z1 - z0, 1e-6)

        def delante(b):
            z_cara = z_en(b[0][1])
            return z_cara is None or max(p[2] for p in b[1]) >= z_cara - 0.12 * fondo
        candidatas = [b for b in candidatas if delante(b)]
    a_la_altura = None  # el borde llega a la altura de los dientes
    if y_dientes is not None and y_ojos is not None and y_ojos > y_dientes:
        holgura = CERCA_DIENTES * (y_ojos - y_dientes)

        def a_la_altura(b):
            return min(p[1] for p in b[1]) - holgura <= y_dientes <= max(p[1] for p in b[1]) + holgura
        candidatas = [b for b in candidatas if a_la_altura(b)] or \
            [b for b in candidatas if b[2] >= ANCHO_BOCA * (y_ojos - y_dientes)]
    if candidatas:
        elegido = max(candidatas, key=lambda b: (b[2], b[0][2]))
        usados.append(elegido)
        indices["boca"] = elegido[4]
        c, pts = elegido[0], elegido[1]
        izq = max(pts, key=lambda p: p[0])
        der = min(pts, key=lambda p: p[0])
        media = (izq[0] - der[0]) / 2.0
        medio = [p for p in pts if abs(p[0] - c[0]) < 0.2 * media] or pts
        arriba = max(medio, key=lambda p: p[1])
        abajo = min(medio, key=lambda p: p[1])
        salida["boca"] = {"izq": izq, "der": der, "arriba": arriba, "abajo": abajo,
                          "hueco": max(arriba[1] - abajo[1], 0.0)}
    # párpados: con el ojo conocido, el borde que lo rodea (centro cerca del ojo visto de frente, de un
    # tamaño parecido y el más ancho de esos); sin él, el borde lateral más adelantado a la altura de los ojos
    for lado in ("L", "R"):
        signo = 1.0 if lado == "L" else -1.0
        del_lado = [b for b in laterales if b[0][0] * signo > 0 and b[0][2] > zc]
        ojo = (ojos or {}).get(lado)
        if ojo is not None:
            (ox, oy, _), r = ojo
            cerca = [b for b in del_lado if math.hypot(b[0][0] - ox, b[0][1] - oy) < 1.2 * r
                     and b[2] >= 0.6 * r]
            # el que rodea el centro del ojo visto de frente (una raja en el pliegue del párpado puede ser igual
            # de ancha) y, entre esos, el más ancho: los agujeritos de la piel del párpado también quedan cerca
            elegido = max(cerca, key=lambda b: (_rodea(b[1], ox, oy), b[2],
                                                -math.hypot(b[0][0] - ox, b[0][1] - oy))) if cerca else None
        else:
            cerca = [b for b in del_lado if y_ojos is None or abs(b[0][1] - y_ojos) <= 0.15 * ancho]
            elegido = max(cerca, key=lambda b: b[0][2]) if cerca else None
        if elegido is None:
            continue
        usados.append(elegido)
        indices[lado] = elegido[4]
        c, pts = elegido[0], elegido[1]
        medio = [p for p in pts if abs(p[0] - c[0]) < 0.25 * elegido[2] / 2.0] or pts
        salida["parpados"][lado] = {"sup": max(medio, key=lambda p: p[1]),
                                    "inf": min(medio, key=lambda p: p[1]), "centro": c}
    for b in info:
        if any(b is u for u in usados):
            continue
        # uno con menos de MIN_PUNTOS_BORDE puntos no puede ser la boca: se tapa, que «Separar labios» no corta
        # por los bordes y lo dejaría abierto junto a la boca
        if (a_la_altura is not None and len(b[1]) >= MIN_PUNTOS_BORDE and abs(b[0][0]) < 0.06 * ancho
                and b[0][2] > zc and a_la_altura(b)):
            indices["protegidos"].append(b[4])
        elif len(b[1]) <= MAX_PUNTOS_AGUJERO:
            salida["agujeros"].append(b[1])
            indices["agujeros"].append(b[4])
    salida["indices"] = indices
    return salida


def revisar(datos):
    """Lista de ``Resultado`` para la malla descrita en ``datos``.

    Claves de ``datos``: es_malla, caras, ngons, historial, congelada, pivote_origen, caja,
    simetria (0..1), bordes (reconocidos), ojos ({lado: (centro, radio)}). Si están: normales_bloqueadas,
    aristas_duras, no_manifold, boca_interior, uv_no_manifold, ojos_holgura ({lado: radios}), ojos_espejo
    (radios), cuencas ({lado: (hueco en radios, hecha)}), ojos_tapados ({lado: caras de piel sobre el ojo}) e
    y_dientes (altura del hueco entre los incisivos).

    Auditoría del modelo (si están): datos_viejos ({"faltan": [piezas], "guias_fuera": n}), formas_sobrantes
    ({malla: n}), sin_congelar ([nodos]), piezas ({pieza: caja}, de todas las piezas menos la cabeza),
    comisura_hundida (anchos de boca) y restos ([mallas]).
    """
    res = []
    viejos = datos.get("datos_viejos") or {}
    if viejos.get("faltan") or viejos.get("guias_fuera"):
        res.append(_r("chk_datos_viejos", AVISO, "reiniciar", lista=", ".join(viejos.get("faltan") or []) or "-",
                      n=viejos.get("guias_fuera", 0)))
    if not datos.get("es_malla"):
        return [_r("chk_malla", ERROR)] + res
    res.append(_r("chk_historial", AVISO, "historial") if datos.get("historial") else _r("chk_historial", BIEN))
    sobrantes = datos.get("formas_sobrantes") or {}
    if "formas_sobrantes" in datos:
        res.append(_r("chk_formas", BIEN) if not sobrantes
                   else _r("chk_formas", AVISO, "formas", lista=", ".join(sorted(sobrantes)),
                           n=sum(sobrantes.values())))
    sin_congelar = datos.get("sin_congelar")
    if sin_congelar is None:
        res.append(_r("chk_congelada", BIEN) if datos.get("congelada") else _r("chk_congelada", AVISO, "congelar"))
    elif not sin_congelar and datos.get("congelada", True):
        res.append(_r("chk_congelada", BIEN))
    else:
        res.append(_r("chk_piezas_congeladas", AVISO, "congelar", lista=", ".join(sin_congelar)))
    res.append(_r("chk_pivote", BIEN) if datos.get("pivote_origen") else _r("chk_pivote", AVISO, "pivote"))

    (x0, y0, z0), (x1, y1, z1) = datos["caja"]
    alto, ancho = y1 - y0, x1 - x0
    centro_x = (x0 + x1) / 2.0
    sitio = estado_plano(datos)
    plano = datos.get("plano") or {}
    if sitio in (None, "dudosa"):  # sin plano propio, por su caja
        res.append(_r("chk_centrada", BIEN) if abs(centro_x) < CENTRADA_X * ancho
                   else _r("chk_centrada", AVISO, None, x=round(centro_x, 2), grados=0.0))
    elif sitio == "centrada":
        res.append(_r("chk_centrada", BIEN))
    else:  # movida o girada: «centrar» la lleva a su sitio con todas sus piezas, sin cambiar su forma
        res.append(_r("chk_centrada", AVISO, "centrar" if sitio == "centrar" else None, x=round(plano["x"], 2),
                      grados=round(plano["giro"], 1)))
    res.append(_r("chk_escala", BIEN, alto=round(alto, 1)) if 8.0 <= alto <= 90.0
               else _r("chk_escala", AVISO, "escala", alto=round(alto, 1)))
    # con hombros o brazos y un torso debajo: la cabeza va unida al cuerpo (escalarla, sus proporciones y el rig
    # serían los de todo el cuerpo)
    if datos.get("cuerpo"):
        res.append(_r("chk_cuerpo", ERROR, alto=round(alto, 1)))
    if datos.get("otras_cabezas"):  # si la que se usa no está en el centro, puede que la buena sea la otra
        otra = {"cabeza": datos.get("nombre_cabeza", ""), "lista": ", ".join(datos["otras_cabezas"])}
        # (movida tan poco que no se nota, se centra igual: «centrar» por tener más parejas en su plano, ``mejor``)
        if sitio == "girada" or (sitio == "centrar" and _movida(datos)) or abs(centro_x) >= CENTRADA_X * ancho:
            res.append(_r("chk_otra_cabeza", ERROR, **otra))
        else:
            res.append(_r("chk_otra_cabeza", AVISO, **otra))

    res += _medidas(datos)
    ojos = datos.get("ojos") or {}
    zc = (z0 + z1) / 2.0
    if not ojos:
        res.append(_r("chk_ojos", AVISO))
        mira = _mira_sin_ojos(datos, sitio)
        if mira is not None:
            res.append(_r("chk_orientacion", ERROR, grados=mira))
    else:
        delante = all(c[2] > zc for c, _ in ojos.values())
        tumbada = _tumbada(ojos, datos["caja"]) if sitio != "girada" else None
        if delante and sitio != "girada" and tumbada is None:
            res.append(_r("chk_orientacion", BIEN))
        else:
            res.append(_r("chk_orientacion", ERROR, grados=tumbada if tumbada is not None
                          else round(plano["giro"]) if delante else _angulo_frente(ojos, datos["caja"])))
        res.append(_r("chk_ojos", BIEN, n=len(ojos)))
        tapados = [lado for lado, n in (datos.get("ojos_tapados") or {}).items() if n]
        if tapados:
            res.append(_r("chk_ojos_tapados", AVISO, "abrir_ojos"))
        holgura = datos.get("ojos_holgura") or {}
        if holgura:
            peor = min(holgura.values())
            res.append(_r("chk_ojos_dentro", BIEN) if peor >= 0.995
                       else _r("chk_ojos_dentro", AVISO, "ojos", pct=int(round((1.0 - peor) * 100))))
        if datos.get("ojos_espejo") is not None:
            res.append(_r("chk_ojos_espejo", BIEN) if datos["ojos_espejo"] <= 0.02
                       else _r("chk_ojos_espejo", AVISO, "ojos"))
        cuencas = datos.get("cuencas") or {}
        if cuencas:
            abiertas = [lado for lado, (hueco, hecha) in cuencas.items() if hueco > 1.03 and not hecha]
            res.append(_r("chk_cuencas", BIEN) if not abiertas else _r("chk_cuencas", AVISO, "ojos"))
        # sin el borde del párpado, los párpados se colocan por proporciones y el rig no sabe por dónde cerrar
        if "bordes" in datos and "parpados" in (datos.get("bordes") or {}):
            sin = [lado for lado in sorted(ojos) if lado not in datos["bordes"]["parpados"]]
            res.append(_r("chk_parpados", BIEN) if not sin
                       else _r("chk_parpados", AVISO, None, lados=", ".join(sin)))

    sim = datos.get("simetria", 0.0)
    if sitio in ("centrar", "girada"):  # movida o girada: la simetría que cuenta es la de su plano
        sim = plano["simetria"]
    # «simetria» corta en X = 0: solo con la cabeza centrada y recta (si no, se centra antes). Si su forma no se
    # refleja en ningún plano («dudosa»), por su caja y la línea de sus ojos (o de unos sin reconocer)
    if sitio == "dudosa":
        giro = _giro_ojos(ojos or datos.get("ojos_sueltos"))
        recta = abs(centro_x) < CENTRADA_X * ancho and (giro is None or giro < CENTRADA_GIRO)
    else:
        recta = sitio in (None, "centrada")
    arreglo = "simetria" if recta else None
    res.append(_r("chk_simetria", BIEN, pct=round(sim * 100, 1)) if sim >= SIMETRIA_MINIMA
               else _r("chk_simetria", AVISO, arreglo, pct=round(sim * 100, 1)))
    caras = datos.get("caras", 0)
    res.append(_r("chk_densidad", BIEN, caras=caras) if 2000 <= caras <= 40000
               else _r("chk_densidad", AVISO, caras=caras))
    ngons = datos.get("ngons", 0)
    res.append(_r("chk_ngons", BIEN) if not ngons else _r("chk_ngons", AVISO, n=ngons))
    bloqueadas, duras = datos.get("normales_bloqueadas", 0), datos.get("aristas_duras", 0)
    res.append(_r("chk_normales", BIEN) if not bloqueadas and not duras
               else _r("chk_normales", AVISO, "normales", bloqueadas=bloqueadas, duras=duras))

    bordes = datos.get("bordes") or {}
    agujeros, raras = len(bordes.get("agujeros") or []), datos.get("no_manifold", 0)
    res.append(_r("chk_agujeros", BIEN) if not agujeros and not raras
               else _r("chk_agujeros", AVISO, "agujeros", n=agujeros, m=raras))
    uv_malas = datos.get("uv_no_manifold", 0)
    res.append(_r("chk_uv", BIEN) if not uv_malas else _r("chk_uv", AVISO, "uv", n=uv_malas))
    boca = bordes.get("boca")
    if boca:
        res.append(_r("chk_boca_entreabierta", BIEN, hueco=round(boca["hueco"], 2)))
        res.append(_r("chk_boca_interior", BIEN) if datos.get("boca_interior")
                   else _r("chk_boca_interior", AVISO, "boca"))
        hundida = datos.get("comisura_hundida")
        if hundida is not None and hundida > COMISURA_HUNDIDA:
            res.append(_r("chk_comisura", AVISO))
        lejos = _boca_lejos_de_los_dientes(boca, datos.get("y_dientes"), ojos)
        if lejos:
            res.append(_r("chk_boca_dientes", AVISO, None, d=round(lejos, 2)))
    else:  # sin borde de los labios: la piel pasa de un labio al otro
        res.append(_r("chk_labios", AVISO, "labios"))
    restos = datos.get("restos")
    if restos is not None:
        res.append(_r("chk_restos", BIEN) if not restos else _r("chk_restos", AVISO, None, lista=", ".join(restos)))
    return res


def estado_plano(datos):
    """Dónde está la cabeza según su plano de simetría (``datos["plano"]``, de ``reparar.plano_propio``):
    ``"centrada"``; ``"centrar"`` (movida, o girada o inclinada hasta GIRO_MAXIMO: «centrar» la lleva a su sitio sin
    cambiar su forma); ``"girada"`` (más girada o inclinada); ``"dudosa"`` (no hay un plano en el que su forma se
    refleje); None sin plano (``malla_maya.datos`` solo lo busca si su topología no es simétrica en X = 0)."""
    plano = datos.get("plano")
    if not plano:
        return None
    if not plano.get("fiable", True):
        return "dudosa"
    if plano["giro"] > GIRO_MAXIMO:
        return "girada"
    mejor = plano["simetria"] - datos.get("simetria", 0.0) >= MEJORA_CENTRAR
    return "centrar" if _movida(datos) or mejor else "centrada"


def _movida(datos):
    """Su plano de simetría (``datos["plano"]``) queda a ``CENTRADA_X`` anchos o más de X = 0 o girado
    ``CENTRADA_GIRO`` grados o más."""
    plano = datos["plano"]
    (x0, _, _), (x1, _, _) = datos["caja"]
    return abs(plano["x"]) >= CENTRADA_X * max(x1 - x0, 1e-6) or plano["giro"] >= CENTRADA_GIRO


def _giro_ojos(ojos):
    """Lo que se aparta de X la línea entre los dos ojos (grados), o None sin los dos."""
    if not ojos or "L" not in ojos or "R" not in ojos:
        return None
    (cl, _), (cr, _) = ojos["L"], ojos["R"]
    d = (cl[0] - cr[0], cl[1] - cr[1], cl[2] - cr[2])
    largo = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
    return math.degrees(math.acos(max(-1.0, min(1.0, abs(d[0]) / largo)))) if largo > 1e-12 else None


def _angulo_frente(ojos, caja):
    """Hacia dónde mira la cara por sus ojos, visto desde arriba: grados desde +Z (0 de frente, 90 de lado, 180 de
    espaldas)."""
    (x0, _, z0), (x1, _, z1) = caja
    mx = sum(c[0] for c, _ in ojos.values()) / len(ojos) - (x0 + x1) / 2.0
    mz = sum(c[2] for c, _ in ojos.values()) / len(ojos) - (z0 + z1) / 2.0
    return int(round(math.degrees(math.atan2(abs(mx), mz))))


def _tumbada(ojos, caja):
    """Cuánto se aparta la cara de +Z (grados, por la altura de sus ojos ``{lado: (centro, radio)}`` vista de lado) si
    la cabeza parece tumbada: los ojos fuera de ``ELEVACION_TUMBADA`` y la caja más honda que alta. Si no, None."""
    (_, y0, z0), (_, y1, z1) = caja
    if y1 - y0 >= z1 - z0:
        return None
    my = sum(c[1] for c, _ in ojos.values()) / len(ojos) - (y0 + y1) / 2.0
    mz = sum(c[2] for c, _ in ojos.values()) / len(ojos) - (z0 + z1) / 2.0
    elevacion = math.degrees(math.atan2(my, mz))
    if ELEVACION_TUMBADA[0] <= elevacion <= ELEVACION_TUMBADA[1]:
        return None
    return int(round(abs(elevacion - ELEVACION_OJOS)))


def _mira_sin_ojos(datos, sitio):
    """Sin ojos reconocidos: cuánto se aparta la cara de +Z (grados) si se sabe que no mira hacia allí, o None. Por su
    plano (``sitio`` ``"girada"``), por unos ojos sin reconocer (``ojos_sueltos``: la cabeza girada no deja reconocerlos)
    que quedan detrás o la dejan tumbada (``_tumbada``) o por los bordes grandes (párpados, boca: ``bordes_lados``,
    ``(delante, detrás)``) si están todos detrás.

    Con su plano («centrada» o «centrar»), lo girada que está lo dice el plano y los ojos sueltos solo si mira hacia
    delante o hacia atrás: inclinada, el centro de su caja ya no está en su plano (CHICA_CARTOON inclinada 8° en Z: los
    ojos quedan 2,2 cm a un lado del centro de la caja, como si mirase 26° de lado)."""
    if sitio == "girada":
        return round(datos["plano"]["giro"])
    (x0, y0, z0), (x1, y1, z1) = datos["caja"]
    sueltos = datos.get("ojos_sueltos") or {}
    if len(sueltos) == 2:
        tumbada = _tumbada(sueltos, datos["caja"])
        if tumbada is not None:
            return tumbada
        mz = sum(c[2] for c, _ in sueltos.values()) / 2.0 - (z0 + z1) / 2.0
        if abs(mz) >= FONDO_OJOS * max(z1 - z0, 1e-6):
            if sitio in ("centrada", "centrar"):
                return 180 - round(datos["plano"]["giro"]) if mz < 0 else None
            angulo = _angulo_frente(sueltos, datos["caja"])
            return angulo if angulo > GIRO_MAXIMO else None
        return None
    delante, detras = datos.get("bordes_lados") or (0, 0)
    if detras >= BORDES_DETRAS and not delante:
        return 180
    return None


def _boca_lejos_de_los_dientes(boca, y_dientes, ojos):
    """Cuánto queda el borde de la boca (en D) de la altura del hueco entre los incisivos, si es más de
    ``CERCA_DIENTES``; si no, o si no se sabe, None."""
    if y_dientes is None or not ojos:
        return None
    D = sum(c[1] for c, _ in ojos.values()) / len(ojos) - y_dientes
    if D <= 0.0:
        return None
    arriba, abajo = max(boca["arriba"][1], boca["abajo"][1]), min(boca["arriba"][1], boca["abajo"][1])
    lejos = max(y_dientes - arriba, abajo - y_dientes, 0.0) / D
    return lejos if lejos > CERCA_DIENTES else None


def _dentro_de(c, caja, holgura=0.1):
    (x0, y0, z0), (x1, y1, z1) = caja
    h = holgura * max(x1 - x0, y1 - y0, z1 - z0)
    return x0 - h <= c[0] <= x1 + h and y0 - h <= c[1] <= y1 + h and z0 - h <= c[2] <= z1 + h


def _medidas(datos):
    """Que los ojos, los dientes y la lengua midan lo que puede medir una pieza de esta cabeza y estén en ella.

    Una pieza que mide de más (una forma oculta de otro tamaño, una copia sin escalar dentro de la misma malla)
    dispara todas las guías que salen de ella: es un error, no un aviso."""
    piezas = datos.get("piezas")
    if piezas is None:
        return []
    (x0, _, _), (x1, _, _) = datos["caja"]
    ancho = max(x1 - x0, 1e-6)
    # el lado de cada ojo, respecto a X = 0 o, con la cabeza movida o girada, a su plano de simetría
    plano = datos.get("plano") if estado_plano(datos) in ("centrar", "girada") else None

    def lado(c):
        if plano is None:
            return c[0]
        n, d = plano["normal"], plano["d"]
        return c[0] * n[0] + c[1] * n[1] + c[2] * n[2] - d
    malas = []
    for pieza, caja in sorted(piezas.items()):
        (a0, b0, c0), (a1, b1, c1) = caja
        centro = ((a0 + a1) / 2.0, (b0 + b1) / 2.0, (c0 + c1) / 2.0)
        mayor = max(a1 - a0, b1 - b0, c1 - c0)
        tope = 2 * MAX_RADIO_OJO if pieza.startswith("ojo") else MAX_PIEZA_BOCA
        if mayor > tope * ancho or not _dentro_de(centro, datos["caja"]):
            malas.append(pieza)
        elif pieza == "ojo_L" and lado(centro) < 0 or pieza == "ojo_R" and lado(centro) > 0:
            malas.append(pieza)
    if malas:
        return [_r("chk_medidas", ERROR, None, lista=", ".join(malas))]
    return [_r("chk_medidas", BIEN)]


# en qué orden se arreglan (lo de antes deja la malla lista para lo de después)
ORDEN_ARREGLOS = ("reiniciar", "formas", "historial", "congelar", "pivote", "centrar", "escala", "normales",
                  "abrir_ojos", "agujeros", "simetria", "ojos", "labios", "boca", "uv")


def pendientes(resultados):
    """Arreglos que proponen los resultados, en el orden en que hay que hacerlos."""
    hay = {r.arreglo for r in resultados if r.arreglo and r.estado != BIEN}
    return [a for a in ORDEN_ARREGLOS if a in hay]


def bloquea(resultados):
    return any(r.estado == ERROR for r in resultados)
