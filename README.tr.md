# AquaSim Studio 1.5.3

AquaSim Studio, su yüzeyindeki atıkları toplayan bir robotu çevrimdışı simüle eder. Manuel sürüş ve otonom görevler aynı göl sahnesinde çalışır. Hareket modelinin parametreleri temsilidir. Gerçek robot ölçümleriyle kalibrasyon yapılmadı.

[English](README.md) · [Kurulum](#kurulum) · [İlk görev](#ilk-görev) · [Matematiksel model](MODEL.md) · [Mimari](ARCHITECTURE.md) · [Testler](VALIDATION.md) · [3B görünüm](renderer_lab/README.md)

Sol menüde **Dil / Language** bölümünden **Türkçe** veya **English** seçin. Tercihiniz sonraki açılışlarda korunur. Görev veya tekrar sırasında da dili değiştirebilirsiniz. PDF raporu seçilen dilde oluşturulur. Simülasyon, görev kayıtları ve veri aktarım biçimleri aynı kalır.

![Konveyör kamerası, güç göstergeleri ve hız grafiği](docs/studio.png)

*1.4.5 geliştirme sürümündeki Godot görünümü. Alt grafik hedef hız ile simülasyonda ölçülen hızı karşılaştırıyor.*

## Windows x64 ve 3D görünüm

Başarılı bir [Windows EXE çalışmasından](https://github.com/furkan-ars/AquaSim-Studio-OSS/actions/workflows/windows.yml) **AquaSimStudio-Windows-x64** paketini indirip ZIP dosyasını çıkar. `AquaSimStudio.exe` dosyasını aç. Açılıştaki WebGL 2 piksel çizim ve okuma denemesi başarısız olursa uygulama WARP ile 3D sahneyi işlemcide çizer. Ekran 2D kalırsa PowerShell üzerinden `./AquaSimStudio.exe --warp` komutunu dene. İşlemciyle çizimde kare hızı daha düşük olabilir. **AquaSimStudio-test-results** paketi hareketli 3D sahneden iki kare ve ana pencere görüntüsünü içerir.

## Rota ve enerji

| A* rota planı | Aynı görevde güç tüketimi |
| --- | --- |
| ![Koyu temada beş yapay hedef ve izlenen rota](docs/planning.png) | ![Açık temada güç eğrisi ve batarya durumu](docs/energy.png) |

*1.5.2 sürümünün Qt arayüzünden, örnek rotayla ve 3B görüntüleyici çalıştırılmadan alınan iki ekran görüntüsü.*

## İki rotayı karşılaştırın

Robot 120 saniyede beş hedefe ulaşabiliyor mu? İki yöntem de aynı başlangıç noktasını, yedi engeli, 35 atığı ve geometrik sensör modelini kullanır. Beyaz noktalar hedefleri, gri daireler sabit engelleri gösterir. Başlangıç noktası aynı zamanda son hedeftir. Izgaranın her kenarı 10 metredir.

![6 numaralı tohumda GPS dört hedefe, A* beş hedefe ulaştı](docs/routes.svg)

| Tohum | Yöntem | Hedef | Mesafe | Enerji | Çarpışma |
| ---: | --- | ---: | ---: | ---: | ---: |
| 6 | GPS | 4/5 | 107,48 m | 1,41 Wh | 0 |
| 6 | A* | 5/5 | 108,01 m | 1,36 Wh | 0 |
| 42 | GPS | 5/5 | 105,64 m | 1,36 Wh | 0 |
| 42 | A* | 5/5 | 105,64 m | 1,36 Wh | 0 |

İlk örnekte A* son hedefe ulaştı. İkinci örnekte iki yöntem aynı sonucu verdi. Bu iki koşu, yöntemlerin genel performansını sıralamak için yeterli değildir.

**20 haritayı karşılaştırın.** GPS 20 görevin 14’ünü, A* 16’sını tamamladı. Dört haritada ikisi de süreyi aştı. [40 koşunun verileri ve tekrarlama adımları](docs/route-sweep.md).

## Kurulum

Bu kaynak sürümü Intel Mac için hazırlanmıştır. Python 3.13, Xcode komut satırı araçları ve C++20 derleyicisi gerekir. Godot görünümü için Godot 4.8'i Uygulamalar klasörüne kurun. Proje dizininde aşağıdaki komutları çalıştırın.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements-build.txt
./native.command
.venv/bin/python -m tools.compare_routes --seed 6
.venv/bin/python -m tools.compare_routes --seed 42
.venv/bin/python main.py
```


**Başlat** veya P ile simülasyonu çalıştırın. E ile bandı açın. Kamera listesindeki **Konveyör** görünümü sarı basamakları ve taşınan atıkları gösterir. Sürüşte veya otonom rotada trackpad üzerinde iki parmağınızı yatay kaydırarak geminin çevresinde dönün. Dikey kaydırarak veya parmaklarınızı açıp kapatarak mesafeyi değiştirin. F veya ◎ kamerayı yumuşak bir geçişle tekrar geminin arkasına getirir. Tab sahneyi büyütür. Godot Mobile ana pencere içinde çalışır. Gerekirse Three.js düğmesiyle önceki çizim yöntemine geçebilirsiniz. [Kamera ve deneme ayrıntıları](renderer_lab/README.md)

Kamera ayarlarındaki **Yumuşatma** hem sürüklemeyi hem de kamera seçimini etkiler. Varsayılan 120 ms ayarında görüntüler arasında geçiş yaklaşık 420 ms sürer. Anında geçiş için değeri sıfıra indirin. **Yörünge** için Dünya seçildiğinde gemi dönerken bakış yönü sabit kalır. Robot seçildiğinde kamera gemiyle birlikte döner.

Uygulama önceki masaüstü sürümüyle aynı görev veritabanını kullanır. Kaynaktan çalışan bağımsız Godot denemesinin veritabanı ayrıdır. Eski kayıtlarda bant mesafesi kaydedilmediğinden bant konumu geri getirilemez.

## İlk görev

1. Proje klasöründe `.venv/bin/python main.py` komutuyla AquaSim Studio’yu açın.
2. **Rota planlama** ekranında **A* rota** seçin. Örnek rota beş hedeften oluşur. Kendi rotanız için **Temizle** düğmesine basıp haritaya noktalar ekleyin. Paralel taramada dikdörtgenin karşılıklı iki köşesini seçin.
3. **Kaydet** ve **Görevi başlat** düğmelerini kullanın. A* ve GPS modunda toplama için konveyörü açın. Tarama ve çöp takibinde otomatik açılır.
4. Kamera menüsünden takip, üstten, serbest, robot veya 2D görünüm seçin. Serbest kamerada sürükleyin ve iki parmakla sıkıştırarak uzaklaşın. Turuncu nesneler şişe, pembe nesneler kutudur. 2D haritada kırmızı engeller hareketlidir.
5. **Kaydı bitir** ile oturumu kaydedin. **Görev tekrarı** ekranında kaydı yükleyin. Zaman çubuğu ve 0,5–4× oynatma kullanın. Canlı göreve döndüğünüzde simülasyon duraklatılmış olur.
6. **Raporlar** ekranında görüntülenen anı PDF olarak kaydedin. CSV için **Görev tekrarı** ekranında kaydı seçin. Kaydın sonunu raporlamak için zaman çubuğunu sona alın.

## Görevler ve kontroller

- **Görev merkezi** içindeki altı karttan birini seçin. Seçim taslaktır. **Görevi başlat** veya **Manuel kontrolü al** ile etkinleştirin. Otonom sürüş sırasında W/A/S/D doğrudan manuel kontrolü devralır.
- **Kamerayı kullanırken sürüş sürer.** İki parmakla yatay veya dikey kaydırın ya da fareyle sürükleyin. Parmakları açıp kapatarak veya fare tekerleğiyle yakınlaşıp uzaklaşın. Shift ile sürükleyerek odağı kaydırın. F, ◎ ve çift tıklama takibe döner. B basılıyken geriye bakılır. C ile kamera, M ile harita değiştirilir. Otonom görevlerde de aynı kontroller çalışır.
- **Tab** sahneyi pencereye yayar. **F11** tam ekran, **H** göstergeler, **Esc** eski düzendir. Mac işlev tuşları sistem denetimlerine ayrıldıysa Fn ile F11 kullanın. **P** duraklatır, **E** bandı, **Q** ekonomik sürüşü değiştirir. Simülasyon ekranından kamera açısı, takip mesafesi, ters eksenler, göreli yön ve otomatik merkezleme ayarlanabilir.
- **Rota planlama** ekranı GPX ile tek bir GeoJSON LineString alır. Önce harita merkezini ayarlayın. Rotalar 60 × 40 m simülasyon sınırına göre kontrol edilir. Sabit engellerin bilinip bilinmediğini seçebilirsiniz.
- **Raporlar → Deney laboratuvarı** bölümünden Monte Carlo koşuları başlatın veya [yapay ölçüm verileri](ARCHITECTURE.md#kalibrasyon) ile kalibrasyon akışını deneyin. Deneyleri ayrı bir süreç yürütür. Profili uygulamak mevcut görevi sıfırlar.
- **Donanım** ekranı son komutun simülasyon adımına ulaşma süresini ve 100 ms üzerindeki gecikmeleri gösterir.

## Görünüm ve akıcılık

Aşağıdaki grafik profilleri Three.js içindir. Godot Mobile ayrı olarak 1280 × 720 çözünürlükte çalışır.

- **Tema** için sol alt köşedeki **Açık temaya geç** veya **Koyu temaya geç** düğmesini kullanın. Ana arayüz, grafik ve iki harita birlikte değişir. Simülasyondaki gece, gündüz ve sis ayarları bağımsızdır.
- **Kare hızı** için 3D görünümün üstünde, kamera menüsünün yanındaki **24, 30, 45 veya 60 FPS** seçeneğini kullanın. Menü hedef üst sınırı, soldaki sayı son ölçüm aralığında çizilen karelerin saniyelik hızını gösterir. 2D haritada bu menü devre dışıdır.
- **60 FPS** varsayılan hedeftir. Ekonomik ve dengeli grafik profilleri yüke göre çözünürlüğü değiştirir. Yüksek profil kendi piksel sınırına kadar çözünürlüğü sabit tutar. Gerçek kare hızı sistem yükü, ekran ve güç koşullarına göre değişebilir.
- Tercihler `~/Library/Application Support/AquaSim Studio/display.ini` dosyasına kaydedilir. Tema ve kare hızı seçimi görevi sıfırlamaz.

## Kontroller ve deneyler

- **Başlat** zamanı ilerletir. **Duraklat** zamanı dondurur. **Sıfırla** kaydı sonlandırır, görevi sıfırlar, arızaları temizler ve seçilen senaryo ayarlarını uygular. Rota taslağı korunur.
- Manuel sürüşte W/S ileri ve geri, A/D sola ve sağa dönüş verir. Tuşlar bırakılınca itki sıfırlanır. Ekran düğmeleri basılı tutulur. Motor sürgüleri seçilen değeri korur. Boşluk motorları ve bandı durdurur. Tekrar sürüş komutu veya yeni görev vererek devam edin. Atalet ve akıntı hareketi sürdürebilir.
- **Simülasyon** ekranında ortam, görünürlük, dalga, akıntı ve rüzgâr canlı değişir. Yeni senaryo bölümünde fizik modelini, tohumu, nesne sayılarını, kütleyi ve tahrik aralığını seçip uygulayın. Aynı tohum aynı başlangıç düzenini üretir.
- **Sensörler** ekranında 3D açıkken ileri bakan sanal kamera OpenCV ile işlenir. Haritada ve rota düzenlerken OpenCV çalışmayı sürdürür. WebGL yoksa geometrik algılamayı Sensörler ekranından seçebilirsiniz. LiDAR haritasında ışınlar, GPS ölçümü ve bulunan nesneler gösterilir.
- **PID ayarları** ekranında hız ve yön kazançlarını ayrı değiştirin. Basamak deneyi akıntı, rüzgâr, dalga, engel, GPS ve IMU gürültüsünü sıfırlar ve 27 m ileri hedef seçer. Kazançları karşılaştırırken ilk 10–15 saniyeyi inceleyin. Hedefe yaklaşınca hız referansı kontrolcü içinde düşer. Ekran son 600 örnek üzerinden hesap yapar.
- **Arıza testleri** sırasında kutuları işaretleyin. GPS, IMU, LiDAR, motor, haberleşme ve bozuk paket arızaları duruşa, düşük batarya dönüşe, sıkışma ise bant kesintisine yol açar. **Donanım** ekranında sanal paket denetimini etkinleştirebilirsiniz. Fiziksel seri port ve STM32 yazılımı bu sürümde yoktur.
- **Raporlar** ekranındaki karşılaştırma aynı başlangıç koşullarında 120'şer saniyelik dört bağımsız deney çalıştırır. Sabit örnek rota ve geometrik görüş kullanılır. Kısa koşular 30 dakikalık dayanımın kanıtı değildir.

Oturumlar `~/Library/Application Support/AquaSim Studio/missions.sqlite` içinde tutulur. Kaydedilen durum ve sensör sonuçları tekrar oynatılır. Ham kamera videosu depolanmaz. Arayüz yenilemesi yavaşlarsa kayıt örnekleri seyrekleşebilir.

## Yerel veriler

Uygulama ayarları ve görev kayıtları işletim sisteminin uygulama veri dizininde kalır. Rota, kalibrasyon ve kayıt dosyaları için proje dışında bir klasör kullanın. Paylaşılacak örneklerde yalnızca yapay veriler kullanın.

## Geliştirme

[Veri akışı](docs/architecture.md) · [Yol haritası](ROADMAP.md) · [Katkı rehberi](CONTRIBUTING.md)

## Sorumluluk Reddi

AquaSim Studio eğitim, araştırma ve mühendislik geliştirme amaçlıdır. **Sonuçları gerçek sistemlerde kullanmadan önce bağımsız olarak doğrulayın. Yazılımı güvenlik açısından kritik sistemlerde tek başına karar verme aracı olarak kullanmayın.**

Yazılım olduğu gibi, herhangi bir garanti olmaksızın sunulur. Simülasyon sonuçlarının doğruluğu garanti edilmez. Yazarlar ve telif hakkı sahipleri, yürürlükteki hukukun izin verdiği ölçüde, kullanımdan doğan veri kaybı, maddi zarar, donanım hasarı ve diğer sonuçlara ilişkin sorumluluğu reddeder. Teknik destek, bakım, güncelleme veya gelecekte geliştirme garantisi verilmez.

[Ayrıntılı sorumluluk reddi](DISCLAIMER.md) · [Güvenlik bildirimi](SECURITY.md)

## Lisans

AquaSim Studio’nun özgün yazılımı ve beraberindeki belgeler [MIT lisansı](LICENSE) kapsamındadır. [Three.js MIT bildirimi](web/LICENSE-three.txt) dahil olmak üzere [üçüncü taraf bileşenlerin](THIRD_PARTY.md) kendi koşulları geçerlidir.
