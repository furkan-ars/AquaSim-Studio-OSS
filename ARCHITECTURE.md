# AquaSim Studio · Mimari

[Veri akış şeması](docs/architecture.md)

## Uygulamanın sınırı

Bu sürüm bir yazılım simülasyonudur (SIL). Motor sürücüsüne çıkış yoktur. Fiziksel platform ve kart seçimi açıktır. Çevrimdışı ölçüm dosyalarıyla kararlar üretilebilir. Saha kontrolü veya gözetimsiz kullanım için onay anlamına gelmez.

| Bileşen | Sahibi ve çalışma düzeni | Sınır |
|---|---|---|
| PySide6 | Ana iş parçacığı, zamanlayıcı en yeni JSON'u 8 ms arayla yoklar | Canlı paneller en çok yaklaşık 9 Hz, grafik 5 Hz |
| WebEngine | Chromium süreçleri, Three.js ve QWebChannel | Görsel aradeğerleme, 24/30/45/60 FPS üst sınırı, ölçüm kamerası ayrı |
| Worker | Tek yazıcı iş parçacığı | 50 Hz sabit adım, 20 Hz tam yayın, manuel sürüş için ara konumlar, 100 ms geride kalınca duvar saati yeniden eşlenir |
| PhysicsWorld ve Sensors | Worker içinde | Dünya, temaslar, enerji, nesne ve sensör üretimi |
| NavigationCore | Worker içinden pybind11 ile çağrılan C++20 kütüphanesi | Yalnız görev, bilinen harita, ölçümler ve operatör komutu |
| AsyncRecorder | Kendi SQLite bağlantısına sahip yazıcı iş parçacığı | 256 kayıt kapasiteli sıra, WAL, dolduğunda görünür hata ve duruş |
| Laboratory | Tek QProcess alt süreci | Sabit veya rastgele deneyler, CSV ile kalibrasyon, iptal edilebilir |
| Çevrimdışı test | CLI ve CTest | Qt bağımsız çekirdek, kayıtlı ölçümler, eski Python referansı |

Kamera görüntüleri birikmez. Son JPEG kullanılır. Yakalama anına en yakın ölçülmüş konumla izdüşüm yapılır. İzleme kamerasının yönü ve yakınlaştırması ölçüm kamerasını değiştirmez. Haritada gelen telemetri sensör görüntüsü üretimini sürdürür. Art arda gelen aynı türden rota, ayar ve kumanda güncellemeleri birleştirilir. Durdurma geçişleri korunur. Kayıt, arayüzün aldığı durumları saklar. Çok yavaş bir arayüz bazı yayınları atlayabilir. Kayıt ve tekrar 50 Hz durum geçmişi garantisi vermez.

## 1.4.4 macOS çalışma süresi

macOS yerel Python bağdaştırıcısındaki [SimulationActivity](aquasim_core/src/activity.mm) yalnızca çalışan simülasyon veya kayıt oynatma süresince `NSProcessInfo` üzerinden `NSActivityUserInitiatedAllowingIdleSystemSleep` bildirimi tutar. Tekrarlanan başlatmalar ek bildirim oluşturmaz. Pencerenin odağını kaybetmesi manuel tuşları bırakma davranışını korur. Duraklatma, sıfırlama, işçi hatası ve pencerenin kapanması bildirimi sona erdirir. Bilgisayar ve ekran uyku ayarları değişmez. macOS uykuya geçerse gerçek zamanlı çalışma beklenmez.

## 1.4.4 çizim zamanlaması

macOS’ta uygulama kurulmadan önce `QSurfaceFormat` için `swapInterval` değeri sıfıra ayarlanır. Chromium ekran yenileme zamanını ve WebGL kare sınırını yönetir. Qt ana iş parçacığı panel ve sahne güncellemelerini işlerken ikinci bir sunum beklemesi yapmaz. Normal ve geniş görünüm aynı Qt penceresinde kalır. Geniş görünümde yalnızca görünen haritalar ve sürüş göstergeleri periyodik olarak yenilenir. Panel düzenine geri dönüldüğünde son tam durum gösterilir.

Her tam yayın arasında, manuel sürüşte tamamlanan fizik adımının çizim verileri ayrı bir kopyaya alınır. Bu kopya, ait olduğu tam yayının nesne kimliğini taşır. Arayüz en yeni ara durumu yalnızca aynı tam yayına ve aynı senaryo nesline ait canlı manuel 3D görünümde kullanır. Eski kopyalar birikmez. Ara durum kaydedilmez, grafik geçmişine eklenmez ve kontrolcüye komut vermez. Kayıt tekrarı ve harita tam yayınları izler.

Qt, WebEngine sahnesini ana pencereyle birlikte birleştirir. Sahneyi ve haritayı taşıyan `QStackedWidget` için `WA_NativeWindow` zorlanmaz. 1.4.2’de bu ayar macOS’ta tek renkli bir alt pencere oluşturabiliyordu. WebGL kare sayacı ve Qt bileşeninin kendi görüntüsü bu kaybı göstermeyebiliyor. Bu nedenle macOS 14 testleri, WindowServer üzerinden yalnızca simülatörün kendi penceresini örnekleyip sahne merkezini denetler. Normal çalışmada ekran görüntüsü alınmaz.

Görsel aradeğerleme ekran yenilemesinin zaman damgasını kullanır. Görünür ve çalışan sahnede son `requestAnimationFrame` çağrısının üzerinden 50 ms’den fazla geçmişse yeni telemetri aynı çizim yordamını çağırabilir. Kare sınırı korunur ve ikinci bir döngü oluşturulmaz. Hem telemetri hem de ekran yenileme durduğunda tahmini bir robot konumu üretilmez.

WebGL 2 ile 320 × 180 ön kamera görüntüsü ayrı bir GPU tamponuna yazılır. `clientWaitSync` sıfır bekleme süresiyle denetlenir. Hazır olmayan aktarımlar 150 ms sonra atılır. Sıfırlama ve görev değişiminde geçersiz kılınan aktarımın kaynağı serbest bırakılır. WebGL 1 eşzamanlı okuma yolunu kullanır.

### Gösterge yükü

Saniyelik WebGL hızı iki ölçüm boyunca seçilen kare sınırının %88’inden düşük kalırsa panel yenileme aralığı 115 ms’den 235 ms’ye çıkar. Son ölçüm %68’in altındaysa aralık 385 ms’ye çıkar. Hız düzelince dört ardışık iyi ölçümden sonra bir basamak geri döner. Bu ayar sadece periyodik 3D panel, grafik ve küçük harita güncellemelerini seyrekleştirir. Görev veya güvenlik durumu değişikliği ve doğrudan arayüz işlemleri bekletilmez.

## Kararlar ve gözlem

- `SafetyManager` durdurma, geçersiz ölçüm, batarya, GPS, IMU, LiDAR, motor, paket ve bağlantı durumunu değerlendirir. Çöp takibinde kamera kaybı duruşa yol açar. Düşük batarya veya dolu hazne dönüş ister. Üs yoksa dönüş engellenir. Sıkışma bandı keser.
- `CommandArbiter` önce eski motor ve bant değerlerini siler. Duruş, duraklama, üsse dönüş, manuel ve otonom kaynaklarını ayırır. Sonuçta `authority`, `safety_reason` ve olay geçişleri vardır. Sanal arıza düzeldiğinde komut yeniden değerlendirilebilir. Boşluk ile verilen durdurma yeni sürüş komutuna kadar korunur.
- Kontrolcüye gerçek poz, gerçek nesne listesi ve hata puanları verilmez. Varsayılan harita senaryonun sabit engellerini içerir. Rota planlamada bu harita kapatılabilir. Hareketli engeller LiDAR ölçümlerinden yerel planlamaya girer. Dinamik engellerin gelecek hareketi kestirilmez. Çarpışmalar mümkündür.
- Sensörler kendi rastgele sayı akışlarını kullanır. Güvenilirlik sınırları GPS için 600 ms, IMU için 120 ms, LiDAR için 350 ms, kamera için 1 s olarak seçildi. Bunlar simülasyon varsayımlarıdır. Sensör ekranında şiddet, sabit sapma, GPS sürüklenmesi, teslim gecikmesi ve örnek kaybı ayarlanabilir.
- Aynı derleme, ayarlar, tohum, sabit adımlara bağlanmış komutlar ve geometrik algılama tekrarlanabilir sonuç üretir. Canlı JPEG zamanlaması ve klavye olayları duvar saatine bağlıdır. Gerçek bir deneyi karşılaştırmak için iki denetleyiciye aynı zaman damgalı ölçümler verilmelidir.

## Gerçek veri için çevrimdışı giriş

Çevrimdışı giriş için kendi yapay JSONL dosyanızı hazırlayın. Başlıkta `cfg`, `waypoints` ve isteğe bağlı sabit `chart` bulunur. Sonraki satırlarda `sensor` ve `cmd` zorunludur.

```sh
mkdir -p build
.venv/bin/python lab.py --shadow local-data/shadow.jsonl > build/decisions.jsonl
.venv/bin/python lab.py --count 10 --seconds 120 --csv build/deney.csv
.venv/bin/python lab.py --calibrate local-data/synthetic-3dof.csv > build/profil.json
.venv/bin/python tools/endurance.py
```

Gövde eksenleri ve birimler [MODEL.md](MODEL.md) dosyasındadır. `t` saniye cinsinden monoton artar. GPS için `x,y` veya `lat,lon` sağlanır. Yerel WGS84 düzlemi için `cfg.origin` sırası enlem ve boylamdır. GeoJSON sırası boylam ve enlemdir. `yaw,speed,omega`, önden başlayıp saat yönünün tersine artan 360 adet `ranges`, `battery,kg,count,link_ok` ve sensör başına `*_t`, `*_ok` gerekir. `detections` yerel metre cinsinden nesne merkezleridir. Eski, ileri tarihli veya geriye giden ölçümler sağlıksız kabul edilir. 200 ms üstü paket aralığında bağlantı kesilir. Dosya okuma sırasında fizik yürütülmez, yalnızca kararlar yazılır.

## Kalibrasyon

CSV başlığı `t,u,v,r,ml,mr` olmalı. Zaman saniye, u ve v suya göre boyuna ve enine hız (m/s), r açısal hız (rad/s), ml ve mr o aralıkta gerçekleşen normalize motor etkileridir (−1…1). Ham joystick değerlerini doğrudan kullanmayın. Durgun su, bilinen sabit yük ve motor itki ölçeği varsayılır. Kütleyi ve motor aralığını önce simülasyonda ayarlayın. En az 81 örnek, 1–200 ms örnek aralığı ve her eksende yeterli hız değişimi gerekir.

İlk %75 ile üç eksenin doğrusal ve karesel sürükleme katsayıları en küçük karelerle kestirilir. Son %25 ile doğrulama ivme hataları hesaplanır. Katsayılar pozitiflik ve sınır denetiminden geçer. Önceki ve yeni hataları inceleyin. Arayüzden açıkça uyguladığınız profil dinamik model için o oturumda tutulur ve JSON olarak saklanabilir. Zayıf uyarım, gürültü, akıntı ve hatalı motor ölçümü sonuçları bozabilir. Gerçek robot verisi henüz yoktur.

## Deney protokolü

Monte Carlo deneyi her tohum için akıntı hızını 0–0,3 m/s, yönü 0–360°, rüzgârı 0–3 m/s, GPS gürültüsünü 0,02–0,35 m, GPS gecikmesini 0–250 ms, LiDAR paket kaybını 0–0,05 arasında düzgün dağılımla seçer. Her koşul dört görev için aynıdır. Görev amaçları farklıdır. Doğrudan rota karşılaştırması GPS ve A* arasında yapılır. Toplamayı ve taramayı kendi ölçütleriyle değerlendirin. JSON istatistiklerinde ortalama, medyan, örnek standart sapması ve ortalama için yaklaşık %95 normal güven aralığının yarı genişliği bulunur. Az sayıda tekrar için aralık güvenilir olmayabilir.
