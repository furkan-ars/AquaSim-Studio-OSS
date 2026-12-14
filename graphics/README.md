# Çizim karşılaştırması

Ana uygulamanın Three.js sahnesi ve bağımsız Qt Quick 3D prototipi aynı 42 numaralı tohum, 1280 × 720 mantıksal pencere, nesne sayıları ve dairesel tekne hareketi ile çalıştırılır. Kamera 5 m ve 25° konumunda, başlangıç görüş açısı 60° olur. İki saniye ısınmadan sonra ölçüm başlar.

```sh
.venv/bin/python graphics/benchmark.py --backend web --scenario S4 --seconds 8
.venv/bin/python graphics/benchmark.py --backend metal --scenario S4 --seconds 8
```

| Senaryo | İçerik |
|---|---|
| S1 | Havuz, boş |
| S2 | 10 atık ve 3 engel |
| S3 | 35 atık ve 7 engel |
| S4 | 100 atık ve 20 engel |
| S5 | S4, kamera ve LiDAR |
| S6 | S4, tam ekran |
| S7 | S3, yörünge kamerası |
| S8 | S5, varsayılan 600 saniye |

Web testinde sayfa içindeki gerçek çizim döngüsüne ölçüm girdisi iletilir. WebGL zaman damgaları çizim komutlarından hemen sonra alınır. Qt Quick ölçümünde frameSwapped bildirimi kullanılır. En yavaş %1 kare süresinin ortalamasının tersi düşük FPS değeridir. CPU ve bellek değerleri yalnız ana süreç içindir. Chromium alt süreçleri hesaba katılmaz.

Prototipte su düz bir yüzeydir. Kıyı, tekne ayrıntıları, yansıma ve etkileşimler farklıdır. Retina fiziksel çözünürlüğü de farklı olabilir. Sonuçlar teknoloji seçimi için tek başına yeterli değildir. Eşdeğer görsel kalite, kamera davranışı, paketleme ve bellek ölçümleri tamamlanmadan motor değiştirilmez. Eşdeğer sahnede yoğun yük medyanında %15 veya en yavaş %1 kare hızında %20 artış hedeflenir.
