[English](README.md) | **Türkçe**

# Dikte

Tepside çalışan hafif dikte + çeviri aracı (Windows 11, Python 3.12). Kısayola basılı tut, konuş, bırak: metin imlecin olduğu pencereye yapıştırılır.

<p align="center">
  <img src="images/ceviri-penceresi.png" alt="Dikte metin çevirme penceresi: solda metin, sağda çeviri" width="720">
</p>
<p align="center"><a href="images/dikte-tanitim.png">Tanıtım görseli (tam boyut)</a></p>

## Kurulum

### Kolay kurulum (Windows)

1. Depoyu ZIP olarak indirin (**Code → Download ZIP**) ve klasöre çıkarın ya da `git clone` yapın.
2. **`kur.bat`** dosyasına çift tıklayın.

`kur.bat` kısa ve okunabilir bir betiktir; şunları yapar (tekrar çalıştırmak güvenlidir):

- Uygun Python yoksa `winget` ile Python 3.12'yi kurar. Python'u kurmak zorunda kaldıysa pencereyi kapatıp `kur.bat`'ı bir kez daha çalıştırın.
- `.venv` içinde ayrı bir sanal ortam oluşturur ve `requirements.txt` paketlerini kurar.
- GPU paketlerini (`requirements-gpu.txt`, ~800 MB) **yalnız NVIDIA ekran kartı varsa** kurar; yoksa atlar.
- Whisper modelini seçer: NVIDIA varsa `medium`, işlemcide `small` (medium işlemcide çok yavaştır) ve indirir. Mevcut `settings.json` asla ezilmez.
- Çevrimdışı çeviri modelinin indirilip indirilmeyeceğini **sorar** (~650 MB, internet/API anahtarı olmadan çeviri). Model CC-BY-NC-4.0 lisanslıdır: ticari kullanım yok. Sonra Ayarlar'dan da indirebilirsiniz.
- Masaüstüne **Dikte** kısayolu koyar. Uygulamayı buradan (ya da `dikte_baslat.cmd` ile) başlatın. Kısayol ve Ayarlar/Çeviri pencereleri Dikte ikonunu kullanır (`dikte/assets/dikte.ico`; değiştirmek için bu dosyayı değiştirin).

Bilerek `.exe` sunulmaz: araç genel klavye kancası kullandığı için paketlenmiş bir çalıştırılabilir dosya antivirüslerce engellenir ve yaklaşık 1 GB olurdu.

### Elle kurulum

```
py -3 -m pip install -r requirements.txt
py -3 -m pip install -r requirements-gpu.txt   # yalnız NVIDIA ekran kartıyla
py -3 -m pip install -r requirements-dev.txt   # geliştirme: pytest ekler
```

Gereksinimler bazı şeyleri özellikle sabitler:

- `av>=11,<16`: `faster-whisper` 1.2.1, `av` 19 ile `metadata_errors` hatası verir (ses çözülemez).
- `sentencepiece`, `langdetect`: çevrimdışı çeviri için.
- `requirements-gpu.txt` (`nvidia-cublas-cu12`, `nvidia-cudnn-cu12<10`): Whisper'ın GPU'da (CUDA) çalışması için. Dikte bu paketlerin DLL klasörlerini kendiliğinden yükleme yoluna ekler; sistem CUDA kurulumu gerekmez. Kurulu değilse Whisper işlemciye (CPU) düşer ve yaklaşık 15 kat yavaşlar.

### Sorun giderme

- **`winget` bulunamadı** (eski Windows 10): Python 3.12'yi <https://www.python.org/downloads/> adresinden kurun ("Add python.exe to PATH" kutusunu işaretleyin), sonra `kur.bat`'ı yeniden çalıştırın.
- **SmartScreen ya da antivirüs `kur.bat` için uyarı verir:** imzasız, açık kaynak bir betiktir; ne çalıştırdığını görmek için Not Defteri ile açıp okuyabilirsiniz. "Ek bilgi → Yine de çalıştır" yalnız bundan rahatsanız seçin.
- **`kur.bat` hatayla kapanır:** mesaj hangi adımın başarısız olduğunu söyler; internet bağlantınızı kontrol edip yeniden çalıştırın, kaldığı yerden devam eder.

## Çalıştırma

`dikte_baslat.cmd` çift tıkla (konsolsuz, `pythonw.exe -m dikte`). Hata ayıklamak için konsollu: `py -3 -m dikte` (isteğe bağlı `--settings yol\settings.json`). Kapatmak için tepsi menüsü → **Çıkış**.

Tepsi simgesi: **sarı** model yükleniyor, **mavi** hazır, **kırmızı** kayıt sürüyor.

## Durum penceresi

Ekranın altında küçük, yarı saydam bir pencere durumu gösterir (yükleniyor, hazır, kayıt, yazıya çevriliyor). Kayıt sırasında canlı ses seviyesi çubuğu ve geçen süre çizilir. **Bildirim ve hata mesajları yalnız burada** (~4 sn) görünür; Windows'un sağ taraftaki bildirimleri kullanılmaz.

- **Taşıma:** sol tuşla sürükle.
- **Büyütme/küçültme:** üstünde fare tekerleği ya da tepsi menüsü → **Pencereyi büyüt / küçült** (%60–%250, adım %10).
- **Sağ tık:** Ayarlar penceresini açar.
- **Gizle/göster:** tepsi menüsü → **Pencereyi göster/gizle**. Gizliyken hata mesajlarını göremezsin, `dikte/dikte.log`'a yazılır.
- **Görünüm modu** (Ayarlar → Genel → **Durum penceresi** ya da tepsi menüsü → **Pencere görünümü**; anında uygulanır, yeniden başlatma gerekmez):
  - **Otomatik** (varsayılan): boşta ve mesaj yokken ~6 sn sonra pencere küçük bir noktaya iner (lacivert daire, ortası sarı); kayıtta, işlem sürerken ya da mesaj gelince hemen genişler.
  - **Hep kutu:** hiç noktaya inmez.
  - **Hep nokta:** hep küçük nokta; rengi tepsi simgesi gibi duruma uyar (boşta lacivert + sarı nokta, yükleniyor sarı, işleniyor mavi, kayıt kırmızı; yazı ve seviye çubuğu yok). Mesaj gelince hata/uyarı kaçmasın diye pencere ~4 sn kutuya genişler, sonra yeniden noktaya iner.
  - Pencereye **çift tıklamak** Otomatik ⇄ Hep kutu arasında geçiş yapar (Hep nokta'dayken Otomatik'e geçer). Seçim `settings.json`'da `window_mode` olarak saklanır (konum ve boyut `dikte/pencere.json`'da kalır). Eski sürümde çift tıkla verdiğin tercih (`pencere.json` içindeki `auto_dot`) bir kez taşınır: açık → Otomatik, kapalı → Hep kutu.
- **Tek örnek:** Dikte ikinci kez başlatılırsa kısa bir "zaten çalışıyor" kutusu gösterip çıkar; çift tepsi simgesi ya da çift yapıştırma olmaz.
- **Uzun mesajlar kesilmez:** pencere merkezini koruyarak büyür (önce iki-üç satıra sarılıp yükselir, gerekirse 460 px'e kadar genişler) ve ekrana sığar; üç satırı aşan metin "…" ile biter. Mesaj süresi bitince pencere normal boyutuna ve yerine döner.
- **Görünüm:** pencereler (durum, Ayarlar, Metin çevir) ortak lacivert + sarı renk temasını kullanır; birincil düğme (Kaydet, Çevir) sarıdır.
- Konum ve boyut `dikte/pencere.json` içinde saklanır (git'e girmez).
- Pencere odağı almamalıdır, yapıştırma hedefi bozulmaz. Açılırken ya da gösterilirken odak bize geçerse önceki pencereye geri verilir (önceki pencere artık pencere oluşturulmadan önce alınır; ilk açılışta da çalışır).
- Kaydın tepe seviyesi çok düşükse (sessizlik) ses yazıya çevrilmeden "mikrofon seviyesi çok düşük" denir (Whisper sessizlikte uydurma cümleler üretir).

## Kısayollar

Basılı tut → konuş → bırak.

Varsayılan kısayollar ve diller (ikisi de ayarlardan değişir):

| Tuş | İş |
|-----|----|
| F8  | Dikte: konuşulan metin olduğu gibi yapıştırılır (dil, `dictate_languages` arasından otomatik) |
| F9  | Türkçe konuş → İngilizce yapıştırılır (`translate_modes.tr_to_en`) |
| F10 | İngilizce konuş → Türkçe yapıştırılır (`translate_modes.en_to_tr`) |
| F7  | Metin çevirme penceresini açar: **seçili metin varsa pencerede otomatik çevrilir (metne dokunulmaz)**, yoksa boş açılır (basılı tutulmaz, tek basış; pencere zaten açıksa yenisi açılmaz, yeni seçim açık pencereye taşınır); ayarlardan değiştirilebilir (`hotkeys.translate_window`) |
| F12 | Seçili metni sesli okur (tek basış; okurken tekrar basınca durur; `hotkeys.read_aloud`). Dil metinden algılanır. edge-tts kullanır (internet gerekir); olmazsa o dil için kurulu Windows (SAPI) sesine düşer. Bu PC'de Türkçe Windows sesi yok, bu yüzden Türkçe için edge-tts gerekir; internet yoksa anlaşılır bir hata görünür. Hız (yavaş/normal/hızlı) Ayarlar'dan seçilir (`read_speed`); çeviri penceresinde de **Oku** düğmesi var |

### Diller

Ayarlar penceresinde: **Dikte dilleri** (virgülle ayrılmış kodlar, örn. `tr,en`) ve F9/F10 için **konuşulan → çevrilecek** dil açılır listeleri. Ya da `settings.json`:

```json
"dictate_languages": ["tr", "en"],
"translate_modes": {"tr_to_en": ["tr", "en"], "en_to_tr": ["en", "tr"]}
```

- `dictate_languages`: F8'de Whisper'ın seçebileceği adaylar. Birden çok dil varsa algılama yalnız bunlar arasında yapılır (tüm diller aday olunca kısa konuşmada Rusça gibi yanlış dil seçilebiliyordu). Tek dil varsa dil sabitlenir, algılama yapılmaz. `language_auto` kapalıysa listedeki ilk dil sabit kullanılır.
- `translate_modes`: `[konuşulan dil, çevrilecek dil]`. Mod adları (`tr_to_en`, `en_to_tr`) kısayol anahtarlarıdır ve dilden bağımsız olarak sabit kalır; F9 yalnız adı gereği "Türkçe→İngilizce" olmak zorunda değildir. Aynı dil iki yana seçilemez.
- **Otomatik (`auto`):** `dictate_languages: ["auto"]` (kutuya `auto` yaz) ya da F9/F10 "konuşulan dil" listesinde ilk seçenek `auto – Otomatik`. Whisper tüm dillerle kendisi algılar (kısıtsız). `auto` diğer kodlarla karıştırılamaz; çeviri **hedef** dili otomatik olamaz (listede çıkmaz). Tepsi satırı "Otomatik→İngilizce (F9)" olur.
- **Uyarı:** tam otomatik (kısıtsız) kısa ya da karışık konuşmada yanlış dil seçebilir (günlükte örnek: `ru`, olasılık 0,37). Bu yüzden varsayılan `tr,en` kalır; çoğu kullanımda aday listesi daha güvenilirdir.
- Geçersiz ya da bilinmeyen kodlar sessizce varsayılana düşer. Tepsi menüsündeki satırlar (örn. "Türkçe→İngilizce (F9)") ayardaki dillerden türer.
- Desteklenen diller (`config.LANGUAGES`): tr Türkçe, en İngilizce, de Almanca, fr Fransızca, es İspanyolca, it İtalyanca, pt Portekizce, ru Rusça, ar Arapça, fa Farsça, nl Felemenkçe, ja Japonca, zh Çince, ko Korece, az Azerbaycanca.

0,4 saniyeden kısa basışlar yok sayılır (`min_record_ms`). Kayıt `max_record_s` (varsayılan 600 sn) sonunda kendiliğinden biter. Model yüklenirken basılan kısayol yok sayılır ve pencerede uyarı çıkar.

**Tuş seçerken:** bazı dizüstülerde F1–F7 donanım işlevlerine (ses, parlaklık…) bağlıdır ve Windows'a hiç tuş olayı göndermez, bu yüzden kısayol olarak kullanılamaz. F11 çoğu programda tam ekran yapar. F8–F10 sessiz ve sorunsuz çalıştı.

**Uyarı (F7):** bazı dizüstü klavyelerde F1–F7 donanım işlevlerine bağlıdır ve Windows'a tuş olayı göndermez; F7 çalışmazsa Ayarlar'dan "Kısayol: Metin çevir" kutusuna başka bir tuş (örn. F12) atayın.

## Ayarlar

- Dosya: `dikte/settings.json` (ilk çalıştırmada varsayılanlarla oluşur, **git'e girmez**, API anahtarı içerir). Örnek: `dikte/settings.example.json`.
- Tepsi menüsü → **Ayarlar…** ya da durum penceresine sağ tık: kısayollar, diller, çeviri **Servisi**, çevrimdışı model, ASR modeli (`small`/`medium`/`large-v3`), arayüz dili. Pencere bölümlere ayrılmıştır; ekrana sığmazsa (ekran yüksekliğinin ~%85'ini hiç aşmaz) fare tekerleğiyle kaydırılır, **Kaydet** altta hep görünür.
- **Kısayol kutuları tuşu yakalar:** kutuya tıkla, tuşa bas (yazma). Kaydedince kısayollar yeniden başlatmadan değişir; aynı tuş iki moda atanırsa ayarlar uygulanmaz ve uyarı çıkar.
- API anahtarı dosya yerine `DIKTE_API_KEY` ortam değişkeninden de verilebilir.

### Çeviri servisi

Base URL bilmeniz gerekmez. Listeden bir **Servis** seçin; adres ve varsayılan model kendiliğinden dolar (gösterilmez):

| Servis | Ne gerekir |
|--------|------------|
| **Çevrimdışı (internetsiz)** | Yalnız çevrimdışı model (aynı pencerede bir kez indirilir, bkz. [Çevrimdışı çeviri](#çevrimdışı-çeviri)). |
| **Groq (ücretsiz anahtar)** | API anahtarı. **Anahtar nereden alınır?** Groq'un anahtar sayfasını açar; Groq kullanım sınırlı ücretsiz anahtar verir. |
| **OpenAI** | API anahtarı (**Anahtar nereden alınır?** OpenAI anahtar sayfasını açar). |
| **Ollama (bu bilgisayarda)** / **LM Studio (bu bilgisayarda)** | Programın bu bilgisayarda açık olması. Dikte onu **kendiliğinden algılar** (Ayarlar açılırken ve servis seçilince; LM Studio 1235 portunda da), "Bulundu: N model" yazar ve makul bir varsayılanı seçili **Model** listesi gösterir. Bulamazsa söyler; programı açıp **Yeniden algıla**'ya basın. |
| **Özel (OpenAI uyumlu)** | Başka bir `/v1/chat/completions` sunucusu: adresini ve modelini **Gelişmiş** bölümüne yazın. |

- **API anahtarı** kutusu yalnız anahtar isteyen servislerde (Groq, OpenAI, Özel) görünür. Anahtar **hiçbir koşulda silinmez**: başka servise geçip kaydetseniz de saklanır, kutu boş bırakılırsa kayıtlı anahtar korunur. (`DIKTE_API_KEY`'den gelen anahtar boş görünür ve dosyaya yazılmaz.)
- **Gelişmiş** (varsayılan kapalı): Özel servisin adresi/modeli, "API başarısızsa yerele düş" ve yerel yedeğin (API başarısız olunca kullanılan Ollama/LM Studio) adresi/modeli.
- Eski `settings.json` dosyaları çalışmaya devam eder: Ayarlar açılınca uyan servis seçili gelir. Hiçbir servise uymayan elle yazılmış adres **Özel** olarak, **Gelişmiş** açık ve değerler değişmeden gösterilir; yeniden açıp kaydetmek elle seçilmiş modeli sıfırlamaz.
- `settings.json` bozuksa uygulama çökmez; varsayılanlarla açılır ve bildirir.

## Çevrimdışı çeviri

Çeviri sağlayıcıları bir zincirle dener: **API → yerel sunucu (Ollama / LM Studio) → çevrimdışı model**. Çevrimdışı model; internet, API anahtarı ya da ek sunucu gerektirmeyen küçük, yerleşik bir yedektir.

- Model **NLLB-200-distilled-600M** (Meta), ~650 MB, **CC-BY-NC-4.0** lisanslı: ticari kullanım yok.
- **Yalnız onayınızla indirilir:** `kur.bat` sorar, sonra Ayarlar'dan da indirebilirsiniz (**İndir** pencere içinde onay ister ve ilerlemeyi gösterir). Yalnız çevrimdışı modeli kullanmak için Servis olarak **Çevrimdışı (internetsiz)** seçin; diğer servislerde "Çevrimdışı çeviriyi yedek olarak kullan" zincirin son halkası olup olmayacağını belirler.
- Kalitesi iyi bir API modelinden düşüktür; basit cümlelerde iyi, uzun ya da deyimsel metinlerde daha zayıf çalışır.

## Çeviri ve yerel yedek

Çeviri OpenAI uyumlu `/v1/chat/completions` ile yapılır (servis Ayarlar'dan seçilir, bkz. [Çeviri servisi](#çeviri-servisi)). API zaman aşımı 20 sn, yerel istek 90 sn (yerel model ilk istekte belleğe yüklenirken uzun sürebilir). Birincil sağlayıcı `api` başarısız olursa (anahtar boş, ağ hatası, limit) ve `fallback_to_local` açıksa yerel sağlayıcı denenir. İki hata birlikte bildirilir.

Denenen yapılandırmalar:

- **Groq (API):** `translate_base_url = https://api.groq.com/openai/v1`, `translate_model = qwen/qwen3.8-27b` (2026-11-26'da `/models` listesinden seçildi, kısa cümlelerde 0,3–0,5 sn). Ölçülen ücretsiz katman limiti: günde 1000 istek, dakikada 8000 token. F8 (dikte) API kullanmaz; yalnız F9/F10 her basışta 1 istek yapar.
- **Ollama (yerel yedek):** `local_base_url = http://127.0.0.1:11434/v1`, `local_model = qwen3-vl:8b`. Ollama sunucusu çalışıyor olmalı.
- **LM Studio:** `http://127.0.0.1:1234/v1` (port kurulumunuza göre değişebilir).

## Seçili metni çevirme (F7)

Bir uygulamada metni seçip F7'ye bas: seçim kopyalanır (Ctrl+C), panonun eski içeriği hemen geri yüklenir ve **Metin çevir** penceresi seçimle açılıp otomatik çevirir. Seçili metne dokunulmaz: hiçbir yere yapıştırılmaz, hiçbir şey silinmez. Çeviriyi pencerede okur, **Kopyala** ile alırsın. Seçim yoksa (Ctrl+C panoyu değiştirmezse, en çok ~0,5 sn beklenir) pencere boş açılır.

- **İki dilli kural:** `selection_languages: ["tr", "en"]` ([A, B], Ayarlar'da "Seçim çevirisi dilleri"). Hedef listesindeki **Otomatik (Türkçe ↔ İngilizce)** seçeneği bu kuralı uygular: metin A dilindeyse B'ye, değilse A'ya çevrilir (Türkçe metin İngilizceye, başka her şey Türkçeye). Pencerenin **varsayılan hedefi Türkçe**dir (`cevir.DEFAULT_TARGET`); Otomatik'i listeden seçersin. İki dil farklı olmalı, `auto` seçilemez; geçersiz değer varsayılana düşer. Listeden başka bir hedef dil seçilirse çeviri o dile sabitlenir.
- **Pano:** işlem öncesi panonun **metni** yedeklenir ve yakalamadan hemen sonra geri yüklenir (seçim bulunsa da bulunmasa da). Yalnız metin yedeklenir: panoda görsel/dosya vardıysa geri gelmez.
- Çeviri sağlayıcısı F9/F10 ile aynıdır (API, yedek yerel); pencerenin çeviri iş parçacığında koşar, kısayol dinleyicisini bloklamaz.
- **Pencere zaten açıksa** F7 yeni pencere açmaz: yeni seçim mevcut pencerenin kaynak kutusunu değiştirir ve otomatik yeniden çevrilir (çeviri sürüyorsa bitince son metinle yeniden çevrilir); pencere öne gelir. Seçim yoksa içeriğe dokunulmaz, pencere yalnız öne gelir.
- **Öne gelme:** pencere hem ilk açılışta hem yeni seçimde gerçekten öne gelir (simge durumundaysa geri açılır; Windows ön plan kısıtı için kısa süre "en üstte" yapılıp ~300 ms sonra bırakılır, kalıcı topmost değildir).
- **Sınırlar:** Ctrl+C'nin kopyalama olmadığı uygulamalar (terminaller: Ctrl+C kesme sinyali yollar, orada seçim çevirisi kullanılmamalı) ve kopyalamaya izin vermeyen alanlar; bunlarda pencere boş açılır.

## Metin çevirme penceresi

Tepsi menüsü → **Metin çevir…** (boş açılır) ya da F7 (seçimle): üstteki kutuya metni yapıştır, **hedef dili** seç, **Çevir**'e bas (ya da Ctrl+Enter). Varsayılan hedef **Türkçe**; listenin ilk seçeneği **Otomatik (Türkçe ↔ İngilizce)** (etiket `selection_languages`'tan türer, iki dilli kural yukarıda), diğer seçenekler sabit hedef dildir (kaynak dili model kendisi algılar). Metin solda, çeviri sağda (yan yana, salt-okunur kutuda) çıkar; **Kopyala** panoya alır. Aynı anda tek pencere açılır, normal bir pencere olduğu için odak alır.

F9/F10 ile aynı sağlayıcı ve ayarlar kullanılır: önce `translate_provider` (API), başarısız olursa ve `fallback_to_local` açıksa yerel model. Çeviri arka planda çalışır (API 20 sn, yerel 90 sn zaman aşımı), sürerken düğme "Çevriliyor…" olur. Hata pencerenin içinde kırmızı yazıyla görünür. Ücretsiz API günlük limitine (bkz. yukarı) bu pencere de sayılır.

## GPU ve bellek

Whisper `int8_float16` kipinde çalışır: GPU belleğinde yaklaşık 1,25 GB tutar (`float16`'da yaklaşık 2,2 GB'tı), hız aynıdır (5 sn ses ≈ 0,2 sn). Video üretimi gibi GPU'yu dolduran bir iş sırasında Whisper hata verirse **5 dakika** işlemcide çalışılır (yaklaşık 3 sn yavaş), sonra GPU yeniden denenir. Geçiş `dikte/dikte.log`'a yazılır.

## Hata davranışı

Metin hiçbir durumda sessizce kaybolmaz:

- Çeviri başarısız → ham transkript **yalnız panoya** konur (yapıştırılmaz), pencerede uyarı çıkar.
- Bırakmadan sonra başka pencereye geçildiyse → metin yapıştırılmaz, panoda kalır.
- Yapıştırma başarısız → metin panoda kalır.
- Ses algılanamazsa → hiçbir şey yapıştırılmaz, uyarı çıkar.

## Günlük

`dikte/dikte.log` (git'e girmez): ham transkript (ilk 300 karakter), çeviri süresi, GPU/CPU geçişleri, hatalar. Konsolsuz (`pythonw`) çalışırken hata ayıklamanın tek yolu budur.

## Model indirme

`faster-whisper` modeli ilk çalıştırmada otomatik indirilir (modele göre ~1–3 GB); bu sırada simge sarıdır. CUDA kullanılamazsa (yükleme ya da çıkarım sırasında) CPU'ya düşülür.

## Kayıt dosyaları

Kayıtlar `dikte/kayitlar/` altına kademeli yazılır ve işlem bitince (başarı ya da hata) silinir.

## Sınırlar

- Yönetici yetkisiyle çalışan pencerelere ve bazı tam ekran oyunlara yapıştırma çalışmaz.
- `keyboard` kütüphanesi bazı durumlarda yönetici yetkisi isteyebilir.
- F8/F9/F10 başka uygulamalarda kullanılıyorsa ayarlardan değiştirin.
- Ücretsiz API limitleri sağlayıcı tarafından değiştirilebilir; yukarıdaki değerler 2026-11-26 ölçümüdür.

## Testler

```
py -3 -m pytest -q
```

Testler donanım, mikrofon, ağ, kısayol ve tepsi olmadan sahte arayüzlerle koşar (285 test).

## Elle doğrulama durumu (2026-11-26)

Gerçek mikrofon, global kısayol ve tepsiyle elle denendi ve çalıştı:

- F8 dikte, F9 (Türkçe→İngilizce), F10 (İngilizce→Türkçe).
- Bırakmadan sonra başka pencereye geçince "pencere değişti", metin panoda kalır.
- Ayarlardan kısayol değiştirme (F8 → F11) yeniden başlatmadan çalıştı, sonra F8'e geri alındı.
- Tepsiden **Çıkış**: süreç çıkış koduyla (0) kapanır.
- Durum penceresi: sağ tık → Ayarlar.

Henüz doğrulanmadı:

- **`kur.bat` / kolay kurulum:** temiz bir Windows'ta denenmedi (winget ile Python kurulumu, `.venv`, GPU algılama, model indirmeleri, masaüstü kısayolu); `dikte/kurulum.py` mantığı sahte arayüzlerle birim testlidir, bat dosyası yalnızca okunarak gözden geçirildi.
- F7 ile açık çeviri penceresine yeni seçim taşıma ve pencerenin gerçekten öne gelmesi (GUI'de denenmedi; yalnız kuyruk mantığı ve öne getirme çağrı sırası testli)
- F7 ile seçili metni çeviri penceresinde açma (gerçek uygulamada seçili metinle, gerçek pano ve Ctrl+C ile; panonun geri yüklenmesi ve pencerenin otomatik çevirmesi elle denenmedi; yalnız sahte pano/klavye ile testli; Ayarlar'daki "Seçim çevirisi dilleri" kutuları da elle denenmedi)

- F7 ile metin çevirme penceresini açan global kısayol (gerçek klavye/kanca ve Ayarlar'daki dördüncü kısayol kutusu elle denenmedi; yalnız yönlendirme mantığı testli).

- Metin çevirme penceresi (yeni görünüm sahte çeviriyle ekran görüntüsünde kontrol edildi; elle kullanılmadı; varsayılan hedef (Türkçe) ve seçimle otomatik çeviri dahil; yalnız `run_translation` ve yönlendirme mantığı testli: pencere açılışı, Ctrl+Enter, thread'den sonuç aktarımı, Kopyala düğmesi, kapatırken devam eden çeviri).

- **Yeni Ayarlar penceresi (Servis listesi, Gelişmiş, çevrimdışı bölümü):** betikle geçici ayar dosyasıyla açılıp Türkçe ve İngilizce, Groq, Ollama, LM Studio, Çevrimdışı ve Özel için ekran görüntüsünde kontrol edildi (kısa ekranda kaydırma dahil). Ollama algılaması gerçek, çalışan Ollama'yla denendi (salt-okunur `GET /v1/models`, 4 model bulundu). Gerçek fareyle elle tıklanmadı: listeden servis seçme, **Anahtar nereden alınır?** (tarayıcı açma), **Yeniden algıla**, gerçek uygulamada **Kaydet**, gerçek LM Studio.
- Tepsideki **Pencere görünümü** alt menüsü (radyo işaretleri) ve tıklanması gerçek tepside denenmedi (menü yapısı testli). Görünüm modları geçici ayar klasörüyle ekran görüntüsünde kontrol edildi: boşta/yükleniyor/işleniyor/kayıt nokta renkleri, mesajda kutuya genişleyip noktaya dönüş, Hep kutu'nun 7 sn sonra kutu kalması, canlı mod geçişi, simüle çift tık. Gerçek fareyle denenmedi; Ayarlar'daki **Durum penceresi** kutusu elle açılmadı.
- **Tek örnek:** iki ayrı Python süreciyle denendi (ikincisi "zaten çalışıyor" aldı); gerçek ileti kutusu ve gerçek uygulamayı iki kez başlatma denenmedi.
- Ayarlar penceresindeki dil kutuları (GUI elle denenmedi; yalnız saf mantık testli; `auto` seçeneği ve gerçek Whisper'la kısıtsız algılama da denenmedi).
- Fare tekerleğiyle büyütme/küçültme (tepsi menüsündeki büyüt/küçült kodla denendi).
- Durum penceresinin yapıştırma sırasında odağı **hiç** çalmadığı. İlk açılışta betikle ölçüldü (2026-11-26): düzeltmeden önce ön planı alıp bırakmıyordu; şimdi ~0,15 sn alıp 0,3 sn içinde geri veriyor. Gerçek F8 kullanımında yeniden denenmeli.
- GPU dolu iken (video üretimi) CPU'ya düşme ve 5 dk sonra GPU'ya dönüş.
- `dikte_baslat.cmd` ile konsolsuz başlatmada siyah konsol penceresinin görünmediği.
- **RAM:** ölçülmedi. Görev Yöneticisi'nde `pythonw.exe` boşta ve model yüklüyken ölçülüp buraya yazılacak (spec hedefi < 150 MB; CUDA kütüphaneleri nedeniyle model yüklenince aşılabilir).

## Lisans

[MIT](LICENSE)
