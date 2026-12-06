# CLAUDE.md — Pix2Vox (2D sprite → 3D voxel model)

## Proje özeti
Pixel-art sprite'lardan (PNG) **ücretsiz ve yerel** olarak 3D voxel model üreten araç.
Çıktı Blender'da düzenlenebilir, FBX/GLB/OBJ olarak dışa aktarılır; Mixamo'da rig'lenip
animasyon alınabilir ve istenirse kardeş proje **BoneToPix** (3D → 2D sprite) ile tekrar sprite'a çevrilebilir.

Hedef kullanıcı: Blender ve Unity kullanan, Windows'ta (RTX 4070 Laptop 8 GB) çalışan bir oyun geliştirici.
Ücretli servis, bulut API'si veya güçlü GPU gerektiren hiçbir şey **zorunlu** olmamalı.

## İletişim kuralları
- Kullanıcıyla **Türkçe** konuş; kısa, adım adım anlat.
- Komutları her biri ayrı ```bash bloğunda ver (Windows CMD'de de çalışacak şekilde; `cd /d` gibi).
- Kullanıcı yeni başlayan seviyesinde: Blender/Unity menü yollarını tam yaz (ör. *Edit ▸ Preferences ▸ Add-ons*).
- Test edemediğin bir şeyi (ör. Unity'de çalıştırma) "test edildi" diye sunma; ne doğrulandı, ne doğrulanmadı açıkça söyle.

## Özellikler (öncelik sırasıyla)
1. **Tek görüntü → extrude:** her opak piksel = renkli küp, sabit/ayarlanabilir kalınlık (`depth`).
2. **İki görüntü (ön + yan) → kesişim (visual hull):** ön görüntü X-Z, yan görüntü Y-Z düzleminde;
   voxel ancak ikisinde de doluysa var olur. Renk: yüzeye en yakın görüntüden.
3. **Üç görüntü (ön + yan + üst)** desteği.
4. **Arka görüntü (isteğe bağlı):** verilmezse ön görüntü aynalanır/koyulaştırılır.
5. **Şişirme (inflate):** tek görüntüde kenarlardan merkeze doğru kalınlaşan, yuvarlak hacim
   (mesafe dönüşümü / distance transform ile) — "yastık" görünümü.
6. **Mesh optimizasyonu:** sadece dış yüzleri üret (iç yüzler yok), **greedy meshing** ile aynı renkli
   komşu yüzleri birleştir; renkler tek bir palet dokusuna (1×N px) UV ile bağlanır → az poligon, tek materyal.
7. **Rig'e hazır çıktı:** model ayakta, ayak tabanı orijinde, -Y'ye (Blender önü) bakar, gerçek ölçek
   (`pixel_size` metre/piksel, varsayılan 1.8 m boy için otomatik).
8. **Dışa aktarma:** `.blend`, `.fbx` (Mixamo uyumlu: Apply Transform, tek mesh), `.glb`, `.obj`, `.vox` (MagicaVoxel).
9. **Blender eklentisi:** N paneli ▸ *Pix2Vox*: görüntü seç, ayarlar, **Preview / Build / Export**.
10. **CLI:** `pix2vox build config.toml`, `pix2vox build front.png --side side.png --out hero.fbx`.

## Mimari
```
pix2vox/
  __init__.py
  config.py        # dataclass ayarları + TOML okuma (tomllib), doğrulama
  image.py         # PNG okuma (Pillow; yoksa bpy), alfa eşiği, kırpma, palet çıkarma
  volume.py        # numpy 3D bool/renk ızgarası: extrude, hull (2-3 görüntü), inflate
  mesher.py        # yüz çıkarma + greedy meshing -> vertices, faces, uv, palette texture
  export_vox.py    # MagicaVoxel .vox yazıcı (saf Python)
  cli.py           # argparse: build / preview / check
  blender/
    build.py       # mesh verisini bpy objesine çevirir, materyal, export (FBX/GLB/OBJ)
    headless.py    # blender -b --python ... giriş noktası
blender_addon/pix2vox_addon/__init__.py   # panel + operatörler (çekirdek kod zip'e gömülür)
tools/build_addon.py                      # -> dist/pix2vox_addon.zip
examples/                                 # örnek sprite'lar + config
tests/                                    # pytest
```
- Çekirdek (`volume`, `mesher`) **sadece numpy** kullanır; Blender olmadan test edilebilir.
- Blender'a özel kod yalnızca `pix2vox/blender/` ve eklentide.
- Eklenti zip'i çekirdek paketi kendi içine kopyalar (kullanıcı ayrıca pip kurmak zorunda kalmasın).

## Koordinat ve ölçek kuralları
- Blender: Z yukarı, karakter **-Y'ye bakar** (Numpad 1 önden görünüm).
- Ön görüntü (karakter bize bakıyor): görüntü x (sağa) → Blender +X, görüntü y (aşağı) → -Z.
- Yan görüntü (karakter **sağa** bakıyor, platformer sprite'ı gibi): görüntü x (sağa) → Blender -Y (karakterin önü),
  görüntü y (aşağı) → -Z.
- Üst görüntü (karakterin başı ekranın üstünde): görüntü x → +X, görüntü y (aşağı) → -Y.
- Bu eşlemeleri testlerle sabitle (asimetrik test görüntüsüyle hangi tarafın nereye düştüğünü kontrol et).
- Görüntülerin yükseklikleri farklıysa alt kenara (ayak) hizala, uyarı ver.
- Varsayılan `pixel_size`: sprite yüksekliği 1.8 m olacak şekilde.

## Blender notları (önceki projeden öğrenilenler)
- Hedef Blender 4.2+ ve 5.x. API farklarına dikkat:
  - Dinamik enum'lar (`render.engine`, `view_settings.view_transform`) sürüme göre değişir → try/except ile dene, yedek değere düş.
  - Blender 4.4+ **slotted actions** (`action_slot`) — animasyonlu bir şey yaparsan buna dikkat.
- Mesh'i `bpy.data.meshes.new` + `from_pydata` ile kur; renkleri **palet dokusu + UV** ile ver (vertex color FBX→Mixamo'da kaybolabilir).
- Doku filtrelemesi **Closest** (pixel-art bulanıklaşmasın).
- FBX export: `apply_scale_options='FBX_SCALE_ALL'`, `axis_forward='-Z'`, `axis_up='Y'`, `use_mesh_modifiers=True`, `path_mode='COPY'`, `embed_textures=True`.
- Headless test için `pip install bpy` (Python sürümü bpy sürümüyle eşleşmeli) — `PIX2VOX_BPY_PYTHON` ortam değişkeniyle gösterilen yorumlayıcıda uçtan uca test çalıştır.

## Mixamo uyumu
- Tek mesh, tek materyal, poligon sayısı makul (greedy meshing şart; 64×64 sprite ≪ 50k üçgen olmalı).
- Karakter T-pose'a yakın değilse Mixamo auto-rig zorlanır → kullanıcıyı uyar (kollar gövdeye yapışıksa).
- Model orijinde, ayaklar Z=0'da, ölçek uygulanmış (Apply All Transforms).

## Test
```bash
pip install -e .[dev]
pytest
```
- Çekirdek testler: extrude voxel sayısı, hull kesişimi (ön+yan küp/silindir), greedy meshing yüz sayısı
  (dolu küp = 6 yüz), iç yüz olmaması, palet UV'lerinin doğru renge düşmesi, .vox dosyasının geri okunabilmesi.
- Blender e2e (varsa bpy): örnek sprite → FBX, objede tek mesh + tek materyal, bounding box yüksekliği ≈ 1.8 m.
- Görsel kontrol için önizleme PNG'si üret (Blender'da ortografik render) ve sonucu kullanıcıya göster.

## Kod stili
- Python 3.10+, tip ipuçları, dataclass'lar; harici bağımlılık sadece `numpy`, `pillow` (Blender'da Pillow yoksa bpy ile oku).
- Fonksiyonlar küçük ve saf; I/O kenarlarda.
- Kullanıcıya görünen ayarların hepsi hem TOML'de hem eklenti panelinde olsun, açıklamalı (tooltip).
- README ve `docs/KULLANIM.md` Türkçe: kurulum, her ayarın ne işe yaradığı, önerilen değerler, sık sorunlar tablosu.

## Git
- Küçük, anlamlı commit'ler; mesajlar İngilizce, açıklama Türkçe olabilir.
- `.gitignore`: `build/`, `dist/`, `__pycache__/`, `*.blend1`, `.venv/`.
- Büyük ikili dosyalar (`.blend`, `.fbx`) için Git LFS.
