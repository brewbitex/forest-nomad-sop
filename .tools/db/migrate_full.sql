-- A layout whose steps carry quantity tokens cannot have its flat steps
-- derived in SQL, so the loader resolves them and passes both.
BEGIN;
CREATE OR REPLACE FUNCTION set_sop_full(
  p_slug text, p_steps_en text[], p_steps_hi text[], p_layout jsonb,
  p_note text DEFAULT NULL, p_by text DEFAULT current_user
) RETURNS int
LANGUAGE plpgsql AS $$
DECLARE v_dish int; v_next int;
BEGIN
  SELECT id INTO v_dish FROM dish WHERE slug = p_slug;
  IF v_dish IS NULL THEN RAISE EXCEPTION 'no dish with slug %', p_slug; END IF;
  IF cardinality(p_steps_en) = 0 THEN RAISE EXCEPTION 'no English steps'; END IF;
  IF cardinality(p_steps_hi) NOT IN (0, cardinality(p_steps_en)) THEN
    RAISE EXCEPTION '% English steps but % Hindi', cardinality(p_steps_en), cardinality(p_steps_hi);
  END IF;
  UPDATE sop SET is_current = false, retired_at = now() WHERE dish_id = v_dish AND is_current;
  SELECT coalesce(max(version), 0) + 1 INTO v_next FROM sop WHERE dish_id = v_dish;
  INSERT INTO sop (dish_id, version, steps_en, steps_hi, layout, note, changed_by)
  VALUES (v_dish, v_next, p_steps_en, p_steps_hi, p_layout, p_note, p_by);
  RETURN v_next;
END $$;
COMMIT;
