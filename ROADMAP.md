# Roadmap · Yol haritası

[First paired experiment](docs/route-sweep.md) · 20 maps, including incomplete runs.

The current baseline is 1.5.2. The milestones below are proposals. Dates and support for additional platforms remain open.

| Priority | Goal | How to verify it |
| --- | --- | --- |
| Next | Make the first experiment reproducible from a fresh checkout | Build the native module on a clean machine, run both seeds and document any platform-dependent differences. |
| Next | Prepare a source release | Confirm rights to the logo, code and artwork, verify the MIT notice and third-party terms, check the exact files to publish and run the hosted tests. |
| Next | Verify desktop recording and replay | Start a new session, change cameras, collect an item and replay the same event from SQLite. Test the packaged app separately. |
| Later | English controls alongside Turkish | Switch languages during a mission and verify that state, units and saved settings survive. |
| Later | Evaluate Linux and Windows desktop support | Test installation, native build, rendering and replay on each system before listing it as supported. |
| Research | Evaluate changes on a separate set of unseen maps | Publish the seed list, time limit, completion rate, collisions and energy distribution, including unsuccessful runs. |
| Research | Calibrate the model | Use authorized measurements, separate fitting and evaluation data and report error by axis. |

## Türkçe

Öncelik, iki örneğin temiz kurulumda tekrarlanması, lisans ve yayın kapsamının netleşmesi, kayıt ile tekrar oynatmanın masaüstünde sınanmasıdır. İngilizce arayüz ve ek işletim sistemleri sonraki hedeflerdir. İlk 20 haritanın sonuçları yayıma hazır. Sonraki aşamada yeni haritalarla doğrulama hedefleniyor. Gerçek verilerle kalibrasyon için izinli ölçümler gerekir.
