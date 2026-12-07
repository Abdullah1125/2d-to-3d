# Pix2Vox — 2D sprite'tan 3D voxel modele

Pixel-art karakter sprite'larınızdan (PNG), **ücretsiz ve tamamen yerel** olarak
3D voxel model üreten bir araç. Çıktı Blender'da düzenlenebilir, FBX/GLB/OBJ
olarak dışa aktarılır, Mixamo'da rig'lenip animasyon alınabilir.

> Bu proje Blender/Unity kullanan, RTX 4070 Laptop (8 GB) gibi orta seviye bir
> GPU'da çalışan oyun geliştiriciler için tasarlandı. Hiçbir adım ücretli bir
> servis, bulut API'si veya güçlü bir GPU **gerektirmez**.

## Özellikler

- **Tek görüntü → extrude**: her opak piksel, sabit kalınlıkta renkli bir küpe dönüşür.
- **Ön + yan görüntü → visual hull**: voksel, ancak her iki görüntüde de doluysa var olur.
- **Ön + yan + üst görüntü**: üçüncü görüntüyle hacim daha da hassaslaşır.
- **Arka görüntü (isteğe bağlı)**: verilmezse ön görüntü otomatik aynalanıp koyulaştırılır.
- **Şişirme (inflate)**: tek görüntüden, kenarlardan merkeze doğru kalınlaşan yuvarlak ("yastık") bir hacim üretir.
- **Greedy meshing**: sadece dış yüzler, aynı renkli komşu yüzler birleştirilir → az poligon, tek materyal.
- **Rig'e hazır çıktı**: ayak tabanı orijinde, karakter -Y'ye bakar, gerçek ölçekte (varsayılan 1.8 m boy).
- **Çıkış formatları**: `.vox` (MagicaVoxel, Blender'sız), `.fbx` / `.glb` / `.obj` / `.blend` (Blender ile).
- **Blender eklentisi**: N paneli ▸ *Pix2Vox* — Preview / Build / Export.
- **CLI**: `pix2vox build`, `pix2vox check`, `pix2vox preview`.

Ayrıntılı kullanım kılavuzu: **[docs/KULLANIM.md](docs/KULLANIM.md)**.

## Kurulum

```bash
pip install -e .[dev]
```

`.vox` çıkışı için başka bir şeye gerek yok. `.fbx`/`.glb`/`.obj`/`.blend` için
ayrıca [Blender](https://www.blender.org/download/) (4.2+) kurup PATH'e eklemeniz,
veya `PIX2VOX_BLENDER` ortam değişkenini `blender.exe` yoluna ayarlamanız gerekir.

## Hızlı başlangıç

```bash
pix2vox build examples/front.png --side examples/side.png --out hero.fbx
```

veya bir TOML yapılandırmasıyla:

```bash
pix2vox build examples/hero.toml
```

Çıkışı kontrol etmeden önce görüntü boyutlarını ve üretilecek voksel sayısını görmek için:

```bash
pix2vox check examples/hero.toml
```

## Test

```bash
pytest
```

Çekirdek testler (`volume`, `mesher`, `export_vox`, `config`, `image`, `cli`) yalnızca
`numpy`/`pillow` kullanır, Blender gerektirmez.

Blender'a özel kod (`pix2vox/blender/headless.py` ile `.fbx` dışa aktarma) **Blender
5.0.1'de elle doğrulandı** (`pix2vox build front.png --side side.png --out x.fbx`
komutu hatasız tamamlandı ve FBX dosyası üretildi). `.glb`/`.obj`/`.blend` çıkışları,
ortografik önizleme (`pix2vox preview`) ve Blender eklenti paneli (`blender_addon/`)
henüz ayrıca doğrulanmadı.

## Blender eklentisi

```bash
python tools/build_addon.py
```

`dist/pix2vox_addon.zip` üretilir. Blender'da *Edit ▸ Preferences ▸ Add-ons ▸
Install...* ile bu zip'i seçip etkinleştirin; 3D görünümde **N** tuşuna basıp
**Pix2Vox** sekmesini açın.

## Mimari

```
pix2vox/            çekirdek paket (numpy + pillow, Blender'dan bağımsız)
pix2vox/blender/    Blender'a özel kod (yalnızca bpy içinde çalışır)
blender_addon/       Blender eklentisi (çekirdek paketi kendi içine gömer)
tools/               build_addon.py, make_example_sprites.py
examples/            örnek sprite'lar + örnek TOML yapılandırması
tests/               pytest testleri
docs/                Türkçe kullanım kılavuzu
```

## Lisans

MIT.
