# Regrouping the kitchen pages

`regroup.py` rebuilds a kitchen page's group structure from a JSON spec,
reusing the item links already on the page. It asserts the spec covers every
item on the page exactly once, so a dish cannot be dropped or invented, and
it packs the groups into the page's columns with an ordered partition so no
column is left carrying the remainder.

    python3 regroup.py cafe_groups.json

The groups follow the `category` / `Sub category` columns of
`Forest_Nomad_Combined_Menu__Final.xlsx`, with one-item sub-categories
folded into their nearest neighbour.
