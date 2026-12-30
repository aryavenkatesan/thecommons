# Turn a captured form into a broadcast adapter

Used by the `add-broadcast-site` skill. AI is allowed here, while writing the adapter, and never when it runs: every value must come from the `CanonicalEvent` or a constant in the adapter file.

## Inputs

`scaffold_adapter --url <form url> --key <site_key>` writes to `broadcast/adapters/_scaffold/<site_key>/` (not committed):

- `schema.json`: every form control, with its label, whether it is required, its `<select>` options and a CSS `selector`
- `page.png`: a screenshot of the form
- `adapter.py.draft`: a starter `ExtensionOnlyAdapter` with one commented line per control

Reference: `broadcast/schema.py` (the event fields available), `broadcast/routing.py` (town and category names), `visit_raleigh.py` (plain form), `triangle_weekender.py` (WordPress "Events Calendar" form with searchable dropdowns).

## Procedure

1. Compare `schema.json` with `page.png`. Decide which control takes each event field.
2. Copy the draft to `broadcast/adapters/<site_key>.py`. Uncomment the fields we have data for and delete the rest. Replace `ev.TODO` with a real field.
3. Leave out hidden or oddly named controls ("leave this blank", "Fake title"). They are spam traps.
4. Choose each field's type:

   | Control | Type |
   |---|---|
   | text, email, phone, URL, number | `text` |
   | multi-line text | `textarea` |
   | date or time box | `date` / `time` |
   | plain dropdown | `select` (the recipe value must be the option's entry in `option_values`, not its visible text) |
   | plain list that takes several choices | `select_multi` (option values, comma-separated) |
   | tick box | `checkbox` |
   | "I agree" box | `terms` |
   | image upload | `file`, with `ev.image_url` |
   | searchable dropdown (select2) | `select2`, or `select2_multi` for several values |
   | anything else | `manual_widget`, with a `hint` telling the person what to do |

5. Format dates and times the way the form shows them. Helpers are in `_helpers.py` (`format_date`, `format_time`, `full_address`, `format_cost`).
6. If the site has categories, map ours to its **exact** option names from `schema.json`. Leave out any without a clear match.
7. If some fields only apply sometimes (no times for an all-day event), override `recipe_field_specs`, as `visit_raleigh.py` does.
8. Set `submit_selector` to the form's submit button. The extension only highlights it. Set `captcha_hint` if there is a captcha, and `ready_selector` if the form appears late.
9. Set `eligibility` to the towns and categories the calendar accepts.

Then return to `add-broadcast-site`, step 4.
