# Reproducing an issue

Use the [source setup](README.md#run-from-source) first. For a navigation issue, include the mode, seed, simulated duration and expected versus observed target count. For a rendering issue, include the backend, camera, window size and whether the window was visible.

Use synthetic inputs. Remove account names, full paths and location data. Keep databases, credentials, logs and private recordings out of public issues. For a suspected data leak, follow the [private reporting procedure](SECURITY.md).

## Local checks

Run from the project root with the native module built. Node.js is needed for the last command.

```sh
ctest --test-dir build/native --output-on-failure
.venv/bin/python -m pytest -q tests
node --test tests/*.cjs
```

The [Linux workflow](.github/workflows/checks.yml) omits the Qt-dependent drive and frame timing suites. Run the complete Python suite locally on the Intel Mac target. A passing headless run does not test the visible window. Use the [desktop checks](VALIDATION.md) for those changes.

When changing navigation, compare both methods with the same seed and retain a failing case as a regression test. Keep physical units explicit. Do not present a synthetic run as a field measurement.

## Türkçe

Hata bildirimine yapay senaryoyu, tohumu, çalışma süresini ve beklenen sonuçla gözlenen farkı ekleyin. Gerçek rota, kişisel bilgi veya ham günlük paylaşmayın. Görsel değişiklikleri görünür pencerede ayrıca sınayın.
