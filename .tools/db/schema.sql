-- ============================================================================
-- Forest Nomad menu + SOP store
--
-- Lives in its own database (forest_nomad). The n8n database, the adsmgr
-- schema and the mtmads schema are not touched by anything in this file.
--
-- An SOP is versioned: changing a process inserts a new version and retires
-- the previous one, so the current text is always one row and the history is
-- never lost. A partial unique index makes "exactly one current version per
-- dish" a database guarantee rather than a convention.
-- ============================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS kitchen (
  id        smallserial PRIMARY KEY,
  slug      text        NOT NULL UNIQUE,
  page      text        NOT NULL UNIQUE,
  name_en   text        NOT NULL,
  name_hi   text        NOT NULL,
  columns   smallint    NOT NULL CHECK (columns BETWEEN 1 AND 12),
  position  smallint    NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dish_group (
  id          serial   PRIMARY KEY,
  kitchen_id  smallint NOT NULL REFERENCES kitchen(id) ON DELETE CASCADE,
  name_en     text     NOT NULL,
  name_hi     text     NOT NULL,
  colour      text     NOT NULL CHECK (colour IN ('blue','red','green','yellow')),
  icon        text     NOT NULL,
  position    smallint NOT NULL,
  UNIQUE (kitchen_id, position)
);

CREATE TABLE IF NOT EXISTS dish (
  id        serial   PRIMARY KEY,
  group_id  int      NOT NULL REFERENCES dish_group(id) ON DELETE CASCADE,
  slug      text     NOT NULL UNIQUE,     -- SOP_CF_CafeLatte
  label_en  text     NOT NULL,            -- the button
  label_hi  text,
  title_en  text     NOT NULL,            -- the SOP page heading
  title_hi  text,
  position  smallint NOT NULL,
  UNIQUE (group_id, position)
);

CREATE TABLE IF NOT EXISTS sop (
  id          bigserial   PRIMARY KEY,
  dish_id     int         NOT NULL REFERENCES dish(id) ON DELETE CASCADE,
  version     int         NOT NULL CHECK (version > 0),
  steps_en    text[]      NOT NULL CHECK (cardinality(steps_en) > 0),
  steps_hi    text[]      NOT NULL,
  note        text,                       -- why it changed
  changed_by  text        NOT NULL DEFAULT current_user,
  created_at  timestamptz NOT NULL DEFAULT now(),
  retired_at  timestamptz,
  is_current  boolean     NOT NULL DEFAULT true,
  UNIQUE (dish_id, version),
  CONSTRAINT sop_hi_matches_en
    CHECK (cardinality(steps_hi) IN (0, cardinality(steps_en))),
  CONSTRAINT sop_retired_iff_not_current
    CHECK ((is_current AND retired_at IS NULL) OR (NOT is_current AND retired_at IS NOT NULL))
);

-- exactly one live version per dish, enforced by the database
CREATE UNIQUE INDEX IF NOT EXISTS sop_one_current_per_dish
  ON sop (dish_id) WHERE is_current;

CREATE INDEX IF NOT EXISTS sop_dish_version ON sop (dish_id, version DESC);

-- what the site generator reads
CREATE OR REPLACE VIEW current_sop AS
SELECT k.slug      AS kitchen,
       k.page      AS kitchen_page,
       g.position  AS group_pos,
       g.name_en   AS group_en,
       g.name_hi   AS group_hi,
       g.colour,
       g.icon,
       d.position  AS dish_pos,
       d.slug,
       d.label_en, d.label_hi,
       d.title_en, d.title_hi,
       s.version, s.steps_en, s.steps_hi, s.created_at
FROM kitchen k
JOIN dish_group g ON g.kitchen_id = k.id
JOIN dish       d ON d.group_id   = g.id
JOIN sop        s ON s.dish_id    = d.id AND s.is_current
ORDER BY k.position, g.position, d.position;

-- Replace a dish's SOP: retires the current version, inserts the next one.
-- Returns the new version number. This is the only supported way to change
-- an SOP, so the history cannot be skipped by accident.
CREATE OR REPLACE FUNCTION set_sop(
  p_slug text,
  p_steps_en text[],
  p_steps_hi text[] DEFAULT '{}',
  p_note text DEFAULT NULL,
  p_by text DEFAULT current_user
) RETURNS int
LANGUAGE plpgsql AS $$
DECLARE
  v_dish int;
  v_next int;
BEGIN
  SELECT id INTO v_dish FROM dish WHERE slug = p_slug;
  IF v_dish IS NULL THEN
    RAISE EXCEPTION 'no dish with slug %', p_slug;
  END IF;

  UPDATE sop SET is_current = false, retired_at = now()
   WHERE dish_id = v_dish AND is_current;

  SELECT coalesce(max(version), 0) + 1 INTO v_next FROM sop WHERE dish_id = v_dish;

  INSERT INTO sop (dish_id, version, steps_en, steps_hi, note, changed_by)
  VALUES (v_dish, v_next, p_steps_en, p_steps_hi, p_note, p_by);

  RETURN v_next;
END $$;

COMMIT;
