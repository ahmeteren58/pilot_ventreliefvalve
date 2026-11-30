# Vent Relief Studio 2.0

Pilot kumandalı vent relief valfi için dinamik model aracı. Pilot, sürekli açık sabit orifis ve ana popet arasındaki etkileşimi çözer; dolum, açılma ve kapanma sürelerini, tank basıncının düştüğü noktayı ve tasarım sınırlarını verir.

## Çalıştırma

**Windows.** Klasörü yazma izniniz olan bir yere koyun ve `Calistir.bat` dosyasını çalıştırın. İlk açılışta yerel bir sanal ortam kurulur ve bağımlılıklar yüklenir. Python 3.10 veya üzeri (64 bit) gerekir.

**Linux / macOS.** `./calistir.sh`

**Hazır Python ortamı.** `python -m pip install -r requirements.txt` ardından `python app.py`

**Çevrimdışı kurulum.** İnternet bağlantılı, aynı işletim sistemi ve Python sürümündeki bir bilgisayarda `python -m pip download --only-binary=:all: -r requirements.txt -d wheelhouse` çalıştırın ve oluşan `wheelhouse` klasörünü uygulamayla birlikte taşıyın. Başlatıcılar bu klasörü görürse paketleri oradan kurar.

## Ekran

| Bölge | İçerik |
|---|---|
| Sol | Parametreler, bileşene göre gruplu. Kesitte bir bileşene tıklamak ilgili grubu açar |
| Simülasyon | Sonuç kartları, canlı valf kesiti, bağlantılı grafikler, olay ve ölçüm tabloları, zaman çizelgesi |
| Statik analiz | Açma basıncında rejim, kritik orifis çapı, tasarım haritası, sürekli rejim karakteristiği |
| Parametre taraması | Bir parametreyi aralıkta tarar; ölçüt eğrisi ve üst üste zaman eğrileri |
| Duyarlılık | Bütün parametreleri ±% oynatır; seçilen ölçütü en çok etkileyenleri sıralar |

## İlk adımlar

1. Açılışta örnek tam çevrim çözülür. **Otomatik** açıkken her parametre değişikliği yeniden çözer. Kapalıyken **Çalıştır** veya **Ctrl+R**.
2. Zaman çizelgesine veya grafiğe tıklayarak anı seçin. Kesit o andaki basınçları, strokları ve debileri gösterir. **Boşluk** oynatır; hız yanındaki kutudan seçilir.
3. Bir sonuç kartına tıklayın: ölçtüğü aralık grafiklerde taranır (ör. dolum süresi, pilotun açmasından ana popetin kalkışına). Basınç kartları imleci ilgili ana götürür. Yeniden tıklamak işareti kaldırır.
4. Grafik görünümleri: **Genel, Basınç, Hareket, Debi, Kuvvet, Isıl, Faz**. Fare tekerleği zamanı yakınlaştırır. **Çevrime odaklan** kapatılınca bütün süre görünür.
5. **Statik analiz** sayfasında orifis çapının kritik değere uzaklığını ve tasarım noktasının haritadaki yerini görün.
6. **Karşılaştır → Bu sonucu referans al** mevcut sonucu sabitler. Sonraki çözümler kesikli referans eğrileriyle ve kartlardaki Δ değerleriyle karşılaştırılır. Referans eğrileri, pilotun açtığı an üst üste gelecek biçimde hizalanır.
7. **Karşılaştır → Test verisi yükle** ölçülen eğrileri grafiklere bindirir. CSV’nin ilk satırı sütun adlarıdır: `t` veya `zaman_s` (saniye) ve `pt`, `pl`, `pc` (bar a), `x` (mm), `qm` (g/s) gibi eğri adları. Dışa aktarılan eğri dosyasının başlıkları da tanınır. Ayırıcı başlık satırından okunur: virgül, noktalı virgül veya sekme. Ondalık virgül desteklenir.
8. **Dosya** menüsü projeyi JSON olarak saklar, eğrileri, olayları ve ölçümleri CSV’ye, özeti PDF rapora aktarır. 1.0 proje dosyaları doğrudan açılır.

## Örnekler

| Örnek | Gösterdiği |
|---|---|
| Tam çevrim | Pilot açar, hat dolar, ana popet açar ve kapanır |
| Yalnız pilot tahliyesi | Orifis kritik çaptan büyük; hat basınçlanamaz, ana popet kapalı kalır |
| Sürekli besleme | Art arda çevrimler ve çevrim frekansı |
| Mekanik pilot | Pilot popetinin yay–kütle dinamiği |
| Kapalı tank boşalması | Beslemesiz, yüksek ilk basınçtan tahliye |

Bütün basınçlar mutlaktır. Örnek değerler temsilidir; denklemler, varsayımlar, sınırlar ve kaynaklar **Dosya → Model ve kaynaklar** altındadır.

## Geliştirme

`python -m pytest` fizik ve arayüz denetimlerini çalıştırır. `ruff check .` ve `ruff format .` kod biçimini denetler.
