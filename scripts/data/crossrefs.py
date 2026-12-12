"""Cross-reference tables used by the build script: extra sources for core desserts, portion notes,
the curated list of points needing head-chef confirmation, pages reviewed, linked sources, scope
decisions and the glossary. Everything here is either a source fact (with its reference) or an
explicitly labelled scope decision made during extraction.
"""

from .other import G, P

EXTRACTION_DATE = "2026-12-11"
DOCUMENT_TITLE = "Digital Food Specs - 2026 - XMAS 26"
SOURCE_URL = "https://bills-restaurants.pagetiger.com/ifchau/page1.htm"
ALLERGEN_INDEX_URL = "https://viewthe.menu/ywbv"

# Additional places where the SAME spec sheet (identical content) is filed -> recorded on the dessert, not as a new record.
CORE_EXTRA_SOURCES = {
    "DESSERT-002": [G(22, "323372", [1], "Same spec (June 26, GF oaty crumble version) filed on the Heritage Set Menu page.")],
    "DESSERT-003": [G(19, "323336", [1, 2], "Identical spec and step-by-step sheets (titled 06.06.22) on the Student Set / Tour Groups page."),
                    G(22, "323374", [1, 2], "Identical spec and step-by-step sheets (titled 06.06.22) on the Heritage Set Menu page."),
                    P("desserts_april", [2], "Older 'Desserts April' list with the same ingredients.", "Desserts April")],
    "DESSERT-004": [G(26, "324264", [1, 2], "Identical spec and step-by-step sheets on the Xmas Set Menu page (step 5 reads 'srinkle' [sic] on both copies).")],
    "DESSERT-009": [G(26, "324266", [1], "Identical sheet ('CHOCOLATE TART - DEC 26 (1)') on the Xmas Set Menu page.")],
    "DESSERT-012": [P("pdr_lunch", [2, 6, 20], "PDR working lunch: 'Serve 1x Tiramisu pot per guest' and the same Tiramisu Pot spec; buffet lists mention '10x Tiramisu Pots'.", "PDR Working Lunch - March 26"),
                    G(24, "323386", [20], "Identical Tiramisu Pot spec on the PDR Working Lunch page (adds the red line 'Serve 1x Tiramisu pot per guest')."),
                    G(24, "323386", [2, 6], "Private-dining lunch buffet slides: '10x Tiramisu pot' for 10 covers (2 per extra 2 covers) and the layout photo '10x Tiramisu Pots'.")],
}

# Portion statements that are actually printed in the source (title or sheet). Null elsewhere.
PORTION_NOTES = {
    "DESSERT-013": {"text": "Sharer — number of guests not specified", "basis": "sheet title 'DOUGHNUT TOWER SHARER'"},
    "DESSERT-050": {"text": "For 10 guests — 20 mini doughnuts", "basis": "sheet title 'DOUGHNUTS - PRIVATE DINING (FOR 10)'; buffet slide 'FOR 10 covers'"},
    "DESSERT-055": {"text": "For 10 guests — 20 mini doughnuts", "basis": "sheet title 'DOUGHNUTS - PRIVATE DINING (FOR 10)'; quantities slide 'FOR 10 covers'"},
}
for _kids in ("DESSERT-018", "DESSERT-019", "DESSERT-020", "DESSERT-021", "DESSERT-022", "DESSERT-023", "DESSERT-024", "DESSERT-025", "DESSERT-026", "DESSERT-041", "DESSERT-042"):
    PORTION_NOTES[_kids] = {"text": "Kids portion", "basis": "listed on the Kids Menu / GF Kids Menu spec pages"}

# Menu-level pricing is derived by the build script from the saved Allergen Checker menus (no per-dessert
# price is published anywhere in the source).

PAGES_REVIEWED = [
    {"page": 1, "url": SOURCE_URL, "section": "Home / contents", "dessert_content": "Contents menu (incl. link to the Allergen Checker at viewthe.menu/ywbv), 11 PDF links (legacy dessert lists, garnish guides) and 3 older galleries of 98 undated sheets, all reviewed: gallery 322928 (items 22–29 apple crumbles and older tart / ice cream / doughnut sheets, item 37 apple filling batch), gallery 322929 (items 19–24 older dessert sheets), gallery 322930 (private dining: doughnuts for 10, lunch-buffet dessert slide, coated brownie pieces). The rest are savoury starters, mains, sides and sandwiches.", "records": ["DESSERT-028", "DESSERT-029", "DESSERT-031", "DESSERT-036", "DESSERT-053", "DESSERT-054", "DESSERT-055", "COMP-036", "COMP-037"]},
    {"page": 2, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page2.htm", "section": "Nibbles, Starters and Sharers", "dessert_content": "No desserts.", "records": []},
    {"page": 3, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page3.htm", "section": "Mains", "dessert_content": "No desserts.", "records": []},
    {"page": 4, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page4.htm", "section": "Sides", "dessert_content": "No desserts.", "records": []},
    {"page": 5, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page5.htm", "section": "DESSERTS SPECS", "dessert_content": "The core dessert list: 17 desserts.", "records": ["DESSERT-%03d" % i for i in range(1, 18)]},
    {"page": 6, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page6.htm", "section": "KIDS MENU SPECS", "dessert_content": "Kids desserts, Pancake Parlour, GF kids sundaes and BYO pancake; kids pancakes and milkshakes are breakfast/drinks (appendix).", "records": ["DESSERT-018", "DESSERT-019", "DESSERT-020", "DESSERT-021", "DESSERT-022", "DESSERT-023", "DESSERT-024", "DESSERT-025"]},
    {"page": 7, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page7.htm", "section": "Breakfast & Brunch", "dessert_content": "No desserts (toast & jam only sweet item).", "records": []},
    {"page": 8, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page8.htm", "section": "Pancakes & Sweet Breakfasts", "dessert_content": "Sweet breakfast dishes only (porridge, pancakes, granola bowl) — appendix.", "records": []},
    {"page": 9, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page9.htm", "section": "Breakfast & Brunch Batches", "dessert_content": "Pancake batch, how to freeze pancakes, GF VG blueberry pancake batch.", "records": ["COMP-001", "COMP-002", "COMP-003"]},
    {"page": 10, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page10.htm", "section": "Batches A–F / G–R / How To A–Z / S–Z", "dessert_content": "Dessert batches: cinnamon sugar, coffee cream, cheesecake mix, dark chocolate mousse, filled flowerpots, chocolate sauce, choc orange sauce.", "records": ["COMP-004", "COMP-005", "COMP-006", "COMP-007", "COMP-008", "COMP-009", "COMP-010", "COMP-011"]},
    {"page": 11, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page11.htm", "section": "Batches G–R / A–F / S–Z / How To A–Z", "dessert_content": "Dessert batches: pancakes (duplicate card), pancake berries, Italian meringue, LMP build, lemon curd syrup, maple butter.", "records": ["COMP-001", "COMP-012", "COMP-013", "COMP-014", "COMP-015", "COMP-016"]},
    {"page": 12, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page12.htm", "section": "Batches S–Z / How To A–Z / A–F / G–R", "dessert_content": "Dessert batches: salted caramel pot, strawberry sugar, whipped vanilla cream, tiramisu pot, Christmas whipped Mactop, spiced winter berries, whisky butterscotch sauce.", "records": ["COMP-017", "COMP-018", "COMP-019", "COMP-020", "COMP-021", "COMP-022", "COMP-023"]},
    {"page": 13, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page13.htm", "section": "How To A–Z / Batches", "dessert_content": "Dessert how-tos: freeze pancakes, baked crumble topping, beetroot wafer, Bill's jam dip, brownie pieces, chocolate soil, soaked lady fingers. Two linked PDFs (flatbread triangles; sugar snap peas) — no desserts.", "records": ["COMP-002", "COMP-024", "COMP-025", "COMP-026", "COMP-027", "COMP-034", "COMP-035"]},
    {"page": 14, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page14.htm", "section": "GF Breakfast and Brunch", "dessert_content": "GF/VG pancakes only (breakfast) — appendix.", "records": []},
    {"page": 15, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page15.htm", "section": "GF CORE MENU", "dessert_content": "GF Bill's Ice Creams & Sorbet.", "records": ["DESSERT-027"]},
    {"page": 16, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page16.htm", "section": "Deliveroo Specs: Starters, Sides, Desserts & Kids", "dessert_content": "Delivery desserts: cinnamon doughnuts, chocolate & salted caramel tart, triple chocolate brownie, mince pie; kids sides & desserts (jellies).", "records": ["DESSERT-037", "DESSERT-038", "DESSERT-039", "DESSERT-040", "DESSERT-041", "DESSERT-042"]},
    {"page": 17, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page17.htm", "section": "Deliveroo Specs: Brunch & Pancakes", "dessert_content": "Delivery pancakes and Pancake Party kits — brunch products (appendix).", "records": []},
    {"page": 18, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page18.htm", "section": "Deliveroo: Burgers, Sandwiches, Shawarmas, Salads & Loaded Mac", "dessert_content": "No desserts; link to 'Batches - Christmas Specials' PDF (cherry & kirsch, white chocolate mousse, soaked cranberries).", "records": ["COMP-031", "COMP-032", "COMP-033"]},
    {"page": 19, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page19.htm", "section": "Student Set / Tour Groups", "dessert_content": "Donut Holes (= mini cinnamon doughnuts sheet), triple chocolate brownie, chocolate & salted caramel tart; link to 'Batches - Christmas Specials' PDF.", "records": ["DESSERT-029", "DESSERT-031", "DESSERT-003", "DESSERT-002"]},
    {"page": 20, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page20.htm", "section": "GF Kids Menu", "dessert_content": "GF kids ice cream; GF kids pancakes and milkshake are breakfast/drinks (appendix).", "records": ["DESSERT-026"]},
    {"page": 21, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page21.htm", "section": "Family Time Deliveroo Specs", "dessert_content": "No desserts (savoury family dishes only); link to 'Batches - Christmas Specials' PDF.", "records": []},
    {"page": 22, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page22.htm", "section": "Heritage Set Menu", "dessert_content": "Salted caramel & chocolate tart, triple chocolate brownie, heritage jam doughnuts, ice cream.", "records": ["DESSERT-030", "DESSERT-028", "DESSERT-002", "DESSERT-003"]},
    {"page": 23, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page23.htm", "section": "AUTUMN SPECIALS", "dessert_content": "Pear & Peppercorn Mess (with its two batches), S'mores Pancakes, Kids S'mores Pancake.", "records": ["DESSERT-032", "DESSERT-033", "DESSERT-034", "COMP-028", "COMP-029"]},
    {"page": 24, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page24.htm", "section": "Working Breakfast & Working Lunch — PDR Buffet", "dessert_content": "Private-dining spec galleries plus the linked PDFs: working lunch — doughnuts for 10 (DESSERT-050), tiramisu pot (same spec as DESSERT-012), lunch-buffet quantity and layout slides; working breakfast — mini pancakes and granola pot (appendix). Also 5 savoury batch/how-to sheets (chimichurri, pork belly bites, French toast, lime mayo, chorizo mince).", "records": ["DESSERT-050", "DESSERT-012"]},
    {"page": 25, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page25.htm", "section": "ROASTS", "dessert_content": "No desserts.", "records": []},
    {"page": 26, "url": "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page26.htm", "section": "XMAS SET MENU", "dessert_content": "Sticky toffee pudding, forest fruits cheesecake, chocolate tart.", "records": ["DESSERT-035", "DESSERT-004", "DESSERT-009"]},
]

LINKED_SOURCES = [
    {"type": "website", "title": "Allergen Checker (Ten Kites 'viewthe.menu')", "url": ALLERGEN_INDEX_URL,
     "linked_from": "Document contents menu — 'Allergen Checker'", "used_for": "Official customer-menu descriptions, dietary suitability ('Suitable for'), allergens ('Contains' / 'May contain'), kilocalories per portion and menu-level prices for 13 menus.",
     "menus_saved": 13},
    {"type": "pdf", "title": "Desserts April", "file_key": "desserts_april", "linked_from": "Page 1 (Home)", "used_for": "Older dessert ingredient lists (7 legacy records)."},
    {"type": "pdf", "title": "Set Menu April", "file_key": "setmenu_april", "linked_from": "Page 1 (Home)", "used_for": "Older set-menu dessert lists."},
    {"type": "pdf", "title": "Dish Guides Compiled July 26", "file_key": "dish_guides", "linked_from": "Page 1 (Home)", "used_for": "Older 'Doughnuts' dish guide (jam dip version)."},
    {"type": "pdf", "title": "July Garnish Guides", "file_key": "garnish_guides", "linked_from": "Page 1 (Home)", "used_for": "Official garnish list per dessert (page 4) and the names 'Eton Mess Sundae' / 'Mini Eton Mess'."},
    {"type": "pdf", "title": "Batches - Christmas Specials", "file_key": "xmas_batches", "linked_from": "Pages 18, 19 and 21", "used_for": "Christmas batch sheets (cherry & kirsch; white chocolate mousse; soaked cranberries)."},
    {"type": "pdf", "title": "PDR Working Lunch - March 26", "file_key": "pdr_lunch", "linked_from": "Page 24", "used_for": "Private-dining doughnuts (for 10) and tiramisu pot."},
    {"type": "pdf", "title": "PDR Working Breakfast - March 26", "file_key": "pdr_breakfast", "linked_from": "Page 24", "used_for": "Breakfast-buffet sweet items (appendix only)."},
    {"type": "pdf", "title": "BreakfastApril / ForthetableApril / MainsApril / ShawarmaApril / SidesApril / StartersApril", "file_key": None, "linked_from": "Page 1 (Home)", "used_for": "Reviewed — no dessert content."},
    {"type": "pdf", "title": "BatchesHowTo1 (flatbread triangles) / BatchesHowTo2 (sugar snap peas)", "file_key": None, "linked_from": "Page 13", "used_for": "Reviewed — no dessert content."},
    {"type": "pagetiger_document", "title": "Virtual Kitchen (bdvzljb)", "url": "https://bills-restaurants.pagetiger.com/bdvzljb/5/page18.htm", "linked_from": "Page 1 (Home)", "used_for": "Table of contents reviewed — links back to this document; no additional dessert specs."},
    {"type": "pagetiger_document", "title": "Virtual Delivery (delivery)", "url": None, "linked_from": "Contents menu", "used_for": "Table of contents reviewed — no additional dessert specs."},
    {"type": "pagetiger_document", "title": "Drinks Specs", "url": None, "linked_from": "Contents menu", "used_for": "Table of contents reviewed — has a MILKSHAKES section (drinks; out of dessert scope)."},
]

SCOPE_DECISIONS = [
    "CORE DESSERTS: all 17 items on the 'DESSERTS SPECS' page (page 5) — record_type 'core_dessert'.",
    "ADDITIONAL DESSERTS: dishes that sit in a dessert section of another spec page or menu in the document (kids desserts, GF kids desserts, GF core menu, Deliveroo desserts, set-menu desserts, Xmas set menu, autumn/Halloween specials) — record_type 'additional_dessert'.",
    "SECTION VARIANTS: older or alternative spec versions of another dessert record whose ingredient list differs (chocolate soil tart; sticky toffee pudding without honeycomb; the home-page private-dining doughnuts) — record_type 'section_variant', linked by parent_dessert_id.",
    "DELIVERY VARIANTS: Deliveroo versions of another dessert record that are packed differently (cinnamon doughnuts, chocolate tart, triple chocolate brownie) — record_type 'delivery_variant', linked by parent_dessert_id. The plain Deliveroo mince pie has no matching core sheet and is an additional dessert.",
    "LEGACY PDF: desserts that exist only as ingredient lists in PDFs linked from the home page or the private-dining PDF — record_type 'legacy_pdf'.",
    "NAME ONLY: dessert names with no spec sheet found — record_type 'name_only'; all detail fields null.",
    "IDENTICAL SHEETS FILED ON SEVERAL PAGES (e.g. the brownie on pages 5, 19 and 22) are one record with every location listed in source.also_listed_on — not duplicates.",
    "SWEET ITEMS THAT ARE NOT DESSERTS (breakfast/brunch pancakes, porridge, granola, French toast, milkshakes) are listed in 'excluded_sweet_items' with the reason; they are NOT counted as desserts. S'mores Pancakes and Kids S'mores Pancake are counted as desserts because they are seasonal specials finished dessert-style (torched meringue, chocolate sauce), although pancake-based — this is a judgement call, flagged on both records.",
    "Kids Pancakes and GF Kids Pancakes are listed under Breakfast on the customer kids menus, so they are in the appendix rather than the dessert list.",
    "HOME-PAGE GALLERIES: the three galleries on the home page (322928, 322929, 322930; 98 undated sheets) were all reviewed. Dessert sheets that describe a dish not found elsewhere (apple crumbles) are 'additional_dessert' records with page 1 as their source; sheets that are an older version of another record are 'section_variant' or are listed under source.also_listed_on.",
    "EVERY DOWNLOADED SPEC IMAGE is either referenced by a record (dessert, component or appendix item) or listed as reviewed-not-a-dessert in the validation report (completeness check).",
]

GLOSSARY = [
    {"term": "CROCKERY", "meaning": "The box on each spec sheet listing the plates, glasses, bowls and boards the dish is served on."},
    {"term": "MEP", "meaning": "The box on each spec sheet listing the small equipment / cutlery served with the dish (e.g. 'Large Spoon', 'Teaspoon (on the plate)'). The abbreviation is not expanded anywhere in the document."},
    {"term": "PACKAGING", "meaning": "Used instead of CROCKERY/MEP on the Deliveroo (delivery) sheets — the containers and lids an order is packed in."},
    {"term": "(See Batch) / (see batch)", "meaning": "Cross-reference printed next to an ingredient meaning a separate batch card exists for it (often printed in red). Resolved to component IDs in this database where a card was found."},
    {"term": "(See How To) / (see how to)", "meaning": "Cross-reference to a 'HOW TO' preparation card (e.g. chocolate soil, brownie pieces). 'GF Oaty Crumble (see how to)' could not be resolved — no card of that name exists."},
    {"term": "Mactop", "meaning": "A cream product used for whipped creams (the Coffee Cream batch card photo shows a 'Mactop® Traditional' pack). Described only as named on the sheets."},
    {"term": "GF", "meaning": "Gluten free (as used throughout the document)."},
    {"term": "VG / VG.", "meaning": "Vegan (as used throughout the document)."},
    {"term": "AG", "meaning": "Abbreviation printed on the freeze-pancakes sheet ('Clearly label if regular or AG and freeze'); it is not explained in the document."},
    {"term": "Bill's wafer", "meaning": "A round wafer disc stamped 'Bill's' (visible in the spec photos); used plain on ice creams and dusted with beetroot powder on the Birthday Pancakes."},
    {"term": "Allergy skewer / allergy stick", "meaning": "A wooden skewer with an 'ALLERGY' flag inserted into GF/allergy orders (illustrated on the GF kids sheets). The site procedure for allergy orders is not part of this document."},
    {"term": "Step-by-step sheet", "meaning": "A companion sheet to some specs showing the same dish as numbered photos with short captions."},
    {"term": "MUST DO", "meaning": "A red heading on batch cards for instructions that must not be skipped."},
    {"term": "Not specified in source", "meaning": "Used in this database whenever the source gives no information. Never guessed or filled from general knowledge."},
]

MISSING_INFORMATION = [
    {"field": "Serving temperature", "scope": "All desserts", "detail": "No spec sheet states a serving temperature. Heating instructions that are printed (microwave/oven times, torching) are kept verbatim under cooking_instructions."},
    {"field": "Storage requirements", "scope": "All dessert dishes; most batches", "detail": "Dish sheets carry no storage instructions. Storage lines exist only where a batch card prints them (e.g. whipped vanilla cream, choc orange sauce, cinnamon sugar, freeze-pancakes how-to)."},
    {"field": "Price", "scope": "All desserts", "detail": "No per-dessert price is published in the source. Only menu-level prices exist (Mini Dessert & a Hot Drink £7.50; Kids 2 courses £7.95; Seasonal Set Menu £26.95/£31.95)."},
    {"field": "Allergens", "scope": "15 dessert records", "detail": "No published allergen entry: full-size Lemon Meringue Pie, Doughnut Tower Sharer, Celebration Brownie, Pear & Peppercorn Mess, S'mores Pancakes, Kids S'mores Pancake, Heritage Jam Doughnuts, all Deliveroo desserts and jellies, both private-dining doughnut sheets, the apple crumbles (home-page gallery), all legacy PDF items, name-only items."},
    {"field": "Allergens", "scope": "4 dessert records", "detail": "Only a low/medium-confidence match: the two coconut-ice-cream tart specs (the published entry describes the berries/orange tart), the legacy sticky toffee puddings and the April brownie pot."},
    {"field": "Allergens", "scope": "All component/batch recipes", "detail": "The Allergen Checker publishes allergens per menu dish only — never per batch or component."},
    {"field": "Microwave power / oven temperature", "scope": "Several dishes", "detail": "Microwave times are given without a power setting; oven temperature is missing for Kids Mini Doughnuts, the Deliveroo doughnuts and mince pies, and 'Heat' has no method for the mince pies on the Desserts page."},
    {"field": "Portion weights", "scope": "Several dishes", "detail": "Scoop weights are given only where printed (e.g. 'vanilla ice cream (50g)', '3x50g'); '1 scoop', '½ Clotted Cream Portion' and '1 clotted cream' have no weight."},
    {"field": "Shelf-life", "scope": "Most batches", "detail": "Printed only for choc orange sauce ('up to 3 days') and implicitly for pancakes (frozen); all other batches have no shelf-life on the card."},
    {"field": "Recipe for pre-prepared items", "scope": "Brownies, tarts, cheesecakes, mince pies, sticky toffee puddings, doughnuts, scones, ice creams", "detail": "Bought-in or centrally produced — no recipe in the document."},
    {"field": "GF Oaty Crumble recipe", "scope": "8 dessert records", "detail": "Referenced '(see how to)' on many sheets but no card of that name exists; the only crumble how-to has a blank ingredient box."},
    {"field": "Apple & maple / apple & blueberry filling recipe", "scope": "2 dessert records (apple crumbles)", "detail": "Both crumble specs say '(see batch)' but the only apple batch card ('BATCH – APPLE FILLING') lists apples and pancake syrup — no maple, no blueberry — and its crumble-topping how-to has a blank ingredient box."},
    {"field": "Mint cheesecake mix", "scope": "Christmas flowerpot", "detail": "'Mint Cheesecake Mix (See Batch)' is referenced but the only cheesecake-mix card has no mint."},
    {"field": "Hot drink", "scope": "'Mini Dessert & a Hot Drink' items; 'Donuts & Coffee'; 'Mince pie & coffee'", "detail": "The drink is part of the menu offer but is not an ingredient on any sheet and its preparation is outside this document."},
    {"field": "Photographs", "scope": "Kids BYO Pancake / GF Kids BYO Pancakes", "detail": "Illustration only — no food photo on the sheet."},
    {"field": "Per-dish recipes", "scope": "Eton Mess Sundae, Mini Eton Mess, Fresh Fruit (kids dessert)", "detail": "Named in the Garnish Guide / customer menu only; no spec sheet found anywhere in the document."},
]

HEAD_CHEF_CONFIRMATION = [
    {"id": "HC-01", "topic": "Allergen gaps", "records": ["DESSERT-005", "DESSERT-013", "DESSERT-014", "DESSERT-030", "DESSERT-032", "DESSERT-033", "DESSERT-034", "DESSERT-037", "DESSERT-038", "DESSERT-039", "DESSERT-040", "DESSERT-041", "DESSERT-042"],
     "question": "These desserts have no entry on the published Allergen Checker. Which allergen matrix applies to each?", "evidence": "Allergen Checker menus (13 saved) list no item matching these dishes."},
    {"id": "HC-02", "topic": "Which chocolate tart is served", "records": ["DESSERT-002", "DESSERT-009", "DESSERT-031", "DESSERT-038"],
     "question": "The customer menu sells one 'Chocolate & Salted Caramel Tart' described 'With mixed winter spiced berries & burnt orange', but the Desserts page has two different specs: a coconut-ice-cream version (June 26) and a berries-and-burnt-orange version titled just 'CHOCOLATE TART'. Neither mentions caramel. Which spec is current, and which allergen entry applies to the coconut version?", "evidence": "Page 5 galleries 322988 and 324079; Allergen Checker recipe 55264."},
    {"id": "HC-03", "topic": "Biscoff on the sticky toffee pudding", "records": ["DESSERT-004", "DESSERT-049"],
     "question": "The menu label says 'Biscoff Sticky Toffee & honeycomb' but the spec lists only honeycomb. The older April list had 20g Biscoff crumb + 20g Biscoff squeezable. Is Biscoff still used?", "evidence": "Page 5 gallery 322992; Desserts April PDF page 1; Garnish Guide 'Biscoff STP'."},
    {"id": "HC-04", "topic": "Mince pie quantity and 'coffee'", "records": ["DESSERT-008", "DESSERT-011"],
     "question": "'Mince pie & coffee' and 'Donuts & Coffee' list no coffee, and the published mince-pie-with-clotted-cream item says TWO pies while the spec says one. Confirm what is served.", "evidence": "Page 5 galleries 324095 and 322987; Allergen Checker recipes 55614 and 53811."},
    {"id": "HC-05", "topic": "Method vs step-by-step order", "records": ["DESSERT-001"],
     "question": "For the Christmas flowerpot the written method dusts icing sugar before placing the flowerpot, while the step-by-step sheet places it last. Which order should staff follow?", "evidence": "Page 5 gallery 322985, images 1 and 2."},
    {"id": "HC-06", "topic": "Missing recipes referenced by sheets", "records": ["DESSERT-002", "DESSERT-007", "DESSERT-015", "DESSERT-024", "DESSERT-025", "DESSERT-033", "DESSERT-034", "COMP-008"],
     "question": "Please supply the recipes/products for: GF Oaty Crumble, Mint Cheesecake Mix, Choc Chip Mix. Is 'HOW TO – BAKED CRUMBLE TOPPING' (blank ingredients) the oaty crumble?", "evidence": "See 'unresolved_references'."},
    {"id": "HC-07", "topic": "'Whipped Mactop' naming", "records": ["DESSERT-006", "DESSERT-015", "COMP-019", "COMP-021"],
     "question": "Several sheets say 'Whipped Mactop (See Batch)'; the only batch is 'WHIPPED VANILLA CREAM' (Mactop + vanilla + double cream). Confirm that is what is meant, and whether Mini LMP Pot step 5 ('10g whipped mactop') is the same as the listed 'Whipped Vanilla Cream'.", "evidence": "Page 5 galleries 322997 and 322994; page 12 gallery 323162."},
    {"id": "HC-08", "topic": "Self-contradicting sheets", "records": ["DESSERT-038", "DESSERT-050", "COMP-017", "DESSERT-025", "DESSERT-010"],
     "question": "Deliveroo tart: oaty crumble (ingredients) or Oreo crumb (method)? Private-dining doughnuts: dulce de leche (ingredients) or chocolate sauce + Bill's jam (method)? Salted caramel pot: where does the 20g chocolate sauce go? GF kids pancakes: are blueberries included?", "evidence": "Pages 16, 23 (PDF), 12, 20."},
    {"id": "HC-09", "topic": "Are the old sheets still current?", "records": ["DESSERT-013", "DESSERT-014", "DESSERT-029", "DESSERT-031", "DESSERT-024", "DESSERT-043", "DESSERT-044", "DESSERT-045", "DESSERT-046", "DESSERT-047", "DESSERT-048", "DESSERT-049", "DESSERT-053", "DESSERT-054", "DESSERT-055"],
     "question": "Doughnut Tower Sharer and Celebration Brownie are dated 01.06.23, the Student/Tour sheets 2022–2023, and the 'Desserts April' PDF is an older menu. Which of these are still served?", "evidence": "Sheet titles with dates; legacy gallery and PDF links on page 1."},
    {"id": "HC-10", "topic": "Heating settings", "records": ["DESSERT-003", "DESSERT-004", "DESSERT-007", "DESSERT-008", "DESSERT-018", "DESSERT-037", "DESSERT-040"],
     "question": "What microwave power is used, and what oven temperature/time for the items that give only a time or only 'Heat'?", "evidence": "Spec sheets give times without power/temperature."},
    {"id": "HC-11", "topic": "Safety procedures not in the document", "records": ["DESSERT-006", "DESSERT-013", "DESSERT-014", "DESSERT-007", "DESSERT-022", "DESSERT-025", "DESSERT-026", "DESSERT-027"],
     "question": "Confirm the site procedures for lit sparklers, alcohol-containing desserts (whisky butterscotch sauce) and allergy orders (allergy skewer/stick). None are covered by the spec document.", "evidence": "Sheets only list sparklers/allergy skewers as items; no procedure text."},
    {"id": "HC-12", "topic": "Desserts with no spec sheet", "records": ["DESSERT-051", "DESSERT-052"],
     "question": "'Eton Mess Sundae' and 'Mini Eton Mess' appear only in the Garnish Guide, and 'Fresh Fruit' only on the kids menu. Are these still served, and what are their specs?", "evidence": "July Garnish Guides PDF page 4; Kids Menu allergen data."},
    {"id": "HC-13", "topic": "Wrong image titles in the document's menu", "records": ["DESSERT-021", "DESSERT-022", "DESSERT-025", "DESSERT-026", "COMP-021", "COMP-023"],
     "question": "Several menu buttons open correctly named sheets but carry wrong titles (e.g. 'KIDS CHEESE & TOMATO PASTA' for the Kids Sundae, 'BATCH PISTACHIO CREAM' for Christmas Whipped Mactop, 'BATCH MACERATED PEARS' for Whisky Butterscotch Sauce). Should these be corrected at source?", "evidence": "Menu item titles in the PageTiger menu feed versus sheet titles."},
    {"id": "HC-14", "topic": "Celebration Brownie sheet title", "records": ["DESSERT-014"],
     "question": "Both Celebration Brownie images are headed 'TRIPLE CHOCOLATE BROWNIE'. Confirm the celebration version (wafer, sprinkles, sparkler) is the correct current spec.", "evidence": "Page 5 gallery 322993."},
    {"id": "HC-15", "topic": "Home-page gallery sheets (apple crumbles, private-dining doughnuts)", "records": ["DESSERT-053", "DESSERT-054", "DESSERT-055", "DESSERT-050", "COMP-036", "COMP-037"],
     "question": "The home page carries undated sheets that are not on the page-5 dessert list: Apple & Maple Crumble, Apple & Blueberry Crumble and a second 'Doughnuts – Private Dining (for 10)' (60g sugar / 150g dulce de leche plus strawberries, mint and brownie bites, versus 50g / 200g on the page-24 sheet). Are the crumbles still served, which doughnut sheet is current, and what exactly are the 'apple & maple' and 'apple & blueberry' fillings (the only batch lists apples and pancake syrup)?",
     "evidence": "Home-page galleries 322928 (items 22–25, 37) and 322930 (items 12, 14, 27, 28); page 24 gallery 323386 item 19."},
]
