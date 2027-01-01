# Changelog

All notable changes are listed here, newest first. Format: [Keep a Changelog](https://keepachangelog.com),
versions from git tags (setuptools-scm).

## Unreleased

### Removed (breaking)
- Cost and reliability, without deprecation: the *Cost and reliability* tab, the purchase
  cost, the cost per flight hour and the motor-out check, the price list
  (`data/prices.yaml`), the modules `predim_vtol.cost` and `predim_vtol.reliability`, the
  outputs and objectives `cost_purchase`, `cost_per_hour` and `motor_out_tw`, the project
  inputs `cost` and `motors.<i>.spin`. A project file holding them still loads: they are
  dropped. Stored runs keep the outputs they were saved with.
- The `mdo` extra: GEMSEO (`gemseo[all]`) is now a main dependency. Install with
  `pip install predim-vtol[ui]`.

### Changed (breaking)
- The cache of the PredimRC evaluations is a `joblib.Memory` folder,
  `~/.predim_vtol/predimrc_cache` by default, instead of the GEMSEO HDF5 file
  `predimrc_cache.h5`. The former file is not read: delete it; the cache fills again as
  the geometries are evaluated (about 0.3 s of Excel each). A *PredimRC cache* setting or
  `$PREDIMRC_CACHE` naming a `.h5` file gives the folder of the same name without the
  suffix. A script and the GUI can now share the cache. `encode_inputs`,
  `decode_inputs`, `encode_outputs`, `decode_outputs` and `output_names` of
  `predim_vtol.aero.cache` are removed.
- Scripts evaluating PredimRC no longer need `if __name__ == "__main__":` (the HDF5
  cache started a `multiprocessing.Manager`).

### Added
- Hosted mode, for an application deployed for several users (`PREDIM_VTOL_HOSTED=1`):
  each browser session keeps its runs, studies, user data and templates of its own and
  writes nothing on the server; the sidebar opens a results folder or a zip and downloads
  everything as a zip, a studies folder of the installed application. PredimRC, the
  settings and *Save project file* are not available there.
- Result databases (`predim_vtol.runs`): `FolderDatabase`, the folders of the studies root
  as before, and `MemoryDatabase`, the same records in memory, imported from a folder or a
  zip and exported as a zip with the layout of the studies root. `RunStore` and
  `StudyStore` take a `database`; their file formats are unchanged.

### Changed
- The motor, propeller and thrust-test databases are cached by user data folder.
- Runs and studies are written with LF line endings on every platform.
  `RunStore.save`, `RunStore.rerun` and `StudyStore.save` return the location of the record
  (its folder for a folder database).
- The exploration runs each design of experiments through a GEMSEO `DOEScenario`
  (algorithms `LHS` and `PYDOE_FULLFACT`). The Latin hypercube gives the same points as
  before for a given seed; the full factorial gives the same points, the first variable
  now varying fastest. The Exploration tab shows the true number of points of a full
  factorial. `predim_vtol.mdo.explore.samples` is replaced by `doe_settings` and
  `design_size`.
- The example scripts moved from `examples/mvp/` to `docs/examples/`, split between
  `usage/` (`optim_multicopter.py`, `optim_quadplane.py`) and `performance/`
  (`benchmark_aero.py`, `doe_timing.py`).
- `sandbox/` is no longer versioned (local experiments only).

## 0.3.1 — linked design parameters, hover calibration warning (2026-11-15)

### Added
- MDO: a design parameter can drive several project fields, `Parameter(..., linked=((path,
  factor), ...))`: the linked paths receive the value times the factor. One variable for
  symmetric motors (`motors.0.x_mm` and `motors.1.x_mm`), or a propeller diameter and the
  radius of its stopped-rotor drag source.
- GUI, Hover tab: a warning when the hover powers are recalibrated on a measured hover point
  (k_h fitted on the motors and propellers of the project): if the measurement was made with
  other propellers or motors, k_h and the vertical-phase powers are possibly wrong.

## 0.3.0 — predim-vtol (2026-11-14)

### Changed (breaking)
- Renamed the project `predimrc_wrapper` to **predim-vtol**, with no compatibility alias:
  - distribution `predim-vtol`, package `predim_vtol`, command `predim-vtol` (was
    `predimrc-ui`);
  - the PredimRC modules moved to `predim_vtol.aero.predimrc` (was
    `predimrc_wrapper.predimrc_wrapper`) and `predim_vtol.aero.cache` (was
    `predimrc_wrapper.aero_cache`);
  - environment variables `$PREDIM_VTOL_SETTINGS`, `$PREDIM_VTOL_STUDIES`,
    `$PREDIM_VTOL_TEMPLATES`, `$PREDIM_VTOL_USER_DATA` (were `$PREDIMRC_*`);
    `$PREDIMRC_PROFILES` and `$PREDIMRC_CACHE`, about PredimRC, are unchanged;
  - user folder `~/.predim_vtol`: at first use, `~/.predimrc_wrapper` is copied to it
    (settings, user data, templates; not the PredimRC cache) and left as is;
  - Windows: application in `%LOCALAPPDATA%\Programs\predim_vtol`, studies in
    `Documents\predim_vtol`, shortcut "Predim VTOL"; the installer moves the studies of a
    former installation and removes the former application and shortcut.
- The MIC cards moved from `docs/models/` to `src/predim_vtol/mic/`: they are shipped with
  the package, so the "Model cards" page also works in an installed application. Their
  Traceability section (links to the specifications) is no longer shown in the application.
- The stable requirements moved from `docs/requirements/` to `spdd/requirements/`, with the
  rest of the specifications; the README no longer points to them.
- **The wing aerodynamics no longer need Excel by default.** New field `aero.backend`:
  `simple` (default, the Python model MIC-AERO-SIMPLE, any platform) or `predimrc` (the
  PredimRC workbook, Windows and Excel; where it cannot run, the simple model is used with
  a warning). Projects without the field now use the simple model: add
  `backend: predimrc` to their `aero` block to keep PredimRC. The simple model gives
  about 25 % less minimum power than PredimRC on the reference cases (MIC card).
- `xlwings` moved to the extra `predimrc` (`pip install 'predim-vtol[predimrc]'`); the
  Windows package installs it.
- The shared inputs and outputs of the aerodynamic backends moved from
  `predim_vtol.aero.predimrc` to `predim_vtol.aero.base` (`WingGeometry`, `StabGeometry`,
  `FuselageGeometry`, `Settings`, `AeroResults`, `ImposedSpeed`, `AeroBackend`,
  `derive_drag`); `predim_vtol.settings.available_profiles` replaced by
  `predim_vtol.aero.profiles(backend, folder)`.

### Fixed
- Closing the console window of `predimrc-ui` (now `predim-vtol`) left the Excel of PredimRC running in the
  background (Python is killed without its exit handlers): Excel is now killed when the
  console closes.

### Added
- Simple aerodynamic model `predim_vtol.aero.simple` (MIC-AERO-SIMPLE): planform integrals,
  Helmbold lift slopes, DATCOM downwash, Nita-Scholz span efficiency, NeuralFoil section
  polars of 11 wing and 4 stabiliser airfoils (`aero/airfoils.yaml`, regenerated by
  `tools/airfoil_polars.py`; user airfoils in `<user data>/airfoils.yaml`), Hoerner
  fuselage drag, pitch equilibrium at every polar point; neutral point calibrated on
  PredimRC. Compared with PredimRC on 52 reference cases
  (`tests/aero/data/predimrc_reference.json`).
- `$PREDIM_VTOL_HOME`: the tool folder (portable installation, tests).
- Releases: pushing a tag `vX.Y.Z` publishes a GitHub release (`.github/workflows/release.yml`)
  with the Windows zip, the wheel, the dependency constraints and one-line installers:
  `install-windows.ps1` (PowerShell) and `install.sh` (Linux, macOS: uv tool with the
  release constraints, applications menu entry on Linux). PredimRC is never in a release.
- README for users who are not developers: one-click and one-line installation, first
  study in 5 minutes, built-in model or PredimRC, where the files are.
- One-click Windows package: `packaging/windows/build_zip.py` builds a zip whose `install.bat`
  installs Python, the locked dependencies and a desktop shortcut, without administrator
  rights. PredimRC is left out unless given with a notice of its author and terms
  (`--predimrc-dir`, `--predimrc-notice`), then copied into the PredimRC folder.
- Licensing: `THIRD_PARTY_NOTICES.md` (PredimRC, Excel, VIMSEO, uv, Python packages), the GNU
  GPL text that the LGPL supplements, and the IRT Saint Exupery notice on the files ported
  from VIMSEO.

### Changed
- GUI: one table of the motor margins in hover (hover, landing, transition, worst-case
  yaw), in the Hover tab; it was repeated in the Results tab, which keeps the margin tiles.
- GUI: battery discharge chart readable: one shaded band per phase, labels above the plot
  stacked when close (the vertical phases last seconds, the cruise tens of minutes),
  larger fonts, legend below the axis.
- Static rotation speed of the blade-element propeller in closed form: C_T does not depend
  on n at V = 0, so n = √(T / (ρ C_T0 D⁴)) with one evaluation instead of about 13 (halvings,
  then regula falsi). Same result to 1e-15. `evaluate_two_phase` about 4 times faster on a
  tricopter with a hover calibration, where the static search took 80 % of the time
  (13.7 → 3.1 s, both versions alternated on the same machine). Forward flight keeps the
  root finding.
- Hover: one surrogate prediction per motor + propeller pair and per bus-voltage pass, on the
  stacked nominal and safety thrusts of its motors, instead of two per motor (12 → 4 per hover
  on a tricopter with two identical front motors). Same results to 1e-14; `evaluate_two_phase`
  2.9 → 1.5 s on the same tricopter.

### Fixed
- Multicopter cruise power overstated the saving on hover (−35 % at the minimum-power speed
  V₁ on the `multicopter` template, 229 W hover against 142 W cruise). The rotor power in
  forward flight was T·(V sin α + v_i)/FM, so dividing by FM scaled the blade profile power
  down with the induced velocity. It is now split as induced κ·T·v_i (κ = 1.15), drag
  T·V sin α = D·V and profile P₀·(1 + 4.65 μ²), with P₀ taken from the hover figure of merit:
  the power at V = 0 is still the hover power. On the template the shaft power at V₁ goes from
  −35 % to −25 % of hover. Multicopter flight times and optimal speeds change (MIC-MIS-SEG).
- GUI: stopping `predimrc-ui` (Ctrl+C) left Excel running. The session was closed by an
  `atexit` handler, which runs after `concurrent.futures` has stopped the Excel thread, so the
  close was refused. `ExcelThreadBackend` now closes itself before that thread stops, and kills
  Excel by its process id if the thread is already gone.
- Cruise power at the target speeds (two-phase): near the stall edge V₁ could be overestimated
  by 10–40 % (−12 % reported between the curve and V₁ on a quadplane with large drag sources).
  The PredimRC imposed-speed grid (airfoil Cz step 0.15) keeps one node in the stall drag rise,
  beyond the end of the polar, and the linear interpolation towards it biased every Cz above
  the previous node. The block is now read by a parabola on its nodes up to the last Cz of
  the polar; beyond them the polar value is used, with a warning. The trimmed wing Cz now
  includes the stabiliser lift (from the PredimRC polar rows; +0.3 to +2.4 % in Cz on the
  easyglider quadplane). A warning is given when the interpolated curve and the block differ
  by more than 3 % (`IsoCheck.warnings`); a target point read on the polar says so
  (`TargetPoint.source`).
- Thrust-power surrogate: each test table now carries its own measurement noise (log variance
  of its P vs U·I disagreement) instead of one noise for all. With the MT2216 tables (up to
  5 % disagreement) the 95 % interval covered 87.5 % of the points (guarantee: 90–99 %); it
  covers 91 % now (LOO mean error 1.6 %). The quadplane template hover (MN2806-650 at
  13.8 V, tested at 15.3 V) stays flagged untrusted: σ 5.2 % for a 5 % threshold.
- Prices of the T-Motor MT2216 KV1100 and KV900 (US$60, `search` status, the KV900 price
  assumed equal to the KV1100 one); help entry of "motor current with T/W min (A)".
- Data tests: a source may be a document supplied by the user (data/README.md), and the
  P = U·I check of those tables allows 6 % (the T-Motor MT2216 tables disagree by up to 5 %).
- Two-phase calibration: a reference point the model cannot reach (e.g. a mass in g typed as
  kg) failed with a SciPy "function value is NaN" error; it now names the point and the mass.
- GUI: every Run of a winged configuration restarted Excel (~7 s, "Could not close the PredimRC
  workbook cleanly" / "Could not quit Excel cleanly"): Streamlit runs each rerun in a new thread
  and COM objects only work in theirs. The PredimRC session now lives in its own thread
  (`ExcelThreadBackend`) and is kept between Runs.
- GUI tables (mass items, test data, wiring overrides, motors, cost overrides): a value often
  had to be entered several times, the editor getting its own edited rows back at each rerun.
  It now keeps the table it was first given (`forms.editor_base`).
- Masses and battery tab: the mass breakdown, the mass recap and the battery text follow the
  edits at once, without Run.
- Sidebar: "Save as template" pre-fills the current user template (else the configuration
  name), says "Update template '<name>'" when that template exists (the "Replace if it exists"
  box is removed) and selects the saved template in the template list. The project
  "Save as" becomes "Project file" / "Save project file", each section saying how it differs
  from the other.
- "Configuration" named two things: the template list becomes "Start from a template" and
  the "Configuration name" field (the project name) becomes "Project name".
- PredimRC evaluation 1.4 s → 0.25 s: raw COM writes on cached sheets (1 ms per cell instead of
  20 ms through xlwings), unchanged inputs not written again, outputs read in three block reads.
- Rotor model 7× faster (a quadplane Run 11.7 s → 4.8 s, then 0.7 s once the propeller
  surrogate is fitted): the induced-velocity and rotation-speed bisections (~50 iterations
  each, nested) are replaced by a bracketed regula falsi (Illinois); same results to 1e-9.

### Removed (breaking)
- The scenario mode (MVP solver): `MissionSolver`, `MissionResult`, `SegmentResult`
  (`mission/solver.py`), the scenarios (`Scenario`, `Segment`, `Project.scenarios`),
  `api.evaluate`, the scenario-mode calibration `calibration.calibrate` and
  `calibration.cruise_parameter`, the MIC-MIS-SOL card and `ui/charts.py`. The two-phase
  evaluation (`evaluate_two_phase`, surrogate and power chain) is the only one; old project
  files load, their `scenarios` and `cruise_parameter` dropped. The cruise speed sweep moves
  to `SegmentPower.cruise_sweep` (`SpeedSweep`, `parabolic_min` in `mission/powers.py`).
- MDO: `PresizingDiscipline` and `optimise` lose `mode` and `scenario` (two-phase only);
  `OUTPUTS` is the two-phase outputs; `CONSTRAINTS` the former `CONSTRAINTS_TWO_PHASE`;
  objectives `flight_time` and `range` removed (default objective `flight_time_v1`);
  `explore` loses `mode`.

### Added
- Battery discharge (MIC-PROP-BAT): open-circuit voltage versus state of charge from a
  generic curve per chemistry (LiPo 3.30 → 4.20 V, Li-ion 2.8 → 4.2 V), internal resistance
  growing below 20 % (× 1.5 at 0 %), cut-off flag, and a stateless `discharge` of a power
  history. Two-phase: the landing hover is evaluated at the reserve state of charge
  (`TwoPhaseResult.landing`, used for the descent energy), every margin is the worst over
  the flight, landing included, and a landing below the cut-off voltage is infeasible
  (`battery_cutoff`); discharge profile and chart in Results (`TwoPhaseResult.discharge`).
  With the default 20 % reserve a LiPo lands on its plateau (3.74 V per cell, above the
  nominal 3.7 V), a Li-ion below (3.47 V against 3.6 V).
- Yaw by tilting motors (Mission tab): `yaw_tilt` = none, front (the lift motors ahead of the
  CG, tilt-rotor) or rear (behind the CG, tricopter rear rotor), and the maximum yaw tilt
  `yaw_tilt_max_deg` δ. Worst case: front, differential tilt about the transition axis, one
  side at θ − δ (vertical component sin(θ − δ)) and the other at θ + δ, both ways; rear,
  lateral tilt, sin θ · cos δ; each motor keeps its hover vertical share F and gives
  T = F / k. Rows in the hover table of Results, margin `yaw_tilt` (feasibility),
  `TwoPhaseResult.yaw_cases`.
- Stored runs (REQ-UI-013): Results tab, "Save run" stores the result with a copy of the
  project under `<studies folder>/runs/<date>-<name>/` (`project.yaml`, `summary.json`,
  `result.json`, `metadata.json`). New "Runs" page: filters (architecture, project, dates,
  name, query, feasible only), table of the runs, varying inputs, comparison table, relative
  differences to a reference run, figures superposing the runs or the families of runs
  differing by one input; rename, delete, open the project of a run, re-run it with the
  current data. API `predimrc_wrapper.runs` (`load_runs`, `RunStore`, `RunResults`:
  `filter`, `varying_inputs`, `families`, `to_dataframe`, `compare_to`, `visualize`), ported
  from the results collections of VIMSEO. The inputs of a stored run are recomputed from its
  project migrated to the current format; a project that no longer loads falls back to the
  stored inputs.
- Provenance (`predimrc_wrapper.provenance`): studies and runs record a hash per source of
  reference data (motors, propellers, prices, drag shapes, boom sections, thrust tests, user
  data folder, PredimRC workbook); `data_changes` names the sources changed since, and the
  Runs page warns when the compared runs do not share the same data or tool version.
- Custom motors: the motor database merges the user file `<user data>/motors.yaml`
  (`$PREDIMRC_USER_DATA`, else `~/.predimrc_wrapper/data`) with the shipped motors, as for
  the propellers. Configuration tab, "Add a custom motor to the database": a form that saves
  the motor there (`add_user_motor`) and can set it as the motor of a propulsion unit type;
  the motor is then offered in the motor lists of the unit types. Only the fields used by the
  computations are required for a user motor (id, role, Kv, Rm, I0, Imax, Pmax, mass);
  manufacturer, product line, source, date and status are optional.
- Hover tab, under the test data: "Add a propeller to the database" (user file
  `<user data>/propellers.yaml`, `add_user_propeller`) and "Add a thrust–power test" (motor,
  propeller, voltage, table typed or filled from a CSV; written in `<user data>/thrust_tests/`
  by `add_user_test`, which checks that the motor and the propeller exist). The surrogate is
  fitted again on the shipped and user tests at the next Run (cache keyed by the test data
  hash). An empty power is voltage × current. For user propellers and tests too, the fields
  no computation uses (manufacturer, name, bench, source, date, status) are optional.
- `csv_table`: the CSV reading of `import_csv`, from a text.
- Propulsion unit types can be renamed (the motors follow) or removed, their motors
  taking the type chosen (a type used by motors could not be removed).
- Results tab: the hover table also lists the tilting motors at the transition tilt
  (T = F / sin θ), with a phase column and the motor current margin; the hover and cruise
  tables are stacked instead of side by side. The margin descriptions say whether the tilt is
  included (transition, hover thrust within test data, battery C) or not (thrust-to-weight,
  motor power, motor current).
- Results tab, hover table: margins with the safety factor T/W min (Mission tab), per motor:
  thrust with T/W min, margin with T/W min against the motor limits (its worst hover row is
  the thrust-to-weight tile) and against the test data, motor current with T/W min and its
  current margin (1 − I / I_max). A caption separates them from the
  margins without safety factor.
- Cruise tab: longitudinal stability read from PredimRC (centrage, foyer, marge statique,
  volume de stab, calage stab, Vé longi.) with the PredimRC descriptions of each quantity.
- Persistent cache of the PredimRC evaluations: GEMSEO discipline with an HDF5 cache
  (`aero_cache`, file `~/.predimrc_wrapper/predimrc_cache.h5`, setting `predimrc_cache` or
  `$PREDIMRC_CACHE`); a cached evaluation does not start Excel. Entries are keyed by the
  workbook content, so a modified workbook starts new entries. Without GEMSEO, no cache.
- Drag tab: one form per drag source with only the fields of its type, a type list and an
  Add button, a Remove button per source (replaces the table).
- Costs in euros: database prices (USD) converted at the ECB rate of the price list,
  `cost.usd_per_eur` to change it; frame, avionics and overrides entered in euros.
- Vertical phases: climb to the transition altitude, hover, transition (tilting motors at a
  tilt angle, vertical thrust T·sin θ, transition margin), descent; table of the phases.
- Cable mass (copper + silicone) in the mass budget and the Power chain tab; mass recap by
  component; battery mass ↔ capacity shown with the specific energy.
- CG check: the PredimRC CG for the static margin entered is shown next to the CG entered,
  with a warning above 2 % of the MAC and a button to use it.
- Two-phase calibration on a measured hover point (motor powers of the test data) and cruise
  point (drag factor), applied by every Run and study.
- Project tooling as in vimseo: tox (tox-uv), ruff, pre-commit, coverage, GitHub Actions, compiled
  requirements.
- Results: power budget, every power sink per phase (MIC-MIS-BUDGET).
- Test data tab: explanation with an energy chain sketch and the formulas of each phase.
- Studies page in the sidebar (exploration, optimisation, stored studies).
- PredimRC folder in the first tab of winged configurations.

- Tilt mask (ArduPilot Q_TILT_MASK): any set of tilting motors, e.g. tricopter with wing and only
  the rear motor tilting; quick choices front / rear / all / none.
- User templates: save the current project as a template, rename and delete them.
- Booms set in the first tab: parallel or diagonal (one per lift motor from an anchor under the
  fuselage), section round / square / profiled; drag on the frontal area (cross-flow, Hoerner)
  shown in the Drag tab; cables along the booms.
- Motor positions drawing with the reference point and the dimensions of each motor.

- Cost and reliability tab: purchase cost from a price list with sources (MIC-COST), cost of
  use per flight and per flight hour, motor-out hover check and single points of failure
  (MIC-REL); KPIs in Results; outputs and objectives for exploration and optimisation.

### Changed
- `pandas` is a dependency (collection of the runs). The outputs of the two-phase mode
  (`OUTPUTS_TWO_PHASE`, `two_phase_outputs`) live in `predimrc_wrapper.runs.summary`, shared
  by the GEMSEO discipline and the stored runs.
- Stopped rotor drag: new `blade_position` of the source (`aligned` / `random` / `crosswind`,
  default `random`). The single C_d,b 0.05 ("blades aligned") is replaced by
  `blade_cd_aligned` 0.015 (skin friction) and `blade_cd_crosswind` 0.15 (sections at their
  pitch angle, worst case); a random stop takes their mean, 0.0825. **Breaking:** the
  `blade_cd` parameter of `DragModel` is removed, and the default stopped-rotor drag rises
  by 65 %.
- 4-in-1 ESC: the power chain is consistent with the board. New wiring options
  `cruise_on_four_in_one` (the cruise motors driven by the board, no separate cruise ESC) and
  `four_in_one_mass_g` (board mass, required with a 4-in-1) and `four_in_one_efficiency`
  (constant-efficiency ESC model, default 0.95, for every channel of the board: chain, hover
  and cruise powers, ESC-input test data). A board drives 4 motors at most, an error
  otherwise. The board mass appears in the
  Masses tab and the mass budget, and replaces the ESC mass of the motors it drives; its loss
  is a new "4-in-1 ESC" bar of the power budget (the ESC bar keeps the separate ESCs only);
  wiring, cost and reliability follow the cruise option.
- **Breaking**: the ESC mass of a propulsion unit type (`esc_mass_g`) has no default (was
  30 g); it is required only for the types with separate ESCs, an error naming the types
  otherwise. Format-1 projects keep 30 g on migration.
- First tab: motor layout in a collapsed box under the wing geometry; the layout generator is
  removed. Battery defined by its mass or its capacity, only the matching field shown.
- The GUI keeps only the two-phase flight time; the scenario mode stays in the Python API.
- Tricopter-with-wing template: units `front` / `rear`, CG = PredimRC CG, rear motor on a tail
  boom at 600 mm with the front motor.
- Wing, stabiliser and fuselage entered in the first tab (the Cruise tab shows the results).
- Propeller overlap error names the motors, their diameters and the distance missing.
- Templates: the manual boom drag sources become the booms of the configuration (same drag).
- Thrust shown in N with kg in parentheses, speeds in km/h (pitch stays in inches).
- Tab order: Cruise and Drag before Hover.
- Propeller sizing: cruise motors (V1 / V2) apart from the lift-only motors (hover).

### Fixed
- Hover chart: surrogate curves drawn in grams while the points were in N.
- Cable gauges sized for the motor maximum current (the cruise chain used thinner cables).
- IndexError in the Power chain tab when motors were removed after a Run.

## 0.2.0 — increment 2 (2026-10-15)

### Added
- Motor list with roles and tilting motors; tricopter and winged tricopter templates.
- Thrust–power surrogate (physics × Gaussian process) on manufacturer tables, with error guarantee.
- Power chain (battery, cables, ESC, motors) with losses per segment.
- PredimRC profiles by folder, iso-model cruise curve at two target speeds, accessory drag off.
- Two-phase flight time (hover, then cruise at V1 / V2) and its GUI (hover, cruise, drag, power chain,
  propeller sizing, test data, exploration, optimisation, studies, MIC cards, glossary).

## 0.1.0 — MVP (2026-10-12)

### Added
- PredimRC wrapper, propulsion / aircraft / mission models, GEMSEO discipline, Streamlit GUI.
