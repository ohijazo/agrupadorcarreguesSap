-- Avisos per correu d'albarans parcials (Gestio d'albarans): l'albara (o el
-- trasllat) no serveix tota la comanda i s'ha avisat farinera@. Un sol avis
-- per albara: la pantalla ensenya "Notificat" i qui ho ha fet. Si despres
-- es cancel·la i es torna a fer complet, s'envia sol l'avis que ho rectifica.
-- Idempotent (IF NOT EXISTS): es pot aplicar sense risc sobre una BD ja migrada.
--
-- docentry: el de la llista d'albarans (NEGATIU per als trasllats d'OWTR).

CREATE TABLE IF NOT EXISTS albarans_notificats (
    docentry    INTEGER     PRIMARY KEY,
    docnum      INTEGER     NOT NULL,
    enviat_per  TEXT        NOT NULL,
    destinatari TEXT        NOT NULL,
    comandes    INTEGER[]   NOT NULL DEFAULT '{}',   -- DocNum de les comandes que no serveix
    ts          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- Rectificacio automatica: l'albara s'ha cancel·lat i se n'ha fet un
    -- de complet per a les mateixes comandes (avisos_parcials.py).
    rectificat_docentry INTEGER,
    rectificat_docnum   INTEGER,
    rectificat_ts       TIMESTAMPTZ
);
