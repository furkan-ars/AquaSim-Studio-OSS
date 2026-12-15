# Reproducing an issue

Use the [source setup](README.md#run-from-source) first. For a navigation issue, include the mode, seed, simulated duration and expected versus observed target count. For a rendering issue, include the backend, camera, window size and whether the window was visible.

Use synthetic inputs. Remove account names, full paths and location data. Keep databases, credentials, logs and private recordings out of public issues. For a suspected data leak, follow the [private reporting procedure](SECURITY.md).

## Local checks

Run from the project root with the native module built. Node.js is needed for the last command.

```sh
ctest --test-dir build/native --output-on-failure
.venv/bin/python -m pytest -q tests renderer_lab/test_mobile.py
node --test tests/*.cjs
```

[Simulation checks](.github/workflows/checks.yml) run the headless suite on Linux and all Python tests on Intel macOS. The Mac job checks for unexpected skips and missing desktop tests. It covers Qt controls, frame timing metrics and the Godot packet format with an offscreen Qt platform. Use the [desktop checks](VALIDATION.md) for actual rendering and frame rate.

The job summary reports Python line coverage and the Linux time per simulation step. The timing check compares the median of three paired runs on seed 6 against the simulation time step. It includes setup and state sampling. Compare timings on similar runners only.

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
