"""Albarans de venda (ODLN) de les carregues, per SQL Server directe.

Contracte (el mateix a `dades/sl/albarans.py`): llista ordenada per carrega i
DocEntry, amb un dict per albara:

    docentry, docnum, data (YYYY-MM-DD), carrega, cli_codi, cli_nom,
    usuari (UserSign: 22/23 = SGA1/SGA2), usuari_nom (OUSR.USER_CODE),
    creat ("YYYY-MM-DD HH:MM"), obert, cancelat

`llistar_albarans_dates` i `llistar_albarans_granel_dates` hi afegeixen
`parcial`: l'albara (o el trasllat) no serveix tota la comanda (o la
sol·licitud de trasllat) d'on surt, i `falta`: quins articles i quant. Vegeu
`_marca_parcials`.

No hi surten els documents de cancel·lacio (CANCELED = 'C'): son el contrapunt
intern de SAP d'un albara cancel·lat, no un albara que s'hagi d'imprimir.

`llistar_albarans_dates` torna el mateix dict, pero ordenat per data i
DocEntry descendents (els mes nous primer).

`llistar_albarans_granel_dates` i `albarans_granel_propi` son per al rol
'granel' i nomes existeixen per SQL: amb `SAP_BACKEND=sl` el commutador avisa
al log i fa servir SQL igualment.
"""
from __future__ import annotations

import re
from datetime import date

from dades.sql.carregues import connectar
from dades.sql.pistolejat import OBJ_SOL_TRASLLAT, _creat

_TROS = 500


def llistar_albarans_carregues(carregues: list[int]) -> list[dict]:
    ids = sorted({int(c) for c in carregues or []})
    if not ids:
        return []
    albarans: list[dict] = []
    conn = connectar()
    try:
        for n in range(0, len(ids), _TROS):
            tros = ids[n:n + _TROS]
            ph = ",".join(["?"] * len(tros))
            for r in conn.execute(f"""
                SELECT o.DocEntry, o.DocNum, o.DocDate, o.U_SEIOrdCargId AS carrega,
                       RTRIM(o.CardCode) AS cli_codi, RTRIM(o.CardName) AS cli_nom,
                       o.UserSign, RTRIM(u.USER_CODE) AS usuari_nom, o.CreateDate, o.DocTime, o.DocStatus, o.CANCELED
                FROM   ODLN o WITH (NOLOCK)
            LEFT   JOIN OUSR u WITH (NOLOCK) ON u.USERID = o.UserSign
                WHERE  o.U_SEIOrdCargId IN ({ph})
                  AND  o.CANCELED <> 'C'
            """, *tros).fetchall():
                albarans.append(_fila(r))
    finally:
        conn.close()
    return sorted(albarans, key=lambda a: (a["carrega"], a["docentry"]))


_SQL_ALBARA = """
    SELECT o.DocEntry, o.DocNum, o.DocDate, o.U_SEIOrdCargId AS carrega,
           RTRIM(o.CardCode) AS cli_codi, RTRIM(o.CardName) AS cli_nom,
           o.UserSign, RTRIM(u.USER_CODE) AS usuari_nom, o.CreateDate, o.DocTime, o.DocStatus, o.CANCELED
    FROM   ODLN o WITH (NOLOCK)
    LEFT   JOIN OUSR u WITH (NOLOCK) ON u.USERID = o.UserSign
"""

# El "client" d'un trasllat es el magatzem de desti.
_SQL_TRASLLAT = """
    SELECT t.DocEntry, t.DocNum, t.DocDate, t.U_SEIOrdCargId AS carrega,
           RTRIM(t.ToWhsCode) AS cli_codi, RTRIM(w.WhsName) AS cli_nom,
           t.UserSign, RTRIM(u.USER_CODE) AS usuari_nom, t.CreateDate, t.DocTime, t.DocStatus, t.CANCELED
    FROM   OWTR t WITH (NOLOCK)
    LEFT   JOIN OUSR u WITH (NOLOCK) ON u.USERID = t.UserSign
    LEFT   JOIN OWHS w WITH (NOLOCK) ON w.WhsCode = t.ToWhsCode
"""


def llistar_albarans_dates(desde: date, fins: date, usuaris: list[int] | None) -> list[dict]:
    """Albarans amb carrega fets pels `usuaris` de SAP (els de l'SGA) amb
    DocDate o CreateDate entre `desde` i `fins`, tots dos inclosos. L'SGA en
    fa amb la data de l'endema (SGA2): sense CreateDate no sortirien a "Avui".
    `usuaris` None: els de qualsevol usuari (permis `tots_albarans`)."""
    if usuaris is None:
        filtre_o = filtre_t = ""
        params: list = []
    else:
        usuaris = sorted({int(u) for u in usuaris})
        if not usuaris:
            return []
        ph = ",".join(["?"] * len(usuaris))
        filtre_o, filtre_t = f"AND o.UserSign IN ({ph})", f"AND t.UserSign IN ({ph})"
        params = usuaris
    conn = connectar()
    try:
        files = conn.execute(f"""
            {_SQL_ALBARA}
            WHERE  ((o.DocDate >= ? AND o.DocDate <= ?)
                    OR (o.CreateDate >= ? AND o.CreateDate <= ?))
              {filtre_o}
              AND  o.U_SEIOrdCargId IS NOT NULL
              AND  o.CANCELED <> 'C'
        """, desde, fins, desde, fins, *params).fetchall()
        albarans = [_fila(r) for r in files]
        # Trasllats d'estoc (OWTR) que l'SGA fa en acabar de pistolejar una
        # sol·licitud de trasllat: fan d'albara d'una carrega cap a un altre
        # magatzem nostre. DocEntry NEGATIU: els d'OWTR i ODLN es repeteixen.
        # El "client" es el magatzem de desti.
        for r in conn.execute(f"""
            {_SQL_TRASLLAT}
            WHERE  ((t.DocDate >= ? AND t.DocDate <= ?)
                    OR (t.CreateDate >= ? AND t.CreateDate <= ?))
              {filtre_t}
              AND  t.U_SEIOrdCargId IS NOT NULL
              AND  t.CANCELED <> 'C'
        """, desde, fins, desde, fins, *params).fetchall():
            albarans.append(_fila_trasllat(r))
        _marca_parcials(conn, albarans)
        _marca_cancelats_sap(conn, albarans)
    finally:
        conn.close()
    return sorted(albarans, key=lambda a: (a["data"] or "", abs(a["docentry"])), reverse=True)


def parcial_albara(docentry: int) -> dict | None:
    """Un sol albara (o trasllat, DocEntry negatiu) amb `parcial` i `falta`,
    llegit ara de SAP, o None si no existeix. Per a l'avis per correu: el que
    falta es calcula aqui, no es el que diu el navegador."""
    conn = connectar()
    try:
        if docentry < 0:
            r = conn.execute(f"{_SQL_TRASLLAT} WHERE t.DocEntry = ?", -docentry).fetchone()
            a = _fila_trasllat(r) if r else None
        else:
            r = conn.execute(f"{_SQL_ALBARA} WHERE o.DocEntry = ?", docentry).fetchone()
            a = _fila(r) if r else None
        if a:
            _marca_parcials(conn, [a])
    finally:
        conn.close()
    return a


# --- Albarans de granel amb transport propi (rol 'granel') ------------------
# El mateix criteri que la pestanya "Albarans Granel (propi)" del tauler de
# Comandes pendents (P:\dashboard_ComandesPendents\02_sql\40_AlbaransGranelPropi.sql):
#   - almenys una linia d'un article "Es Granel" (propietat 5, QryGroup5);
#   - transportista efectiu d'Agri Energia: el de l'albara (U_SEITranportEf)
#     o, si es buit, el de la seva ordre de carrega ([@SEI_ORDENCARGA].U_SEITransp).
# No es filtra per usuari: els pot haver creat qualsevol usuari de SAP.
TRANSPORT_PROPI = ("006", "013", "014")   # Agri Energia: Volvo, Renault, Cisterna

_SQL_GRANEL_PROPI = f"""
    EXISTS (SELECT 1 FROM DLN1 l WITH (NOLOCK)
            JOIN   OITM i WITH (NOLOCK) ON i.ItemCode = l.ItemCode
            WHERE  l.DocEntry = o.DocEntry AND i.QryGroup5 = 'Y')
    AND COALESCE(NULLIF(o.U_SEITranportEf, ''), oc.U_SEITransp)
        IN ({",".join(f"'{c}'" for c in TRANSPORT_PROPI)})
"""


def albarans_posteriors(docentry: int, comandes: list[int]) -> list[int]:
    """Albarans (o trasllats, si `docentry` es negatiu) no cancel·lats de les
    `comandes` (DocNum de la comanda o de la sol·licitud de trasllat) fets
    despres de `docentry`, el mes nou primer. Per rectificar l'avis d'un
    albara parcial que s'ha cancel·lat i s'ha tornat a fer."""
    nums = sorted({int(c) for c in comandes or []})
    if not nums:
        return []
    trasllat = docentry < 0
    cap, lin, base, tipus = (("OWTR", "WTR1", "OWTQ", OBJ_SOL_TRASLLAT) if trasllat
                             else ("ODLN", "DLN1", "ORDR", 17))
    conn = connectar()
    try:
        files = conn.execute(f"""
            SELECT DISTINCT d.DocEntry
            FROM   {lin} l WITH (NOLOCK)
            JOIN   {cap} d WITH (NOLOCK) ON d.DocEntry = l.DocEntry
            JOIN   {base} c WITH (NOLOCK) ON c.DocEntry = l.BaseEntry
            WHERE  l.BaseType = {tipus} AND c.DocNum IN ({",".join(["?"] * len(nums))})
              AND  d.CANCELED = 'N' AND d.DocEntry > ?
            ORDER  BY d.DocEntry DESC
        """, *nums, abs(docentry)).fetchall()
    finally:
        conn.close()
    return [-int(r.DocEntry) if trasllat else int(r.DocEntry) for r in files]


def llistar_albarans_granel_dates(desde: date, fins: date) -> list[dict]:
    """Albarans de granel amb transport propi, fets per qualsevol usuari, amb
    DocDate o CreateDate entre `desde` i `fins`. Mateix dict que
    `llistar_albarans_dates`; `carrega` pot ser None (sense ordre de carrega)."""
    conn = connectar()
    try:
        files = conn.execute(f"""
            SELECT o.DocEntry, o.DocNum, o.DocDate, o.U_SEIOrdCargId AS carrega,
                   RTRIM(o.CardCode) AS cli_codi, RTRIM(o.CardName) AS cli_nom,
                   o.UserSign, RTRIM(u.USER_CODE) AS usuari_nom, o.CreateDate, o.DocTime, o.DocStatus, o.CANCELED
            FROM   ODLN o WITH (NOLOCK)
            LEFT   JOIN OUSR u WITH (NOLOCK) ON u.USERID = o.UserSign
            LEFT JOIN [@SEI_ORDENCARGA] oc WITH (NOLOCK) ON oc.DocEntry = o.U_SEIOrdCargId
            WHERE  ((o.DocDate >= ? AND o.DocDate <= ?)
                    OR (o.CreateDate >= ? AND o.CreateDate <= ?))
              AND  o.CANCELED <> 'C'
              AND  {_SQL_GRANEL_PROPI}
        """, desde, fins, desde, fins).fetchall()
        albarans = [_fila(r) for r in files]
        _marca_parcials(conn, albarans)
    finally:
        conn.close()
    return sorted(albarans, key=lambda a: (a["data"] or "", a["docentry"]), reverse=True)


def albarans_granel_propi(docentries: list[int]) -> set[int]:
    """Quins d'aquests DocEntry son albarans de granel amb transport propi. El
    rol 'granel' nomes pot imprimir aquests."""
    ids = sorted({int(d) for d in docentries or []})
    if not ids:
        return set()
    trobats: set[int] = set()
    conn = connectar()
    try:
        for n in range(0, len(ids), _TROS):
            tros = ids[n:n + _TROS]
            ph = ",".join(["?"] * len(tros))
            for r in conn.execute(f"""
                SELECT o.DocEntry
                FROM   ODLN o WITH (NOLOCK)
                LEFT JOIN [@SEI_ORDENCARGA] oc WITH (NOLOCK) ON oc.DocEntry = o.U_SEIOrdCargId
                WHERE  o.DocEntry IN ({ph})
                  AND  {_SQL_GRANEL_PROPI}
            """, *tros).fetchall():
                trobats.add(int(r.DocEntry))
    finally:
        conn.close()
    return trobats


# Albara parcial: alguna linia de la comanda d'on surt no la serveix sencera
# aquest albara (en serveix menys, o no hi es: s'ha deixat per a un altre
# albara o s'ha tancat sense servir). Per al trasllat, el mateix amb la
# sol·licitud de trasllat. Tolerancia per les quantitats amb decimals.
_SQL_PARCIALS = """
    SELECT b.DocEntry, RTRIM(r.ItemCode) AS art_codi, RTRIM(r.Dscription) AS art_descrip,
           COALESCE(NULLIF(RTRIM(r.unitMsr), ''), RTRIM(i.SalUnitMsr)) AS unitat,
           r.Quantity - s.servit AS falta, c.DocNum AS comanda
    FROM   (SELECT DISTINCT DocEntry, BaseEntry FROM {lin} WITH (NOLOCK)
            WHERE  BaseType = {tipus} AND DocEntry IN ({ph})) b
    JOIN   {base} r WITH (NOLOCK) ON r.DocEntry = b.BaseEntry
    JOIN   {cap_base} c WITH (NOLOCK) ON c.DocEntry = r.DocEntry
    LEFT   JOIN OITM i WITH (NOLOCK) ON i.ItemCode = r.ItemCode
    CROSS  APPLY (SELECT COALESCE(SUM(l.Quantity), 0) AS servit FROM {lin} l WITH (NOLOCK)
                  WHERE  l.DocEntry = b.DocEntry AND l.BaseType = {tipus}
                    AND  l.BaseEntry = r.DocEntry AND l.BaseLine = r.LineNum) s
    WHERE  r.Quantity > s.servit + 0.0001
    ORDER  BY b.DocEntry, r.LineNum
"""


def _marca_parcials(conn, albarans: list[dict]) -> None:
    """Hi posa `parcial` i `falta`: els articles de la comanda que aquest
    albara no serveix sencers, amb el que hi falta (vegeu `_quantitat_falta`)."""
    for a in albarans:
        a["parcial"] = False
        a["falta"] = []
    for tipus, lin, base, cap_base, base_type in (
            ("albara", "DLN1", "RDR1", "ORDR", 17),
            ("trasllat", "WTR1", "WTQ1", "OWTQ", OBJ_SOL_TRASLLAT)):
        per_doc = {abs(a["docentry"]): a for a in albarans if a["tipus"] == tipus}
        ids = sorted(per_doc)
        for n in range(0, len(ids), _TROS):
            tros = ids[n:n + _TROS]
            sql = _SQL_PARCIALS.format(lin=lin, base=base, cap_base=cap_base, tipus=base_type,
                                       ph=",".join(["?"] * len(tros)))
            for r in conn.execute(sql, *tros).fetchall():
                a = per_doc[int(r.DocEntry)]
                a["parcial"] = True
                a["falta"].append({"art_codi": r.art_codi or "",
                                   "art_descrip": (r.art_descrip or "").strip(),
                                   "comanda": int(r.comanda),
                                   "palet": _es_palet(r.unitat, r.art_descrip),
                                   **_quantitat_falta(float(r.falta), r.unitat)})


def _es_palet(unitat: str | None, descrip: str | None) -> bool:
    """El mateix criteri que el palet dels trasllats (`dades/sql/carregues.py`):
    per unitats i "PALET" a la descripcio. L'avis per correu no els compta."""
    return (unitat or "").strip().upper() == "UNI" and "PALET" in (descrip or "").upper()


def _quantitat_falta(quan: float, unitat: str | None) -> dict:
    """La quantitat de la linia es en kg, tret dels articles per unitats
    (palets: UNI). Unitat de sacs (S25 o S25KG, 25 kg per sac): {sacs, kg};
    kg o granel: {kg}; la resta: {unitats}."""
    u = (unitat or "").strip().upper()
    m = re.fullmatch(r"S(\d+(?:[.,]\d+)?)(?:KG)?", u)
    kg_sac = float(m.group(1).replace(",", ".")) if m else 0
    # Els sacs son sempre sencers: s'arrodoneix (com `_sacs_trasllat`). Menys
    # de mig sac no es un sac: llavors nomes els kg.
    sacs = int(round(quan / kg_sac)) if kg_sac > 0 else 0
    if sacs >= 1:
        # Els kg, dels sacs: que quadrin (40 sacs de 25 = 1.000 kg).
        return {"sacs": sacs, "kg": round(sacs * kg_sac, 2)}
    if kg_sac > 0:
        return {"kg": round(quan, 2)}
    if u in ("", "GRA", "KG", "KGS"):
        return {"kg": round(quan, 2)}
    return {"unitats": round(quan, 2)}


# El document de cancel·lacio (CANCELED = 'C') apunta l'original a les linies:
# BaseType = el tipus de l'original (15 albara, 67 trasllat).
_SQL_CANCELATS_SAP = """
    SELECT DISTINCT l.BaseEntry AS DocEntry, COALESCE(NULLIF(RTRIM(u.U_NAME), ''), RTRIM(u.USER_CODE)) AS nom
    FROM   {lin} l WITH (NOLOCK)
    JOIN   {cap} x WITH (NOLOCK) ON x.DocEntry = l.DocEntry AND x.CANCELED = 'C'
    LEFT   JOIN OUSR u WITH (NOLOCK) ON u.USERID = x.UserSign
    WHERE  l.BaseType = {tipus} AND l.BaseEntry IN ({ph})
"""


def _marca_cancelats_sap(conn, albarans: list[dict]) -> None:
    for tipus, cap, lin, base_type in (("albara", "ODLN", "DLN1", 15), ("trasllat", "OWTR", "WTR1", 67)):
        per_doc = {abs(a["docentry"]): a for a in albarans if a["tipus"] == tipus and a["cancelat"]}
        ids = sorted(per_doc)
        for n in range(0, len(ids), _TROS):
            tros = ids[n:n + _TROS]
            sql = _SQL_CANCELATS_SAP.format(cap=cap, lin=lin, tipus=base_type,
                                            ph=",".join(["?"] * len(tros)))
            for r in conn.execute(sql, *tros).fetchall():
                if r.nom:
                    per_doc[int(r.DocEntry)]["cancelat_sap"] = r.nom


def _fila_trasllat(r) -> dict:
    # DocEntry NEGATIU: els d'OWTR i ODLN es repeteixen.
    return {**_fila(r), "docentry": -int(r.DocEntry), "tipus": "trasllat"}


def _fila(r) -> dict:
    return {
        "docentry": int(r.DocEntry),
        "docnum": int(r.DocNum),
        "data": r.DocDate.strftime("%Y-%m-%d") if r.DocDate else None,
        "carrega": int(r.carrega) if r.carrega is not None else None,
        "cli_codi": r.cli_codi or "",
        "cli_nom": (r.cli_nom or "").strip(),
        "usuari": int(r.UserSign) if r.UserSign is not None else None,
        "usuari_nom": (getattr(r, "usuari_nom", None) or "").strip(),
        # Quan es va fer a SAP: "2026-11-25 03:51" (CreateDate + DocTime).
        "creat": _creat(getattr(r, "CreateDate", None), getattr(r, "DocTime", None)),
        "obert": r.DocStatus == "O",
        "cancelat": r.CANCELED == "Y",
        "tipus": "albara",
    }
