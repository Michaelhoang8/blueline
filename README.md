# Blueline

**Hand it the drawings for a building and it tells you what to buy, where the trades will collide, and whether the schedule can be believed.**

![A tour: the building lifts apart, quantities light up, a clash is circled in red pencil, and the site schedule is tested](docs/tour.webp)

**[Open the live version](https://michaelhoang8.github.io/blueline/)** and click any part of the building.

Before anyone builds, someone has to work out how much concrete, brick and pipe to order. Someone else checks that the plumber's pipe does not run through the electrician's panel. A third person checks that the dates make sense. Blueline does all three from the original design files, on real buildings.

## What it found

| Question | Answer |
| --- | --- |
| How many boilers does this duplex need? | **2.** A plain count says 6, because three trades each drew the same two. |
| Can the measurements be trusted? | They match the design software's own figures within 2% for **98.9% of areas** and **every pipe length**. One party wall is 28% bigger than its label. |
| Where do trades collide? | **34 places**, including a light fixture inside a shower stall and a water pipe cutting into a door. |
| How many holes are needed in concrete, brick and the fire wall? | **99**, listed by size and level. |
| Does the site schedule hold together? | It looks tidy, but **61% of tasks have nothing driving their start**. Its critical path is one task: handover. |
| What happened on site? | **194 installation steps ran late**, nearly all on the façade, across trades the plan never linked together. |

![Quantities, with the exterior brick wall picked out in the building](docs/quantities.jpg)

![A light fixture and a shower stall share the same space, circled in red](docs/clash.jpg)

![Slipping one task shows which others move, and how few do](docs/schedule.jpg)

![Each brick is one installation step; red ones were late](docs/progress.jpg)

There is also an [Excel bid workbook](site/bid-workbook.xlsx) with waste, unit prices, overhead and a clash log to fill in. It comes without prices, because real ones depend on where and when you buy.

## Will the concrete hold?

<p align="center"><img src="docs/concrete.webp" alt="Two concrete cylinders in test presses. You guess whether the second one will be strong enough, then it is crushed and two rules are scored on the same mixes" width="100%"></p>

Concrete is tested by crushing cylinders of it. The result that counts comes 28 days after the pour, so crews crush one at 7 days and guess. **[Try making the call yourself](https://michaelhoang8.github.io/blueline/concrete/)** on 114 real lab mixes.

- The rule of thumb says concrete has 65% of its strength by day 7. That's right for plain cement. When half the cement is swapped for slag or fly ash, the typical figure is **47%**.
- A rule that allows for the swap cuts the typical miss from **5.2 to 2.3 MPa**, judged only on mixes it hadn't seen.
- If a job needs 25 MPa, the rule of thumb would reject **16 of 90 good mixes** at day 7. The better rule rejects **7**, and lets one weak mix through.
- Above 50 MPa neither one is safe to rely on. The day 28 test still decides.

<details>
<summary>How it was checked</summary>

The better rule uses four numbers fitted to the day 7 strength and the share of slag and fly ash. To judge it fairly, each mix is guessed by a version that never saw that combination of powders. `tests/test_concrete.py` recomputes every guess and count in Python with NumPy, separately from the JavaScript behind the page. Rebuild with `node concrete/build.mjs`.

These are lab mixes, not samples from a building site, and the 28-day results carry their own scatter.

</details>

## How it works

```
IFC models ──► measure each mesh ──► drop repeats ──► bid items ──► workbook
                      └──► test trade against trade ──► sort by what to do about it
MS Project XML ──► working-day calendar ──► critical path ──► schedule checks
Site log ──► late steps by task and week
```

- **Measuring.** Areas come from each part's silhouette and volumes from closed meshes. A mesh that is not watertight has no volume, so it is never given one. The first version skipped that check and reported ceilings 70 times too large; the comparison against the file's own figures caught it.
- **Repeats.** Parts of the same type in the same spot, drawn by different trades, count once.
- **Clashes.** Triangle against triangle, only between trades, ignoring overlaps under 10 mm. The 440 raw hits are sorted by the action they need, so routine pipes inside stud walls go last.
- **Schedule.** Forward and backward pass over the plan's own calendar. It reproduces the planner's start date for 111 of 114 tasks. Check limits follow the DCMA 14-point assessment.

## Run it

Python 3.11+ and Node 22+.

```sh
pip install -r requirements.txt && npm ci
sh scripts/fetch_data.sh        # about 65 MB of source files
python scripts/build.py         # measure, check, export
npm run build
python -m http.server -d site 8000
```

Tests: `python -m unittest discover -s tests` and `npm run test:web`. The browser and Python schedule engines are tested against each other on all 114 tasks.

## Limits

- The model and the schedule belong to **two different buildings**. No open dataset offers complete trade models and a tracked schedule for the same one.
- "On time" and "late" are the site study's own labels. Blueline counts them; it did not process the drone footage.
- Two parts of the same type drawn more than 5 cm apart are not treated as repeats, so a few valves show up as clashes instead.
- Quantities are net, before waste. A person should review them before anything is ordered.

## Sources

- **Duplex Apartment** models: BSI (2020) "Duplex Apartment Test Files," buildingSMART International, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), from the [community sample files](https://github.com/buildingsmart-community/Community-Sample-Test-Files). Meshes were simplified for the browser; measurements use the originals.
- **Schependomlaan** schedule and site log: Stijn van Schaijk, TU Eindhoven, with Hendriks Bouw en Ontwikkeling, ROOT, TNO and RAAMAC, shared for scientific and academic use through the [same collection](https://github.com/buildingsmart-community/Community-Sample-Test-Files). The raw files are downloaded, not stored here. Task names were translated from Dutch.
- **Concrete tests:** I-Cheng Yeh (1998), [Concrete Compressive Strength](https://doi.org/10.24432/C5PK67), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Typefaces: National Park, Architects Daughter, Big Shoulders Stencil and Hanken Grotesk, SIL Open Font License.

Code is [MIT licensed](LICENSE).
