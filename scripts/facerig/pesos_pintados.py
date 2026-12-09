"""Los pesos de la cabeza, que el usuario puede haber pintado. No depende de Maya.

* ``espejar``: copia los de un lado al otro vértice a vértice, con las parejas de ``espejo.mapa`` sobre la malla en
  reposo (como el espejo de las formas). Con el rig hecho la cara deformada tiene los labios juntos (cerrar_labios), y
  buscar el punto más cercano sobre ella (``copySkinWeights``) daba a la comisura de un lado los pesos del labio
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
