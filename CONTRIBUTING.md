# Reproducing an issue

Use the [source setup](README.md#run-from-source) first. For a navigation issue, include the mode, seed, simulated duration and expected versus observed target count. For a rendering issue, include the backend, camera, window size and whether the window was visible.

Use synthetic inputs. Remove account names, full paths and location data. Keep databases, credentials, logs and private recordings out of public issues. For a suspected data leak, follow the [private reporting procedure](SECURITY.md).

## Local checks

Run from the project root with the native module built. Install Node.js for the mesh export test and the JavaScript suite.

```sh
ctest --test-dir build/native --output-on-failure
.venv/bin/python -m pytest -q tests renderer_lab/test_mobile.py
node --test tests/*.cjs
```

[Simulation checks](.github/workflows/checks.yml) run the headless suite on Linux and all Python tests on Intel macOS. The Mac job checks for unexpected skips and missing desktop tests. It covers Qt controls, frame timing metrics and the Godot packet format with an offscreen Qt platform. Use the [desktop checks](VALIDATION.md) for actual rendering and frame rate.

The macOS job fails below **80% Python line coverage**. It counts tracked Python modules, including command-line tools and renderers, excluding only test files. The desktop diagnostics use synthetic frames and a virtual clock to verify that a frozen view, missing camera feed or failed renderer cannot pass a check. The real display and GPU still require a separate run.

To reproduce the coverage check after building the native module, run these commands from the project root.

```sh
.venv/bin/python -m pip install -r requirements-ci.txt
QT_QPA_PLATFORM=offscreen .venv/bin/python -m coverage run --source=. -m pytest -q tests renderer_lab/test_mobile.py
git ls-files -z -- '*.py' ':!tests/**' ':!renderer_lab/test_*.py' |
  xargs -0 .venv/bin/python -m coverage report --precision=2 --fail-under=80
```

The Linux job reports time per simulation step. The timing check compares the median of three paired runs on seed 6 against the simulation time step. It includes setup and state sampling. Compare timings on similar runners only.

The quality job checks Python errors, JavaScript syntax, workflow syntax, known vulnerabilities in pinned Python dependencies and version consistency. For a local check, install `requirements-ci.txt` in a separate environment, then run the following from the project root.

```sh
ruff check --select E9,F63,F7,F82,F811 .
python tools/check_version.py
python -m pip_audit --strict --no-deps --disable-pip -r requirements-build.txt -r requirements-ci.txt
```

[CodeQL](.github/workflows/codeql.yml) scans Actions, C++, JavaScript and Python. Review findings under Security. [Dependabot](.github/dependabot.yml) checks for Python and Actions updates weekly. Review changes before merging.

When changing navigation, compare both methods with the same seed and retain a failing case as a regression test. Keep physical units explicit. Do not present a synthetic run as a field measurement.

## Türkçe

Hata bildirimine yapay senaryoyu, tohumu, çalışma süresini ve beklenen sonuçla gözlenen farkı ekleyin. Gerçek rota, kişisel bilgi veya ham günlük paylaşmayın. Görsel değişiklikleri görünür pencerede ayrıca sınayın.
