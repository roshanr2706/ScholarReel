# Biology, chemistry and physics primitives: design

**Status:** open questions resolved, awaiting final approval · **Date:** 2026-11-26

## Why
Today ScholarReel can only show what its seven primitives can draw. Five of them are for CS (`byte_row`, `code_block`, `pipeline_grid`, `cache_fsm`) or math (`vector_field`). The other two, `title_card` and `equation`, are plain text. A reel about a Punnett cross, a balanced reaction or a free-body diagram therefore turns into a slideshow of text cards. The pipeline (notes → DeepSeek JSON → Kokoro → Manim → MP4) doesn't care about subject. The bottleneck is the visual vocabulary and the prompt.

## Goals
- Bio, chem and physics reels show the subject's own visuals: reactions, molecules, forces, waves, crosses, sequences and graphs.
- **The science on screen is computed, not trusted.** Wherever the answer can be worked out, the renderer or validator works it out: balancing, Punnett cells, net force, equivalent resistance, image distance, pH. The model only supplies the inputs.
- Each course sees only the primitives that fit it, so the prompt stays small and the model picks well.
- The current rule holds: the model fills parameters, and hand-written code in `worker/render_spec.py` draws them. Nothing the model writes is ever executed.

**Non-goals:** humanities subjects, photos or outside images, 3D or interactive viewers, and animation within a sentence (each sentence still gets one static visual that fades in).
**Anti-goals:** a confident, wrong visual, like an unbalanced equation, a Punnett grid that doesn't follow from its parents, or an arrow pointing the wrong way. It's better to fail validation and retry than to render wrong science.

## Approaches considered
1. **Let the model draw arbitrary shapes (coordinates, lines, labels).** It's flexible, but layout and science errors would get through unchecked, and it breaks the "nothing generated is code-like" stance. Rejected.
2. **A few generic primitives (plot, flow, cards).** Cheap, but they can't show a molecule, a circuit or a cross.
3. **A domain catalogue where the renderer computes results, filtered per course (chosen).** It's more code, but each primitive is small and self-contained, and computing the results is what makes these visuals safe to trust.

## Design

### 1. How a primitive works
- Each primitive gets a schema entry in `shared/scene-spec.schema.json` with tight bounds that make it fit the 7.8 × 6 body area, and a branch in `primitive()` in `worker/render_spec.py`.
- Some primitives also get a semantic check in `validate_spec` (`worker/engine.py`). These go into a per-primitive registry that replaces today's one-off `highlight` check.
- **Derived values come from code.** If a primitive shows a result (net force, Req, image distance, offspring ratios, pH), the renderer computes it from the inputs and draws it. The model never supplies the result to draw.
- **Claim checks.** Primitives that show a result accept an optional `claimed` value: what the narration says the answer is. The validator compares it with the computed value, within a tolerance of 2% or the stated significant figures. On a mismatch it fails with a specific message (for example `circuit: claimed Req 6 Ω, computed 4 Ω`). The existing 3-attempt retry loop sends that back to the model. The prompt asks the model to fill `claimed` whenever its narration states the number. That keeps narration and visual consistent and catches the model's arithmetic mistakes.
- **Narration check (decided 2026-11-26).** When a visual has `claimed`, the narration of that beat must state it. Numbers are pulled from the narration after the SAY step, so both digits ("4.5") and number words ("four point five", "a quarter") count, along with common forms like "4.5 ohms" and "45 percent". At least one of them must match `claimed` within the same tolerance. If none does, validation fails with `beat 3: narration never states the computed Req (4 Ω)`, and the retry loop fixes it. The narration must also not state a *different* value for the same quantity: a number followed by the same unit that's outside tolerance fails too. Numbers that are the visual's own inputs are allowed, though: a free-body narration can say "10 newtons of gravity and 4 of friction" before it says the net force. Beats without `claimed` aren't checked.

### 2. Shared typesetting
- **Formulas.** Parameters carry plain strings like `C6H12O6`, `SO4^2-`, `Fe^3+`, `H2O(l)`. The renderer parses them and sets subscripts, superscripts and state symbols itself, by positioning scaled `Text` pieces rather than relying on Unicode subscript glyphs. That's safer, because CMU Serif may not have those glyphs. The same parser feeds the atom count used to check balance.
- **Units.** `m/s^2`, `kg·m/s`, `mol/L`, `Ω`, `°C`, `nm`, `bp` are parsed into a value, its unit and a superscript. One unit table drives both the display and unit cancelling in `dimensional_analysis`.
- **Element data.** A bundled `shared/elements.json` holds symbol, name, Z, group, period, molar mass, electronegativity, atomic radius and the known exceptions to electron configuration (Cr, Cu and so on). It's used by the formula parser, `periodic_table` and `orbital_diagram`. There's no network access.
- **Genetic code.** The standard codon table lives in `worker/render_spec.py` or a shared JSON file, and `sequence` uses it.

### 3. Subject-aware menus
- `shared/subjects.json` maps course-code prefixes (`BIOL`, `CHEM`, `PHYS`, `MATH`, `CPSC`…) to a subject family. If no prefix matches, keywords in the course title decide. Anything still unmatched gets **general STEM**: the core primitives plus everything except the CS-only ones.
- Each family lists its allowed primitives. `make_script` (`worker/script.py`) and `rewrite_spec` (`worker/fix.py`) send a **filtered schema**: the full schema with `definitions.visual.oneOf` reduced to that menu. They also send one tiny example per allowed primitive. The prompt's word "STEM" stays, and examples like `byte_row` are only shown to CS courses.
- **Validation accepts any valid primitive**, so a stray off-menu choice that is still correct won't fail a job. The menu only steers the model.
- v1 derives the family only from `shared/subjects.json`, with no database column and no UI (decided 2026-11-26). An editable override is listed under Later.

| Family | Gets |
|---|---|
| Biology | core + biology + `energy_diagram`, `molecule`, `periodic_table` |
| Chemistry | core + chemistry + `energy_bars`, `field_lines` |
| Physics | core + physics + `vector_field` |
| Math | core + `vector_field`, `vector_add` |
| CS | core + today's CS primitives |

### 4. Prompt changes
- Narration says formulas in words ("H two O", "C O two") or by name ("water"), and visuals use the formula strings. The validator rejects raw formula tokens like `H2O` in narration, and the retry message explains why.
- Numbers in narration that a visual derives should appear in that visual's `claimed`.
- Pronunciations: IUPAC names, species names and units go through the existing pronunciation layer. Seed `say-table.json` with common chemistry and biology terms that Kokoro gets wrong. The builder finds these by listening to the smoke reels.

## Primitive catalogue
Limits are the starting bounds. The builder can tighten them once the smoke renders show what fits.

### Core (all STEM families)
| Primitive | Inputs | Computed / checked |
|---|---|---|
| `plot` | up to 2 axes `{label, unit, min, max, scale: linear\|log}`; up to 3 curves, each a whitelisted family (`linear`, `quadratic`, `power`, `exponential`, `logistic`, `sine`, `inverse`, `gaussian`, `michaelis_menten`) with bounded coefficients, or `points` (≤12, optional best fit); markers: point at x, vertical/horizontal line, shaded area | Renderer samples the curves itself; best-fit line by least squares; marker values read off the curve |
| `preset_graph` | `kind`: `action_potential`, `oxygen_dissociation`, `enzyme_temperature`, `enzyme_ph`, `maxwell_boltzmann`, `heating_curve`, `blackbody`; highlight one named phase | Fixed canonical shapes with correct labels |
| `bar_chart` | ≤8 bars `{label, value, error?}`, unit | Axis scale and order from the data |
| `flow` | ≤8 nodes `{id, label}`, edges `{from, to, label?}`, `layout`: `chain\|cycle\|branch\|tiers` | Validator checks the ids exist and the graph fits the layout; `tiers` also covers food webs and trophic levels |
| `compare` | 2–3 columns × ≤5 rows of short text | — |
| `term_card` | term, definition, example | — |
| `equation` (extended) | today's `expression` and `label`, plus optional `given` (≤4 `{symbol, value, unit}`) and `steps` (≤4 lines) | With `given` and a whitelisted formula id (for example `kinematics_v`, `ideal_gas`, `ohms_law`, `coulomb`), the renderer computes the result and checks `claimed` |
| `dimensional_analysis` | start `{value, unit}`, ≤4 factors `{num:{value,unit}, den:{value,unit}}` | Renderer cancels units (struck through), computes the result, and rejects a leftover unit that doesn't match the target |
| `scale_bar` | `kind`: `ph\|em_spectrum\|length\|custom_log`; ≤6 markers `{label, value}` | Markers placed on a fixed log scale; values outside the range are rejected |

### Physics
| Primitive | Inputs | Computed / checked |
|---|---|---|
| `free_body` | object `box\|ball\|block_on_incline` (angle); ≤5 forces `{name: gravity\|normal\|friction\|tension\|applied\|drag\|spring, magnitude, angleDeg}`; `showNet` | Arrows drawn to scale; net force and its direction computed; on an incline, normal force ⟂ surface is checked |
| `vector_add` | 2–3 vectors `{label, magnitude, angleDeg}`; `showComponents` | Head-to-tail layout; resultant magnitude and angle computed |
| `projectile` | v0, angle, launch height, g (default 9.81) | Trajectory, range, apex and flight time computed and marked |
| `wave` | amplitude, wavelength, `mode: traveling\|standing\|superpose`; harmonic n for standing; second wave for superpose | Nodes and antinodes and the summed waveform computed; λ and A labelled |
| `oscillator` | `spring\|pendulum`, amplitude, phase snapshot (`0\|quarter\|half\|three_quarter`) | Velocity and acceleration arrows (direction and relative size) derived from the phase |
| `collision` | two bodies `{mass, velocity}`, `elastic\|perfectly_inelastic` | Final velocities from momentum (and energy) conservation; before/after panels |
| `energy_bars` | ≤3 snapshots, each `{KE, PEg, PEs, thermal}`, optional work input | Validator checks the totals are conserved (allowing for the stated work/thermal) |
| `circuit` | battery V; `topology: series\|parallel\|series_parallel`; ≤4 resistors (Ω) | Req, total current and per-resistor current/voltage computed and labelled |
| `field_lines` | ≤3 point charges `{sign, magnitude, x, y}` | E-field lines or arrows computed from Coulomb superposition |
| `ray_diagram` | `converging_lens\|diverging_lens\|concave_mirror\|convex_mirror`, f, object distance and height | Image distance, height, real/virtual and upright/inverted from the thin-lens/mirror equation; three principal rays drawn |
| `vector_field` (existing) | unchanged | — |

### Chemistry
| Primitive | Inputs | Computed / checked |
|---|---|---|
| `reaction` | reactants/products `{coef, formula, state?}` (≤4 each); arrow `forward\|equilibrium`; conditions text; optional ΔH | **Atom and charge balance checked** using the formula parser; an unbalanced reaction fails validation with the element that's off |
| `molecule` | `smiles` (≤30 heavy atoms), `style: skeletal\|full`, optional highlighted atom indexes | Parsed and laid out in 2D by **RDKit** (`Compute2DCoords`); drawn in house style with Manim lines and text. An invalid SMILES fails validation |
| `lewis_structure` | ≤8 atoms `{element}`, bonds `{a, b, order 1–3}`, lone pairs per atom | Formal charges computed and shown; total valence electrons checked against the elements and overall charge |
| `vsepr_shape` | central atom, bonding domains, lone pairs | Shape name, ideal bond angle and a wedge/dash sketch derived from the counts |
| `orbital_diagram` | element, optional ion charge, `show: boxes\|notation\|both` | Configuration computed (Aufbau + exception table); boxes filled by Hund's rule |
| `periodic_table` | highlight ≤10 elements or a group/period/block; optional trend arrow `atomic_radius\|electronegativity\|ionization_energy` | Trend direction from fixed data; invalid symbols rejected |
| `energy_diagram` | reactant, product and Ea energies; optional catalysed Ea; ≤2 intermediates | Smooth profile; ΔH computed and labelled exo/endothermic |
| `titration_curve` | acid `strong\|weak` (Ka), titrant base `strong`, concentrations, volume | pH curve computed; equivalence and half-equivalence points marked (pKa shown for weak) |
| `ice_table` | balanced reaction, initial concentrations, K | Solves for x (quadratic, with the physical root chosen); fills the I/C/E rows; checks `claimed` |
| `phase_diagram` | `water\|co2\|generic`; optional point `{T, P}` or a path between two points | Region of the point read from fixed boundary data |

### Biology
| Primitive | Inputs | Computed / checked |
|---|---|---|
| `punnett` | parent genotypes (1–2 genes, letter alleles), `dominance: complete\|incomplete\|codominant`, optional X-linked | **Grid filled by code**; genotype and phenotype ratios computed and shown |
| `pedigree` | ≤12 people `{id, sex, affected, carrier?, generation, parents?}` | Layout by generation; validator checks the parent links are consistent; optional mode-of-inheritance check (for example an affected child of two unaffected parents rules out autosomal dominant) |
| `sequence` | `dna\|rna\|protein`, ≤24 residues; `op: none\|complement\|transcribe\|translate\|mutate` (position, new base) | Complement, transcript and translation computed from the codon table; the mutation is classified silent/missense/nonsense/frameshift |
| `gel` | ladder sizes; ≤6 lanes of fragment sizes (bp) | Band positions from log(size); out-of-range sizes rejected |
| `tree` | cladogram with ≤8 leaves as nested lists; optional traits on branches | Layout computed; validator checks it's a proper tree |
| `membrane_transport` | `diffusion\|facilitated\|active\|osmosis`, particle counts or concentrations on each side | Net direction derived from the gradient; active transport must go against it, otherwise it's rejected |
| `hardy_weinberg` | p or q (or the observed recessive phenotype frequency) | p², 2pq, q² computed and shown as bars |
| `bio_diagram` | `template`: `animal_cell\|plant_cell\|neuron\|mitochondrion\|chloroplast\|membrane\|dna_helix\|heart\|nephron`; highlight ≤4 part names from that template's fixed list | Hand-drawn template, so labels can only name real parts |

That's 9 core, 11 physics, 10 chemistry and 8 biology: 38 in all, counting today's `vector_field` and the extended `equation`.

## Rollout
Each batch is shippable on its own and adds smoke renders and tests.
1. **Foundations and first five:** filtered menus, formula/unit typesetting, `elements.json`, the semantic-check registry with claim checks, plus `plot`, `flow`, `reaction`, `free_body`, `punnett`. Also `term_card`, `compare` and the extended `equation`, which are small.
2. **Most-used next:** `molecule` (RDKit), `energy_diagram`, `orbital_diagram`, `periodic_table`, `dimensional_analysis`, `sequence`, `pedigree`, `wave`, `circuit`, `vector_add`, `projectile`.
3. **Computed specialists:** `titration_curve`, `ice_table`, `lewis_structure`, `vsepr_shape`, `phase_diagram`, `ray_diagram`, `collision`, `energy_bars`, `oscillator`, `field_lines`, `gel`, `tree`, `membrane_transport`, `hardy_weinberg`, `bar_chart`, `scale_bar`, `preset_graph`.
4. **`bio_diagram` from a curated SVG library** (changed 2026-11-27): licence-checked scientific SVGs (e.g. BioIcons, Servier) loaded with Manim's `SVGMobject`, each with fixed part names so labels can only name parts that exist. Most are CC-BY, so every asset gets a licence record and a burned-in credit. Curating the set is manual work, which is why it stays last.

## Testing
- `worker/tests/render_smoke.py` renders every primitive at low resolution. Each one is inspected visually once when it lands, to check fit, overlap and labels.
- Python unit tests cover each semantic check: an unbalanced reaction is rejected, the Punnett grid for `AaBb × AaBb` gives 9:3:3:1, Req for series and parallel circuits, thin-lens image distance, the ICE root choice, translation and mutation classes, the Cr/Cu configurations, and claim-check mismatches. The narration check needs tests too: digits and number words both match, a missing number fails, and a conflicting number with the same unit fails.
- One real end-to-end reel per family (bio, chem, physics) through live DeepSeek, to see how often the model picks and fills the new primitives correctly and how often claim checks force a retry.

## Risks
- **Prompt size.** The full schema roughly quadruples. Filtered menus keep each prompt to about 12–20 primitives. If that's still too long, the schema could be sent in a compact form.
- **Retry budget.** Stricter semantic checks mean more retries. If 3 attempts aren't enough in practice, raise them for science courses only, or make the error messages more specific.
- **RDKit** (approved) adds about 30–40 MB to the image. It has prebuilt Linux wheels, needs no compiler and runs without network access. Pin the version in `worker/requirements.txt`, and confirm the Docker build on can-west-5 still passes its health checks.
- The generic-content regex scans the whole spec, params included. Formula strings shouldn't trip it (`[A-Z]{2,5}\s*\d{3}`), but the smoke tests should include long formulas and sequences to confirm.

## Builder's calls
Exact bounds per primitive, the layout algorithms (flow, pedigree, tree), the colour scheme per primitive within the existing palette, the formula grammar, claim tolerances, the family keyword lists, and which formula ids `equation` supports at first.

## Open questions
1. ~~Is RDKit acceptable as a dependency?~~ **Decided 2026-11-26: yes.** Add `rdkit` to `worker/requirements.txt`; `molecule` ships in batch 2 as planned.
2. ~~Should a course's subject family be editable in the UI?~~ **Decided 2026-11-26: no.** v1 uses only the prefix and title-keyword mapping in `shared/subjects.json`, with no `subject` column and no UI. A wrong mapping is fixed by editing that file.
3. ~~Should the claim check also look for the number in the narration?~~ **Decided 2026-11-26: yes.** See the narration check under Design §1.

## Decisions on outside ideas (2026-11-27)
- **Next, in [reel quality and looks](2026-11-27-reel-quality-and-looks-design.md):** layout overlap/overflow checks, word-level timing from Kokoro's own timestamps (verified: the voice server's `/dev/captioned_speech`), per-beat render caching, and several looks. The looks reverse an earlier "one look only" call: not every reel should look like 3Blue1Brown.
- **RDKit:** batch 2, as planned.
- **Simulations** (seeded genetic drift, recorded sorting traces) are built as primitives in this renderer, not a separate system.
- **Statistics primitives** (distribution, histogram, regression) go in a later batch. CS ones (stack, heap, linked list, code trace) go in a CS batch.
- **Only if live reels show a need:** a visual-director planning call, a judge that checks claims against the uploaded notes, and Graphviz/ELK once graphs exceed what `flow` lays out.
- **No:**
  - Remotion, Motion Canvas or a second renderer
  - Blender, Three.js, 3Dmol or Mol\*
  - AI-generated images or video
  - physics engines or SPICE
  - SymPy checks
  - Vega/D3, Lottie or Shiki
  - Redis, BullMQ or Celery
  - vision-model frame review

## Later
- Animation within a sentence (forces appearing one by one, a wave travelling, a reaction arrow drawing) once static primitives are proven.
- `protein_allostery` and other structure visuals from PLAN.md's biology note, possibly as pre-rendered structures.
- Letting authors pick or swap a beat's primitive in the fix flow.
- A per-course subject override (a `subject` column on `courses`, editable in the UI) if the prefix mapping turns out to be wrong too often.
