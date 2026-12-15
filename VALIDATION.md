# Kaynak kodu doğrulama

[Kurulumu](README.tr.md#kurulum) tamamladıktan sonra proje kökünde çalıştırın. Yerel derleme C++ testlerini de çalıştırır. Model dışa aktarma ve JavaScript testleri için Node.js gerekir.

```sh
./native.command
.venv/bin/python -m pytest -q tests renderer_lab/test_mobile.py
node --test tests/*.cjs
```

Python testleri sanal sensörleri, rota kararlarını, kayıt biçimini ve arayüz denetimlerini sınar. Arayüz testlerinde gerçek WebEngine görünümünün yerini bir test bileşeni alır. JavaScript testleri kamera ve çizim mantığını kontrol eder. Bu testler fiziksel robot doğruluğunu veya gerçek ekrandaki kare hızını ölçmez.

## GitHub Actions

Linux üzerinde çekirdek testleri, arayüz gerektirmeyen Python testleri ve JavaScript testleri çalışır. Intel macOS üzerinde tüm Python testleri çalışır. Arayüz, kare zamanlaması ve Godot iletişim testlerinde eksik ya da atlanan testler denetimi başarısız kılar.

Python satır kapsamı **%80’in altına düşerse** macOS denetimi başarısız olur. Ölçüme testler dışındaki tüm sürüm kontrolündeki Python dosyaları dahildir. [Yerel ölçüm komutları](CONTRIBUTING.md#local-checks) GitHub ile aynı dosyaları kullanır.

Ekran tanılama testleri sanal saat ve yapay karelerle donma, boş görüntü ve pencere geçişlerini sınar. Gerçek ekran ve GPU performansı için görünür pencere testini ayrıca çalıştırın.

İş özetinde Python satır kapsamı ve Linux üzerinde adım başına geçen süre bulunur. Performans denetimi aynı senaryoyu üç kez çalıştırır. Ortanca süre fizik adımının süresine ulaşırsa denetim başarısız olur.

## Görünür pencere testi

```sh
.venv/bin/python smoke.py
```

Test sırasında pencereyi görünür ve odakta tutun. Görüntüler geçici test dizininde oluşturulur ve oturum normal sonlandığında silinir.

## macOS paketi

Yeniden paketlemek için Godot 4.8'in /Applications/Godot.app konumunda olması gerekir. `build.command` yeni paketi `dist/1.5.3` altında üretir. Kurulu uygulamayı değiştirmez. `--godot-test` geçici veritabanında gömülü Godot, manuel sürüş, konveyör, sıkışma, kamera, kayıt ve A* testlerini yapar. Sayısal argüman A* aşamasının saniye cinsinden süresidir.

```sh
./build.command
.venv/bin/python tools/verify_mac.py "dist/1.5.3/AquaSim Studio.app"
```

Paketin yerel olarak test edilmesi, dağıtım için imzalama veya noter onayı yerine geçmez. Üçüncü taraf uygulamaların ve varlıkların dağıtım izinlerini ayrıca doğrulayın.
