-- A dish may carry a richer SOP: ingredients with several ways to measure
-- them, and steps with a time and a thing to watch for. Stored as jsonb so a
-- dish can have one without every dish needing one.
BEGIN;

ALTER TABLE sop ADD COLUMN IF NOT EXISTS layout jsonb;

-- Set a rich SOP. The plain steps_en / steps_hi are derived from the layout,
-- so anything reading the flat columns still sees the right thing and the two
-- can never drift apart.
CREATE OR REPLACE FUNCTION set_sop_layout(
  p_slug text,
  p_layout jsonb,
  p_note text DEFAULT NULL,
  p_by text DEFAULT current_user
) RETURNS int
LANGUAGE plpgsql AS $$
DECLARE
  v_dish int;
  v_next int;
  v_en text[];
  v_hi text[];
BEGIN
  SELECT id INTO v_dish FROM dish WHERE slug = p_slug;
  IF v_dish IS NULL THEN RAISE EXCEPTION 'no dish with slug %', p_slug; END IF;

  SELECT array_agg((s->>'t') || ' - ' || (s->>'d') ORDER BY i)
    INTO v_en FROM jsonb_array_elements(p_layout->'en'->'steps') WITH ORDINALITY AS t(s, i);
  SELECT array_agg((s->>'t') || ' - ' || (s->>'d') ORDER BY i)
    INTO v_hi FROM jsonb_array_elements(p_layout->'hi'->'steps') WITH ORDINALITY AS t(s, i);

  IF v_en IS NULL OR cardinality(v_en) = 0 THEN
    RAISE EXCEPTION 'layout has no English steps';
  END IF;
  IF v_hi IS NOT NULL AND cardinality(v_hi) <> cardinality(v_en) THEN
    RAISE EXCEPTION 'layout has % English steps but % Hindi', cardinality(v_en), cardinality(v_hi);
  END IF;

  UPDATE sop SET is_current = false, retired_at = now()
   WHERE dish_id = v_dish AND is_current;

  SELECT coalesce(max(version), 0) + 1 INTO v_next FROM sop WHERE dish_id = v_dish;

  INSERT INTO sop (dish_id, version, steps_en, steps_hi, layout, note, changed_by)
  VALUES (v_dish, v_next, v_en, coalesce(v_hi, '{}'), p_layout, p_note, p_by);

  RETURN v_next;
END $$;

COMMIT;
