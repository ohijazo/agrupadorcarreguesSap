-- Columnes de la rectificacio a `albarans_notificats` per a les BD on la taula
-- es va crear amb la primera versio de la 010 (sense `comandes` ni
-- `rectificat_*`): el CREATE TABLE IF NOT EXISTS de la 010 ja no les hi afegeix.
-- Idempotent (IF NOT EXISTS): es pot aplicar sense risc sobre una BD ja migrada.

ALTER TABLE albarans_notificats
    ADD COLUMN IF NOT EXISTS comandes            INTEGER[] NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS rectificat_docentry INTEGER,
    ADD COLUMN IF NOT EXISTS rectificat_docnum   INTEGER,
    ADD COLUMN IF NOT EXISTS rectificat_ts       TIMESTAMPTZ;
