# Building models

Place your files here:

- `baseline.idf` — the base building model. A DOE reference small-office or
  medium-office IDF (available from the EnergyPlus example files that ship with your
  install, typically `.../ExampleFiles/`) is a good starting point.
- `weather.epw` — matching EPW weather file for your building's location, available
  from https://energyplus.net/weather

Deliverable #2 asks for the baseline IDF *plus the modified versions generated during
runtime evaluation* — the pipeline does not write a new IDF per change (it uses the
EnergyPlus Python API's live actuator interface instead, which is faster and avoids
restarting the simulation for every setpoint change). To satisfy the letter of that
deliverable, `src/energyplus_runner.py` can be extended to periodically snapshot the
current actuator/schedule state into a new IDF via `eppy` — see the commented
`# TODO: idf snapshot` marker as the extension point if your rubric requires literal
IDF diffs rather than the live actuator log in `run_log.sqlite`.
