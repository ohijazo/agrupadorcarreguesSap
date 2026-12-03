-- Avisos per correu d'albarans parcials (Gestio d'albarans): l'albara (o el
-- trasllat) no serveix tota la comanda i s'ha avisat farinera@. Un sol avis
-- per albara: la pantalla ensenya "Notificat" i qui ho ha fet.
-- Idempotent (IF NOT EXISTS): es pot aplicar sense risc sobre una BD ja migrada.
--
-- docentry: el de la llista d'albarans (NEGATIU per als trasllats d'OWTR).

CREATE TABLE IF NOT EXISTS albarans_notificats (
    docentry    INTEGER     PRIMARY KEY,
    docnum      INTEGER     NOT NULL,
    enviat_per  TEXT        NOT NULL,
    destinatari TEXT        NOT NULL,
    ts          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
