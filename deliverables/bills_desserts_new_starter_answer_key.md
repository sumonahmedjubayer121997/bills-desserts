# Answer Key — Bill's Restaurants Dessert Training — New Starter Assessment

*For the trainer · keep this document separate from the question paper · 20 questions, 40 marks*

**How to mark**

- Each question is worth 2 marks (40 in total). Suggested pass mark: 32 — training advice, not an official rule; the head chef sets it.
- “Model answer” means any wording that carries the same facts is acceptable; where a line is quoted in “ ” it is the spec sheet's own wording.
- Every quoted line below was checked against `bills_desserts_database.json` when this key was generated (47 checks passed), so nothing here contradicts the database.
- Each answer names its **source** (record id) and its **kind**: *official* = printed on the spec sheet or published by the Allergen Checker; *database finding* = worked out from the whole document; *rule of this training material* = how to behave when the source is silent.

## Section A — How the information works

### Question 1  (2 marks)

*Question:* On the Triple Chocolate Brownie spec sheet one ingredient line reads *25g chocolate sauce (see batch)*. What does “(see batch)” tell you?

- **A.**  The sauce is bought in and there is no recipe for it
- **B.**  A separate batch card exists for the chocolate sauce — it is made to that recipe  ✔
- **C.**  The sauce has to be made in batches of 25 g
- **D.**  Any chocolate sauce can be used

**Correct answer: B.** “(see batch)” is a cross-reference: a separate batch card with the recipe for that ingredient exists. This line leads to the batch card COMP-009 “BATCH – CHOCOLATE SAUCE” (Part 4 of the manual, Sheet 7 of the Quick Reference). A is wrong because a recipe does exist; C is wrong because 25 g is the amount used per portion, not a batch size; D is wrong because the spec names the batch recipe.

**Source:** DESSERT-003 — official spec sheet text: “25g chocolate sauce (see batch)”; the link to the batch card is a finding of this database.

### Question 2  (2 marks)

*Question:* The Chocolate & Salted Caramel Tart sheet lists *10g GF Oaty crumble (see how to)*, but the document has no how-to sheet with that name. What do you do?

**Model answer:** Do not guess or invent a recipe. Ask the head chef what product or recipe is meant, and do not send the dish until you know.

**How to mark:** 1 mark for not guessing / not making it up; 1 mark for asking the head chef (a manager who checks with the head chef is also acceptable).

This is head-chef question HC-06 (“Please supply the recipes/products for: GF Oaty Crumble, Mint Cheesecake Mix, Choc Chip Mix. Is 'HOW TO – BAKED CRUMBLE TOPPING' (blank ingredients) the oaty crumble?”).

**Source:** DESSERT-002 — official spec sheet text: “10g GF Oaty crumble (see how to)”. The database records that no sheet exists: “No sheet with this title exists. The only crumble how-to is 'HOW TO – BAKED CRUMBLE TOPPING' (COMP-024), whose ingredient box is blank.”

### Question 3  (2 marks)

*Question:* A guest tells you they have a nut allergy and asks whether the Lemon Meringue Pie is safe. The Allergen Checker has no published entry for this dessert. What is the right thing to do?

**Correct answer: C.** The allergens of this dessert are *Not specified in source*: there is no official entry to read from, so nobody in the kitchen can confirm it is safe. Allergy questions are answered from the site's allergen matrix by a manager — never from memory, and never from a similar dessert.

A is wrong because a missing entry does not mean an ingredient is absent; B is wrong because another dessert's allergens say nothing about this one; D is never acceptable.

**Source:** DESSERT-005 Lemon Meringue Pie — allergen status in the database: “no published entry” (allergens left empty on purpose).

### Question 4  (2 marks)

*Question:* Five desserts on the DESSERTS SPECS page have no official allergen information. Name any three of them.

**Model answer (any three):** DESSERT-002 Chocolate & Salted Caramel Tart; DESSERT-005 Lemon Meringue Pie; DESSERT-008 Mince pie & coffee; DESSERT-013 Doughnut Tower Sharer; DESSERT-014 Celebration Brownie.

**How to mark:** 1 mark for one correct dessert, 2 marks for three. A dessert that *does* have official allergens cancels one correct answer.

**Source:** Database: these five core desserts have no official Allergen Checker labels (DESSERT-002 and DESSERT-008 have no confirmed entry; the others have no entry at all).

### Question 5  (2 marks)

*Question:* Which of these does NO spec sheet in the document state?

- **A.**  The crockery each dessert is served on
- **B.**  The quantities of the ingredients
- **C.**  The serving temperature  ✔
- **D.**  The garnish for each dessert

**Correct answer: C.** No spec sheet states a serving temperature. The same is true of the price of a dessert and of how to store a plated dessert — all three are marked *Not specified in source* throughout the manual. Heating lines that *are* printed (oven temperatures, microwave times) are kept word for word.

A, B and D are wrong: crockery, ingredient quantities and garnishes are printed on the sheets.

**Source:** Database: `serving_temperature` and `price` are empty for all 55 dessert records; `storage_requirements` is empty for every served dessert.

## Section B — The main desserts (DESSERTS SPECS page)

### Question 6  (2 marks)

*Question:* Triple Chocolate Brownie: for how long is the brownie microwaved, and what is poured around it?

**Model answer:** 10–15 seconds, then warm chocolate sauce is poured around it. Printed on the sheet: “Microwave brownie for 10-15 seconds in dish, then pour warm chocolate sauce around.” (DESSERT-003).

**How to mark:** 1 mark for 10–15 seconds; 1 mark for warm chocolate sauce around (not over) the brownie.

**Source:** DESSERT-003 Triple Chocolate Brownie — official spec sheet text: “Microwave brownie for 10-15 seconds in dish, then pour warm chocolate sauce around.”

### Question 7  (2 marks)

*Question:* Biscoff Sticky Toffee & honeycomb: write the five step-by-step captions in the right order (you may shorten the wording).

**Model answer (the five captions, in order):**

1. “Place pudding in the centre of the bowl, then microwave for 40 seconds”

2. “Microwave sauce until bubbly”

3. “Pour sauce around the pudding”

4. “Top with ice cream”

5. “Garnish with a mint sprig and srinkle of honeycomb”

**How to mark:** 2 marks for the five steps in order (wording may be shortened; “sprinkle” accepted for the printed “srinkle”); 1 mark if one step is missing or out of order; 0 if the sauce goes over the top or the ice cream goes in before the pudding.

**Source:** DESSERT-004 Biscoff Sticky Toffee & honeycomb — official step-by-step sheet text (captions 1–5). The sheet prints “srinkle”; it is kept as printed.

### Question 8  (2 marks)

*Question:* Cream Tea Scone: at what temperature, and for how long, are the scones warmed?

- **A.**  180°C for 3–4 minutes  ✔
- **B.**  200°C for 4 minutes
- **C.**  In the microwave for 40 seconds
- **D.**  No temperature is printed on the sheet

**Correct answer: A.** Printed on the sheet: “Warm scones in the oven at 180°C for 3-4 minutes.” (DESSERT-010).

B is wrong: 200 °C is the flat-top temperature of the pancake batch, not the scone oven; C is the sticky toffee pudding microwave time (DESSERT-004); D is wrong because the temperature is printed.

**Source:** DESSERT-010 Cream Tea Scone — official spec sheet text: “Warm scones in the oven at 180°C for 3-4 minutes.”

### Question 9  (2 marks)

*Question:* Tiramisu Pot: what two toppings go on top, and what does the method say to do with them?

**Model answer:** Chocolate shavings and cocoa powder. The method says: “Dust tiramisu pot with cocoa and top with chocolate shavings” (DESSERT-012). The ingredient list gives the amounts: “10g Chocolate Shavings” and “1g Cocoa Powder”.

**How to mark:** 1 mark for both toppings; 1 mark for dust / top as printed.

**Source:** DESSERT-012 Tiramisu Pot — official spec sheet text: “Dust tiramisu pot with cocoa and top with chocolate shavings”

### Question 10  (2 marks)

*Question:* Trio of mini desserts: which three desserts make up the trio, and how many shot glasses does it use?

**Model answer:** “1 Mini LMP (See Spec)”; “1 Mini Tiramisu pot (See Spec)”; “1 Salted Caramel Brownie Pot (See Spec)” — it is plated in “3x Shot Glass”, on a blue starter plate with a square napkin. Printed on the sheet: “Assemble Mini Pots per spec and plate together on a blue starter plate with napkin. Ensure a small space between glasses to stop them hitting each other.”

**How to mark:** 1 mark for the three desserts; 1 mark for three shot glasses with a small space between them.

**Source:** DESSERT-017 Trio of mini desserts — official spec sheet text (ingredient lines, crockery, method).

### Question 11  (2 marks)

*Question:* Doughnut Tower Sharer: how many mini doughnuts does it use, and where does the sparkler go?

**Model answer:** “40 mini doughnuts”. “Insert large sparkler securely in the centre.” (DESSERT-013). The sheet also says: “Serve with two jugs of extra chocolate sauce on the side.”

**How to mark:** 1 mark for 40 mini doughnuts; 1 mark for the sparkler in the centre (held by the large brownie piece in the kids sundae glass).

**Source:** DESSERT-013 Doughnut Tower Sharer — official spec sheet text (ingredient lines and service instructions).

### Question 12  (2 marks)

*Question:* Which three desserts have a sparkler printed on their spec sheet?

- **A.**  Birthday Pancakes, Doughnut Tower Sharer, Celebration Brownie  ✔
- **B.**  Triple Chocolate Brownie, Birthday Pancakes, Cream Tea Scone
- **C.**  Doughnut Tower Sharer, Mini LMP Pot, Tiramisu Pot
- **D.**  Celebration Brownie, Kids Sundae, Mince pie & butterscotch

**Correct answer: A.** Birthday Pancakes, Doughnut Tower Sharer, Celebration Brownie. On no other dessert sheet is a sparkler printed. Follow the site's sparkler and fire-safety procedure; light it only at the last moment before the dish leaves the pass (that procedure is not part of the spec document — head-chef question HC-11).

**Source:** Database: crockery / MEP / service lines naming a sparkler, on DESSERT-006, DESSERT-013, DESSERT-014 only.

## Section C — Kids, gluten-free and delivery desserts

### Question 13  (2 marks)

*Question:* Kids Mini Doughnuts: what does the sheet say about heating them, and is an oven temperature printed?

**Model answer:** “Heat mini doughnuts in the oven for 3-4 minutes until soft all the way through.” (DESSERT-018). No oven temperature is printed — ask the head chef rather than guessing (head-chef question HC-10).

**How to mark:** 1 mark for the heating line (oven, 3–4 minutes, until soft all the way through); 1 mark for saying that no temperature is printed.

**Source:** DESSERT-018 Kids Mini Doughnuts — official spec sheet text: “Heat mini doughnuts in the oven for 3-4 minutes until soft all the way through.” (No temperature appears anywhere on the record.)

### Question 14  (2 marks)

*Question:* Kids Sundae: the sheet says “Topped with either:”. List the ingredient lines of each of the two options.

**Model answer:** both start with “2 scoops of chosen ice cream”, then one of the two options — not both:

- Option 1: “10g Chocolate sauce (see how to)” ; “0.25 chocolate brownie (cut into cubes)” ; “1 wafer”

- Option 2: “15g Strawberry puree” ; “1 strawberry (cut into quarters)” ; “1 wafer”

**How to mark:** 1 mark for each complete option; accept a missing “(see how to)”. The option names “Chocolate brownie sundae” / “Strawberry sundae” are labels written for this database — the sheet prints the options without names.

**Source:** DESSERT-021 Kids Sundae — official spec sheet text (ingredient lines). The option labels are the database's own (see `name_basis`).

### Question 15  (2 marks)

*Question:* Which desserts have an Allergy Skewer printed on their spec sheet?

- **A.**  GF Kids Sundae, GF Kids Ice Cream (1 / 2 scoop), GF Bill's Ice Creams & Sorbet  ✔
- **B.**  Kids Sundae, Kids Brownie, Kids Ice Cream
- **C.**  Every dessert on the kids menus
- **D.**  No dessert

**Correct answer: A.** GF Kids Sundae, GF Kids Ice Cream (1 / 2 scoop), GF Bill's Ice Creams & Sorbet. Where the skewer is printed it is part of the spec. The site procedure for allergy orders is not part of the spec document (head-chef question HC-11).

**Source:** Database: crockery / service lines naming an allergy skewer, on DESSERT-022, DESSERT-026, DESSERT-027 only.

### Question 16  (2 marks)

*Question:* Cinnamon Doughnuts (Deliveroo): what packaging is listed on the sheet, and how are the sauces sent?

**Model answer:** PACKAGING: “1 Medium Rectangle & Lid”; “2 Dip Pot & Lid”. The sauces go in separate dip pots: “Add sauces to separate dip pots.” (DESSERT-037).

**How to mark:** 1 mark for the packaging (rectangle container with lid plus two dip pots with lids); 1 mark for separate dip pots.

**Source:** DESSERT-037 Cinnamon Doughnuts (Deliveroo) — official spec sheet text (PACKAGING box and method).

### Question 17  (2 marks)

*Question:* True or false? Tick one box for each statement.

| # | Statement | Answer | Printed on the sheet |
|---|---|---|---|
| 1 | Kids Ice Cream is served with 1 or 2 scoops of ice cream and a wafer. | **True** | DESSERT-019 — ingredient lines: “1 or 2 scoops of ice cream” ; “1 wafer” |
| 2 | The Ice Lolly is made in the kitchen. | **False** | DESSERT-023 — the sheet lists “1 Judes Fruit Twist” and the method is “Serve 1 ice lolly from the freezer”: it is a bought-in lolly served from the freezer. |
| 3 | Kids Brownie uses half a brownie. | **True** | DESSERT-020 — ingredient line: “1/2 brownie” |
| 4 | Kids Mini Doughnuts is a portion of six doughnuts. | **False** | DESSERT-018 — ingredient line: “3 Mini Doughnuts” |

**How to mark:** ½ mark for each correct tick (4 statements = 2 marks).

## Section D — Batch and how-to sheets

### Question 18  (2 marks)

*Question:* Chocolate Sauce batch (COMP-009): list the ingredients and the four steps, in order.

**Model answer:** ingredients: “2000g chocolate sauce base” and “400g double cream”. Steps:

1. “Weigh out Double cream and chocolate sauce base”

2. “Add the Double cream to the chocolate sauce base”

3. “Stir ingredients together well”

4. “when fully combined and smooth, decant into container.”

**How to mark:** 1 mark for both ingredients; 1 mark for the four steps in order (wording may be shortened).

The sheet prints no storage or shelf-life line for this batch.

**Source:** COMP-009 — official text of the batch sheet “BATCH – CHOCOLATE SAUCE”.

### Question 19  (2 marks)

*Question:* True or false? Tick one box for each statement.

| # | Statement | Answer | Printed on the sheet |
|---|---|---|---|
| 1 | The pancake batch must be whisked by hand. | **True** | COMP-001 — MUST DO: “Must be whisked by hand” |
| 2 | For Italian Meringue the sugar syrup goes onto the egg whites when it reaches 117°C. | **True** | COMP-013 — printed line: “Probe syrup, when it hits 117°C, pour slowly into the egg white mix and continue to whisk until white and glossy approx 10 minutes.” |
| 3 | Freeze Pancakes: the pancakes may be stored three layers deep in a gastro. | **False** | COMP-002 — printed line: “MAXIMUM 2 layers per gastro.” |
| 4 | Cinnamon Sugar is stored in an airtight container for service. | **True** | COMP-004 — printed line: “Store in airtight container for service.” |

**How to mark:** ½ mark for each correct tick (4 statements = 2 marks).

## Section E — Telling instruction from advice

### Question 20  (2 marks)

*Question:* In the training manual, which text is official Bill's instruction?

- **A.**  The “🟨 Training note” lists of common mistakes and tips
- **B.**  The text marked “🟦 Official — copied from the spec sheet”  ✔
- **C.**  The 👁 description of the photo on the spec sheet
- **D.**  The lines marked “Finding of this database”

**Correct answer: B.** Text marked “🟦 Official — copied from the spec sheet” is the company instruction, word for word. “🟦 From the spec sheet” (the tick lists) re-states those requirements in shortened wording.

A is AI-generated training advice, not official instruction; C is a description of the photo, not an ingredient list; D is a finding of this database (for example which batch sheet a “(see batch)” refers to) — useful, but not printed on any sheet. Your head chef's word overrides any training note.

**Source:** Manual, “How to use this manual → Five kinds of text”; database `conventions.official_vs_ai`: “official_information / ingredients / method / allergens are verbatim source data; training_notes, quality_checklist items and component descriptions are AI-generated and labelled as such”

---

*Generated from `bills_desserts_database.json` by `scripts/build_assessment.py`, which stops if any fact in a question or answer fails its check against the database. Rebuild: `python3 -I scripts/build_assessment.py`*

