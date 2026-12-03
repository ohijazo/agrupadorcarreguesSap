"""Tests de l'avis per correu d'un albara parcial
(`POST /api/albarans/<n>/notifica-parcial`) i del modul `notificacions`, sense
SAP, PostgreSQL ni Microsoft Graph: tot es substitueix per falsos.
"""
import contextlib
import os
import sys
import types
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

sys.modules.setdefault("motor", types.ModuleType("motor"))
_models = types.ModuleType("models")
class _Estat:
    value = "OK"
_models.Estat = _Estat
sys.modules.setdefault("models", _models)


def _albara(**kw):
    a = {"docentry": 225, "docnum": 26700225, "data": "2026-11-20", "carrega": 126,
         "cli_codi": "C1", "cli_nom": "DESCAMPS COS, ALBERT", "tipus": "albara",
         "parcial": True,
         "falta": [{"art_codi": "30560", "art_descrip": "FARINA Nº5F", "comanda": 26600452,
                    "sacs": 40.0, "kg": 1000.0},
                   {"art_codi": "01010", "art_descrip": "BASE PALET", "comanda": 26600452,
                    "palet": True, "unitats": 2.0}]}
    a.update(kw)
    return a


class _PG:
    """`db` fals: la taula albarans_notificats en un dict."""
    def __init__(self):
        self.notificats = {}

    def fetch_one(self, sql, params):
        n = self.notificats.get(params[0])
        return dict(n) if n else None

    def fetch_all(self, sql, params):
        return [{"docentry": d, **n} for d, n in self.notificats.items() if d in params[0]]

    def execute(self, sql, params):
        docentry, _docnum, enviat_per, _desti, comandes = params
        self.notificats.setdefault(docentry, {"enviat_per": enviat_per, "comandes": comandes,
                                              "ts": datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc)})
        return 1


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "false")
    import app as app_module
    import db
    app_module._rate_buckets.clear()
    app_module.app.config["CSRF_ENABLED"] = False

    @contextlib.contextmanager
    def bloqueig(doc_entry):
        yield
    monkeypatch.setattr(app_module, "_bloqueig_albara", bloqueig)
    monkeypatch.setattr(app_module.audit, "log", lambda *a, **k: None)
    pg = _PG()
    for nom in ("fetch_one", "fetch_all", "execute"):
        monkeypatch.setattr(db, nom, getattr(pg, nom))
    enviats = []

    def envia(albara, enviat_per):
        enviats.append((albara["docnum"], enviat_per))
        return {"ok": True, "destinatari": "farinera@agrienergia.com"}
    monkeypatch.setattr(app_module.notificacions, "enviar_albara_parcial", envia)
    monkeypatch.setattr(app_module, "parcial_albara", lambda n: _albara(docentry=n))
    with app_module.app.test_client() as c:
        yield c, app_module, pg, enviats
    app_module.app.config["CSRF_ENABLED"] = True


def _notifica(c, n=225):
    return c.post(f"/api/albarans/{n}/notifica-parcial")


def test_envia_una_sola_vegada(client):
    c, _, pg, enviats = client
    r = _notifica(c)
    assert r.status_code == 200
    assert r.get_json()["destinatari"] == "farinera@agrienergia.com"
    assert enviats == [(26700225, "?")]
    assert 225 in pg.notificats
    r = _notifica(c)
    assert r.status_code == 409
    assert "Ja es va notificar" in r.get_json()["error"]
    assert len(enviats) == 1


def test_no_parcial_no_envia(client, monkeypatch):
    c, app_module, pg, enviats = client
    monkeypatch.setattr(app_module, "parcial_albara", lambda n: _albara(parcial=False, falta=[]))
    assert _notifica(c).status_code == 409
    assert enviats == [] and pg.notificats == {}


def test_nomes_falten_palets_no_envia(client, monkeypatch):
    c, app_module, pg, enviats = client
    monkeypatch.setattr(app_module, "parcial_albara", lambda n: _albara(falta=[
        {"art_codi": "01010", "art_descrip": "BASE PALET", "comanda": 1, "palet": True, "unitats": 2.0}]))
    r = _notifica(c)
    assert r.status_code == 409 and "palets" in r.get_json()["error"]
    assert enviats == [] and pg.notificats == {}


def test_es_palet():
    from dades.sql.albarans import _es_palet
    assert _es_palet("UNI", "BASE PALET") and _es_palet("UNI", "PALET FUSTA EUROPEU 120X80")
    assert not _es_palet("S25", "FARINA PALET") and not _es_palet("UNI", "SAC BUIT")


def test_no_existeix(client, monkeypatch):
    c, app_module, _, enviats = client
    monkeypatch.setattr(app_module, "parcial_albara", lambda n: None)
    assert _notifica(c).status_code == 404
    assert enviats == []


def test_error_de_correu_no_desa(client, monkeypatch):
    c, app_module, pg, _ = client
    monkeypatch.setattr(app_module.notificacions, "enviar_albara_parcial",
                        lambda a, p: {"ok": False, "error": "HTTP 401"})
    r = _notifica(c)
    assert r.status_code == 503 and "HTTP 401" in r.get_json()["error"]
    assert pg.notificats == {}


def test_trasllat_amb_docentry_negatiu(client):
    c, _, pg, _ = client
    assert _notifica(c, n=-24).status_code == 200
    assert -24 in pg.notificats


def test_llista_marca_els_notificats(client, monkeypatch):
    c, app_module, pg, _ = client
    monkeypatch.setattr(app_module, "llistar_albarans_dates", lambda d, f, u: [
        {**_albara(), "usuari": 22, "obert": True, "cancelat": False},
        {**_albara(docentry=226, docnum=26700226), "usuari": 22, "obert": True, "cancelat": False}])
    _notifica(c)
    j = c.get("/api/albarans?desde=2026-11-20&fins=2026-11-20").get_json()
    per = {a["docentry"]: a.get("notificat_per") for a in j["albarans"]}
    assert per == {225: "?", 226: None}
    assert j["albarans"][0]["notificat_ts"]


# --- Modul notificacions -------------------------------------------------
def test_text_falta():
    import notificacions as n
    assert n.text_falta({"sacs": 39.9, "kg": 998.0}) == "39,9 sacs (998 kg)"
    assert n.text_falta({"kg": 1250.0}) == "1.250 kg"
    assert n.text_falta({"unitats": 1.0}) == "1 unitat"


def test_enviament_per_graph(monkeypatch):
    import notificacions as n
    monkeypatch.setenv("MAIL_TENANT_ID", "t")
    monkeypatch.setenv("MAIL_CLIENT_ID", "c")
    monkeypatch.setenv("MAIL_CLIENT_SECRET", "s")
    monkeypatch.setenv("MAIL_FROM_EMAIL", "farinera@agrienergia.com")
    monkeypatch.delenv("ALBARANS_PARCIAL_MAIL_TO", raising=False)
    monkeypatch.setattr(n, "_token", {"valor": None, "caduca": 0.0})
    crides = []

    class _R:
        def __init__(self, status, dades=None):
            self.status_code, self._dades, self.text = status, dades or {}, ""

        def json(self):
            return self._dades

    def post(url, **kw):
        crides.append((url, kw))
        if "oauth2" in url:
            return _R(200, {"access_token": "tok", "expires_in": 3600})
        return _R(202)
    monkeypatch.setattr(n.requests, "post", post)
    r = n.enviar_albara_parcial(_albara(cli_nom="<script>"), "Joan")
    assert r == {"ok": True, "destinatari": "farinera@agrienergia.com"}
    url, kw = crides[1]
    assert url.endswith("/users/farinera@agrienergia.com/sendMail")
    msg = kw["json"]["message"]
    assert msg["toRecipients"] == [{"emailAddress": {"address": "farinera@agrienergia.com"}}]
    assert "Albarà parcial 26700225" in msg["subject"]
    cos = msg["body"]["content"]
    assert "&lt;script&gt;" in cos and "<script>" not in cos
    assert "40 sacs (1.000 kg)" in cos and "26600452" in cos and "Joan" in cos
    assert "BASE PALET" not in cos   # els palets no van al correu


def test_sense_credencials_no_llença(monkeypatch):
    import notificacions as n
    for k in ("MAIL_TENANT_ID", "MAIL_CLIENT_ID", "MAIL_CLIENT_SECRET"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MAIL_FROM_EMAIL", "farinera@agrienergia.com")
    monkeypatch.setattr(n, "_token", {"valor": None, "caduca": 0.0})
    r = n.enviar_albara_parcial(_albara(), "Joan")
    assert r["ok"] is False and "credencials" in r["error"]


def test_sacs_que_falten_sempre_sencers():
    from dades.sql.albarans import _quantitat_falta as q
    assert q(998.0, "S25") == {"sacs": 40, "kg": 1000.0}   # els kg, dels sacs
    assert q(1000.0, "S25KG") == {"sacs": 40, "kg": 1000.0}
    assert q(10.0, "S25") == {"kg": 10.0}   # menys de mig sac: nomes kg
    assert q(2.0, "UNI") == {"unitats": 2.0}


# --- Rectificacio automatica (avisos_parcials) -----------------------------
class _PGRect:
    def __init__(self, files):
        self.files = {f["docentry"]: dict(f, rectificat_ts=None) for f in files}

    def fetch_all(self, sql, params):
        return [dict(f) for f in self.files.values() if f["rectificat_ts"] is None]

    def execute(self, sql, params):
        docentry = params[-1]
        f = self.files[docentry]
        if "rectificat_ts = NOW()" in sql:
            if f["rectificat_ts"] is not None:
                return 0
            f.update(rectificat_docentry=params[0], rectificat_docnum=params[1], rectificat_ts="ara")
        else:
            f.update(rectificat_docentry=None, rectificat_docnum=None, rectificat_ts=None)
        return 1


@pytest.fixture
def rect(monkeypatch):
    import app  # noqa: F401  (carrega el .env i el sys.path)
    import avisos_parcials as ap
    import db
    pg = _PGRect([{"docentry": 225, "docnum": 26700225, "comandes": [26600452],
                   "ts": datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc)}])
    monkeypatch.setattr(db, "fetch_all", pg.fetch_all)
    monkeypatch.setattr(db, "execute", pg.execute)
    monkeypatch.setattr(ap.audit, "log", lambda *a, **k: None)
    sap = {225: _albara(cancelat=True),
           240: _albara(docentry=240, docnum=26700240, cancelat=False, parcial=False, falta=[])}
    monkeypatch.setattr(ap, "parcial_albara", lambda d: sap.get(d))
    monkeypatch.setattr(ap, "albarans_posteriors", lambda d, c: [240])
    enviats = []

    def envia(anterior, nou):
        enviats.append((anterior["docnum"], nou["docnum"]))
        return {"ok": True, "destinatari": "farinera@agrienergia.com"}
    monkeypatch.setattr(ap.notificacions, "enviar_rectificacio", envia)
    return ap, pg, sap, enviats


def test_rectifica_quan_es_cancel_la_i_es_refa_complet(rect):
    ap, pg, _, enviats = rect
    assert ap.rectifica_pendents() == {"revisats": 1, "rectificats": 1}
    assert enviats == [(26700225, 26700240)]
    assert pg.files[225]["rectificat_docnum"] == 26700240
    assert ap.rectifica_pendents()["rectificats"] == 0   # no es repeteix
    assert len(enviats) == 1


def test_no_rectifica_si_no_s_ha_cancel_lat(rect):
    ap, _, sap, enviats = rect
    sap[225] = _albara(cancelat=False)
    assert ap.rectifica_pendents()["rectificats"] == 0 and enviats == []


def test_no_rectifica_si_el_nou_tambe_es_parcial(rect):
    ap, _, sap, enviats = rect
    sap[240] = _albara(docentry=240, docnum=26700240, cancelat=False)
    assert ap.rectifica_pendents()["rectificats"] == 0 and enviats == []


def test_el_nou_complet_tret_dels_palets_rectifica(rect):
    ap, _, sap, enviats = rect
    sap[240] = _albara(docentry=240, docnum=26700240, cancelat=False, falta=[
        {"art_codi": "01010", "art_descrip": "BASE PALET", "comanda": 1, "palet": True, "unitats": 2.0}])
    assert ap.rectifica_pendents()["rectificats"] == 1


def test_si_falla_el_correu_es_torna_a_provar(rect, monkeypatch):
    ap, pg, _, _ = rect
    monkeypatch.setattr(ap.notificacions, "enviar_rectificacio", lambda a, n: {"ok": False, "error": "x"})
    assert ap.rectifica_pendents()["rectificats"] == 0
    assert pg.files[225]["rectificat_ts"] is None


def test_correu_de_rectificacio(monkeypatch):
    import notificacions as n
    enviat = {}
    monkeypatch.setattr(n, "_envia", lambda d, a, c: enviat.update(desti=d, assumpte=a, cos=c) or {"ok": True})
    monkeypatch.delenv("ALBARANS_PARCIAL_MAIL_TO", raising=False)
    r = n.enviar_rectificacio(
        {"docnum": 26700225, "comandes": [26600452], "ts": datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc)},
        _albara(docnum=26700240, parcial=False, falta=[]))
    assert r["ok"] and enviat["desti"] == "farinera@agrienergia.com"
    assert "complet 26700240" in enviat["assumpte"] and "26700225" in enviat["assumpte"]
    assert "Rectificació" in enviat["cos"] and "26600452" in enviat["cos"]
