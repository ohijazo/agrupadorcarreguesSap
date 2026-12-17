"""Gestio d'albarans per SQL: amb `usuaris` None (permis `tots_albarans`) no
es filtra per l'usuari de SAP; amb una llista, nomes els d'aquests usuaris."""
from datetime import date

from dades.sql import albarans


def _crides(monkeypatch, usuaris):
    crides = []

    class Conn:
        def execute(self, s, *params):
            crides.append((" ".join(s.split()), params))
            return type("R", (), {"fetchall": lambda self: []})()

        def close(self):
            pass

    monkeypatch.setattr(albarans, "connectar", Conn)
    assert albarans.llistar_albarans_dates(date(2026, 12, 1), date(2026, 12, 17), usuaris) == []
    return crides


def test_tots_sense_filtre_d_usuari(monkeypatch):
    crides = _crides(monkeypatch, None)
    assert len(crides) == 2   # albarans (ODLN) i trasllats (OWTR)
    for s, params in crides:
        assert "UserSign IN" not in s
        assert "U_SEIOrdCargId IS NOT NULL" in s
        assert len(params) == 4   # nomes les dates


def test_amb_usuaris_filtra(monkeypatch):
    crides = _crides(monkeypatch, [23, 22])
    assert "o.UserSign IN (?,?)" in crides[0][0] and "t.UserSign IN (?,?)" in crides[1][0]
    assert all(params[4:] == (22, 23) for _, params in crides)


def test_llista_buida_no_consulta(monkeypatch):
    assert _crides(monkeypatch, []) == []
