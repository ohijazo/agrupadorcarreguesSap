"""Rectificacio automatica dels avisos d'albara parcial.

Un albara parcial s'avisa per correu des de Gestio d'albarans
(`/api/albarans/<n>/notifica-parcial`, taula `albarans_notificats`). Si despres
es cancel·la i l'SGA en fa un de nou per a les mateixes comandes que ja les
serveix senceres, s'envia sol un correu que rectifica l'avis anterior.

Ho crida `scripts/rectificar_avisos_parcials.py` (timer de systemd cada 2
minuts). Nomes mira els avisos dels darrers dies i nomes escriu quan rectifica.
"""
from __future__ import annotations

import logging

import audit
import notificacions
from consultes_carregues import albarans_posteriors, parcial_albara

log = logging.getLogger("agrupacio")


def rectifica_pendents(dies: int = 7) -> dict:
    """{"revisats": n, "rectificats": n}."""
    import db

    pendents = db.fetch_all(
        "SELECT docentry, docnum, comandes, ts FROM albarans_notificats "
        "WHERE rectificat_ts IS NULL AND ts > NOW() - make_interval(days => %s)", (dies,))
    fets = 0
    for n in pendents:
        if not n["comandes"]:
            continue
        original = parcial_albara(n["docentry"])
        if original is None or not original["cancelat"]:
            continue
        # El mes nou de les mateixes comandes, no cancel·lat. Si encara es
        # parcial no es rectifica: es pot avisar des de la pantalla.
        nous = albarans_posteriors(n["docentry"], n["comandes"])
        nou = parcial_albara(nous[0]) if nous else None
        if nou is None or nou["cancelat"] or notificacions.productes_falta(nou):
            continue
        # Es reserva abans d'enviar: dues execucions alhora no envien dos correus.
        if not db.execute(
                "UPDATE albarans_notificats SET rectificat_docentry = %s, rectificat_docnum = %s, "
                "rectificat_ts = NOW() WHERE docentry = %s AND rectificat_ts IS NULL",
                (nou["docentry"], nou["docnum"], n["docentry"])):
            continue
        r = notificacions.enviar_rectificacio(n, nou)
        if not r["ok"]:
            log.error("No s'ha pogut enviar la rectificació de l'albarà %s: %s", n["docnum"], r["error"])
            db.execute(
                "UPDATE albarans_notificats SET rectificat_docentry = NULL, rectificat_docnum = NULL, "
                "rectificat_ts = NULL WHERE docentry = %s", (n["docentry"],))
            continue
        fets += 1
        audit.log("rectifica_albara_parcial", target=str(n["docnum"]),
                  detall={"docentry": n["docentry"], "nou": nou["docnum"], "destinatari": r["destinatari"]})
    return {"revisats": len(pendents), "rectificats": fets}
