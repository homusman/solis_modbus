# PV total energy in Extreme polling

The Extreme profile now includes the existing PV energy register group on the configured **Slow Poll Interval** (default 30 seconds). This restores **PV Total Energy Generation** (registers 33029/33030) and the other PV energy counters in that group while preserving the fast meter/CT + PV polling set and optional battery/Smart Port reads.

There is no separate profile named Hybrid in this fork. Extreme now combines fast live readings with this slow energy-counter read. Existing profile selections are retained. Full and Essential polling are unchanged. Sensor unique IDs, kWh units, U32 decoding and total-increasing semantics are preserved.

Update through HACS and restart Home Assistant. Keep Extreme selected; adjust Slow Poll Interval if desired. If PV Total Energy Generation was previously disabled, enable it on the inverter device. The inverter must have PV enabled in its integration configuration and support the counter registers.

Validation: offline tests exercise the real profile selection function and fast/slow poll routing, verify both counter registers and semantics, and confirm the fast frame set with each battery/Smart Port opt-in. Existing zero-setpoint dispatch regressions and Python compilation also run before publishing. No production inverter writes or hardware testing were performed.
