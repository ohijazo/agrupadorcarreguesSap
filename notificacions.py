"""Correus de l'app per Microsoft Graph (App Registration amb Mail.Send).

El mateix mecanisme que el `mailer.py` de l'app de comandes
(P:\\preparacioComandesVenda, vegeu MAIL_SETUP.md alla): token de
client_credentials i `POST /users/{remitent}/sendMail`. Les credencials MAIL_*
les hereta app.py del .env d'aquella app (KAIS_APP_PATH).

Ara nomes hi ha l'avis d'albara parcial (Gestio d'albarans): l'albara s'ha fet
pero no serveix tota la comanda.
"""
from __future__ import annotations

import logging
import os
import re
import time
from datetime import datetime
from html import escape

import requests

log = logging.getLogger("agrupacio")

DESTINATARI_PARCIAL = "farinera@agrienergia.com"

_token = {"valor": None, "caduca": 0.0}


def destinatari_parcial() -> str:
    return (os.environ.get("ALBARANS_PARCIAL_MAIL_TO") or DESTINATARI_PARCIAL).strip()


def _token_graph() -> str:
    """Token de Graph, guardat fins un minut abans que caduqui."""
    if _token["valor"] and time.time() < _token["caduca"] - 60:
        return _token["valor"]
    tenant = os.environ.get("MAIL_TENANT_ID", "")
    client_id = os.environ.get("MAIL_CLIENT_ID", "")
    secret = os.environ.get("MAIL_CLIENT_SECRET", "")
    if not (tenant and client_id and secret):
        raise ValueError("El correu no està configurat (falten les credencials MAIL_* al servidor).")
    r = requests.post(
        f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
        data={"client_id": client_id, "client_secret": secret,
              "scope": "https://graph.microsoft.com/.default",
              "grant_type": "client_credentials"},
        timeout=15,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Microsoft ha rebutjat l'autenticació del correu (HTTP {r.status_code}).")
    dades = r.json()
    _token["valor"] = dades["access_token"]
    _token["caduca"] = time.time() + dades.get("expires_in", 3600)
    return _token["valor"]


def _adreces(text: str) -> list[dict]:
    return [{"emailAddress": {"address": p.strip()}}
            for p in re.split(r"[,;]", text or "") if p.strip()]


def _envia(destinatari: str, assumpte: str, html: str) -> dict:
    """{"ok": True} o {"ok": False, "error": ...}. No llença mai."""
    remitent = os.environ.get("MAIL_FROM_EMAIL", "").strip()
    if not remitent:
        return {"ok": False, "error": "El correu no està configurat (falta MAIL_FROM_EMAIL al servidor)."}
    try:
        token = _token_graph()
        r = requests.post(
            f"https://graph.microsoft.com/v1.0/users/{remitent}/sendMail",
            json={"message": {"subject": assumpte,
                              "body": {"contentType": "HTML", "content": html},
                              "toRecipients": _adreces(destinatari)},
                  "saveToSentItems": True},
            headers={"Authorization": f"Bearer {token}"},
            timeout=20,
        )
    except (ValueError, RuntimeError) as e:
        log.error("Correu: %s", e)
        return {"ok": False, "error": str(e)}
    except requests.RequestException as e:
        log.error("Correu: error de connexió amb Microsoft: %s", e)
        return {"ok": False, "error": "No s'ha pogut connectar amb el servidor de correu."}
    if r.status_code in (200, 202):
        return {"ok": True}
    log.error("Graph sendMail HTTP %s: %s", r.status_code, r.text[:500])
    return {"ok": False, "error": f"El servidor de correu ha rebutjat l'enviament (HTTP {r.status_code})."}


def _num(x: float) -> str:
    """1.234,5 (format català, sense decimals si es sencer)."""
    s = f"{x:,.1f}".rstrip("0").rstrip(".")
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def productes_falta(albara: dict) -> list[dict]:
    """El que falta, sense els palets: a farinera@ no li cal saber-ho."""
    return [f for f in albara.get("falta") or [] if not f.get("palet")]


def text_falta(f: dict) -> str:
    """"12 sacs (300 kg)", "450 kg" o "2 unitats" (com l'avis de la pantalla)."""
    if f.get("sacs") is not None:
        return f"{_num(f['sacs'])} sacs ({_num(f['kg'])} kg)"
    if f.get("kg") is not None:
        return f"{_num(f['kg'])} kg"
    u = f.get("unitats") or 0
    return f"{_num(u)} {'unitat' if u == 1 else 'unitats'}"


def _cos_parcial(a: dict, enviat_per: str) -> str:
    trasllat = a.get("tipus") == "trasllat"
    doc = "trasllat" if trasllat else "albarà"
    base = "sol·licitud de trasllat" if trasllat else "comanda"
    falta = productes_falta(a)
    comandes = sorted({str(f["comanda"]) for f in falta if f.get("comanda")})
    files = "".join(
        f"<tr><td style='padding:4px 8px;border-bottom:1px solid #e2e8f0'>{escape(f.get('art_codi', ''))}</td>"
        f"<td style='padding:4px 8px;border-bottom:1px solid #e2e8f0'>{escape(f.get('art_descrip', ''))}</td>"
        f"<td style='padding:4px 8px;border-bottom:1px solid #e2e8f0;text-align:right'>{escape(text_falta(f))}</td></tr>"
        for f in falta)
    dades = [
        (doc.capitalize(), str(a["docnum"])),
        ("Data", a.get("data") or ""),
        ("Client" if not trasllat else "Destí", f"{a.get('cli_nom') or ''} ({a.get('cli_codi') or ''})"),
        ("Càrrega", f"#{a['carrega']}" if a.get("carrega") is not None else "—"),
        (base.capitalize(), ", ".join(comandes) or "—"),
    ]
    taula_dades = "".join(
        f"<tr><td style='padding:2px 12px 2px 0;color:#4a5568'>{escape(k)}</td>"
        f"<td style='padding:2px 0;font-weight:600'>{escape(v)}</td></tr>" for k, v in dades)
    return f"""<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#1a202c">
<p>S'ha fet el {escape(doc)} <b>{escape(str(a['docnum']))}</b>, però <b>no serveix tota la {escape(base)}</b>.
Hi falten aquests productes:</p>
<table style="border-collapse:collapse;margin:8px 0 16px">{taula_dades}</table>
<table style="border-collapse:collapse">
<tr style="background:#feebc8"><th style="padding:4px 8px;text-align:left">Article</th>
<th style="padding:4px 8px;text-align:left">Descripció</th><th style="padding:4px 8px;text-align:right">Falta</th></tr>
{files}</table>
<p style="color:#718096;font-size:12px;margin-top:16px">Avís enviat per {escape(enviat_per)} el
{datetime.now():%d/%m/%Y a les %H:%M} des de Gestió d'albarans (Agrupació de càrregues).</p>
</div>"""


def enviar_albara_parcial(albara: dict, enviat_per: str) -> dict:
    """Avis que `albara` (dict de `dades.sql.albarans`, amb `falta`) no serveix
    tota la comanda. Torna {"ok", "destinatari"} o {"ok": False, "error"}."""
    desti = destinatari_parcial()
    doc = "Trasllat" if albara.get("tipus") == "trasllat" else "Albarà"
    carrega = f" (càrrega #{albara['carrega']})" if albara.get("carrega") is not None else ""
    assumpte = f"{doc} parcial {albara['docnum']} – {albara.get('cli_nom') or albara.get('cli_codi') or ''}{carrega}"
    r = _envia(desti, assumpte, _cos_parcial(albara, enviat_per))
    if r["ok"]:
        log.info("Avís d'albarà parcial %s enviat a %s per %s", albara["docnum"], desti, enviat_per)
        return {"ok": True, "destinatari": desti}
    return r


def enviar_rectificacio(anterior: dict, nou: dict) -> dict:
    """Avis que rectifica el d'un albara parcial: `anterior` (fila
    d'`albarans_notificats`: docnum, ts, comandes) s'ha cancel·lat i `nou`
    (dict de `dades.sql.albarans`) serveix tota la comanda. Mateix retorn que
    `enviar_albara_parcial`."""
    desti = destinatari_parcial()
    trasllat = nou.get("tipus") == "trasllat"
    doc = "trasllat" if trasllat else "albarà"
    base = "sol·licitud de trasllat" if trasllat else "comanda"
    client = nou.get("cli_nom") or nou.get("cli_codi") or ""
    carrega = f" (càrrega #{nou['carrega']})" if nou.get("carrega") is not None else ""
    assumpte = (f"{doc.capitalize()} complet {nou['docnum']} – {client}{carrega}"
                f" · rectifica l'avís de l'{doc} {anterior['docnum']}")
    if trasllat:
        assumpte = assumpte.replace("l'trasllat", "el trasllat")
    quan = anterior["ts"].astimezone().strftime("%d/%m/%Y a les %H:%M") if anterior.get("ts") else ""
    comandes = ", ".join(str(c) for c in anterior.get("comandes") or []) or "—"
    dades = [
        (f"{doc.capitalize()} nou", str(nou["docnum"])),
        ("Data", nou.get("data") or ""),
        ("Client" if not trasllat else "Destí", f"{client} ({nou.get('cli_codi') or ''})"),
        ("Càrrega", f"#{nou['carrega']}" if nou.get("carrega") is not None else "—"),
        (base.capitalize(), comandes),
        (f"{doc.capitalize()} anterior (cancel·lat)", str(anterior["docnum"])),
    ]
    taula = "".join(
        f"<tr><td style='padding:2px 12px 2px 0;color:#4a5568'>{escape(k)}</td>"
        f"<td style='padding:2px 0;font-weight:600'>{escape(v)}</td></tr>" for k, v in dades)
    cos = f"""<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#1a202c">
<p style="background:#c6f6d5;padding:8px 12px;border-radius:6px"><b>Rectificació:</b> ja no falta res.</p>
<p>L'{escape(doc)} <b>{escape(str(anterior['docnum']))}</b>, que es va avisar com a parcial{(' el ' + escape(quan)) if quan else ''},
s'ha cancel·lat. S'ha fet l'{escape(doc)} <b>{escape(str(nou['docnum']))}</b>, que <b>serveix tota la {escape(base)}</b>.
Aquest avís rectifica l'anterior.</p>
<table style="border-collapse:collapse;margin:8px 0 16px">{taula}</table>
<p style="color:#718096;font-size:12px;margin-top:16px">Avís automàtic de Gestió d'albarans
(Agrupació de càrregues), {datetime.now():%d/%m/%Y a les %H:%M}.</p>
</div>"""
    if trasllat:
        cos = cos.replace("L'trasllat", "El trasllat").replace("l'trasllat", "el trasllat")
    r = _envia(desti, assumpte, cos)
    if r["ok"]:
        log.info("Rectificació de l'avís de l'albarà %s enviada a %s (nou: %s)",
                 anterior["docnum"], desti, nou["docnum"])
        return {"ok": True, "destinatari": desti}
    return r
