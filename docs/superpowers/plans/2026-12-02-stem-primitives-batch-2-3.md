# STEM primitives, batches 2 and 3: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The remaining 28 primitives from the spec, minus `bio_diagram`. Batch 2 is the most-used set: `molecule`, `energy_diagram`, `orbital_diagram`, `periodic_table`, `dimensional_analysis`, `sequence`, `pedigree`, `wave`, `circuit`, `vector_add`, `projectile`. Batch 3 is the computed specialists: `titration_curve`, `ice_table`, `lewis_structure`, `vsepr_shape`, `phase_diagram`, `ray_diagram`, `collision`, `energy_bars`, `oscillator`, `field_lines`, `gel`, `tree`, `membrane_transport`, `hardy_weinberg`, `bar_chart`, `scale_bar`, `preset_graph`. As in batch 1, every result on screen is computed by our code, checked against `claimed` and the narration, and offered only to the families it fits.

**Architecture:** the batch-1 layout, with no new mechanisms.
- Science stays pure Python with no Manim, one module per domain. New modules: `units.py`, `atoms.py`, `molecules.py` (the only RDKit user), `bonding.py`, `physchem.py`, `molbio.py`, `biology.py`, `electric.py`, `waves.py`, `optics.py`, `charts.py`. `mechanics.py` and `genetics.py` grow.
- Each primitive registers a check in `worker/checks.py` that calls its module and returns a `Derived` or `None`. Nothing in `check_beat`, `_repair` or `validate_spec` changes.
- Drawing goes in four new renderer modules, so `render_stem.py` doesn't double in size: `render_chem.py`, `render_phys.py`, `render_bio.py`, `render_charts.py`. Each one registers with `render_stem.draw`. `render_stem.py` imports them at its end so `STEM_DRAW` is complete whenever `render_spec.primitive()` dispatches.
- Charts that need axes (`energy_diagram`, `titration_curve`, `phase_diagram`, `bar_chart`, `preset_graph`, `wave`) share one `chart_axes()` helper in `render_charts.py`, built the way `draw_plot` builds its axes: `Axes` without numbers and `text()` tick labels.

**Tech Stack:** Python 3 + unittest, jsonschema (Draft 7), Manim 0.19 (Cairo, `Text`/`MarkupText` only), numpy, RDKit (`rdkit==2025.3.6`, which has wheels for Python 3.11 on Linux and 3.13 on Windows).

**Spec:** `docs/superpowers/specs/2026-11-26-stem-primitives-design.md` (*Primitive catalogue*, *Rollout* batches 2–3, *Testing*, *Risks*, *Builder's calls*).

**Branch:** `claude/stem-batch-2-3-ce03f1`, cut from `stem-primitives` at `e5239d3`. Another session is changing `worker/engine.py`, `worker/script.py` and adding `scripts/` on `stem-primitives`, so this plan touches none of those. Don't merge, push or deploy.

## Global Constraints

Everything in the batch-1 plan's Global Constraints still holds: no LaTeX, nothing the model writes is executed, the 7.8 × 6 body, the claim tolerance, validation accepting any schema-valid primitive, the family only from `shared/subjects.json`, retries at 3, error messages that start with `"<primitive>: "`, and one commit per task with no attribution lines. In addition:
- **Colours come from the active look at draw time** (`look().ink`, `.muted`, `.accent`, `.curves`, `.track`, `.panel`). Fixed hue sets, like element and base colours, follow `force_color`: one bright set, plus a darker ink set for `paper`.
- **Every example passes `check_layout` in all four looks.** `test_layout.test_examples_pass_in_every_look` enforces this.
- **RDKit is imported lazily and only by `molecules.py` and the bond layout in `render_chem.py`.** Without RDKit, the `molecule` check raises `"molecule: RDKit is not installed"`, and the tests that need RDKit skip (`HAS_RDKIT`), the same way the Manim tests skip. The worker image installs it from `worker/requirements.txt`.
- **No new units outside `numbers.UNIT_FORMS`.** A primitive whose unit isn't canonical returns `unit: None` in its `Derived`, so any number in the narration can match it.
- **New claim units:** `m`, `cm`, `nm`, `km`, `g`, `g/mol`, `mL`, `M`, `Hz`, `kJ`, `kJ/mol`, `eV`, `°`, `bp`. Each takes its symbol and its spoken forms. Longest-first matching keeps `m/s` and `mol` working.
- **Don't edit** `worker/engine.py`, `worker/script.py`, `worker/fix.py` or `worker/pipeline.py`. Nothing here needs to.

## Review Focus

1. **Existing claims keep their meaning.** The new units (`m`, `°`, `M`) must not change what `quantities` returns for batch-1 narration. "30 degrees" now carries `°`, but free-body claims compare only `N`. Test: `test_numbers.test_new_units_do_not_shadow_old` ("5 mol", "3 m/s", "10 min", "2 M").
2. **RDKit missing.** On a machine without RDKit, `discover` stays green, and only the molecule tests skip.
3. **Chosen roots and branches.** The ICE root lies in the physical interval. Titration pH is solved from the charge balance, not stitched together from Henderson–Hasselbalch pieces. Projectile flight time takes the positive root. A thin lens with the object inside f gives a virtual, upright image. Each case has a test.
4. **Layout in four looks.** Dense primitives (`periodic_table`, `sequence`, `gel`, `scale_bar`, `pedigree`) are the likeliest to trip `MIN_FONT` or overlap. Their examples are sized to pass, and their bounds are tightened if they don't.
5. **Recursive schema.** `tree` adds `definitions.clade`. `filtered_schema` deep-copies all `definitions`, so the filtered prompt schema still resolves `$ref`. Test in Task 16.

---

## Recipe shared by every primitive task

Each primitive gets the batch-1 recipe plus two steps:
1. **Schema:** a `oneOf` branch under `definitions.visual` in `shared/scene-spec.schema.json`, with `additionalProperties: false`, a `const` for `primitive`, and bounds on every string, array and number.
2. **Example:** `shared/primitive-examples.json` gets `"<name>": {"hint": ..., "visual": ...}`. The hint says when to use the primitive and which `claimed` it takes.
3. **Menu:** `shared/subjects.json`, per the spec's family table. **Core** = `title_card equation plot flow compare term_card dimensional_analysis scale_bar bar_chart preset_graph`. **Biology** adds `punnett reaction pedigree sequence gel tree membrane_transport hardy_weinberg energy_diagram molecule periodic_table`. **Chemistry** adds `reaction molecule lewis_structure vsepr_shape orbital_diagram periodic_table energy_diagram titration_curve ice_table phase_diagram energy_bars field_lines`. **Physics** adds `free_body vector_add projectile wave oscillator collision energy_bars circuit field_lines ray_diagram vector_field`. **Math** adds `vector_field vector_add`. **CS** adds the four CS primitives. **General** is everything but the CS four, and it picks up new primitives on its own.
4. **Check:** `@register("<name>")` in `worker/checks.py`, which calls the domain module.
5. **Draw:** `@draw("<name>")` in the renderer module, returning a `VGroup`. It sets `.parts` where the pieces have names the narration will say (bars, people, rays, lanes), so they appear on their word.
6. **Layout and look:** `test_layout` and `test_render_stem` pick the example up automatically in all four looks.
7. **Smoke still:** `worker/tests/smoke_stills.py` (Task 0) writes one PNG per example per look. Open the night still, plus one other look for primitives with fixed hue sets, and check fit, overlap and labels.

Tests come first in every task. Run `python -m unittest worker.tests.test_<module> -v` and see the failure, implement, run it again, then run the full suite and the Manim tests with the venv Python.

---

## Batch 2

### Task 0: Groundwork

**Files:**
- Modify: `worker/numbers.py` (`UNIT_FORMS`), `worker/render_stem.py` (import the renderer modules at the end), `worker/requirements.txt` (`rdkit==2025.3.6`)
- Create: `worker/render_charts.py` with `chart_axes`, `worker/render_chem.py`, `worker/render_phys.py`, `worker/render_bio.py` (empty registrations at first), `worker/tests/smoke_stills.py`
- Test: `worker/tests/test_numbers.py`

**Interfaces:**
- `chart_axes(x: dict, y: dict, size=(6.4, 4.4), ticks_x=None, ticks_y=None) -> (VGroup, point(x, y) -> np.ndarray, Axes)`. `x` and `y` are `{label, unit?, min, max, scale?}`, as in `plot`. Explicit tick lists replace min/mid/max when given, either as values or as `(value, text)` pairs.
- `smoke_stills.py [look ...] [--only name,...]` renders each example with `fit_body` into `<scratch>/stills/<look>/<name>.png`, using `-ql` with `save_last_frame`.

- [ ] **Step 1: Failing tests.** `quantities("30 centimeters and 0.1 molar") == [(30, "cm"), (0.1, "M")]`, `quantities("104.5 degrees") == [(104.5, "°")]`, `quantities("180 grams per mole") == [(180, "g/mol")]`, `quantities("-50 kJ/mol")`. Review Focus 1: `test_new_units_do_not_shadow_old`.
- [ ] **Step 2: Implement.** Add the units and the empty modules, then run the full suite.
- [ ] **Step 3: Commit:** `feat(worker): units, chart axes and renderer modules for STEM batches 2-3`

### Task 1: `molecule`

**Files:** Create `worker/molecules.py`; modify the recipe files and `worker/requirements.txt`. Test: `worker/tests/test_molecules.py` (skips without RDKit).

**Interfaces:**
- `parse_smiles(smiles) -> Mol`
- `molar_mass(smiles) -> float`
- `layout(smiles, style) -> {"atoms": [(symbol, x, y, label, charge)], "bonds": [(a, b, order)]}`. The coordinates come from RDKit `Compute2DCoords` (CoordGen preferred), with the median bond length scaled to 1. Aromatic rings are kekulized. Skeletal style hides carbons that have bonds and gives each heteroatom its implicit-H label (`OH`, `NH2`). Full style adds explicit H atoms.
- Check → `{"label": "molar mass", "value": MolWt, "unit": "g/mol", "inputs": []}`

**Params:** `smiles` (1–80 characters), `style?` (`skeletal|full`), `highlight?` (≤6 atom indexes), `label?` (≤32), `claimed?`.

**Errors:**
- `"molecule: 'X' isn't valid SMILES"`
- `"molecule: 34 heavy atoms; at most 30 fit"`
- `"molecule: full style fits at most 12 heavy atoms; use skeletal"`
- `"molecule: highlight 9 is outside the 7 atoms"`

**Draw:** bonds as lines, with double and triple bonds offset in parallel. Bond ends are trimmed at labelled atoms. Heteroatoms use a fixed bright/ink hue set (O red, N blue, S amber, halogens green, P orange). Highlighted atoms get an accent ring. The name goes below in `muted`. The molecule is scaled to at most 7.2 × 4.8, with bonds no longer than 1.0.

- [ ] **Tests:**
  - aspirin `CC(=O)Oc1ccccc1C(=O)O` has 13 heavy atoms and a molar mass of 180.16
  - benzene has 3 double bonds after kekulization
  - ethanol's skeletal layout labels exactly one atom, `OH`
  - an invalid SMILES, `C1CC`, fails, as does a highlight out of range
  - 31 carbons fail
  - a claim of 180 g/mol goes through `check_beat` with "about one hundred eighty grams per mole"
- [ ] **Example:** aspirin, skeletal, `label: "aspirin"`, `claimed: 180.2`. **Menus:** biology, chemistry.
- [ ] **Commit:** `feat(worker): molecule primitive laid out by RDKit`

### Task 2: `periodic_table` and `orbital_diagram`

**Files:** Create `worker/atoms.py`; modify the recipe files. Test: `worker/tests/test_atoms.py`.

**Interfaces:**
- `position(symbol) -> (row, column, block)`. Rows 1–7 hold the main table. Lanthanides and actinides go in rows 8 and 9, columns 3–16, and La/Ac sit in the f rows (the IUPAC-style 15-wide f rows are a builder's call: La–Lu and Ac–Lr).
- `group_of`, `period_of`
- `configuration(symbol, charge=0) -> list[(n, l, count)]`, in filling order. The rules:
  - Madelung order, with an exception table: Cr, Cu, Nb, Mo, Ru, Rh, Pd, Ag, Pt, Au, La, Ce, Gd, Ac, Th, Pa, U, Np, Cm.
  - Cations lose electrons from the highest n first, and within an n from the highest l.
  - Anions gain electrons by Aufbau.
- `notation(config, core=True) -> list[segments]` uses noble-gas cores (`[Ar] 3d⁵ 4s¹`).
- `boxes(n, l, count) -> list[str]` fills by Hund's rule: `"ud"`, `"u"` or `""` per orbital.
- `unpaired(config) -> int`
- `TRENDS = {"atomic_radius": ("left", "down"), "electronegativity": ("right", "up"), "ionization_energy": ("right", "up")}`. Each pair is the direction it increases across a period and down a group.

**periodic_table params:**
- `highlight?`: ≤10 symbols
- `group?`: 1–18
- `period?`: 1–7
- `block?`: `s|p|d|f`
- `trend?`
- `label?`

Errors:
- `"periodic_table: 'Xx' isn't an element"`
- `"periodic_table: give highlight, group, period, block or trend"`

Draw: 18 × 7 cells of 0.40, plus the two f rows. Symbols are 13 pt. Highlighted cells are filled with the accent and the rest are outlined in `track`. Selected group, period or block cells get a 35 % accent fill. Trend arrows run along the top and the right side, labelled "{trend} increases". Highlighted elements are parts.

**orbital_diagram params:**
- `element`
- `charge?`: −3..3
- `show?`: `boxes|notation|both`
- `claimed?`: number of unpaired electrons

The check returns `{"label": "unpaired electrons", "value": n, "unit": None}`. Errors:
- `"orbital_diagram: 'Xx' isn't an element"`
- `"orbital_diagram: elements past Rn (86) aren't drawn"`
- `"orbital_diagram: Li with charge 4 has no electrons left"`

Draw: the notation line, then boxes for the subshells outside the noble-gas core (every subshell for Z ≤ 10). The arrows are up/down glyph `Arrow`s. Subshells wrap to a second row after 14 boxes.

- [ ] **Tests:**
  - Configurations: Cr = `[Ar] 3d5 4s1`, Cu = `[Ar] 3d10 4s1`, Fe³⁺ = `[Ar] 3d5` (4s emptied first), O = `1s2 2s2 2p4` with 2 unpaired, N³⁻ = Ne's configuration.
  - Positions and trends: Hund filling of p⁴ is `["ud", "u", "u"]`. Fe sits at row 4, column 8. Ce is in an f row. The trend directions hold.
  - Errors: `Xx`, `Li` with charge 4, and `Fr`.
- [ ] **Examples:** `periodic_table` highlights the halogens (`group: 17`) with the electronegativity trend. `orbital_diagram`: Fe, both, `claimed: 4`. **Menus:** periodic_table for biology and chemistry; orbital_diagram for chemistry.
- [ ] **Commit:** `feat(worker): periodic_table and orbital_diagram with computed configurations`

### Task 3: `energy_diagram`

**Files:** Create `worker/physchem.py` (the energy profile part); modify the recipe files. Test: `worker/tests/test_physchem.py`.

**Interfaces:** `energy_profile(params) -> {"points": [(x, E)], "catalysed": [(x, E)] | None, "dH": float, "peaks": [...]}`. The profile is a sequence of extrema (reactant plateau, peak, valley, …, product plateau) joined by cosine easing, so the slope is zero at every extremum. The check returns `{"label": "ΔH", "value": dH, "unit": unit if canonical, "inputs": [all energies, Ea, catalysed Ea, peak energies]}`.

**Params:**
- `reactant`, `product`: `{label ≤20, energy}`
- `ea`: >0, measured above the reactant
- `catalysedEa?`
- `intermediates?`: ≤2 × `{label?, energy, ea}`. The intermediate's energy is a valley, and its `ea` is the barrier out of it.
- `unit?`: `kJ/mol|kJ|eV`
- `claimed?`

**Errors:**
- `"energy_diagram: the peak must be above the products (Ea must exceed ΔH = 40)"`
- `"energy_diagram: catalysedEa must be below ea"`
- `"energy_diagram: intermediate 1 must sit below the peaks around it"`

**Draw:** chart axes with no numeric ticks, "energy (kJ/mol)" and "reaction progress". The catalysed path is a dashed second curve. The Ea double arrow runs from the reactant level to the first peak, labelled `Ea = 75 kJ/mol`. The ΔH double arrow sits at the products, labelled `ΔH = −50 kJ/mol (exothermic)`.

- [ ] **Tests:**
  - ΔH sign and the exo/endo label
  - the peak sits at reactant + Ea
  - the curve is monotonic between extrema
  - an Ea that doesn't clear the products fails
  - an intermediate above its peak fails
  - the ΔH claim goes through `check_beat`, and "Ea is 75 kilojoules per mole, so ΔH is −50 kJ/mol" doesn't conflict
- [ ] **Example:** an exothermic reaction with a catalysed path, `claimed: -50`. **Menus:** biology, chemistry.
- [ ] **Commit:** `feat(worker): energy_diagram primitive with computed ΔH`

### Task 4: `dimensional_analysis`

**Files:** Create `worker/units.py`; modify the recipe files. Test: `worker/tests/test_units.py`.

**Interfaces:**
- `parse_unit(text) -> Counter[str, int]`. The grammar is `term ("·"|"*" term)* ("/" term ("·" term)*)?`, where `term = name (" " qualifier)? ("^" -?digit)?`. Names are letters plus `µ Ω ° %`. A qualifier is a formula or word, so `mol O2` and `mol H2O` are different units.
- `convert(params) -> (value, leftover Counter, struck: list[(factor index, "num"|"den")])`
- `format_unit(counter) -> str`

**Params:**
- `start`: `{value, unit ≤16}`
- `factors`: 1–4 × `{num: {value, unit}, den: {value, unit}}`
- `target`: ≤16
- `label?`
- `claimed?`

**Errors:**
- `"dimensional_analysis: units left are g·mol, not g"`
- `"dimensional_analysis: factor 2 divides by zero"`
- `"dimensional_analysis: factor 1 cancels nothing"`: neither its numerator nor its denominator unit cancels anything before or after it

The check returns `{"label": "result", "value": v, "unit": canonical_unit(target), "inputs": [start value, factor values]}`.

**Draw:** the start quantity, then `×` and stacked fractions with a bar. Units that cancel are struck through with a muted line. Then `=` and the result in the accent colour. The result moves to its own line when the row is wider than 7.6.

- [ ] **Tests:**
  - 36 g H2O × (1 mol H2O / 18.02 g H2O) × (6.022e23 molecules / 1 mol H2O) = 1.2e24 molecules
  - the qualified units cancel
  - km/h → m/s (5 → 1.389)
  - powers: m^2 → cm^2
  - a leftover unit fails
  - a zero denominator fails
  - the struck list is right
- [ ] **Example:** grams of water to moles, with `claimed: 2`. **Menus:** core.
- [ ] **Commit:** `feat(worker): dimensional_analysis primitive with unit cancelling`

### Task 5: `sequence`

**Files:** Create `worker/molbio.py` (the codon table and sequence ops); modify the recipe files. Test: `worker/tests/test_molbio.py`.

**Interfaces:**
- `CODONS` (all 64 entries)
- `complement(dna)`
- `transcribe(dna, strand)`
- `translate(rna) -> list[str]`: three-letter names, stopping after `Stop`
- `mutate(seq, kind, position, base) -> str`
- `classify(original, mutant, kind) -> "silent"|"missense"|"nonsense"|"frameshift"|"in-frame"`

**Params:**
- `kind`: `dna|rna|protein`
- `residues`: 3–24 characters, upper case
- `op?`: `none|complement|transcribe|translate|mutate`
- `strand?`: `coding|template`, for `transcribe` and `translate` from DNA
- `mutation?`: `{kind: substitution|insertion|deletion, position: 1-based, base?}`
- `label?`

**Errors:**
- `"sequence: 'X' at position 5 isn't a DNA base"`
- `"sequence: complement needs DNA"`
- `"sequence: proteins only show (op none)"`
- `"sequence: mutate needs mutation"`
- `"sequence: position 4 is already G"`
- `"sequence: mutation position 30 is past the end"`

**Draw:** monospace letters in coloured boxes, using fixed base hues for A/T/U/G/C and muted for amino acids. A complement strand sits under the original with tick bonds between them. A translation groups codons with gaps and puts their amino-acid names below. A mutation shows both strands with the changed base outlined in the accent colour, plus a line naming the mutation class. Codons are parts.

- [ ] **Tests:**
  - `ATGGCC` complements to `TACCGG`
  - transcription of the coding and template strands
  - `AUGUUUUAA` translates to Met-Phe-Stop
  - substitutions classify as silent (`GCU→GCC`), missense and nonsense
  - an insertion is a frameshift
  - every error message above
- [ ] **Example:** a translate on `ATGGCCTTTAAAGGCTAA`. **Menus:** biology.
- [ ] **Commit:** `feat(worker): sequence primitive with transcription, translation and mutation classes`

### Task 6: `pedigree`

**Files:** Modify `worker/genetics.py` (`check_pedigree`, `pedigree_layout`) and the recipe files. Test: add to `worker/tests/test_genetics.py`.

**Params:**
- `people`: 2–12 × `{id ≤4, sex: male|female, affected, carrier?, generation: 1–4, parents?: [id, id]}`
- `mode?`: `autosomal_dominant|autosomal_recessive|x_linked_recessive|x_linked_dominant`
- `label?`

**Rules and errors:**
- `"pedigree: duplicate id 'II1'"`
- `"pedigree: 'II1' names unknown parent 'I9'"`
- `"pedigree: the parents of 'II1' must be one male and one female"`
- `"pedigree: 'II1' is in generation 2, so its parents must be in generation 1"`
- `"pedigree: 'I1' is marked both affected and carrier"`

**Mode checks** (the spec's "rules out" logic):
- **autosomal dominant:** an affected child needs an affected parent. `"pedigree: 'II2' is affected but neither parent is, which rules out autosomal dominant"`
- **autosomal recessive:** two affected parents can't have an unaffected child.
- **X-linked recessive:**
  - an affected daughter needs an affected father
  - an affected mother has only affected sons
  - males are never carriers
- **X-linked dominant:**
  - an affected father has only affected daughters
  - an affected child needs an affected parent

**Layout:** one row per generation (Roman numerals at the left), going down.
- Sibships are ordered by their parents' midpoint.
- A partner who married in sits right next to their partner.
- Spacing is `min(1.3, 7.0 / count)`.
- Lines:
  - a couple line between the partners
  - a drop from the couple's midpoint to a sibship bar
  - a short drop from the bar to each child

**Draw:** squares and circles 0.5 across. Affected people are filled with ink, carriers get a centre dot, and each id goes under its symbol at 16 pt. People are parts, labelled by id.

- [ ] **Tests:**
  - each error above
  - each mode's violating and valid families
  - the layout keeps partners adjacent and children under their parents, with every x in [−3.5, 3.5]
- [ ] **Example:** a three-generation autosomal recessive family with carriers. **Menus:** biology.
- [ ] **Commit:** `feat(worker): pedigree primitive with consistency and inheritance-mode checks`

### Task 7: `wave`

**Files:** Create `worker/waves.py`; modify the recipe files. Test: `worker/tests/test_waves.py`.

**Interfaces:**
- `wave_samples(params, n=240) -> dict`, with keys:
  - `x`
  - `curves`: list of y lists
  - `nodes`
  - `antinodes`
  - `derived`
- `standing_wavelength(length, n) = 2L/n`
- `superpose_amplitude(a1, λ1, a2, λ2, phase) -> float`, the peak of the sum, sampled

**Params:**
- `mode`: `traveling|standing|superpose`
- `amplitude`: 0–10
- `wavelength?`: >0, m
- `frequency?`: Hz
- `length?`: m, standing only
- `harmonic?`: 1–8
- `second?`: `{amplitude, wavelength, phaseDeg}`
- `claimed?`

**Derived:**
- traveling with frequency: `speed = fλ` (m/s)
- standing: `wavelength = 2L/n` (m)
- superpose: `resultant amplitude` (m)

**Errors:**
- `"wave: traveling and superpose need wavelength"`
- `"wave: standing needs length and harmonic"`
- `"wave: superpose needs second"`
- `"wave: give frequency only for traveling"`

**Draw:** chart axes without numbers, showing 2–2.5 wavelengths or the whole string. The λ bracket sits between two crests and the A arrow points from the axis to a crest. A standing wave shows its envelope (± curves) with dots at the nodes (N) and antinodes (A). A superposition shows the two components thin in `curves[1..2]` and the sum thick in the accent colour.

- [ ] **Tests:**
  - the third harmonic of a 1.2 m string has λ = 0.8 m and 4 nodes
  - v = fλ
  - in-phase equal waves sum to 2A, and waves in antiphase to 0
  - each error
- [ ] **Example:** a standing wave, L = 1.2 m, n = 3, `claimed: 0.8`. **Menus:** physics.
- [ ] **Commit:** `feat(worker): wave primitive with computed nodes and superposition`

### Task 8: `circuit`

**Files:** Create `worker/electric.py` (the circuit part); modify the recipe files. Test: `worker/tests/test_electric.py`.

**Interfaces:** `solve_circuit(params) -> {"req", "current", "each": [(I, V)]}`. `series_parallel` means R1 in series with the parallel group of the rest, so it needs ≥3 resistors.

**Params:**
- `voltage`: 0–1000
- `topology`
- `resistors`: 1–4 × `{label ≤4, ohms 0–1e6}`
- `find?`: `resistance|current`
- `claimed?`

Derived: `equivalent resistance` (Ω) or `current` (A). Its inputs are V, each R, and each resistor's I and V.

**Errors:**
- `"circuit: parallel needs at least 2 resistors"`
- `"circuit: series_parallel needs at least 3 resistors"`
- `"circuit: duplicate label R1"`

**Draw:** a rectangular loop with the battery on the left (long and short plates, `V` label). Resistors are zigzags, along the top for series and as vertical branches between the rails for parallel. Each resistor is labelled `R1 4 Ω`, with `2 A · 8 V` muted beneath. The summary line under the loop, `Req = 6 Ω   I = 2 A`, is in the accent colour. Resistors are parts.

- [ ] **Tests:**
  - series 2 + 4 = 6 Ω
  - parallel 6 ∥ 3 = 2 Ω
  - series_parallel 2 + (6 ∥ 3) = 4 Ω, with branch currents that sum
  - a claim mismatch gives `"claimed equivalent resistance 6 Ω, computed 4 Ω"`
  - "12 volts across 4 ohms gives 3 amps" passes with `find: current`
- [ ] **Example:** series_parallel at 12 V, `claimed: 4`. **Menus:** physics.
- [ ] **Commit:** `feat(worker): circuit primitive with computed Req and branch currents`

### Task 9: `vector_add` and `projectile`

**Files:** Modify `worker/mechanics.py` and the recipe files. Test: add to `worker/tests/test_mechanics.py`.

**Interfaces:**
- `resultant(vectors) -> (magnitude, angleDeg)`
- `trajectory(v0, angle, height, g) -> {"range", "max_height", "apex_x", "flight_time", "points"}`. The flight time is the positive root of `h + v sinθ t − ½gt² = 0`.

**vector_add params:**
- `vectors`: 2–3 × `{label ≤6, magnitude 0–1e5, angleDeg 0–360}`
- `unit`: `N|m|m/s|km|m/s^2`
- `showComponents?`
- `claimed?`

Derived: `resultant` in `unit`, with the magnitudes as inputs. Draw: head-to-tail arrows from the origin in `curves` colours, then the resultant as a dashed accent arrow labelled `R = 5 N at 37°`. With `showComponents`, it adds dashed Rx and Ry legs. Everything is scaled to fit 6.6 × 4.6. The vectors are parts.

**projectile params:**
- `v0`: 0–200
- `angleDeg`: 0–90
- `height?`: 0–500
- `g?`: 1–30
- `find?`: `range|max_height|flight_time`
- `claimed?`

Error: `"projectile: launched flat from the ground it never leaves it"` (0° with no height). Draw: the ground, the launch height, and the path, with x and y scaled independently to fill 6.8 × 3.6. The v0 arrow is tangent to the path as drawn. The apex dot is labelled `max height 5.1 m`, and the landing mark `range 35.3 m`. A `t = 2.04 s` note sits under the ground.

- [ ] **Tests:**
  - resultant of 3 N at 0° and 4 N at 90° is 5 N at 53.13°
  - opposite equal vectors give 0
  - 20 m/s at 30° from the ground: range 35.3 m, apex 5.10 m, t 2.04 s
  - launched horizontally from 20 m at 10 m/s: t 2.02 s, range 20.2 m
  - 0° from the ground fails
  - the claims go through `check_beat`
- [ ] **Examples:** vector_add with 3 and 4 N at right angles, `claimed: 5`. projectile with 20 m/s at 30°, `claimed: 35.3`. **Menus:** vector_add for physics and math; projectile for physics.
- [ ] **Commit:** `feat(worker): vector_add and projectile primitives`

## Batch 3

### Task 10: `titration_curve` and `ice_table`

**Files:** Modify `worker/physchem.py` and the recipe files. Test: add to `worker/tests/test_physchem.py`.

**Interfaces:**
- `titration_ph(acid, ka, ca, va, cb, vb) -> float`. It solves the charge balance `[H⁺] + [Na⁺] = [OH⁻] + [A⁻]` by bisection on log[H⁺], where `[A⁻] = C·Ka/(Ka + [H⁺])`, or `C` for a strong acid.
- `titration(params) -> {"veq", "ph_eq", "ph_half", "curve"}`
- `solve_ice(reactants, products, k) -> (x, rows)`. The reaction quotient is monotonic in x over the interval where every concentration stays ≥ 0, so bisection there finds the one physical root. Species with an `(s)` or `(l)` state are left out of K.

**titration_curve params:**
- `acid`: `strong|weak`
- `ka?`: 1e-12..1e-1, weak only
- `acidConc`, `acidVolume` (mL), `baseConc`
- `acidName?`
- `find?`: `equivalence_ph|half_equivalence_ph|equivalence_volume`
- `claimed?`

Derived: pH (unit None) or volume (mL). Errors:
- `"titration_curve: a weak acid needs ka"`
- `"titration_curve: half-equivalence pH is only defined for a weak acid"`

Draw: pH axis 0–14 against base volume 0–2·Veq. The equivalence dot and dashed line are labelled `equivalence 25 mL, pH 8.72`. For a weak acid, the half-equivalence dot is labelled `pKa = 4.74`.

**ice_table params:**
- `reactants`, `products`: 1–3 × `{coef 1–4, formula, initial ≥ 0}`
- `k`: >0
- `find?`: a formula in the reaction
- `claimed?`

The check runs, in order:
1. the formulas parse
2. the reaction balances (`chem.check_balance`)
3. `"ice_table: nothing can react: every initial concentration on both sides is 0"`

Derived: `x` (M), or `[formula] at equilibrium` (M). Draw: a table whose header is the species, set by `formula()`. Its rows are I, C (`−x`, `+2x`) and E (values). Under it goes `K = 50   x = 0.78 M` in the accent colour.

- [ ] **Tests:**
  - 0.1 M HCl with 0.1 M NaOH: pH 7.00 at equivalence and 1.00 at the start
  - 0.1 M acetic acid (Ka 1.8e-5), 25 mL: Veq 25 mL, half-equivalence pH 4.74 ± 0.02, equivalence pH 8.72 ± 0.05
  - ICE for H2 + I2 ⇌ 2HI with K = 50 from 1/1/0 gives x = 0.780, not the non-physical root 1.28
  - an ICE run from the products only gives a negative x
  - an unbalanced ICE fails
- [ ] **Examples:** a weak-acid titration with `find: half_equivalence_ph`, `claimed: 4.74`. The HI ICE table with `find: "HI"`, `claimed: 1.56`. **Menus:** chemistry.
- [ ] **Commit:** `feat(worker): titration_curve and ice_table with solved equilibria`

### Task 11: `lewis_structure` and `vsepr_shape`

**Files:** Create `worker/bonding.py`; modify the recipe files. Test: `worker/tests/test_bonding.py`.

**Interfaces:**
- `valence_electrons(symbol)`, for main-group elements only
- `check_lewis(params) -> {"total", "formal": [int]}`
- `vsepr(bonding, lone) -> {"geometry", "shape", "angle" | None, "positions": [(dx, dy, depth)], "lone_slots": [...]}`

**lewis_structure params:**
- `atoms`: 2–8 × `{element, lonePairs 0–4}`
- `bonds`: 1–10 × `{a, b, order 1–3}`
- `charge?`: −3..3
- `claimed?`: total valence electrons

**Errors:**
- `"lewis_structure: Fe isn't a main-group element"`
- `"lewis_structure: bond 2 joins atom 1 to itself"`
- `"lewis_structure: atoms 0 and 1 are bonded twice"`
- `"lewis_structure: atom 3 isn't bonded to anything"`
- `"lewis_structure: 18 electrons drawn, but CO2 with charge 0 has 16"`
- `"lewis_structure: H can make only one bond and has no lone pairs"`
- `"lewis_structure: N has 10 electrons around it; period-2 atoms hold at most 8"`

**Draw:** coordinates from RDKit 2D layout of the bond graph, with sanitisation off and the same scaling as `molecule`. Element symbols at 34 pt. Bonds as lines with parallel offsets. Lone pairs as dot pairs set in the widest free angular gaps. Non-zero formal charges as superscripts beside the atom. Under it, `16 valence electrons` in muted.

**vsepr_shape params:**
- `central`
- `bonding`: 2–6
- `lonePairs`: 0–3, with total domains ≤6
- `ligand?`: an element, default `H`
- `claimed?`: bond angle in °

The angle table:

| Shape | Angle |
|---|---|
| linear | 180 |
| trigonal planar | 120 |
| tetrahedral | 109.5 |
| trigonal pyramidal | 107 |
| bent (4 domains) | 104.5 |
| square planar | 90 |
| octahedral | 90 |
| T-shaped | 90 |
| linear (5 domains) | 180 |

Shapes with two angles (trigonal bipyramidal, seesaw, square pyramidal) and bent with 3 domains return `None`, so a claim there is removed by `_repair`. Lone pairs go in equatorial slots for 5 domains, trans for 6, and the top slot for 3 or 4 domains.

**Draw:** in-plane bonds as lines, bonds toward the viewer as filled wedges, and bonds away as hashed wedges. Lone pairs are lobes with two dots. An arc and the angle label sit between the first two in-plane bonds. Shape name in the accent colour, then the electron geometry in muted.

- [ ] **Tests:**
  - CO2 (O=C=O, 2 lone pairs on each O) is valid with 16 electrons and all formal charges 0
  - NH4+ with charge +1 gives N a formal charge of +1
  - an extra lone pair fails with the electron message
  - an H with 2 bonds fails
  - the VSEPR table: (2,2) is bent at 104.5, (4,2) square planar, (3,2) T-shaped
  - (7,0) is rejected by the schema
- [ ] **Examples:** a Lewis structure for CO2, `claimed: 16`. VSEPR for water, `claimed: 104.5`. **Menus:** chemistry.
- [ ] **Commit:** `feat(worker): lewis_structure and vsepr_shape primitives`

### Task 12: `phase_diagram`

**Files:** Modify `worker/physchem.py` and the recipe files. Test: add to `worker/tests/test_physchem.py`.

**Interfaces:**
- `PHASES[substance]`, which holds:
  - knots that map real T (°C) and P (atm) onto a schematic 0–1 square, piecewise linear in T and in log P, the way textbooks draw the diagram not to scale
  - the triple and critical points
  - the boundary curves in schematic space
- `phase_at(substance, T, P) -> "solid"|"liquid"|"gas"|"supercritical"|"boundary:solid/liquid"…`
- `path_phases(substance, a, b) -> list[str]`, sampled along the segment

**Params:**
- `substance`: `water|co2|generic`
- `point?`: `{T, P}`
- `path?`: 2 × `{T, P}`
- `label?`

Errors: `"phase_diagram: point at 900 °C is outside the water diagram (−50–450 °C)"`.

Water's fusion line leans left and CO2's leans right.

**Draw:** axes ticked only at the key values (triple point, 1 atm, critical point, normal melting and boiling points). Regions are named in muted text. The point is an accent dot labelled `liquid`, and the path is an arrow labelled with the phases it crosses (`solid → liquid → gas`).

- [ ] **Tests:**
  - water at 25 °C / 1 atm is liquid
  - water at −10 °C / 1 atm is solid
  - water at 150 °C / 1 atm is gas
  - water at 400 °C / 250 atm is supercritical
  - CO2 at 25 °C / 1 atm is gas, and at −60 °C / 10 atm is solid
  - water's 1 atm path from −20 to 120 °C crosses solid → liquid → gas
  - an out-of-range point fails
- [ ] **Example:** water with a heating path at 1 atm. **Menus:** chemistry.
- [ ] **Commit:** `feat(worker): phase_diagram primitive with region lookup`

### Task 13: `ray_diagram`

**Files:** Create `worker/optics.py`; modify the recipe files. Test: `worker/tests/test_optics.py`.

**Interfaces:** `image(element, f, do, ho) -> {"di", "m", "hi", "real", "upright"}`. Converging lenses and concave mirrors have f > 0; diverging and convex have f < 0. The equation is `1/f = 1/do + 1/di`, with a real image when di > 0.

**Params:**
- `element`
- `focal`: >0, the magnitude
- `objectDistance`, `objectHeight`: >0
- `unit?`: `cm|m`
- `find?`: `image_distance|magnification|image_height`
- `claimed?`

**Errors:**
- `"ray_diagram: the object is at the focal point, so no image forms"`
- `"ray_diagram: the image is 12× farther than the object; move the object away from the focal point"`

**Draw:** the optical axis with F and F′ marks. Lenses are a vertical double-arrow (heads out for converging, in for diverging) and mirrors a shallow arc. The object arrow is in ink and the image arrow in the accent colour, dashed when virtual. All three principal rays meet the element at heights ho, 0 and hi. Each leaves through the image point (real) or away from it, with a dashed back-extension (virtual). The summary reads `image: 30 cm, real, inverted, 2× bigger`.

- [ ] **Tests:**
  - converging, f 10, do 15: di 30, m −2, real, inverted
  - do 5 inside f: di −10, virtual, upright, m 2
  - diverging, f 10, do 15: di −6, m 0.4
  - concave mirror, f 10, do 30: di 15
  - convex mirror is always virtual
  - an object at F fails
- [ ] **Example:** converging lens, f 10 cm, do 15 cm, `claimed: 30`. **Menus:** physics.
- [ ] **Commit:** `feat(worker): ray_diagram primitive with thin-lens images and principal rays`

### Task 14: `collision`, `energy_bars` and `oscillator`

**Files:** Modify `worker/mechanics.py` and the recipe files. Test: add to `worker/tests/test_mechanics.py`.

**Interfaces:**
- `collide(m1, v1, m2, v2, kind) -> (v1', v2', ke_lost)`
- `check_energy_bars(params) -> Derived`
- `oscillator_state(kind, phase) -> {"x": -1|0|1, "v": …, "a": …}`, in units of the maximum. The convention is x = A cos ωt: at phase 0 the mass is at +A with v = 0 and a pointing to the centre.

**collision params:**
- `bodies`: 2 × `{label ≤8, mass 0–1e4, velocity −1e3..1e3}`, 1D, with right positive
- `type`: `elastic|perfectly_inelastic`
- `find?`: `v1|v2`
- `claimed?`

Error: `"collision: body 1 must move toward body 2 (v1 > v2)"`. Derived: `final velocity of {label}` (m/s), with the inputs, the other final velocity and the total momentum as inputs. Draw: "before" and "after" panels, with blocks whose width grows with mass^(1/3) and velocity arrows to scale (`v = 0` shown as text). The footer reads `p = 6 kg·m/s before and after`, plus `KE lost 4.5 J` when inelastic.

**energy_bars params:**
- `snapshots`: 1–3 × `{label ≤16, KE, PEg, PEs?, thermal?, work?}`, all ≥ 0 J except `work`, which is the external work done since the first snapshot
- `claimed?`: total energy

Error: `"energy_bars: 'bottom' totals 80 J, but the first snapshot's 100 J plus 0 J of work should give 100 J"`, using a tolerance of 2 % of the largest total or 0.5 J. Derived: `total energy` (J). Draw: grouped bars per snapshot, one bar for each energy kind used anywhere, in fixed `curves` colours. Values sit above the bars, kind labels below, and snapshot labels under each group.

**oscillator params:**
- `kind`: `spring|pendulum`
- `amplitude?`: m, spring
- `amplitudeDeg?`: 5–60, pendulum
- `phase`: `0|quarter|half|three_quarter`
- `label?`

Draw: for a spring, a wall, a zigzag spring, a block on the floor, and dashed `−A 0 +A` marks. For a pendulum, a pivot, a string, a bob, a dashed swing arc and the vertical. The v arrow is in the accent colour and the a arrow in `curves[1]`, with `v = 0` or `a = 0` shown as text. A note reads `all potential` or `all kinetic`.

- [ ] **Tests:**
  - an elastic collision of equal masses swaps velocities
  - 2 kg at 3 m/s into 1 kg at rest (elastic): v1′ = 1, v2′ = 4
  - perfectly inelastic: shared 2 m/s, KE lost 3 J
  - a non-approaching pair fails
  - conserved bars pass
  - missing energy fails with the message
  - work makes up the difference
  - each oscillator phase gives the right arrow directions
- [ ] **Examples:** an elastic collision with `find: v2`, `claimed: 4`. A ramp energy_bars at top, middle and bottom, `claimed: 100`. A spring at phase 0. **Menus:** collision, oscillator for physics; energy_bars for physics and chemistry.
- [ ] **Commit:** `feat(worker): collision, energy_bars and oscillator primitives`

### Task 15: `field_lines`

**Files:** Modify `worker/electric.py` and the recipe files. Test: add to `worker/tests/test_electric.py`.

**Interfaces:**
- `field(charges, x, y) -> (Ex, Ey)`
- `field_lines(charges) -> list[list[(x, y)]]`: RK2 with step 0.04, 8 lines per unit of charge (at most 16), starting from the positive charges. A line stops at a negative charge (r < 0.2), when it leaves the box |x| ≤ 3.6, |y| ≤ 2.6, or after 400 steps. When every charge is negative, the lines start from them and integrate backwards.

**Params:**
- `charges`: 1–3 × `{sign: "+"|"-", magnitude 1–5, x: −3..3, y: −2..2}`
- `style?`: `lines|arrows`
- `label?`

Error: `"field_lines: charges 0 and 1 are too close to draw (closer than 0.8)"`.

**Draw:** lines in `muted` with one arrowhead at the middle of each. The arrows style is a normalised grid. Charges are circles with `+` or `−`, warm for positive and cool for negative (bright and ink pairs).

- [ ] **Tests:**
  - a single charge's lines are radial (angle constant within 1°)
  - a dipole line from + ends within 0.2 of −
  - a field at the midpoint of a dipole points from + to −
  - charges too close fail
- [ ] **Example:** a dipole. **Menus:** physics, chemistry.
- [ ] **Commit:** `feat(worker): field_lines primitive from Coulomb superposition`

### Task 16: `gel`, `tree` and `membrane_transport`

**Files:** Extend `worker/molbio.py` (gel) and create `worker/biology.py` (tree, membrane), then modify the recipe files. The schema gains `definitions.clade`. Test: add to `worker/tests/test_molbio.py`; create `worker/tests/test_biology.py`.

**gel**
- **Interfaces:** `band_y(size, ladder) -> float` in [0, 1], linear in log10(size), with the largest size at the wells (0).
- **Params:**
  - `ladder`: 2–10 sizes, 10–50000 bp
  - `lanes`: 1–6 × `{label ≤10, bands: 1–6 × bp}`
  - `label?`
- **Error:** `"gel: lane 'B' has a 30000 bp band, outside the ladder (100–10000 bp)"`.
- **Draw:** a panel-filled gel with wells. The ladder is on the left with size labels at 14 pt. Bands are short thick lines in the accent colour, and lane labels sit above. Lanes are parts.

**tree**
- **Interfaces:**
  - `leaves(clade)`
  - `check_tree(params)`
  - `tree_layout(clade) -> (nodes: {path: (x, y)}, edges)`: leaves on the right, evenly spaced top to bottom, the root on the left, and each node's x set by its height
- **Params:**
  - `tree`: a `clade` (a leaf string ≤16, or an array of 2–4 clades)
  - `traits?`: ≤5 × `{label ≤20, clade: [leaf names]}`
  - `label?`
- **Errors:**
  - `"tree: 2–8 leaves fit, got 9"`
  - `"tree: leaf 'bird' appears twice"`
  - `"tree: trait 'feathers' names bird and lizard, which aren't one clade"`
  - `"tree: trait 'cells' marks the whole tree; there's no branch to put it on"`
- **Draw:** a rectangular cladogram, with trait ticks and their labels on the branch into each trait's clade. Leaves are parts.

**membrane_transport**
- **Interfaces:** `net_direction(mode, outside, inside) -> "in"|"out"|None`. Diffusion runs down the gradient; osmosis moves water toward more solute.
- **Params:**
  - `mode`: `diffusion|facilitated|active|osmosis`
  - `particle` ≤16
  - `outside`, `inside`: 0–12
  - `direction?`: `in|out` (required for active)
  - `label?`
- **Errors:**
  - `"membrane_transport: diffusion runs down the gradient (outside 8, inside 2), so the net movement is in, not out"`
  - `"membrane_transport: active transport needs direction"`
  - `"membrane_transport: active transport moves particles against their gradient; with more outside, pumping out runs down it"`
- **Draw:**
  - a bilayer band of head circles across the middle, with "outside" above and "inside" below
  - particles placed by a fixed jittered grid, not random
  - a channel gap (facilitated) or an `ATP` pump (active)
  - the net-movement arrow in the accent colour, captioned "net movement: into the cell" or, for osmosis, "water moves out"

**Tests:**
- gel positions are monotonic, and an out-of-range band fails
- tree:
  - the layout's y order equals leaf order
  - a trait clade check
  - duplicates and 9 leaves fail
  - the filtered schema keeps `definitions.clade` (Review Focus 5)
- membrane: each mode's direction, and each error

**Examples:** a gel of a restriction digest with 3 lanes; a vertebrate cladogram with 5 leaves and 2 traits; sodium pumped out by active transport. **Menus:** biology.

**Commit:** `feat(worker): gel, tree and membrane_transport primitives`

### Task 17: `hardy_weinberg`

**Files:** Modify `worker/genetics.py` and the recipe files. Test: add to `worker/tests/test_genetics.py`.

**Params:**
- `given`: `p|q|q2`
- `value`: 0–1, exclusive
- `find?`: `p|q|p2|2pq|q2`
- `population?`: 1–1e9
- `claimed?`

Derived: each `find` has its own label, with unit None and the other frequencies as inputs. The hint asks for decimals.

**Draw:**
- `p = 0.7   q = 0.3` at the top
- `p² + 2pq + q² = 1`
- three bars (AA, Aa, aa), with the found bar in the accent colour
- values above the bars, and counts `(420 of 1000)` when `population` is set

**Tests:** given q² = 0.09: q = 0.3, 2pq = 0.42. Given p = 0.6: q² = 0.16. A claim mismatch fails.

**Example:** q² = 0.16, `find: 2pq`, `claimed: 0.48`. **Menus:** biology.

**Commit:** `feat(worker): hardy_weinberg primitive`

### Task 18: `bar_chart`, `scale_bar` and `preset_graph`

**Files:** Create `worker/charts.py`; modify the recipe files. Test: `worker/tests/test_charts.py`.

**Interfaces:**
- `nice_ticks(lo, hi, n=4) -> list[float]`, on the 1-2-5 steps
- `SCALES[kind] -> {"min", "max", "log", "unit", "bands": [...]}`
- `PRESETS[kind] -> {"x", "y", "curves": [[(x, y)]], "phases": {name: {"kind": "span"|"point"|"line", ...}}}`. The curves are sampled from fixed closed forms:
  - Hill (n 2.7, P50 26 mmHg)
  - Planck at 3000, 4000 and 5000 K
  - Maxwell–Boltzmann at two temperatures
  - piecewise heating and action-potential shapes
  - a skewed enzyme–temperature curve and a Gaussian enzyme–pH curve

**bar_chart params:**
- `bars`: 2–8 × `{label ≤14, value, error?}`
- `unit?`, `yLabel?`
- `highlight?`: an index

Errors:
- `"bar_chart: every value is 0"`
- `"bar_chart: error must be ≥ 0"`
- `"bar_chart: highlight 9 is past the last bar"`

Draw: nice ticks, wrapped labels, values above the bars and I-beam error bars. Bars are parts.

**scale_bar params:**
- `kind`: `ph|em_spectrum|length|custom_log`
- `markers`: 1–6 × `{label ≤16, value}`
- `range?`, `unit?` (custom_log only)
- `label?`

Errors:
- `"scale_bar: marker 'X' at 1e5 m is outside the em_spectrum scale (1e-12–1000 m)"`
- `"scale_bar: custom_log needs range with 0 < min < max"`

Draw: a coloured bar, with pH segments or EM bands. Markers alternate above and below on leader lines. Markers are parts.

**preset_graph params:**
- `kind`
- `highlight?`: a phase name
- `label?`

Error: `"preset_graph: heating_curve has no phase 'peak'; use one of …"`. Draw: chart axes with the kind's fixed key ticks and the curve(s). The highlighted phase is overlaid in the accent colour with its label.

**Tests:**
- `nice_ticks(0, 87)` gives `[0, 20, 40, 60, 80, 100]`
- pH 15 is out of range
- every preset's curves stay inside its axes
- the Wien peak of 5000 K is at 580 nm ± 5
- Hill gives 50 % at P50
- every phase name of every kind draws (in `test_render_stem`)

**Examples:**
- bar_chart: enzyme activity in 4 conditions with errors
- scale_bar: pH of household substances
- preset_graph: action_potential with `highlight: depolarization`

**Menus:** core.

**Commit:** `feat(worker): bar_chart, scale_bar and preset_graph primitives`

### Task 19: Verification and report

**Files:** Modify `README.md` (the primitive list near the primitive contract) and `PLAN.md` (one line). Leave a hand-over note in the shared notes folder.

- [ ] **Step 1:** `python -m unittest discover -s worker/tests`, using the system Python (Manim and RDKit tests skip) and then the venv Python (all run). Then `npm test`. Expected: green.
- [ ] **Step 2:** Run `smoke_stills.py` for all four looks, then open every new primitive's still in night and spot-check the rest.
- [ ] **Step 3:** Write the report: what was cut or deferred and why, and any bound tightened after the stills.
- [ ] **Step 4: Commit:** `docs: STEM primitives batches 2-3`

**Not in scope:** `bio_diagram` (batch 4), live DeepSeek reels per family (the spec's end-to-end check, which needs the dev instance and API budget), and the Docker image rebuild on can-west-5. Each goes in the report as a follow-up.
