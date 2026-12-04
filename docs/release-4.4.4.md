# Configurable Hybrid telemetry polling

Adds **Hybrid (fast live + selected slow groups)** as a separate polling profile. Its fast lane keeps the small Extreme meter/CT + PV set, with the existing battery/load and Smart Port fast opt-ins. A named multi-select dropdown chooses additional input-register groups for the slow lane; labels show register ranges. PV energy is selected by default, and battery energy, household-load energy, detailed meter data and other supported telemetry can be added. An empty selection means fast-only.

Additional groups are remapped to Slow Poll Interval without modifying shared definitions. Fast opt-ins take precedence, avoiding duplicate reads. The background pass yields between blocks to let queued fast reads proceed, skips overlapping passes and clears its guard on cancellation. A single slow read/timeout can still delay fast polling; this is not a hard real-time controller.

The selector cannot add arbitrary addresses or holding-register settings. Clock and identity blocks are excluded. Existing inverter feature checks apply. Other inverter types fall back to Essential when the fast mapping is unsupported. Full, Essential and existing Extreme selections are preserved; Hybrid is not enabled automatically. Dispatch behaviour and actuator commands are unchanged.

Update through HACS, restart HA, open the Solis integration's Configure / Options page, select Hybrid, choose additional slow groups and save. PV total energy defaults to the slow lane. Fast Poll Interval may be 2 seconds; Slow Poll Interval remains at least 30 seconds. Sensor IDs and energy semantics are preserved.

Release verification runs the full pytest suite, lint and Python compilation. Tests cover selector validation, derived-entity filtering, per-entry isolation, fast/slow precedence, read-only selection, background yielding, overlap and cancellation. Hardware and live HA verification remain necessary; no production inverter writes were performed.
