# Kaynak kodu doğrulama

[Kurulumu](README.tr.md#kurulum) tamamladıktan sonra proje kökünde çalıştırın. Yerel derleme C++ testlerini de çalıştırır. JavaScript testleri için Node.js gerekir.

```sh
./native.command
.venv/bin/python -m pytest -q
node --test tests/*.cjs
```

Python testleri sanal sensörleri, rota kararlarını, kayıt biçimini ve arayüz denetimlerini sınar. Arayüz testlerinde gerçek WebEngine görünümünün yerini bir test bileşeni alır. JavaScript testleri kamera ve çizim mantığını kontrol eder. Bu testler fiziksel robot doğruluğunu veya gerçek ekrandaki kare hızını ölçmez.

## Görünür pencere testi

```sh
.venv/bin/python smoke.py
```

Test sırasında pencereyi görünür ve odakta tutun. Görüntüler geçici test dizininde oluşturulur ve oturum normal sonlandığında silinir.

## macOS paketi

Yeniden paketlemek için Godot 4.8'in /Applications/Godot.app konumunda olması gerekir. `build.command` yeni paketi `dist/1.5.2` altında üretir. Kurulu uygulamayı değiştirmez. `--godot-test` geçici veritabanında gömülü Godot, manuel sürüş, konveyör, sıkışma, kamera, kayıt ve A* testlerini yapar. Sayısal argüman A* aşamasının saniye cinsinden süresidir.

```sh
./build.command
.venv/bin/python tools/verify_mac.py "dist/1.5.2/AquaSim Studio.app"
```

Paketin yerel olarak test edilmesi, dağıtım için imzalama veya noter onayı yerine geçmez. Üçüncü taraf uygulamaların ve varlıkların dağıtım izinlerini ayrıca doğrulayın.
