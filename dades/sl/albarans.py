"""Albarans de venda de les carregues pel Service Layer. Contracte a
`dades/sql/albarans.py`; ha de retornar exactament el mateix
(`scripts/paritat_backends.py --funcio llistar_albarans_carregues`).

`CancelStatus` es l'equivalent de `ODLN.CANCELED`: csYes = 'Y',
csNo = 'N', csCancellation = 'C' (el document de cancel·lacio).
"""
from __future__ import annotations

from datetime import date, timedelta

from sl_lectura import odata as od
from sl_lectura.client import client

ALBARANS = "DeliveryNotes"
_CAMPS = ("DocEntry,DocNum,DocDate,CardCode,CardName,U_SEIOrdCargId,"
          "UserSign,DocumentStatus,CancelStatus")


def llistar_albarans_carregues(carregues: list[int]) -> list[dict]:
    ids = sorted({int(c) for c in carregues or []})
    if not ids:
        return []
    c = client()
    albarans: list[dict] = []
    for tros in od.trossos(ids):
        for d in c.tot(
            ALBARANS,
            select=_CAMPS,
            filtre=od.i(od.qualsevol_num("U_SEIOrdCargId", tros),
                        "CancelStatus ne 'csCancellation'"),
        ):
            albarans.append(_doc(d))
    return sorted(albarans, key=lambda a: (a["carrega"], a["docentry"]))


def llistar_albarans_dates(desde: date, fins: date, usuaris: list[int] | None) -> list[dict]:
    # PENDENT: els trasllats d'estoc (OWTR) nomes surten per SQL, que es el
    # backend d'aquesta funcio a produccio. `usuaris` None: tots els usuaris.
    if usuaris is not None:
        usuaris = sorted({int(u) for u in usuaris})
        if not usuaris:
            return []
    de, fi = od.data_hora(desde), od.data_hora(fins + timedelta(days=1))
    docs = client().tot(
        ALBARANS,
        select=_CAMPS,
        filtre=od.i(f"((DocDate ge {de} and DocDate lt {fi}) or "
                    f"(CreationDate ge {de} and CreationDate lt {fi}))",
                    *([od.qualsevol_num("UserSign", usuaris)] if usuaris is not None else []),
                    "U_SEIOrdCargId ne null",
                    "CancelStatus ne 'csCancellation'"),
    )
    # PENDENT: `parcial` i `falta` (albara que no serveix tota la comanda) nomes per SQL.
    albarans = [{**_doc(d), "parcial": False, "falta": []} for d in docs]
    return sorted(albarans, key=lambda a: (a["data"] or "", a["docentry"]), reverse=True)


def _doc(d: dict) -> dict:
    return {
        "docentry": int(d["DocEntry"]),
        "docnum": int(d["DocNum"]),
        "data": (d.get("DocDate") or "")[:10] or None,
        "carrega": int(d["U_SEIOrdCargId"]),
        "cli_codi": (d.get("CardCode") or "").strip(),
        "cli_nom": (d.get("CardName") or "").strip(),
        "usuari": int(d["UserSign"]) if d.get("UserSign") is not None else None,
        "usuari_nom": "",   # PENDENT: el nom (OUSR.USER_CODE) nomes surt per SQL
        "creat": None,      # PENDENT: nomes per SQL
        "obert": d.get("DocumentStatus") == "bost_Open",
        "cancelat": d.get("CancelStatus") == "csYes",
        "tipus": "albara",
    }
