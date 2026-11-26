# Dikte

Tepside çalışan hafif dikte + çeviri aracı (Windows 11, Python 3.12). Kısayola basılı tut, konuş, bırak: metin imlecin olduğu pencereye yapıştırılır.

## Kurulum

```
py -3 -m pip install -r requirements.txt
```

## Çalıştırma

`dikte_baslat.cmd` çift tıkla (konsolsuz, `pythonw.exe -m dikte`). Hata ayıklamak için konsollu: `py -3 -m dikte` (isteğe bağlı `--settings yol\settings.json`).

Tepsi simgesi: **sarı** model yükleniyor, **mavi** hazır, **kırmızı** kayıt sürüyor.

## Durum penceresi

Ekranın altında ortada küçük, yarı saydam bir pencere durumu gösterir (yükleniyor, hazır, kayıt, yazıya çevriliyor) ve kayıt sırasında canlı ses seviyesi çubuğu ile geçen süreyi çizer; bildirim metinleri de burada ~4 sn görünür. Odağı almaz, yapıştırma hedefi bozulmaz. Tepsi menüsü → **Pencereyi göster/gizle**. Kaydın tepe seviyesi çok düşükse (sessizlik) ses yazıya çevrilmeden "mikrofon seviyesi çok düşük" denir.

## Kısayollar

Basılı tut → konuş → bırak.

| Tuş | İş |
|-----|----|
| F8  | Dikte: konuşulan metin olduğu gibi yapıştırılır (dil otomatik) |
| F9  | Türkçe konuş → İngilizce yapıştırılır |
| F10 | İngilizce konuş → Türkçe yapıştırılır |

0,4 saniyeden kısa basışlar yok sayılır (`min_record_ms`). Kayıt `max_record_s` (varsayılan 600 sn) sonunda kendiliğinden biter. Model yüklenirken basılan kısayol yok sayılır ve bildirim çıkar.

## Ayarlar

- Dosya: `dikte/settings.json` (ilk çalıştırmada varsayılanlarla oluşur, git'e girmez). Örnek: `dikte/settings.example.json`.
- Tepsi menüsü → **Ayarlar…**: kısayollar, ASR modeli (`small`/`medium`/`large-v3`), çeviri sağlayıcı (`api`/`local`), API URL/anahtar/model, yerel yedek. Kaydedince kısayollar yeniden başlatmadan değişir; aynı tuş iki moda atanırsa ayarlar uygulanmaz ve bildirim çıkar.
- API anahtarı dosya yerine `DIKTE_API_KEY` ortam değişkeninden de verilebilir.
- `settings.json` bozuksa uygulama çökmez; varsayılanlarla açılır ve bildirir.

## Çeviri ve yerel yedek

Çeviri OpenAI uyumlu `/v1/chat/completions` ile yapılır (zaman aşımı 20 sn). Birincil sağlayıcı `api` başarısız olursa (anahtar boş, ağ hatası) ve `fallback_to_local` açıksa yerel sağlayıcı denenir: varsayılan LM Studio `http://127.0.0.1:1234/v1`.

## Hata davranışı

Metin hiçbir durumda sessizce kaybolmaz:

- Çeviri başarısız → ham transkript **yalnız panoya** konur (yapıştırılmaz), bildirim çıkar.
- Bırakmadan sonra başka pencereye geçildiyse → metin yapıştırılmaz, panoda kalır.
- Yapıştırma başarısız → metin panoda kalır.
- Ses algılanamazsa → hiçbir şey yapıştırılmaz, bildirim çıkar.

## Model indirme

`faster-whisper` modeli ilk çalıştırmada otomatik indirilir (modele göre ~1–3 GB); bu sırada simge sarıdır ve "Model yükleniyor…" / "Hazır" bildirimleri görünür. CUDA kullanılamazsa (yükleme ya da çıkarım sırasında) CPU'ya düşülür.

## Kayıt dosyaları

Kayıtlar `dikte/kayitlar/` altına kademeli yazılır ve işlem bitince (başarı ya da hata) silinir.

## Sınırlar

- Yönetici yetkisiyle çalışan pencerelere ve bazı tam ekran oyunlara yapıştırma çalışmaz.
- `keyboard` kütüphanesi bazı durumlarda yönetici yetkisi isteyebilir.
- F8/F9/F10 başka uygulamalarda kullanılıyorsa ayarlardan değiştirin.

## Testler

```
py -3 -m pytest -q
```

Testler donanım, mikrofon, ağ, kısayol ve tepsi olmadan sahte arayüzlerle koşar (56 test).

## Elle doğrulanacak (henüz yapılmadı)

Aşağıdaki duman testi gerçek mikrofon, global kısayol ve tepsi gerektirdiği için **elle doğrulanacak**; şu ana kadar çalıştırılmadı:

1. Tepside önce sarı, sonra mavi simge; yükleme sürerken F8 yok sayılıp bildirim çıkar; konsol yok (`dikte_baslat.cmd`).
2. F8 basılıyken simge kırmızı, bırakınca normale döner; metin imleçteki pencereye yapışır.
3. F8 bırakıldıktan sonra yapıştırma bitmeden pencere değişirse metin yapışmaz, panoda kalır, bildirim çıkar.
4. API anahtarı boşken F9: önce yerel yedek denenir; o da yoksa ham Türkçe metin yalnız panoda kalır, bildirim çıkar.
5. Ayarlardan kısayol F8 → F7 yapılıp kaydedilince yeniden başlatmadan F7 çalışır, F8 çalışmaz.

**RAM:** henüz ölçülmedi. Görev Yöneticisi'nde `pythonw.exe` boşta ve model yüklüyken ölçülüp buraya yazılacak (spec hedefi < 150 MB; CUDA kütüphaneleri nedeniyle model yüklenince aşılabilir).
