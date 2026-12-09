"""Los pesos de la cabeza, que el usuario puede haber pintado. No depende de Maya.

* ``espejar``: copia los de un lado al otro vértice a vértice, con las parejas de ``espejo.mapa`` sobre la malla en
  reposo (como el espejo de las formas). Con el rig hecho la cara deformada tiene los labios juntos (cerrar_labios), y
  buscar el punto más cercano sobre ella (``copySkinWeights``) daba a la comisura de un lado los pesos del labio
  contrario.
* ``sobre_otras_guias``: lleva lo pintado a un rig hecho con otras guías (Volver a guías, mover una guía y construir):
  los pesos iniciales de las guías nuevas y, encima, lo que se apartaba de los de las guías de antes.
"""

import math

# por debajo, no es pintado: lo que cambia un peso al guardarlo y leerlo, o al rehacer las cuentas
TOLERANCIA = 1e-7


def parejas_exactas(puntos, parejas, tolerancia):
    """Por cada vértice, si su pareja (``espejo.mapa``: el vértice más cercano al punto reflejado) es su espejo de
    verdad: el punto reflejado cae a menos de ``tolerancia`` de ella."""
    salida = []
    for p, j in zip(puntos, parejas):
        if j is None or j < 0:
            salida.append(False)
            continue
        q = puntos[j]
        salida.append(math.sqrt((q[0] + p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2) <= tolerancia)
    return salida


def _destino(x, desde, centro):
    """¿Está en el lado que recibe los pesos? Los del centro (``|x| <= centro``) no reciben."""
    return x < -centro if desde == "L" else x > centro


def espejar(tabla, puntos, parejas, exactas, espejo_de, desde="L", centro=0.0, cercanos=None):
    """Los pesos ``tabla`` (``{influencia: [peso por vértice]}``) con el lado ``desde`` (L: +X) copiado en el otro.

    Cada vértice del otro lado toma los de su pareja (``parejas``) con las influencias cambiadas de lado
    (``espejo_de``: L_ <-> R_; las del centro, las mismas). Los que no tienen pareja exacta (``exactas``) toman los de
    ``cercanos`` (la tabla que da el punto más cercano en la malla en reposo, si se tiene) o, sin ella, los de su
    pareja aproximada. Los del centro (``|x| <= centro``) y los del lado ``desde`` se quedan como están. Si la
    influencia espejo de una no está en la tabla, lo suyo se reparte entre las demás (cada vértice suma 1).

    Devuelve ``(tabla nueva, vértices que cambian, vértices sin pareja exacta en el lado que recibe)``."""
    n = len(puntos)
    salida = {inf: list(col) for inf, col in tabla.items()}
    cambiados, sin_pareja = [], []
    for i, p in enumerate(puntos):
        if not _destino(p[0], desde, centro):
            continue
        if exactas[i]:
            j = parejas[i]
            nuevos = {inf: tabla[espejo_de(inf)][j] if espejo_de(inf) in tabla else 0.0 for inf in tabla}
        else:
            sin_pareja.append(i)
            if cercanos is not None:
                nuevos = {inf: cercanos[inf][i] if inf in cercanos and len(cercanos[inf]) == n else 0.0
                          for inf in tabla}
            else:
                j = parejas[i]
                nuevos = {inf: tabla[espejo_de(inf)][j] if espejo_de(inf) in tabla else 0.0 for inf in tabla}
        total = sum(nuevos.values())
        if total <= 1e-9:
            continue  # nada que copiar: se queda como estaba
        cambia = False
        for inf, v in nuevos.items():
            v /= total
            if abs(v - tabla[inf][i]) > TOLERANCIA:
                cambia = True
            salida[inf][i] = v
        if cambia:
            cambiados.append(i)
    return salida, cambiados, sin_pareja


def mismas_guias(a, b, claves, tolerancia):
    """¿Están las guías ``claves`` en el mismo sitio en ``a`` y en ``b`` (a menos de ``tolerancia``)? Si a alguna le
    falta una, no."""
    for k in claves:
        if k not in a or k not in b:
            return False
        if math.sqrt(sum((a[k][c] - b[k][c]) ** 2 for c in range(3))) > tolerancia:
            return False
    return True


def sobre_otras_guias(guardados, viejos, nuevos, tolerancia=TOLERANCIA):
    """Los pesos ``guardados`` (los de un rig: sus pesos iniciales ``viejos``, con lo pintado y lo corregido encima)
    llevados a un rig cuyos pesos iniciales son ``nuevos`` (hecho con otras guías): los nuevos y, encima, lo que los
    guardados se apartaban de los viejos. Donde no se pintó nada quedan los nuevos tal cual; donde las guías no han
    cambiado (los viejos y los nuevos son iguales), lo guardado tal cual. Lo pintado en una influencia que el rig nuevo
    no tiene se pierde (el vértice se reparte entre las demás); las que solo tiene el rig nuevo salen de los nuevos.
    Ningún peso baja de 0 y cada vértice pintado suma 1.

    Las tres tablas son ``{influencia: [peso por vértice]}`` del mismo número de vértices. Devuelve ``(tabla,
    vértices pintados)``."""
    n = len(next(iter(nuevos.values()), []))
    cero = [0.0] * n
    salida = {inf: list(col) for inf, col in nuevos.items()}
    pintados = set()
    for inf in set(guardados) | set(viejos):
        g, v = guardados.get(inf, cero), viejos.get(inf, cero)
        destino = salida.get(inf)
        for i in range(n):
            d = g[i] - v[i]
            if abs(d) > tolerancia:
                pintados.add(i)
                if destino is not None:
                    destino[i] += d
    for i in pintados:
        valores = {inf: max(0.0, col[i]) for inf, col in salida.items()}
        total = sum(valores.values())
        if total <= 1e-9:  # todo lo que tenía era de influencias que ya no están: los nuevos
            valores = {inf: col[i] for inf, col in nuevos.items()}
            total = sum(valores.values()) or 1.0
        for inf, x in valores.items():
            salida[inf][i] = x / total
    return salida, sorted(pintados)
