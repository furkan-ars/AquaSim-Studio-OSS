# Twenty paired maps / Yirmi eşleştirilmiş harita

[All 40 runs (CSV)](route-sweep.csv) · [Source](../tools/route_sweep.py) · [Setup](../README.md#run-from-source)

**Question:** Do both controllers finish the five targets within 120 simulated seconds?

| Controller | Completed | Total collisions | Modeled energy range (Wh) | Incomplete seeds |
| --- | ---: | ---: | ---: | --- |
| GPS waypoints | 14/20 | 2 | 1.357–1.440 | 1, 6, 10, 11, 16, 18 |
| A* | 16/20 | 1 | 1.357–1.412 | 1, 10, 11, 18 |

Both finished on 14 maps. Only A* finished on seeds 6 and 16. Neither finished on four maps. A collision is counted separately from reaching all targets. The energy range includes incomplete trials, so lower consumption alone does not demonstrate greater efficiency.

Each pair uses the same seed (1 through 20), starting point, route, seven obstacles, 35 floating objects, known chart, active belt and geometric sensor model. The script checks that the paired charts match. It uses the 1.5.2 simulation core at 50 Hz for the full time budget. CSV distances and energies are rounded to three decimals. Floating-point results may vary by build.

After building the native module, run from the project root:

```sh
.venv/bin/python -m tools.route_sweep
.venv/bin/python -m tools.compare_routes --seed 1
.venv/bin/python -m tools.compare_routes --seed 16
```

Seed 1 is useful for debugging a shared failure. Seed 16 separates the controllers. Compare the path and collision count before changing the planner. Keep the original seeds for regression checks and use separate seeds to evaluate tuning. This small synthetic set does not establish real-world accuracy or overall superiority.

## Türkçe

Her haritada iki yöntem aynı beş hedefi 120 simülasyon saniyesinde tamamlamaya çalıştı. GPS 14, A* 16 haritada tamamladı. 1, 10, 11 ve 18 numaralı haritalarda iki yöntem de süreyi aştı. Çarpışmalar ayrıca sayıldı. Enerji aralığı başarısız denemeleri de içerir. Daha düşük tüketim tek başına daha verimli bir rota anlamına gelmez.

İlk komut 40 satırı CSV olarak ekrana yazar. İkinci komut ortak başarısızlığı, üçüncü komut farklı sonuç alınan bir örneği gösterir. Parametre ayarından sonra bağımsız haritalarla doğrulama yapın. Bu sonuçlar saha ölçümü değildir.
