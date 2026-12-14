# AquaSim Studio matematiksel modeli

## Koordinatlar ve zaman

60 × 40 m alanda x doğuya, y kuzeye artar. Yön doğudan saat yönünün tersine radyanla ölçülür. Arayüz derece gösterir. Sabit fizik adımı 0,02 s, hedef telemetri hızı 20 Hz'dir. 3D çizim 24, 30, 45 veya 60 FPS üst sınırıyla çalışır. Görsel aradeğerleme için canlı manuel 3D sürüşte 35 ms, otonom sürüşte 65 ms zaman payı ayrılır. Manuel görünüm tam telemetri yayınlarının arasındaki 50 Hz fizik konumlarından da yararlanır. Bu zaman payı tuştan ekrana toplam gecikmeyi ölçmez. Son durumlar arasında konum doğrusal, yön ise en kısa açı üzerinden hesaplanır. Duraklatma ve sıfırlamada görüntü doğrudan ilgili duruma geçer. Çizim çözünürlüğü OpenCV için alınan 320 × 180 piksel görüntüden bağımsızdır. 3D görevde paneller saniyede en çok yaklaşık 8 kez, çizim yavaşladığında yaklaşık 4 veya 2,5 kez güncellenir. Bu sınır fizik adımına veya kayıt örneklemesine uygulanmaz. Model zamanı, işlemci yükü yüksekken duvar saatinin gerisinde kalabilir.

## Tahrik

Sol ve sağ komutlar −1 ile 1 arasındadır. Tahrik hatları arası uzaklık L, suya göre boyuna hız u, yan hız v ve açısal hız r olsun. Kinematik modelde u = 1,5 (sol + sağ) / 2, r = 1,5 (sağ − sol) / L ve v = 0 alınır.

Dinamik modelde her motor için a ← a + Δt (komut − a) / 0,2 kullanılır. Alt indisler L ve R sol ve sağ motoru temsil eder. Kütle m, boş gövde ile haznedeki yükün toplamıdır. Atalet dikdörtgen yaklaşımıyla I = m (2² + 1,5²) / 12 alınır.

- Boyuna kuvvet Fₓ = 18 (aL + aR) − (9 + 10 |u|) u + 0,18 Wₓ
- Yanal kuvvet Fᵧ = −(32 + 14 |v|) v + 0,30 Wᵧ + 1,2 H sin(2,1 t)
- Moment M = 9 L (aR − aL) − (10 + 2 |r|) r + 0,45 H sin(1,7 t)
- du/dt = Fₓ/m + rv, dv/dt = Fᵧ/m − ru, dr/dt = M/I

W, rüzgâr hızının gövde eksenlerindeki bileşenlerini, H ise 0, 1 veya 2 değerli dalga seviyesini belirtir. Doğrusal hız dünya eksenlerine döndürülür ve akıntı eklenir. Nehirde akıntı 1 − (y/20)² çarpanıyla kıyıya doğru azalır. Görsel yüzey dalgası, dikey heave, pitch ve roll için doğrulanmış fizik sağlamaz.

Varsayılan katsayılar yukarıdaki değerlerdir. `hydro.py` ayrıca eksen bazında ek kütle ve atalet alır. A = m + added_u, B = m + added_v, J = I + added_r için hız değişimleri şöyledir.

- du/dt = (Fₓ + Bvr) / A
- dv/dt = (Fᵧ − Aur) / B
- dr/dt = (M + (A − B)uv) / J

Kıyı veya engel temasında yalnızca yüzeyin içine yönelen bağıl hız bileşeni kesilir. Teğet hareket ve akıntıya karşı yeniden ivmelenme korunur. Kütle ve sürükleme ölçülmeden katsayılar temsilidir. Altı sürükleme katsayısının tahmini [kalibrasyon bölümünde](ARCHITECTURE.md#kalibrasyon) anlatılır.

## Algılama ve kontrol

GPS 5 Hz, IMU 50 Hz, LiDAR 10 Hz, sanal kamera yaklaşık 5 Hz çalışır. GPS yerel referansı varsayılan olarak 41° K ve 29° D'dir. LiDAR 360 yatay ışında kıyı ve dairesel engellere ilk kesişimi bulur. Kamera 320 × 180 piksel görüntüde renk eşikleri ve konturları kullanır. Algılanan nesneler su düzlemine yansıtılır. Görüş sınırları gündüz 15, gece 9, siste 6 metredir. Sınıf ve 1 m konum toleransı ile eşleşme değerlendirilir. Renk tabanlı tespit gerçek sudaki genel çöp türleri için eğitilmiş değildir.

Statik engeller harita açıkken bilinir. A* gövde payı içeren 1 m ızgara kullanır. Hareketli engeller için yerel LiDAR tepkisi vardır. Hız ve yön PID çıkışları diferansiyel olarak karıştırılır. Açı hatası ±π aralığına sarılır. Türev filtrelenir, doyumda integral birikimi sınırlanır. Çarpışma sınırı gövdeyi örten 1,25 m yarıçaplı çemberdir.

## Toplama ve enerji

Robot ekseninde 0,55–1,15 m önde ve merkezden en fazla 0,5 m yandaki çöpler aktif banda alınır. Şişe 50 g, kutu 25 g varsayılır. 1,2 m bant yolu tamamlanınca nesne hazneye eklenir. Akıntı ve rüzgâr yüzen nesneleri sürükler.

Güç W cinsinden 30 (aL² + aR²) + 8 + aktif bant için 15 × bant hızı / 0,6 olarak modellenir. Enerji adımı P Δt / 3600 Wh'dir. Kullanılabilir enerji 0,8 × V × Ah olup varsayılan 96 Wh'dir. Sabit 83 W yükte tahmin yaklaşık 69,4 dakikadır. Doluluk nominal kullanılabilir kapasiteye göredir. Gerilim düşümü ve sıcaklık etkisi modellenmez.

## Performans

GPS başarısı ulaşılan rota noktalarının toplam hedeflere, tarama ziyaret edilen 1 m hücrelerin seçili alandaki erişilebilir hücrelere, toplama hazneye giren nesnelerin başlangıç sayısına oranıdır. Engel karşılaşması çarpışma sınırına 2,5 m kalınca başlar. Temassız çıkış başarılı sayılır. Devam eden karşılaşma başarı hanesine henüz eklenmez. Süre simülasyon zamanıdır. %90, %85, %90, %80 ve 30 dakika rapor eşikleridir. GPS ve karşılaşma paydaları yoksa sonuç boş kalır.

Gerçek deneylerden önce motorun itki ve güç eğrileri, serbest yavaşlama, dönüş, yük kapasitesi, sensör gürültüsü ve batarya deşarjı ölçülerek katsayılar güncellenmelidir.
