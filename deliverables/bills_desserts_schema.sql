-- Bill's Restaurants - Dessert Kitchen Training Database (schema)
-- Generated from bills_desserts_database.json (the master source of truth) on 2026-12-11.
-- Compatible with SQLite 3 and PostgreSQL 10+.
--
-- CONVENTIONS
--   * NULL everywhere means 'Not specified in source'. Nothing is guessed or defaulted.
--   * Columns listed as (JSON) hold a JSON document stored as TEXT.
--     PostgreSQL: cast with ::jsonb to query inside them.
--   * Booleans are INTEGER 0/1. Dates are ISO-8601 TEXT.
--   * "*_id INTEGER PRIMARY KEY" columns are filled explicitly in the data file (no sequence is needed in PostgreSQL).
--   * Table and column names are lower-case; the data file quotes them (identical names in both engines).
--   * Column notes for every table are given in the comment block above each CREATE TABLE below.
--   * Rules that are checked by the validation script rather than by constraints:
--       - ingredients, preparation_steps and source_references: exactly one of dessert_id / component_id is set.
--       - allergens holds confirmed ('high' confidence) labels only; see allergen_matches for every candidate match.
--
-- LOAD ORDER
--   1) bills_desserts_schema.sql   2) bills_desserts_data.sql
--   Enable foreign key enforcement when loading (SQLite: PRAGMA foreign_keys=ON; PostgreSQL: on by default).
--   The data file holds INSERT statements only, in one transaction, parents before children, so it loads
--   with foreign keys enforced once the schema is in place.
--
-- DIFFERENCES BETWEEN SQLITE AND POSTGRESQL
--   * SQLite: "x INTEGER PRIMARY KEY" is the row id. PostgreSQL: a plain integer primary key. The data file supplies every id.
--   * SQLite stores the schema exactly as written here; PostgreSQL folds unquoted names to lower-case (the same names).
--   * No SQLite-only types are used (no BLOB); all text is UTF-8.
--   * The data file is a plain transaction: BEGIN TRANSACTION; ... COMMIT;  (valid in both engines).

-- TABLE allergen_matches  --  every official Allergen Checker menu item matched to a dessert, with match_confidence high / medium / low
--     allergen_match_id INTEGER PRIMARY KEY
--     dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     menu_code TEXT NOT NULL
--     menu_name TEXT NOT NULL
--     menu_url TEXT
--     menu_section TEXT
--     recipe_id TEXT NOT NULL
--     menu_item_name TEXT
--     match_confidence TEXT    -- high = name and description match; medium = same dish, details differ; low = nearest entry only (labels NOT copied)
--     match_note TEXT
CREATE TABLE allergen_matches (
    allergen_match_id INTEGER PRIMARY KEY,
    dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id),
    menu_code TEXT NOT NULL,
    menu_name TEXT NOT NULL,
    menu_url TEXT,
    menu_section TEXT,
    recipe_id TEXT NOT NULL,
    menu_item_name TEXT,
    match_confidence TEXT,
    match_note TEXT
);

-- TABLE allergens  --  confirmed allergen labels only (high-confidence matches): one row per label
--     allergen_id INTEGER PRIMARY KEY
--     dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     allergen_match_id INTEGER NOT NULL REFERENCES allergen_matches (allergen_match_id)
--     label_type TEXT NOT NULL CHECK (label_type IN ('contains','may_contain'))    -- contains | may_contain
--     label TEXT NOT NULL    -- official allergen label
CREATE TABLE allergens (
    allergen_id INTEGER PRIMARY KEY,
    dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id),
    allergen_match_id INTEGER NOT NULL REFERENCES allergen_matches (allergen_match_id),
    label_type TEXT NOT NULL CHECK (label_type IN ('contains','may_contain')),
    label TEXT NOT NULL
);

-- TABLE component_recipes  --  one row per component: the recipe as printed (JSON columns)
--     component_id TEXT PRIMARY KEY REFERENCES components (component_id)    -- COMP-nnn
--     ingredients TEXT    -- (JSON) ingredient lines as printed
--     ingredient_table TEXT
--     ingredient_groups TEXT
--     notes TEXT    -- (JSON)
--     must_do TEXT    -- (JSON)
--     preparation_steps TEXT    -- (JSON) steps as printed
--     cooking_instructions TEXT    -- (JSON) printed temperatures
--     storage_requirements TEXT    -- (JSON) storage lines as printed; NULL for dishes
--     crockery TEXT    -- (JSON)
CREATE TABLE component_recipes (
    component_id TEXT PRIMARY KEY REFERENCES components (component_id),
    ingredients TEXT,
    ingredient_table TEXT,
    ingredient_groups TEXT,
    notes TEXT,
    must_do TEXT,
    preparation_steps TEXT,
    cooking_instructions TEXT,
    storage_requirements TEXT,
    crockery TEXT
);

-- TABLE component_sources  --  one row per component: provenance, usage, flags, AI notes and the complete record
--     component_id TEXT PRIMARY KEY REFERENCES components (component_id)    -- COMP-nnn
--     source_url TEXT
--     page_reference TEXT
--     verification_status TEXT    -- (JSON) how the record was verified
--     spec_images TEXT
--     pdf_sources TEXT
--     conflicts_and_flags TEXT    -- (JSON)
--     training_notes TEXT    -- (JSON) AI-generated advice - not official instruction
--     used_by_desserts TEXT    -- (JSON) desserts using the component, directly or via another component
--     raw_json TEXT NOT NULL    -- the complete record as JSON text
CREATE TABLE component_sources (
    component_id TEXT PRIMARY KEY REFERENCES components (component_id),
    source_url TEXT,
    page_reference TEXT,
    verification_status TEXT,
    spec_images TEXT,
    pdf_sources TEXT,
    conflicts_and_flags TEXT,
    training_notes TEXT,
    used_by_desserts TEXT,
    raw_json TEXT NOT NULL
);

-- TABLE components  --  one row per batch / how-to recipe (COMP-nnn)
--     component_id TEXT PRIMARY KEY    -- COMP-nnn
--     name TEXT NOT NULL
--     kind TEXT NOT NULL
--     spec_title TEXT
--     menu_label TEXT
--     sheet_date TEXT    -- date of the spec: from the sheet's title in the document's menu (dessert sheets print no date themselves), else from the sheet image
--     description TEXT    -- official customer-menu description; NULL if not published
--     yield_text TEXT
--     allergen_note TEXT    -- why allergens are NULL
CREATE TABLE components (
    component_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    spec_title TEXT,
    menu_label TEXT,
    sheet_date TEXT,
    description TEXT,
    yield_text TEXT,
    allergen_note TEXT
);

-- TABLE data_quality_flags  --  contradictions and notes found in the source, plus the questions for the head chef
--     flag_id INTEGER PRIMARY KEY
--     record_type TEXT NOT NULL    -- core_dessert | additional_dessert | section_variant | delivery_variant | legacy_pdf | name_only
--     record_id TEXT
--     flag_text TEXT NOT NULL    -- contradiction, note or question
CREATE TABLE data_quality_flags (
    flag_id INTEGER PRIMARY KEY,
    record_type TEXT NOT NULL,
    record_id TEXT,
    flag_text TEXT NOT NULL
);

-- TABLE database_metadata  --  document-level information: source, dates, conventions, pages reviewed, missing information, glossary ...
--     key TEXT PRIMARY KEY    -- metadata key
--     value TEXT    -- metadata value (JSON or text)
CREATE TABLE database_metadata (
    key TEXT PRIMARY KEY,
    value TEXT
);

-- TABLE dessert_components  --  links a dessert's ingredient lines to the component sheets they refer to
--     dessert_component_id INTEGER PRIMARY KEY
--     dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     line_no INTEGER NOT NULL
--     ingredient_line TEXT NOT NULL
--     component_id TEXT REFERENCES components (component_id)    -- COMP-nnn
--     related_dessert_id TEXT REFERENCES desserts (dessert_id)    -- set when a line is built to another dessert's spec (e.g. the trio of mini desserts)
--     component_name TEXT
--     status TEXT NOT NULL    -- official_allergen_checker or Not specified in source
CREATE TABLE dessert_components (
    dessert_component_id INTEGER PRIMARY KEY,
    dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id),
    line_no INTEGER NOT NULL,
    ingredient_line TEXT NOT NULL,
    component_id TEXT REFERENCES components (component_id),
    related_dessert_id TEXT REFERENCES desserts (dessert_id),
    component_name TEXT,
    status TEXT NOT NULL
);

-- TABLE dessert_menus  --  which desserts appear on which menu / spec page
--     menu_id TEXT NOT NULL REFERENCES menus (menu_id)
--     dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     PRIMARY KEY (menu_id, dessert_id)
CREATE TABLE dessert_menus (
    menu_id TEXT NOT NULL REFERENCES menus (menu_id),
    dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id),
    PRIMARY KEY (menu_id, dessert_id)
);

-- TABLE dessert_presentation  --  one row per dessert: printed presentation facts and the photo description (JSON)
--     dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     garnishes TEXT    -- (JSON) official garnish-guide list + quoted garnish sentences
--     crockery TEXT    -- (JSON)
--     mep TEXT    -- (JSON) small equipment as printed
--     packaging TEXT    -- (JSON) delivery packaging
--     photo_observations TEXT    -- (JSON) visual description of the sheet photo
CREATE TABLE dessert_presentation (
    dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id),
    garnishes TEXT,
    crockery TEXT,
    mep TEXT,
    packaging TEXT,
    photo_observations TEXT
);

-- TABLE dessert_service_details  --  one row per dessert: service facts (always NULL where the source is silent)
--     dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     temperature_related_instructions TEXT    -- (JSON) heating/torching as printed
--     storage_requirements TEXT    -- (JSON) storage lines as printed; NULL for dishes
--     portion_size_basis TEXT
--     price_context TEXT    -- (JSON) menu/section-level prices that do exist
--     special_service_instructions TEXT    -- (JSON) printed lines about sparklers, allergy skewers, torching, dips
--     must_do TEXT    -- (JSON)
CREATE TABLE dessert_service_details (
    dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id),
    temperature_related_instructions TEXT,
    storage_requirements TEXT,
    portion_size_basis TEXT,
    price_context TEXT,
    special_service_instructions TEXT,
    must_do TEXT
);

-- TABLE dessert_sheet_info  --  one row per dessert: sheet details, provenance, missing fields and the complete record (raw_json)
--     dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     sheet_title TEXT
--     sheet_date TEXT    -- date of the spec: from the sheet's title in the document's menu (dessert sheets print no date themselves), else from the sheet image
--     menu_label TEXT
--     source_url TEXT NOT NULL
--     page_reference TEXT NOT NULL
--     verification_status TEXT    -- (JSON) how the record was verified
--     missing_fields TEXT    -- (JSON) fields that are NULL because the source does not specify them
--     conflicts_and_flags TEXT    -- (JSON)
--     raw_json TEXT NOT NULL    -- the complete record as JSON text
CREATE TABLE dessert_sheet_info (
    dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id),
    sheet_title TEXT,
    sheet_date TEXT,
    menu_label TEXT,
    source_url TEXT NOT NULL,
    page_reference TEXT NOT NULL,
    verification_status TEXT,
    missing_fields TEXT,
    conflicts_and_flags TEXT,
    raw_json TEXT NOT NULL
);

-- TABLE dessert_training  --  one row per dessert: AI-generated training advice (JSON) - NOT official instruction
--     dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     training_notes TEXT NOT NULL    -- (JSON) AI-generated advice - not official instruction
CREATE TABLE dessert_training (
    dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id),
    training_notes TEXT NOT NULL
);

-- TABLE desserts  --  one row per dessert record
--     dessert_id TEXT PRIMARY KEY    -- DESSERT-nnn
--     name TEXT NOT NULL
--     record_type TEXT NOT NULL    -- core_dessert | additional_dessert | section_variant | delivery_variant | legacy_pdf | name_only
--     parent_dessert_id TEXT REFERENCES desserts (dessert_id)    -- core dessert a variant is a version of
--     menu_section TEXT
--     description TEXT    -- official customer-menu description; NULL if not published
--     allergen_status TEXT NOT NULL    -- official_allergen_checker | no_confirmed_published_entry | no_published_entry
--     portion_size_text TEXT    -- portion statement as printed; NULL if not stated
--     price REAL    -- always NULL: no per-dessert price is published
--     serving_temperature TEXT    -- always NULL: never stated in the source
CREATE TABLE desserts (
    dessert_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    record_type TEXT NOT NULL,
    parent_dessert_id TEXT REFERENCES desserts (dessert_id),
    menu_section TEXT,
    description TEXT,
    allergen_status TEXT NOT NULL,
    portion_size_text TEXT,
    price REAL,
    serving_temperature TEXT
);

-- TABLE dietary_information  --  one row per dessert with dietary data (official 'Suitable for' labels, kcal, sheet markings)
--     dietary_id INTEGER PRIMARY KEY
--     dessert_id TEXT NOT NULL UNIQUE REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     suitable_for TEXT    -- (JSON) official 'Suitable for' labels
--     suitable_for_varies INTEGER NOT NULL DEFAULT 0    -- 1 when the labels differ between matched menu items (then suitable_for is NULL)
--     energy_kcal INTEGER    -- official kcal per portion; NULL if it varies or is not published
--     dietary_source TEXT
--     sheet_markings TEXT    -- (JSON) GF / VG / Vegan markings printed on the spec sheet
--     alcohol_related_lines TEXT    -- (JSON) lines naming an alcohol (text evidence)
--     status TEXT    -- official_allergen_checker or Not specified in source
CREATE TABLE dietary_information (
    dietary_id INTEGER PRIMARY KEY,
    dessert_id TEXT NOT NULL UNIQUE REFERENCES desserts (dessert_id),
    suitable_for TEXT,
    suitable_for_varies INTEGER NOT NULL DEFAULT 0,
    energy_kcal INTEGER,
    dietary_source TEXT,
    sheet_markings TEXT,
    alcohol_related_lines TEXT,
    status TEXT
);

-- TABLE excluded_sweet_items  --  sweet items reviewed and judged NOT to be desserts (breakfast pancakes, porridge, granola, French toast, milkshakes)
--     item_id TEXT PRIMARY KEY
--     name TEXT NOT NULL
--     category TEXT
--     why_not_a_dessert TEXT    -- reason the sweet item is not counted as a dessert
--     spec_status TEXT
--     spec_sheet_title TEXT
--     page_no INTEGER    -- document page for spec pages
--     gallery_id TEXT
--     url TEXT
--     ingredients TEXT    -- (JSON) ingredient lines as printed
--     method TEXT
--     notes TEXT    -- (JSON)
--     raw_json TEXT NOT NULL    -- the complete record as JSON text
CREATE TABLE excluded_sweet_items (
    item_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT,
    why_not_a_dessert TEXT,
    spec_status TEXT,
    spec_sheet_title TEXT,
    page_no INTEGER,
    gallery_id TEXT,
    url TEXT,
    ingredients TEXT,
    method TEXT,
    notes TEXT,
    raw_json TEXT NOT NULL
);

-- TABLE ingredients  --  one row per ingredient line of a dessert or a component (verbatim text + parsed quantity)
--     ingredient_id INTEGER PRIMARY KEY
--     dessert_id TEXT REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     component_id TEXT REFERENCES components (component_id)    -- COMP-nnn
--     line_no INTEGER NOT NULL
--     ingredient_text TEXT NOT NULL    -- verbatim ingredient line
--     quantity_text TEXT    -- parsed quantity (heuristic; the verbatim line is authoritative)
--     quantity_numeric REAL    -- number part of the quantity
--     measure_unit TEXT    -- g | ml | kg | l
--     item_name TEXT    -- ingredient without its quantity
--     variant_name TEXT    -- set when the line belongs to an option of the dish: the option's name as printed, or - where the sheet prints the option without a name (Kids Sundae, GF Kids Sundae) - a label written for this database (name_basis in the record's raw_json > variants)
--     linked_component_id TEXT    -- component sheet this line refers to
CREATE TABLE ingredients (
    ingredient_id INTEGER PRIMARY KEY,
    dessert_id TEXT REFERENCES desserts (dessert_id),
    component_id TEXT REFERENCES components (component_id),
    line_no INTEGER NOT NULL,
    ingredient_text TEXT NOT NULL,
    quantity_text TEXT,
    quantity_numeric REAL,
    measure_unit TEXT,
    item_name TEXT,
    variant_name TEXT,
    linked_component_id TEXT
);

-- TABLE menus  --  official menus (Allergen Checker) and spec pages of the document
--     menu_id TEXT PRIMARY KEY
--     name TEXT NOT NULL
--     menu_type TEXT NOT NULL    -- customer_menu_allergen_checker | spec_page
--     url TEXT
--     page_no INTEGER    -- document page for spec pages
--     description TEXT    -- official customer-menu description; NULL if not published
CREATE TABLE menus (
    menu_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    menu_type TEXT NOT NULL,
    url TEXT,
    page_no INTEGER,
    description TEXT
);

-- TABLE plating_instructions  --  verbatim method steps and step-by-step captions
--     plating_id INTEGER PRIMARY KEY
--     dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     step_no INTEGER    -- number printed on the sheet (NULL if unnumbered)
--     instruction TEXT NOT NULL    -- text of the step
--     instruction_source TEXT NOT NULL    -- method | step_by_step
--     unnumbered_on_sheet INTEGER NOT NULL    -- 1 if the sheet prints no step number
CREATE TABLE plating_instructions (
    plating_id INTEGER PRIMARY KEY,
    dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id),
    step_no INTEGER,
    instruction TEXT NOT NULL,
    instruction_source TEXT NOT NULL,
    unnumbered_on_sheet INTEGER NOT NULL
);

-- TABLE preparation_steps  --  preparation steps of desserts and component recipes
--     step_id INTEGER PRIMARY KEY
--     dessert_id TEXT REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     component_id TEXT REFERENCES components (component_id)    -- COMP-nnn
--     step_no INTEGER NOT NULL    -- number printed on the sheet (NULL if unnumbered)
--     step_kind TEXT NOT NULL    -- component_reference | make_ahead_or_prep_instruction (verbatim) | component_recipe_step | photo_caption (a component sheet's caption printed apart from its numbered steps)
--     instruction TEXT NOT NULL    -- text of the step
--     is_verbatim INTEGER NOT NULL    -- 1 = quoted from the sheet; 0 = generated reference line
CREATE TABLE preparation_steps (
    step_id INTEGER PRIMARY KEY,
    dessert_id TEXT REFERENCES desserts (dessert_id),
    component_id TEXT REFERENCES components (component_id),
    step_no INTEGER NOT NULL,
    step_kind TEXT NOT NULL,
    instruction TEXT NOT NULL,
    is_verbatim INTEGER NOT NULL
);

-- TABLE quality_checklists  --  QC checklist items with their basis (spec = official; general_kitchen_practice = AI suggestion)
--     qc_id INTEGER PRIMARY KEY
--     dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     item_no INTEGER NOT NULL
--     check_text TEXT NOT NULL    -- the check
--     basis TEXT NOT NULL CHECK (basis IN ('spec','general_kitchen_practice'))    -- spec | general_kitchen_practice
--     is_official INTEGER NOT NULL    -- 1 = taken from the spec sheet; 0 = suggested good practice only (AI)
CREATE TABLE quality_checklists (
    qc_id INTEGER PRIMARY KEY,
    dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id),
    item_no INTEGER NOT NULL,
    check_text TEXT NOT NULL,
    basis TEXT NOT NULL CHECK (basis IN ('spec','general_kitchen_practice')),
    is_official INTEGER NOT NULL
);

-- TABLE source_references  --  every image, PDF page, allergen menu and document a record was built from
--     reference_id INTEGER PRIMARY KEY
--     dessert_id TEXT REFERENCES desserts (dessert_id)    -- DESSERT-nnn
--     component_id TEXT REFERENCES components (component_id)    -- COMP-nnn
--     reference_type TEXT NOT NULL    -- spec_image | pdf | allergen_checker | document
--     title TEXT
--     url TEXT
--     local_file TEXT
--     page_reference TEXT
--     note TEXT
--     is_primary INTEGER NOT NULL    -- 1 = main source of the record
CREATE TABLE source_references (
    reference_id INTEGER PRIMARY KEY,
    dessert_id TEXT REFERENCES desserts (dessert_id),
    component_id TEXT REFERENCES components (component_id),
    reference_type TEXT NOT NULL,
    title TEXT,
    url TEXT,
    local_file TEXT,
    page_reference TEXT,
    note TEXT,
    is_primary INTEGER NOT NULL
);

-- INDEX idx_allergens_dessert
CREATE INDEX idx_allergens_dessert ON allergens (dessert_id);

-- INDEX idx_allergens_label
CREATE INDEX idx_allergens_label ON allergens (label);

-- INDEX idx_dessert_components_dessert
CREATE INDEX idx_dessert_components_dessert ON dessert_components (dessert_id);

-- INDEX idx_dessert_menus_dessert
CREATE INDEX idx_dessert_menus_dessert ON dessert_menus (dessert_id);

-- INDEX idx_flags_record
CREATE INDEX idx_flags_record ON data_quality_flags (record_id);

-- INDEX idx_ingredients_dessert
CREATE INDEX idx_ingredients_dessert ON ingredients (dessert_id);

-- INDEX idx_ingredients_item
CREATE INDEX idx_ingredients_item ON ingredients (item_name);

-- INDEX idx_matches_dessert
CREATE INDEX idx_matches_dessert ON allergen_matches (dessert_id);

-- INDEX idx_source_refs_dessert
CREATE INDEX idx_source_refs_dessert ON source_references (dessert_id);
