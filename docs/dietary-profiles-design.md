# Individual dietary profiles and composable meal planning

## Status and scope
Design for implementation after review. No medical diet, allergy-safety certification, calorie deficit or therapeutic target is enabled by this design. All examples are illustrative, not a statement about the owner's family.

## Profile model
- One stable member ID per household member; adult/child age group, optional participation per meal, and optional temporary guest profile. Do not key health records solely by changing display names or array positions.
- Independent fields: allergens (explicit ingredients and the nine major US allergen groups, distinguishing fish, crustaceans, mollusks and specific tree nuts), intolerances (e.g., lactose), celiac/gluten avoidance, other strict exclusions, dietary pattern (vegetarian, vegan, pescatarian, religious/ethical restrictions), flexible preferences, adult goal (maintenance, weight management, muscle gain, athletic fueling), clinician-provided targets and limits, effective dates.
- Preferences and allergies are not interchangeable. An intolerance's tolerated dose is not an allergy exception; do not infer it.
- Support multiple restrictions/conditions and a goal simultaneously. Explicitly flag contradictions, do not silently drop a constraint.
- Default healthy/growth-supporting nutrition for children. No child calorie-deficit, weight-loss mode, body-weight scoring, or muscle-bulking prescription. Adult goal modes opt-in; pregnancy/lactation, frailty, eating disorder history and other circumstances needing individualized care should not be managed by automated weight goals.
- Store locally by default; opt-in encrypted household sharing with explicit disclosure that authorized household members can see dietary information. Never place profiles, medical notes or restrictions in calendar feeds, generic regional email feeds, public repositories, telemetry, or store research queries. No external health connector is needed.

## Constraint engine
1. Strict exclusions and verified clinician limits are gates, never weights. For a shared meal, use the union of constraints of people actually attending; if unknown, conservatively consider all household members.
2. Each ingredient must carry canonical identity, raw/cooked state, composition and allergen provenance. Composite products (bread, broth, sauces, spice blends, packaged goods) require actual label review where relevant. Imported recipes and unknown ingredients remain unverified. Known conflict => exclude; unknown => explicit review required; no match is not proof of allergen safety. Cross-contact cannot be inferred from recipe text or nutrient data.
3. Apply gates to draft creation, research menu selection, active and draft swaps, edits, imported recipes, sides, nutrition coach additions, leftover pairings, pantry substitutions, unplanned cooking and schedule changes. Revalidate whenever relevant input changes. Do not silently use unsafe fallback; show why no suitable plan exists and suggest safe review or alternate meal.
4. Nutrient upper and lower bounds must be separate. Missing data must never mean zero or demonstrate compliance. Track complete/partial/unknown per nutrient. Prefer a robust feasible solution; explain conflicting goals and request clinician clarification for conflicts between medical targets.
5. Rank feasible plans by individual nutrient coverage (including the weakest covered person, not only household average), verified grocery value, diversity and preference. Optimize time, seasonal food, shared packages and leftovers within constraints.
6. Shared base meal with optional individually scaled sides and add-ons. Prefer one family dinner; if necessary suggest a genuinely separate safe recipe and preparation workflow, not simply removing a topping from a dish after cooking. For allergies consider separate utensils, storage, preparation and cross-contact. Scale ingredient and actual inventory quantities from approved individual portions and meal attendance; do not count guest intake toward household coverage.

## Supported feature tiers
| Tier | Example | Requirements |
| --- | --- | --- |
| Strict food exclusions | Milk, eggs, peanuts, tree nuts, soy, wheat, fish, crustacean shellfish, sesame; other allergens; celiac/gluten avoidance | Ingredient-level evidence, unknown review and cross-contact warning. Wheat allergy is distinct from celiac disease. |
| Preferences and patterns | Vegetarian, vegan, pescatarian, pork-free, alcohol-free; lactose intolerance | Clear pattern semantics, optional exclusions and substitutions; do not claim halal/kosher certification from ingredient names. |
| Adult wellness goals | Maintain, weight management, muscle growth, endurance, healthy aging | Optional personalized targets, adequate energy and protein, meal portions, no automatic restrictive child targets. Calories/macros for all food intake cannot be inferred from 5 dinners and 4 lunches. |
| Common condition-aware planning | Hypertension/DASH-style, elevated LDL/heart-health, diabetes/prediabetes, IBS, reflux, gout | Evidence-based food pattern guidance, configurable clinician-approved targets (not treatment), distinguish triggers from universal limits, account for missing data and medications without offering dosing advice. |
| Specialist plans | CKD, dialysis, pregnancy, dysphagia, severe GI disease, complex multiple conditions | Clinician-defined requirements, no automatic therapeutic targets or claims. Kidney needs may conflict with high protein or high potassium goals. Texture modification needs specialist guidance. |

## Data and quality work required
- Existing ingredient mappings and 500 recipe drafts need culinary and provenance review. Add energy, protein, carbohydrate, fiber, total and added sugars (where available), sodium, saturated fat, potassium, phosphorus and other relevant values with verified data coverage. Keep nutrition-label units and US customary cooking measurements.
- Add portion/energy reference tools only for adults with explicit permission and sufficient inputs. Show partial daily intake from Family Fuel meals, never imply full-day intake when breakfast/snacks are missing.
- Product-level label review and safe pantry lot matching before allergen gating can be trusted. Keep product identity, ingredient statements and user review separate from generic food-composition records.
- Test milk vs lactose intolerance, wheat allergy vs celiac, nut/soy/sesame in composite ingredients, unknown imported recipes, allergies in sauces/sides and leftovers, conflicting adult muscle and renal limits, simultaneous diabetes/heart-health goals, adult goal plus growing children, guest attendance, no feasible plan, shared calendar/email privacy, and saved-plan revalidation.

## Implementation phases
1. Profile UI with clear status/consent, stable member identity, age guardrails and temporary guest profiles.
2. Canonical ingredient/allergen evidence and fail-closed constraint validation; review existing library and all mutation paths.
3. Individual portion allocation, known macro and micronutrient completeness, adult wellness goal support; validate real-world cooking and grocery quantities.
4. Configurable clinician-directed nutrient limits and condition-specific evidence; conflict resolution and validation.
5. Optional clinician-reviewed specialized templates; recipe audits and practical household workflow.

References:
- FDA, Food Allergies: https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies
- NIDDK, Healthy Eating for Adults with Chronic Kidney Disease: https://www.niddk.nih.gov/health-information/kidney-disease/chronic-kidney-disease-ckd/healthy-eating-adults-chronic-kidney-disease
- NIDDK, Diabetes Nutrition Counseling for the Non-RD: https://www.niddk.nih.gov/health-information/professionals/diabetes-discoveries-practice/diabetes-nutrition-counseling
- AAP HealthyChildren, Helping Kids Build Healthy Active Lives: https://www.healthychildren.org/English/health-issues/conditions/obesity/Pages/Obesity-Prevention-AAP-Policy-Explained.aspx
