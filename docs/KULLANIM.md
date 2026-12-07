# Pix2Vox Kullanım Kılavuzu

## 1. Kurulum

```bash
cd /d C:\yol\pix2vox
```

```bash
pip install -e .[dev]
```

Bu, `pix2vox` komutunu ve Python paketini kurar. `.vox` dışında bir format
(`.fbx`, `.glb`, `.obj`, `.blend`) istiyorsanız Blender 4.2 veya üstünü kurup
PATH'e eklemeniz, **ya da** `PIX2VOX_BLENDER` ortam değişkenini `blender.exe`
dosyasının tam yoluna ayarlamanız gerekir.

Windows'ta ortam değişkenini kalıcı ayarlamak için:

```bash
setx PIX2VOX_BLENDER "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
```

> Not: `.vox` çıkışı tamamen saf Python'dur ve testlerle doğrulanmıştır.
> `.fbx` dışa aktarma Blender 5.0.1'de elle doğrulandı (hatasız tamamlandı).
> `.glb`/`.obj`/`.blend` çıkışları, önizleme (`pix2vox preview`) ve Blender
> eklenti paneli (`blender_addon/`) henüz ayrıca doğrulanmadı; ilk
> kullanımda dikkatle kontrol edin.

## 2. İlk modelinizi üretme

Tek görüntüden (extrude) hızlı bir deneme:

```bash
pix2vox build karakter_on.png --depth 6 --out karakter.vox
```

Ön + yan görüntüyle daha gerçekçi bir hacim (visual hull):

```bash
pix2vox build karakter_on.png --side karakter_yan.png --out karakter.fbx
```

`.vox` dosyasını [MagicaVoxel](https://ephtracy.github.io/)'de,
`.fbx`/`.glb`/`.obj` dosyasını Blender'da açabilirsiniz.

## 3. TOML yapılandırması

Birden çok ayarı tekrar tekrar komut satırına yazmak yerine bir `config.toml`
dosyası kullanabilirsiniz (bkz. `examples/hero.toml`):

```toml
front = "front.png"
side = "side.png"
# top = "top.png"

alpha_threshold = 1
crop = true

target_height = 1.8

out = "hero.vox"
```

```bash
pix2vox build config.toml
```

### Ayarlar ve önerilen değerler

| Ayar | TOML / CLI | Ne işe yarar | Önerilen değer |
|---|---|---|---|
| Ön görüntü | `front` / konumsal argüman | **Zorunlu.** Karakterin önden görünümü. | — |
| Yan görüntü | `side` / `--side` | Verilirse "hull" (kesişim) modu kullanılır; karakter sağa bakmalı. | Genelde `front` ile birlikte |
| Üst görüntü | `top` / `--top` | `side` ile birlikte üçüncü bir kesit ekler, hacmi daraltır. | İsteğe bağlı, ince ayar için |
| Arka görüntü | `back` / `--back` | Verilmezse ön görüntü aynalanıp koyulaştırılır. | Çoğu zaman gerekmez |
| Alfa eşiği | `alpha_threshold` / `--alpha-threshold` | Bu değerin altındaki şeffaflık = boş piksel. | `1` (yalnızca tam şeffafı ele) |
| Kenar kırpma | `crop` / `--no-crop` | Şeffaf kenarları otomatik kırpar. | `true` |
| Kalınlık | `depth` / `--depth` | Yalnızca **extrude** (tek görüntü) modunda: voksel kalınlığı. | 4-8 (ince karakterler için az, şişman için çok) |
| Şişirme | `inflate` / `--inflate` | Kenarlardan merkeze yuvarlaklaşan "yastık" hacim. `side`/`top` ile **birlikte kullanılamaz**. | Yalnızca tek görüntü + yuvarlak görünüm isteniyorsa |
| Şişirme çarpanı | `inflate_scale` / `--inflate-scale` | `inflate` gücü; büyütmek daha şişkin yapar. | `1.0` |
| Piksel boyutu | `pixel_size` / `--pixel-size` | 1 pikselin kaç **metre** olacağı. Verilirse `target_height` yok sayılır. | Genelde boş bırakın |
| Hedef yükseklik | `target_height` / `--target-height` | `pixel_size` verilmezse, modelin toplam yüksekliği buna gelecek şekilde otomatik ölçeklenir. | `1.8` (insan boyu) |
| Çıkış | `out` / `--out` | `.vox` / `.fbx` / `.glb` / `.obj` / `.blend` | `.fbx` (Mixamo için) veya `.vox` (hızlı önizleme) |
| Otomatik pixel'leştir | `auto_pixelate` / `--auto-pixelate` | Pixel-art **olmayan** (gölgeli/yüksek çözünürlüklü) çizimleri küçültüp renk sayısını azaltır. Bkz. bölüm 4.1. | Yalnızca pixel-art olmayan çizimlerde açın |
| Pixel'leştirme yüksekliği | `pixelate_height` / `--pixelate-height` | `auto_pixelate` açıkken hedef piksel yüksekliği. | 64-150 (yüksek = daha fazla detay ama daha çok poligon) |
| Pixel'leştirme renk sayısı | `palette_size` / `--palette-size` | `auto_pixelate` açıkken hedef renk sayısı (2-255). | 16-32 |

### 4.1 Pixel-art olmayan (gölgeli/illüstrasyon) çizimler

Bu araç temelde **düz renkli pixel-art sprite** varsayımıyla çalışır: her
piksel = tek bir voksel rengi. Yumuşak gölgeli, anti-alias'lı bir
illüstrasyon (örn. bir çizim programında boyanmış karakter) doğrudan
verilirse genelde **binlerce benzersiz renk** içerir — bu da:

- `.vox` çıkışında MagicaVoxel'in 255 renk sınırını aşar (`HATA: MagicaVoxel paleti en çok 255 renk destekler`),
- `.fbx`/`.glb` çıkışında ise greedy meshing komşu voksel renklerini neredeyse hiç birleştiremediği için devasa, oyun için kullanılamayacak bir poligon sayısına yol açar.

Çözüm: `--auto-pixelate` bayrağı (veya TOML'de `auto_pixelate = true`).
Bu, görüntüyü içe aktarırken otomatik olarak **küçültür** (`pixelate_height`
piksele) ve **renk sayısını azaltır** (`palette_size` renge, posterize).
Tek görüntülü bir illüstrasyon için önerilen komut:

```bash
pix2vox build cizim.png --auto-pixelate --pixelate-height 96 --palette-size 24 --inflate --out karakter.fbx
```

- Sadece tek görüntünüz varsa `--inflate` kullanın (düz "karton" extrude yerine daha yuvarlak/figür gibi bir hacim verir).
- `pixelate_height` ne kadar yüksekse detay o kadar korunur ama poligon sayısı artar; `pix2vox check` ile önce üçgen sayısını kontrol edin (Mixamo için 50.000'in altında kalması önerilir).
- `palette_size`'ı düşürmek (örn. 12-16) daha "bloklu"/stilize bir görünüm verir; yükseltmek (örn. 48-64) daha yumuşak geçişler korur ama `.vox` çıkışında 255'i geçmemelidir.
- Bu, görüntünün **yalnızca tek açıdan** (genelde önden) çekilmiş/çizilmiş olması gerçeğini değiştirmez: sonuç hâlâ o tek görüntüden tahmin edilen bir hacimdir, gerçek yan profili yansıtmaz.

## 4. Görüntü hazırlama ipuçları

- PNG'ler **şeffaf arka plan** (alfa kanalı) içermeli; JPEG kullanmayın.
- Ön ve yan görüntülerin **yükseklikleri** (piksel) mümkünse eşit olsun; farklıysa
  araç otomatik olarak **alt kenara (ayak)** hizalar ve bir uyarı basar.
- Yan görüntüde karakter **sağa** bakmalı (platformer sprite'ı gibi); sola
  bakan bir sprite kullanırsanız sonuç ters yönde çıkar — görüntüyü önce
  (herhangi bir araçla) yatayda çevirin.
- Daha fazla ayrıntı için daha yüksek çözünürlüklü sprite kullanın, ama çok
  büyük görüntüler (>256 piksel kenar) `.vox` çıkışında MagicaVoxel'in 256
  voksel sınırını aşabilir.

## 5. Blender eklentisi

```bash
python tools/build_addon.py
```

Bu komut `dist/pix2vox_addon.zip` üretir (çekirdek Python paketi zip'in içine
gömülür, ayrıca `pip install` gerekmez).

1. Blender'ı açın.
2. *Edit ▸ Preferences ▸ Add-ons ▸ Install...* ile `dist/pix2vox_addon.zip`'i seçin.
3. Eklenti listesinde "Pix2Vox"u işaretleyip etkinleştirin.
4. 3D görünümde **N** tuşuna basın, açılan panelde **Pix2Vox** sekmesine geçin.
5. Görüntüleri seçin, ayarları yapın, **Preview** (geçici önizleme) veya
   **Build** (kalıcı model) butonuna basın, sonra **Export**.

> Bu eklenti gerçek Blender'da test edilmemiştir; ilk denemede küçük bir
> sprite ile başlayın ve beklenmeyen bir davranış görürseniz bildirin.

## 6. Mixamo'ya aktarma

1. `pix2vox build ... --out karakter.fbx` ile FBX üretin.
2. [mixamo.com](https://www.mixamo.com/)'a yükleyin.
3. Mixamo otomatik rig için karakterin **T-pose'a yakın** durmasını ister:
   kollar gövdeye yapışıksa (çoğu pixel-art sprite'ta olduğu gibi) otomatik
   rig zorlanabilir — bu durumda Mixamo'nun kol/bacak eklem işaretleyicilerini
   elle düzeltmeniz gerekebilir.
4. Rig'lenmiş FBX'i geri indirip Blender veya Unity'ye aktarın.

## 7. Sık Sorunlar

| Sorun | Olası Sebep | Çözüm |
|---|---|---|
| `HATA: blender çalıştırılabilir dosyası bulunamadı` | Blender PATH'te yok | `PIX2VOX_BLENDER` ortam değişkenini `blender.exe` yoluna ayarlayın, veya `--out model.vox` kullanın |
| Üretilen hacim boş / "hiç dolu voksel yok" hatası | `alpha_threshold` çok yüksek veya görüntü tamamen şeffaf | `alpha_threshold`'u düşürün (örn. `1`), PNG'nin gerçekten opak piksel içerdiğini kontrol edin |
| Ön+yan hull modunda model çok "ince" çıkıyor | Yan görüntü karakterin gerçek genişliğini yansıtmıyor | Yan görüntüyü karakterin gerçek yan siluetine göre yeniden çizin |
| Model ters yöne bakıyor | Yan sprite sola bakıyor | Yan görüntüyü yatayda çevirin (karakter sağa bakmalı) |
| Mixamo otomatik rig kolları/bacakları yanlış yerleştiriyor | Karakter T-pose'a yakın değil (kollar gövdeye yapışık) | Mixamo'nun elle işaretleme adımını kullanın, veya sprite'ı T-pose'a yakın çizin |
| `.vox` dosyası MagicaVoxel'de açılmıyor | Hacim 256 vokselden büyük bir eksene sahip | Daha küçük bir sprite kullanın veya `pixel_size`/`depth`'i azaltın |
| Blender'da doku bulanık görünüyor | Doku filtrelemesi "Closest" değil | Eklenti/CLI bunu otomatik ayarlar; elle içe aktardıysanız materyal düğümünde `Image Texture ▸ Interpolation ▸ Closest` seçin |
| FBX Mixamo'da "tek mesh değil" hatası veriyor | Sahnede birden fazla obje seçiliyken export edildi | Yalnızca Pix2Vox objesini seçili bırakıp tekrar dışa aktarın |

## 8. BoneToPix ile geri dönüş (3D → 2D)

Pix2Vox ile üretip Mixamo'da animasyonlu hale getirdiğiniz modeli, kardeş
proje **BoneToPix** ile tekrar sprite'a (2D) render edebilirsiniz. Bu depo
yalnızca 2D→3D yönünü kapsar; BoneToPix ayrı bir projedir.
