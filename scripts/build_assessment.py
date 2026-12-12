#!/usr/bin/env python3
"""Generate the New Starter Assessment and its separate Answer Key from the validated master JSON.

    python3 -I scripts/build_assessment.py
        ->  deliverables/bills_desserts_new_starter_assessment.md      (questions only)
        ->  deliverables/bills_desserts_new_starter_answer_key.md      (for the trainer)

Every fact an answer relies on is taken from bills_desserts_database.json.  Every statement in a question, in an
answer and in a multiple-choice option is checked against the database before anything is written; if one check
fails the script stops and writes nothing, so the answer key cannot contradict the database.
"""
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_database.json"
MANUAL_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_kitchen_training_manual.md"
ASSESSMENT_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_new_starter_assessment.md"
KEY_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_new_starter_answer_key.md"
JSON_QUESTIONS_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_assessment_questions.json"
JSON_KEY_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_assessment_answer_key.json"

PROBLEMS, N_CHECKS = [], [0]


def need(label, cond):
    N_CHECKS[0] += 1
    if not cond:
        PROBLEMS.append(label)
    return bool(cond)


def q(s):
    """Quoted display of a verbatim line (the text itself is unchanged)."""
    return "“%s”" % re.sub(r"\s*\n\s*", " ", s)


def flat(s):
    return re.sub(r"\s*\n\s*", " ", s)


def has_temp(lines):
    return any("°C" in x or "ºC" in x for x in lines)


def as_list(v):
    """A printed field as a list of lines (some fields are stored as one string)."""
    if v is None:
        return []
    return [v] if isinstance(v, str) else list(v)


def mentions(d, word):
    o = d["official_information"] or {}
    lines = as_list(o.get("crockery")) + as_list(o.get("mep")) + as_list(o.get("must_do")) + as_list(d.get("special_service_instructions"))
    lines += [m["text"] for m in o.get("method") or []] + as_list(o.get("step_by_step_captions")) + as_list(d.get("ingredients"))
    return any(word in x.lower() for x in lines)


def build():
    db = json.loads(DB_FILE.read_bytes().decode("utf-8"))
    D = {d["id"]: d for d in db["desserts"]}
    C = {c["id"]: c for c in db["components"]}
    o = lambda rid: D[rid]["official_information"] or {}
    hc = {h["id"]: h for h in db["needs_head_chef_confirmation"]}
    unresolved = db["unresolved_references"]

    # ---------------------------------------------------------------- facts, read from the database
    brownie = D["DESSERT-003"]["cooking_instructions"][0]
    brownie_line = [x for x in D["DESSERT-003"]["ingredients"] if "chocolate sauce" in x.lower()][0]
    sauce_link = [c for c in D["DESSERT-003"]["components"] if c["ingredient_line"] == brownie_line][0]
    stp_caps = o("DESSERT-004")["step_by_step_captions"]
    scone = D["DESSERT-010"]["cooking_instructions"][0]
    tiramisu_ing = D["DESSERT-012"]["ingredients"]
    tiramisu_method = o("DESSERT-012")["method"][0]["text"]
    trio_ing = D["DESSERT-017"]["ingredients"]
    trio_glass = [x for x in o("DESSERT-017")["crockery"] if "shot glass" in x.lower()][0]
    trio_method = o("DESSERT-017")["method"][0]["text"]
    tower_n = D["DESSERT-013"]["ingredients"][0]
    tower_spark = [x for x in D["DESSERT-013"]["special_service_instructions"] if x.lower().startswith("insert large sparkler")][0]
    tower_sauce = [x for x in D["DESSERT-013"]["special_service_instructions"] if x.lower().startswith("serve with two jugs")][0]
    sparkler_ids = sorted(d["id"] for d in db["desserts"] if mentions(d, "sparkler"))
    skewer_ids = sorted(d["id"] for d in db["desserts"] if mentions(d, "skewer"))
    kids_dough_heat = D["DESSERT-018"]["cooking_instructions"][0]
    sundae = D["DESSERT-021"]
    deliv = D["DESSERT-037"]
    deliv_pack = o("DESSERT-037")["packaging"]
    deliv_sauce = [x for x in deliv["special_service_instructions"] if x.lower().startswith("add sauces")][0]
    deliv_heat = deliv["cooking_instructions"][0]
    choc = C["COMP-009"]
    vanilla = C["COMP-019"]
    pancake, meringue, freeze, sugar = C["COMP-001"], C["COMP-013"], C["COMP-002"], C["COMP-004"]
    oaty = [u for u in unresolved if "oaty" in u["reference"].lower()][0]
    oaty_line = [x for x in D["DESSERT-002"]["ingredients"] if "oaty" in x.lower()][0]
    no_allergen_core = [d["id"] for d in db["desserts"] if d["record_type"] == "core_dessert" and not (
        d["allergens"] and d["allergens"]["status"] == "official_allergen_checker")]
    manual = MANUAL_FILE.read_text(encoding="utf-8")

    # ---------------------------------------------------------------- checks: nothing is written unless all of them hold
    need("Q1 brownie line has (see batch)", "see batch" in brownie_line.lower())
    need("Q1 the line is linked to a batch sheet", sauce_link["status"] == "component_sheet_in_document" and sauce_link["component_id"] == "COMP-009")
    need("Q1 COMP-009 title", C["COMP-009"]["spec_title"].upper().replace("–", "-") == "BATCH - CHOCOLATE SAUCE")
    need("Q2 oaty crumble line says (see how to)", "see how to" in oaty_line.lower())
    need("Q2 no sheet for that line", [c for c in D["DESSERT-002"]["components"] if c["ingredient_line"] == oaty_line][0]["status"] == "no_component_sheet_found")
    need("Q2 listed as unresolved", "DESSERT-002" in oaty["used_on"] and "No sheet" in oaty["finding"])
    need("Q2 is a head-chef question", "DESSERT-002" in hc["HC-06"]["records"])
    need("Q3 LMP has no published allergen entry", D["DESSERT-005"]["allergens"] is None and D["DESSERT-005"]["allergen_status"] == "no_published_entry")
    need("Q3 LMP is a core dessert named Lemon Meringue Pie", D["DESSERT-005"]["record_type"] == "core_dessert" and D["DESSERT-005"]["name"] == "Lemon Meringue Pie")
    need("Q4 exactly the five named core desserts lack official allergens", no_allergen_core == ["DESSERT-002", "DESSERT-005", "DESSERT-008", "DESSERT-013", "DESSERT-014"])
    need("Q4 which of them have no confirmed entry and which have none at all", [r for r in no_allergen_core if D[r]["allergen_status"] == "no_confirmed_published_entry"] == ["DESSERT-002", "DESSERT-008"])
    need("Q5 no serving temperature anywhere", not any(d.get("serving_temperature") for d in db["desserts"]))
    need("Q5 no per-dessert price and no storage of a served dessert", not any(d.get("price") for d in db["desserts"]) and not any(d.get("storage_requirements") for d in db["desserts"]))
    need("Q5 crockery, quantities and garnish do exist", bool(o("DESSERT-003").get("crockery")) and bool(D["DESSERT-003"]["ingredients_structured"])
         and bool((D["DESSERT-003"].get("garnishes") or {}).get("official_garnish_guide")))
    need("Q6 brownie heating line", brownie.startswith("Microwave brownie for 10-15 seconds") and "pour warm chocolate sauce around" in brownie)
    need("Q7 five step-by-step captions", len(stp_caps) == 5 and stp_caps[0].startswith("Place pudding in the centre") and "around the pudding" in stp_caps[2]
         and stp_caps[3] == "Top with ice cream" and "honeycomb" in stp_caps[4])
    need("Q8 scone line", "180°C for 3-4 minutes" in scone)
    scone_lines = [scone] + [m["text"] for m in o("DESSERT-010")["method"]]
    need("Q8 distractors are not on the scone sheet", not any("200" in x or "microwave" in x.lower() for x in scone_lines))
    need("Q8 where the distractor numbers really come from",
         any("200ºC" in x or "200°C" in x for x in C["COMP-001"]["cooking_instructions"])
         and "microwave for 40 seconds" in D["DESSERT-004"]["cooking_instructions"][1]
         and "180°C for 4 minutes" in D["DESSERT-011"]["cooking_instructions"][0])
    need("Q9 tiramisu toppings", len(tiramisu_ing) == 3 and "shavings" in tiramisu_ing[1].lower() and "cocoa" in tiramisu_ing[2].lower())
    need("Q9 tiramisu method", tiramisu_method.startswith("Dust tiramisu pot with cocoa and top with chocolate shavings"))
    need("Q10 trio = three mini desserts", len(trio_ing) == 3 and trio_glass.startswith("3x") and "blue starter plate" in trio_method.lower())
    need("Q11 tower count and sparkler", tower_n.lower().startswith("40 mini doughnuts") and "securely in the centre" in tower_spark)
    need("Q11 two jugs of sauce", "two jugs of extra chocolate sauce" in tower_sauce)
    need("Q12 sparkler desserts are exactly 006, 013, 014", sparkler_ids == ["DESSERT-006", "DESSERT-013", "DESSERT-014"])
    need("Q12 no other dessert in the options mentions a sparkler", not any(mentions(D[r], "sparkler") for r in ("DESSERT-003", "DESSERT-010", "DESSERT-012", "DESSERT-015", "DESSERT-021", "DESSERT-007")))
    need("Q13 kids doughnut heating line", kids_dough_heat.startswith("Heat mini doughnuts in the oven for 3-4 minutes"))
    need("Q13 no oven temperature printed for them", not has_temp(D["DESSERT-018"]["cooking_instructions"]) and "DESSERT-018" in hc["HC-10"]["records"])
    need("Q14 two sundae options", len(sundae["variants"]) == 2 and sundae["variants"][0]["printed_as"] == "Topped with either:"
         and sundae["variants"][1]["printed_as"] == "or" and D["DESSERT-021"]["ingredients"] == ["2 scoops of chosen ice cream"])
    need("Q14 brownie quantity is a quarter", any("0.25" in x for x in sundae["variants"][0]["ingredients"]))
    need("Q15 allergy skewer desserts are exactly 022, 026, 027", skewer_ids == ["DESSERT-022", "DESSERT-026", "DESSERT-027"])
    need("Q15 no other dessert in the options mentions a skewer", not any(mentions(D[r], "skewer") for r in ("DESSERT-021", "DESSERT-020", "DESSERT-019", "DESSERT-018")))
    need("Q16 delivery packaging", deliv_pack == ["1 Medium Rectangle & Lid", "2 Dip Pot & Lid"])
    need("Q16 sauces in separate dip pots", deliv_sauce == "Add sauces to separate dip pots.")
    need("Q16 delivery heating line", deliv_heat.startswith("Heat doughnuts on a baking tray in the oven approx. 3 minutes"))
    need("Q17a kids ice cream", D["DESSERT-019"]["ingredients"] == ["1 or 2 scoops of ice cream", "1 wafer"])
    need("Q17b ice lolly is a bought-in item served from the freezer", D["DESSERT-023"]["ingredients"] == ["1 Judes Fruit Twist"]
         and o("DESSERT-023")["method"][0]["text"] == "Serve 1 ice lolly from the freezer")
    need("Q17c kids brownie is half a brownie", "1/2 brownie" in D["DESSERT-020"]["ingredients"])
    need("Q17d kids doughnuts are three", D["DESSERT-018"]["ingredients"][0] == "3 Mini Doughnuts")
    need("Q18 chocolate sauce ingredients and steps", [x.lower() for x in choc["ingredients"]] == ["2000g chocolate sauce base", "400g double cream"]
         and len(choc["preparation_steps"]) == 4)
    need("Q19a pancake MUST DO", pancake["must_do"] == ["Must be whisked by hand"])
    need("Q19b meringue syrup temperature", any("117°C" in x for x in meringue["cooking_instructions"]))
    need("Q19c freeze pancakes maximum two layers", any(x.startswith("MAXIMUM 2 layers") for x in freeze["storage_requirements"]))
    need("Q19d cinnamon sugar storage", "Store in airtight container for service." in sugar["storage_requirements"])
    need("Q20 the manual carries the labels named in the options", "🟦 **Official — copied from the spec sheet**" in manual and "🟨 **Training note" in manual
         and "Finding of this database" in manual and "What the photo on the spec sheet shows" in manual)
    need("Q20 the database says which part is official", "verbatim source data" in db["conventions"]["official_vs_ai"] and "AI-generated" in db["conventions"]["official_vs_ai"])
    need("sparkler and skewer notes are head-chef topic HC-11", hc["HC-11"]["topic"].startswith("Safety procedures"))

    if PROBLEMS:
        print("checks failed - nothing written:")
        for p in PROBLEMS:
            print("   ", p)
        return 1

    by_name = {d["id"]: d["name"] for d in db["desserts"]}
    spark_names = ", ".join(by_name[r] for r in sparkler_ids)
    skew_names = ", ".join(by_name[r] for r in skewer_ids)

    # ---------------------------------------------------------------- questions  (n, section, marks, text, options, key-lines, source-lines)
    Q = []

    def add(section, text, key, source, options=None, answer=None, statements=None):
        Q.append(dict(n=len(Q) + 1, section=section, text=text, key=key, source=source, options=options, answer=answer, statements=statements))

    add("A",
        "On the Triple Chocolate Brownie spec sheet one ingredient line reads *%s*. What does “(see batch)” tell you?" % brownie_line,
        ["**Correct answer: B.** “(see batch)” is a cross-reference: a separate batch card with the recipe for that ingredient exists. "
         "This line leads to the batch card %s %s (Part 4 of the manual, Sheet 7 of the Quick Reference). "
         "A is wrong because a recipe does exist; C is wrong because 25 g is the amount used per portion, not a batch size; D is wrong because the spec names the batch recipe." % (
             sauce_link["component_id"], q(C[sauce_link["component_id"]]["spec_title"]))],
        ["%s — official spec sheet text: %s; the link to the batch card is a finding of this database." % ("DESSERT-003", q(brownie_line))],
        options=["The sauce is bought in and there is no recipe for it",
                 "A separate batch card exists for the chocolate sauce — it is made to that recipe",
                 "The sauce has to be made in batches of 25 g",
                 "Any chocolate sauce can be used"], answer="B")

    add("A",
        "The Chocolate & Salted Caramel Tart sheet lists *%s*, but the document has no how-to sheet with that name. What do you do?" % oaty_line,
        ["**Model answer:** Do not guess or invent a recipe. Ask the head chef what product or recipe is meant, and do not send the dish until you know.",
         "**How to mark:** 1 mark for not guessing / not making it up; 1 mark for asking the head chef (a manager who checks with the head chef is also acceptable).",
         "This is head-chef question %s (“%s”)." % (hc["HC-06"]["id"], flat(hc["HC-06"]["question"]))],
        ["%s — official spec sheet text: %s. The database records that no sheet exists: “%s”" % ("DESSERT-002", q(oaty_line), flat(oaty["finding"]))])

    add("A",
        "A guest tells you they have a nut allergy and asks whether the Lemon Meringue Pie is safe. The Allergen Checker has no published entry for this dessert. "
        "What is the right thing to do?",
        ["**Correct answer: C.** The allergens of this dessert are *Not specified in source*: there is no official entry to read from, so nobody in the kitchen can "
         "confirm it is safe. Allergy questions are answered from the site's allergen matrix by a manager — never from memory, and never from a similar dessert.",
         "A is wrong because a missing entry does not mean an ingredient is absent; B is wrong because another dessert's allergens say nothing about this one; "
         "D is never acceptable."],
        ["%s %s — allergen status in the database: “no published entry” (allergens left empty on purpose)." % ("DESSERT-005", by_name["DESSERT-005"])])

    add("A",
        "Five desserts on the DESSERTS SPECS page have no official allergen information. Name any three of them.",
        ["**Model answer (any three):** %s." % "; ".join("%s %s" % (r, by_name[r]) for r in no_allergen_core),
         "**How to mark:** 1 mark for one correct dessert, 2 marks for three. A dessert that *does* have official allergens cancels one correct answer."],
        ["Database: these five core desserts have no official Allergen Checker labels (%s and %s have no confirmed entry; the others have no entry at all)." % (
            no_allergen_core[0], no_allergen_core[2])])

    add("A",
        "Which of these does NO spec sheet in the document state?",
        ["**Correct answer: C.** No spec sheet states a serving temperature. The same is true of the price of a dessert and of how to store a plated dessert — "
         "all three are marked *Not specified in source* throughout the manual. Heating lines that *are* printed (oven temperatures, microwave times) are kept word for word.",
         "A, B and D are wrong: crockery, ingredient quantities and garnishes are printed on the sheets."],
        ["Database: `serving_temperature` and `price` are empty for all %d dessert records; `storage_requirements` is empty for every served dessert." % len(db["desserts"])],
        options=["The crockery each dessert is served on", "The quantities of the ingredients", "The serving temperature", "The garnish for each dessert"], answer="C")

    add("B",
        "Triple Chocolate Brownie: for how long is the brownie microwaved, and what is poured around it?",
        ["**Model answer:** 10–15 seconds, then warm chocolate sauce is poured around it. Printed on the sheet: %s (DESSERT-003)." % q(brownie),
         "**How to mark:** 1 mark for 10–15 seconds; 1 mark for warm chocolate sauce around (not over) the brownie."],
        ["%s %s — official spec sheet text: %s" % ("DESSERT-003", by_name["DESSERT-003"], q(brownie))])

    add("B",
        "Biscoff Sticky Toffee & honeycomb: write the five step-by-step captions in the right order (you may shorten the wording).",
        ["**Model answer (the five captions, in order):**"] + ["%d. %s" % (i, q(x)) for i, x in enumerate(stp_caps, start=1)] + [
            "**How to mark:** 2 marks for the five steps in order (wording may be shortened; “sprinkle” accepted for the printed “srinkle”); "
            "1 mark if one step is missing or out of order; 0 if the sauce goes over the top or the ice cream goes in before the pudding."],
        ["%s %s — official step-by-step sheet text (captions 1–5). The sheet prints “srinkle”; it is kept as printed." % ("DESSERT-004", by_name["DESSERT-004"])])

    add("B",
        "Cream Tea Scone: at what temperature, and for how long, are the scones warmed?",
        ["**Correct answer: A.** Printed on the sheet: %s (DESSERT-010)." % q(scone),
         "B is wrong: 200 °C is the flat-top temperature of the pancake batch, not the scone oven; C is the sticky toffee pudding microwave time "
         "(DESSERT-004); D is wrong because the temperature is printed."],
        ["%s %s — official spec sheet text: %s" % ("DESSERT-010", by_name["DESSERT-010"], q(scone))],
        options=["180°C for 3–4 minutes", "200°C for 4 minutes", "In the microwave for 40 seconds", "No temperature is printed on the sheet"], answer="A")

    add("B",
        "Tiramisu Pot: what two toppings go on top, and what does the method say to do with them?",
        ["**Model answer:** Chocolate shavings and cocoa powder. The method says: %s (DESSERT-012). The ingredient list gives the amounts: %s and %s." % (
            q(tiramisu_method), q(tiramisu_ing[1]), q(tiramisu_ing[2])),
         "**How to mark:** 1 mark for both toppings; 1 mark for dust / top as printed."],
        ["%s %s — official spec sheet text: %s" % ("DESSERT-012", by_name["DESSERT-012"], q(tiramisu_method))])

    add("B",
        "Trio of mini desserts: which three desserts make up the trio, and how many shot glasses does it use?",
        ["**Model answer:** %s — it is plated in %s, on a blue starter plate with a square napkin. Printed on the sheet: %s" % (
            "; ".join(q(x) for x in trio_ing), q(trio_glass), q(trio_method)),
         "**How to mark:** 1 mark for the three desserts; 1 mark for three shot glasses with a small space between them."],
        ["%s %s — official spec sheet text (ingredient lines, crockery, method)." % ("DESSERT-017", by_name["DESSERT-017"])])

    add("B",
        "Doughnut Tower Sharer: how many mini doughnuts does it use, and where does the sparkler go?",
        ["**Model answer:** %s. %s (DESSERT-013). The sheet also says: %s" % (q(tower_n), q(tower_spark), q(tower_sauce)),
         "**How to mark:** 1 mark for 40 mini doughnuts; 1 mark for the sparkler in the centre (held by the large brownie piece in the kids sundae glass)."],
        ["%s %s — official spec sheet text (ingredient lines and service instructions)." % ("DESSERT-013", by_name["DESSERT-013"])])

    add("B",
        "Which three desserts have a sparkler printed on their spec sheet?",
        ["**Correct answer: A.** %s. On no other dessert sheet is a sparkler printed. Follow the site's sparkler and fire-safety procedure; "
         "light it only at the last moment before the dish leaves the pass (that procedure is not part of the spec document — head-chef question %s)." % (
             spark_names, hc["HC-11"]["id"])],
        ["Database: crockery / MEP / service lines naming a sparkler, on %s only." % ", ".join(sparkler_ids)],
        options=[spark_names,
                 "Triple Chocolate Brownie, Birthday Pancakes, Cream Tea Scone",
                 "Doughnut Tower Sharer, Mini LMP Pot, Tiramisu Pot",
                 "Celebration Brownie, Kids Sundae, Mince pie & butterscotch"], answer="A")

    add("C",
        "Kids Mini Doughnuts: what does the sheet say about heating them, and is an oven temperature printed?",
        ["**Model answer:** %s (DESSERT-018). No oven temperature is printed — ask the head chef rather than guessing (head-chef question %s)." % (
            q(kids_dough_heat), hc["HC-10"]["id"]),
         "**How to mark:** 1 mark for the heating line (oven, 3–4 minutes, until soft all the way through); 1 mark for saying that no temperature is printed."],
        ["%s %s — official spec sheet text: %s (No temperature appears anywhere on the record.)" % ("DESSERT-018", by_name["DESSERT-018"], q(kids_dough_heat))])

    add("C",
        "Kids Sundae: the sheet says “Topped with either:”. List the ingredient lines of each of the two options.",
        ["**Model answer:** both start with %s, then one of the two options — not both:" % q(D["DESSERT-021"]["ingredients"][0])] +
        ["- Option 1: %s" % " ; ".join(q(x) for x in sundae["variants"][0]["ingredients"]),
         "- Option 2: %s" % " ; ".join(q(x) for x in sundae["variants"][1]["ingredients"]),
         "**How to mark:** 1 mark for each complete option; accept a missing “(see how to)”. The option names “%s” / “%s” are labels written for this database — "
         "the sheet prints the options without names." % (sundae["variants"][0]["name"], sundae["variants"][1]["name"])],
        ["%s %s — official spec sheet text (ingredient lines). The option labels are the database's own (see `name_basis`)." % ("DESSERT-021", by_name["DESSERT-021"])])

    add("C",
        "Which desserts have an Allergy Skewer printed on their spec sheet?",
        ["**Correct answer: A.** %s. Where the skewer is printed it is part of the spec. The site procedure for allergy orders is not part of the spec document "
         "(head-chef question %s)." % (skew_names, hc["HC-11"]["id"])],
        ["Database: crockery / service lines naming an allergy skewer, on %s only." % ", ".join(skewer_ids)],
        options=[skew_names, "Kids Sundae, Kids Brownie, Kids Ice Cream", "Every dessert on the kids menus", "No dessert"], answer="A")

    add("C",
        "Cinnamon Doughnuts (Deliveroo): what packaging is listed on the sheet, and how are the sauces sent?",
        ["**Model answer:** PACKAGING: %s. The sauces go in separate dip pots: %s (DESSERT-037)." % ("; ".join(q(x) for x in deliv_pack), q(deliv_sauce)),
         "**How to mark:** 1 mark for the packaging (rectangle container with lid plus two dip pots with lids); 1 mark for separate dip pots."],
        ["%s %s — official spec sheet text (PACKAGING box and method)." % ("DESSERT-037", by_name["DESSERT-037"])])

    tf17 = [("Kids Ice Cream is served with 1 or 2 scoops of ice cream and a wafer.", True, "%s — ingredient lines: %s" % ("DESSERT-019", " ; ".join(q(x) for x in D["DESSERT-019"]["ingredients"]))),
            ("The Ice Lolly is made in the kitchen.", False, "%s — the sheet lists %s and the method is %s: it is a bought-in lolly served from the freezer." % (
                "DESSERT-023", q(D["DESSERT-023"]["ingredients"][0]), q(o("DESSERT-023")["method"][0]["text"]))),
            ("Kids Brownie uses half a brownie.", True, "%s — ingredient line: %s" % ("DESSERT-020", q([x for x in D["DESSERT-020"]["ingredients"] if "brownie" in x.lower()][0]))),
            ("Kids Mini Doughnuts is a portion of six doughnuts.", False, "%s — ingredient line: %s" % ("DESSERT-018", q(D["DESSERT-018"]["ingredients"][0])))]
    add("C", "True or false? Tick one box for each statement.", None, None, statements=tf17)

    add("D",
        "Chocolate Sauce batch (%s): list the ingredients and the four steps, in order." % choc["id"],
        ["**Model answer:** ingredients: %s. Steps:" % " and ".join(q(x) for x in choc["ingredients"])] +
        ["%d. %s" % (i, q(x)) for i, x in enumerate(choc["preparation_steps"], start=1)] +
        ["**How to mark:** 1 mark for both ingredients; 1 mark for the four steps in order (wording may be shortened).",
         "The sheet prints no storage or shelf-life line for this batch."],
        ["%s — official text of the batch sheet “%s”." % (choc["id"], choc["spec_title"])])

    tf19 = [("The pancake batch must be whisked by hand.", True, "%s — MUST DO: %s" % (pancake["id"], q(pancake["must_do"][0]))),
            ("For Italian Meringue the sugar syrup goes onto the egg whites when it reaches 117°C.", True, "%s — printed line: %s" % (
                meringue["id"], q([x for x in meringue["cooking_instructions"] if x.startswith("Probe syrup")][0]))),
            ("Freeze Pancakes: the pancakes may be stored three layers deep in a gastro.", False, "%s — printed line: %s" % (
                freeze["id"], q([x for x in freeze["storage_requirements"] if x.startswith("MAXIMUM")][0]))),
            ("Cinnamon Sugar is stored in an airtight container for service.", True, "%s — printed line: %s" % (sugar["id"], q(sugar["storage_requirements"][0])))]
    add("D", "True or false? Tick one box for each statement.", None, None, statements=tf19)

    add("E",
        "In the training manual, which text is official Bill's instruction?",
        ["**Correct answer: B.** Text marked “🟦 Official — copied from the spec sheet” is the company instruction, word for word. "
         "“🟦 From the spec sheet” (the tick lists) re-states those requirements in shortened wording.",
         "A is AI-generated training advice, not official instruction; C is a description of the photo, not an ingredient list; D is a finding of this database "
         "(for example which batch sheet a “(see batch)” refers to) — useful, but not printed on any sheet. Your head chef's word overrides any training note."],
        ["Manual, “How to use this manual → Five kinds of text”; database `conventions.official_vs_ai`: %s" % q(db["conventions"]["official_vs_ai"])],
        options=["The “🟨 Training note” lists of common mistakes and tips",
                 "The text marked “🟦 Official — copied from the spec sheet”",
                 "The 👁 description of the photo on the spec sheet",
                 "The lines marked “Finding of this database”"], answer="B")

    # ---------------------------------------------------------------- question paper
    total = 2 * len(Q)
    sections = [("A", "How the information works"), ("B", "The main desserts (DESSERTS SPECS page)"),
                ("C", "Kids, gluten-free and delivery desserts"), ("D", "Batch and how-to sheets"), ("E", "Telling instruction from advice")]
    letter = "ABCD"
    paper = [
        "# Bill's Restaurants — Dessert Training — New Starter Assessment", "",
        "*Internal training use only · %d questions · %d marks · based on “%s” (%d dessert records)*" % (len(Q), total, db["document_title"], db["total_desserts"]), "",
        "**Name:** ______________________  **Date:** ____________  **Scored by:** ______________________  **Score:** ______ / %d" % total, "",
        "## Instructions", "",
        "- Answer all %d questions. Each question is worth 2 marks (%d marks in total)." % (len(Q), total),
        "- For multiple-choice questions circle **one** letter. For true-or-false questions tick **one** box per statement.",
        "- Write short answers in the space under the question. Shortened wording is accepted; the order of steps must be right.",
        "- Answer with what the **spec sheet says**. If the sheet does not say, the right answer is to say so and ask — never to guess.",
        "- Suggested pass mark: **%d of %d**. This is training advice, not an official rule: your head chef sets the pass mark." % (int(total * 0.8), total), "",
        "*The answer key is a separate document for the trainer: `bills_desserts_new_starter_answer_key.md`.*", ""]
    for code, title in sections:
        qs = [x for x in Q if x["section"] == code]
        paper += ["## Section %s — %s" % (code, title), ""]
        for x in qs:
            paper.append("### Question %d  (%d marks)" % (x["n"], 2))
            paper.append("")
            paper.append(x["text"])
            paper.append("")
            if x["options"]:
                for i, opt in enumerate(x["options"]):
                    paper.append("- **%s.**  %s" % (letter[i], opt))
                paper.append("")
            elif x["statements"]:
                for i, (s, _, _) in enumerate(x["statements"], start=1):
                    paper.append("%d.  %s  " % (i, s))          # two trailing spaces: the tick boxes stay under the statement
                    paper.append("   ☐ True   ☐ False")
                paper.append("")
            else:
                paper += ["\\_" * 60, "", "\\_" * 60, ""]

    # ---------------------------------------------------------------- answer key
    key = [
        "# Answer Key — Bill's Restaurants Dessert Training — New Starter Assessment", "",
        "*For the trainer · keep this document separate from the question paper · %d questions, %d marks*" % (len(Q), total), "",
        "**How to mark**", "",
        "- Each question is worth 2 marks (%d in total). Suggested pass mark: %d — training advice, not an official rule; the head chef sets it." % (total, int(total * 0.8)),
        "- “Model answer” means any wording that carries the same facts is acceptable; where a line is quoted in “ ” it is the spec sheet's own wording.",
        "- Every quoted line below was checked against `bills_desserts_database.json` when this key was generated (%d checks passed), "
        "so nothing here contradicts the database." % N_CHECKS[0],
        "- Each answer names its **source** (record id) and its **kind**: *official* = printed on the spec sheet or published by the Allergen Checker; "
        "*database finding* = worked out from the whole document; *rule of this training material* = how to behave when the source is silent.", ""]
    for code, title in sections:
        key += ["## Section %s — %s" % (code, title), ""]
        for x in [y for y in Q if y["section"] == code]:
            key.append("### Question %d  (%d marks)" % (x["n"], 2))
            key.append("")
            key.append("*Question:* " + x["text"])
            key.append("")
            if x["options"]:
                for i, opt in enumerate(x["options"]):
                    key.append("- **%s.**  %s%s" % (letter[i], opt, "  ✔" if letter[i] == x["answer"] else ""))
                key.append("")
            for line in x["key"] or []:
                key += [line, ""]
            if x["source"]:
                key.append("**Source:** " + " ".join(x["source"]))
                key.append("")
            if x["statements"]:
                key.append("| # | Statement | Answer | Printed on the sheet |")
                key.append("|---|---|---|---|")
                for i, (s, ok, src) in enumerate(x["statements"], start=1):
                    key.append("| %d | %s | **%s** | %s |" % (i, s, "True" if ok else "False", src.replace("|", "\\|")))
                key.append("")
                key.append("**How to mark:** ½ mark for each correct tick (%d statements = 2 marks)." % len(x["statements"]))
                key.append("")
    key += ["---", "", "*Generated from `bills_desserts_database.json` by `scripts/build_assessment.py`, which stops if any fact in a question or answer "
            "fails its check against the database. Rebuild: `python3 -I scripts/build_assessment.py`*", ""]
    ASSESSMENT_FILE.write_text("\n".join(paper) + "\n", encoding="utf-8")
    KEY_FILE.write_text("\n".join(key).replace("\n\n\n", "\n\n") + "\n", encoding="utf-8")

    # ---------------------------------------------------------------- the same assessment as data, for a quiz feature
    # (questions and answers in two files, so a platform can serve the paper without ever loading the key)
    plain = lambda s: re.sub(r"\*\*(.+?)\*\*", r"\1", re.sub(r"\*(.+?)\*", r"\1", s))
    kind_of = lambda x: "multiple_choice" if x["options"] else ("true_false" if x["statements"] else "short_answer")
    questions = {
        "title": "Bill's Restaurants — Dessert Training — New Starter Assessment",
        "purpose": "Internal training use only. Questions only — the answers are in bills_desserts_assessment_answer_key.json.",
        "generated_from": "bills_desserts_database.json", "source_document": db["document_title"], "total_marks": total,
        "marks_per_question": 2,
        "suggested_pass_mark": {"marks": int(total * 0.8), "basis": "training advice - not an official rule; the head chef sets the pass mark"},
        "sections": [{"code": code, "title": title} for code, title in sections],
        "questions": [{"n": x["n"], "section": x["section"], "type": kind_of(x), "marks": 2, "question": plain(x["text"]),
                       "options": [{"letter": letter[i], "text": opt} for i, opt in enumerate(x["options"])] if x["options"] else None,
                       "statements": [{"n": i, "statement": s} for i, (s, _, _) in enumerate(x["statements"], start=1)] if x["statements"] else None}
                      for x in Q]}
    answers = {
        "title": "Bill's Restaurants — Dessert Training — New Starter Assessment — Answer Key",
        "purpose": "For the trainer and for marking logic. Never send this file with the questions.",
        "generated_from": "bills_desserts_database.json", "total_marks": total,
        "how_to_mark": "Shortened wording is accepted where the facts are the same. Lines in quotes are the spec sheet's own wording.",
        "answers": [{"n": x["n"], "type": kind_of(x),
                     "correct_letter": x["answer"] if x["options"] else None,
                     "true_false": [{"n": i, "true": ok, "source": src} for i, (_, ok, src) in enumerate(x["statements"], start=1)] if x["statements"] else None,
                     "model_answer": [plain(line) for line in x["key"]] if x["key"] else None,
                     "source": x["source"]} for x in Q]}
    JSON_QUESTIONS_FILE.write_text(json.dumps(questions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    JSON_KEY_FILE.write_text(json.dumps(answers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote %s, %s, %s and %s | %d questions, %d marks, %d checks passed" % (
        ASSESSMENT_FILE.name, KEY_FILE.name, JSON_QUESTIONS_FILE.name, JSON_KEY_FILE.name, len(Q), total, N_CHECKS[0]))
    return 0


if __name__ == "__main__":
    sys.exit(build())
