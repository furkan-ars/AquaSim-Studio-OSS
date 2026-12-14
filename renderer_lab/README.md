# AquaSim · Bağımsız grafik laboratuvarı

## Canlı AquaSim · Godot Mobile

Kaynaktan çalıştırmak için Finder’da [AquaSim Godot Mobile.command](../AquaSim%20Godot%20Mobile.command) dosyasını açın. Komut, kaynak klasöründeki Python ortamı ile Godot 4.8 uygulamasını kullanır. Godot editörünü açmanız gerekmez. Deneme sürümü ayar ve görev kayıtlarını ayrı bir uygulama dizininde tutar.

1. **Görev merkezi** ve **Simülasyon** sayfalarında Godot Mobile aynı pencerenin 3D alanında çalışır. Başlangıçta GPU ile eşzamanlama tamamlanıp sekiz düzenli kare aralığı ölçülene kadar önceki görünüm korunur. Bu bekleme ilk çizimden sonra yaklaşık iki saniyeyle sınırlıdır.
2. P ile simülasyonu başlatın. Görev merkezinde **Konveyör aktif** kutusunu işaretleyin veya E tuşuna basın. Üstteki kamera listesinden **Konveyör** seçin. Sarı basamaklar bant hareketini gösterir. Bant hızı, yüklerin konumu ve sıkışmadaki duruş gerçek simülasyon adımlarına bağlıdır. Eski kayıtların bant mesafesi verisi yoksa konveyör görseli sabit kalır.
3. WASD veya yön tuşları manuel sürüşü devralır. Shift hızlandırır, boşluk motorları durdurur. Fareyle sürükleyin veya trackpad ile yatay kaydırın. Dikey kaydırma ve iki parmağı açıp kapama mesafeyi değiştirir. F veya ◎ takibe döner. Tab genişletir, F11 tam ekrana geçer, Esc geri döner.
4. **Rota planlama** 2D haritayı gösterir. Tüm 3D operatör kameraları Godot kullanır. OpenCV’nin sabit robot kamerası WebEngine üzerinde bağımsız çalışır. Üstteki Three.js düğmesiyle Godot kapatılabilir. Godot aç düğmesi aynı simülasyonu yeniden bağlar.

Kamera en yeni komutu alır. Tekne konumu için kullanılan gecikmeli örnekler operatör hareketlerine uygulanmaz. Açı, eğim, mesafe ve görüş açısı çizim sırasında güncellenir. F, kamera değişimi ve B ile geri bakma sırasında açı geçişi en kısa yönden başlar. Kamera hareketi ve zamanlama testleri için aşağıdaki komutlar kullanılabilir.

```sh
/Applications/Godot.app/Contents/MacOS/Godot --headless --path renderer_lab/godot --script res://TestCamera.gd
.venv/bin/python -B -m renderer_lab.endurance 30
```

Çıktıda `warmup` ilk Godot çiziminden hazır bildirimine kadarki süreyi, `gaps_us` ardışık çizim bildirimleri arasındaki mikrosaniyeleri verir. `exposure_drawn` Qt görünürlük değişiminden bu değişikliği alan ilk çizim bildirimine kadar geçen süreyi bildirir. Pencere örtülüyken gelen örnekler toplam ölçüme dahildir. Bu ölçüm monitörde fiziksel olarak gösterilen kareleri veya parmak hareketinden ekrana kadar geçen süreyi doğrudan ölçmez.

Görüntü, AquaSim’in 20 Hz raporları ve manuel sürüşteki 50 Hz konum örnekleri arasında hesaplanır. Hedef üst sınır 60 FPS’tir. Göl kıyısı sabittir. Görüş, dalga, su rengi, hedef, ilk 256 rota noktası, atıklar ve hareketli engeller canlı güncellenir. Kayıt tekrarında manuel sürüş kapalıdır. Gerçek cihaza komut gönderilmez.

**macOS bağlantısı** — Godot ayrı bir süreçte çalışır. [Godot’un gömülü macOS görüntü sürücüsü](https://github.com/godotengine/godot/blob/master/platform/macos/display_server_macos_embedded.mm) ve [editörün katman yerleşimi](https://github.com/godotengine/godot/blob/master/platform/macos/display_server_macos.mm) örnek alındı. mac_view.py yalnızca yerel bağlantıdan gelen süreç ve görüntü kimliklerini okur. Katman Qt sahnesine bağlanır. Piksel verisi Python üzerinden kopyalanmaz. Bu bağlantı Godot 4.8 ile Intel Mac üzerinde doğrulandı. Godot ve macOS sürüm yükseltmelerinde dahili arayüzler değişebilir. Bağlantı kurulamazsa Three.js kullanılabilir.

## Etkileşimli önizleme

Finder’da [Godot Onizleme.command](Godot%20Onizleme.command) dosyasını açın. Bu önizleme, C++ kontrolcüsü ve AquaSim fiziğiyle daha önce hesaplanmış 15 saniyelik örnek sürüşü döngüde oynatır. Yeniden derleme ve ağ bağlantısı gerekmez. Fareyle sürükleyerek ya da trackpad ile kamerayı döndürün, iki parmakla yakınlaştırın. F takibe döner, boşluk duraklatır, R başa alır, H yazıları gizler, Esc kapatır. Kamera hareketi teknenin rotasını değiştirmez. Önizlemede gerçek donanım bağlantısı veya manuel motor kontrolü yoktur.

[Godot projesi](godot/project.godot) içinde `Lake.tscn` ölçüm sahnesi, `Preview.tscn` kullanıcı önizlemesidir. Uygulama ve sahne ayrı dosyalardır. Godot editöründe çalışmak için proje dosyasını içe aktarın ve önizleme sahnesini açın.

## Deney düzeni

- Aynı [model](../web/model.js), [kıyı, göl ve gökyüzü](../web/environment.js) ile [atık ve engel](../web/scene.js) geometrileri Node üzerinden okunur. Ortak ikili dosyalarda konum, normal, renk ve indeksler tutulur. Katamaran 6.728, su yüzeyi 85.000 üçgendir. İki küçük yazı dokusu bütün sürümlerde atlandı. Bant ve tarayıcı parçaları aynı konumda sabitlendi.
- Ortak gündüz ışığı, su denklemleri ve gürültü alanı kullanılır. Dalga yüksekliği parametresi 0,047 m’dir. Tekneye göre hareket eden kameranın dikey görüş açısı 55° ve çıktı 1280 × 720 pikseldir. Kenar yumuşatma, dinamik çözünürlük ve özel sinematik efektler kapalıdır. Ortak malzeme, motorların en iyi grafik kalitesini temsil etmez.
- Her tur yeni bir [Simulation](../simulation.py) oluşturur. Tohum 42, adım 20 ms, 35 atık, 7 engel. Python fizik modeli ve [C++ NavigationCore](../navigation.py) aynı makinede canlı çalışır. Otomatik diferansiyel sürüş komutları her adımda yeniden hesaplanır. Tüm motorlar 127.0.0.1 üzerinde geçici UDP portundan aynı durumu alır. Godot fizik motoru bu deneye katılmaz.
- Three.js r160, PySide6 QtWebEngine ve QWebChannel kullanır. Qt Quick 3D ayrı QQuickView ile Metal üzerinde temel çizim döngüsünü çalıştırır. Godot standart 4.8 Intel uygulaması sahneyi çalıştırır. Üç modun gerçek sürücüsü ve GPU adı çalışma günlüğünde denetlenir.
- İlk kare üretimi ve ardından üç saniye ısınma ölçüm dışındadır. İlk tur Three.js, Qt, Forward+, Mobile ve Compatibility sırasını izler. İkinci tur sıra ters çevrilir. Pencereler normaldir. Uygulamalar arasında geçiş engellenmez. İşletim sistemi diğer uygulamalar ve örtülü pencereler nedeniyle yükü değiştirebilir.
- Sadece görüntüleme katmanı karşılaştırılır. PySide6 panelleri, canlı OpenCV kamerası, telemetri grafiği ve disk kaydı yoktur. Geometrik sensörler kullanılır. Bu sonuçlar tam uygulamadaki 10 dakikalık geçiş testinin yerini tutmaz.

## Tekrarlama

Aşağıdaki komutlar proje kökünde, mevcut Python ortamı, yerel C++ modülü ve Node.js ile çalışır. İlk iki komut geometriyi ve önizleme kaydını üretir. Sonuçlar her seferinde yeni bir klasöre yazılır.

```sh
.venv/bin/python -B renderer_lab/prepare.py
.venv/bin/python -B renderer_lab/run.py --preview
.venv/bin/python -B renderer_lab/run.py --seconds 30 --rounds 2
```

Üçüncü komutun yazdığı klasör yolunu analiz komutuna verin. `--export` hedefi mevcut dosyaları yeniler. Örneğin yeni bir sonuç klasörü için

```sh
.venv/bin/python -B renderer_lab/analyze.py build/renderer-lab/OTURUM --export build/renderer-lab/yeni-rapor
```

[Godot macOS indirme sayfası](https://godotengine.org/download/macos/) üzerinden standart Intel sürümü kullanılabilir. CPU ve GPU sıcaklıkları için [osx-cpu-temp 1.1.0](https://github.com/lavoiesl/osx-cpu-temp/tree/1.1.0) yerel olarak derlendi. Çalıştırıcı `build/renderer-lab/sdk/osx-cpu-temp-1.1.0/osx-cpu-temp` mevcutsa bunu kullanır. Okunamayan değerler boş kalır. Sistem ayarları değişmez.

## Ölçüm sınırları

FPS, 30 saniyedeki çizim bildirimlerinin sayısına dayanır. %1 düşük FPS en uzun %1’lik kare aralıklarının ortalamasının tersidir. Tek kare aralıklarından P95 ve P99 hesaplanır. Karşılaştırmada 60 Hz tavanı vardır. Daha yüksek hızdaki potansiyel performansın sıralaması bu ölçümden çıkmaz.

Komut zamanı kontrol adımından önce alınır. Aynı adım birkaç karede gösterilmişse yalnızca ilk kare kullanılır. Arada atlanan durumlar gecikme dağılımına girmez. Çizilen adım yüzdesi bu yüzden ayrıca gösterilir. Üç sinyal noktası WebGL çizim çağrısı sonu, Qt frameSwapped ve Godot frame_post_draw olayıdır. Bunlar ekranın fiziksel ışık verme anını ölçmez. Sinyallerin farklı aşamalarda gelmesi, mutlak gecikme farkını etkiler.

macOS ps ile çizim süreci ve alt süreçlerinin CPU ve RSS toplamı yaklaşık saniyede bir örneklenir. 100 CPU puanı bir mantıksal çekirdeğe denk gelir. RSS paylaşılan sayfaları birden fazla sayabilir. Ortak simülasyon süreci bu toplama dahil değildir. AMD GPU kullanım yüzdesi IOAccelerator sayaçlarından alınır ve bütün bilgisayarı kapsar. CPU/GPU sıcaklıkları da sistem geneline aittir. Bunlar kontrollü termal dayanıklılık testi değildir. Görüntü karşılaştırması başlangıç karelerinin RGB kanallarındaki ortalama mutlak farka dayanır. Düşük fark referansa benzerliği gösterir.
