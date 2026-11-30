# Vent Relief Studio 1.0

Pilot çıkışındaki sürekli açık orifis ile ana pistonun etkileşimini incelemek için PyQt6 masaüstü uygulaması.

## Çalıştırma

**Windows** üzerinde arşivin tamamını yazma izniniz olan bir klasöre çıkarın. 64 bit Python 3.12 ile `Calistir.bat` dosyasını çalıştırın. Başlatıcı ilk seferde yerel bir sanal ortam oluşturur ve bağımlılıkları yükler. Sonraki açılışlar çevrimdışı çalışır. Hazır bir Python ortamınız varsa `python -m pip install -r requirements.txt` ardından `python app.py` komutlarını da kullanabilirsiniz.

**Çevrimdışı ilk kurulum** için aynı Windows mimarisi ve Python sürümündeki internet bağlantılı bir bilgisayarda uygulama klasöründen `py -3.12 -m pip download --only-binary=:all: -r requirements.txt -d wheelhouse` çalıştırın. Oluşan `wheelhouse` klasörünü uygulama ile birlikte taşıyın. Hedef bilgisayarda Python 3.12 yüklüyken başlatıcı bu paketleri kullanır. Birden fazla Python sürümü kuruluysa sanal ortamı önce `py -3.12 -m venv .venv` ile oluşturun.

**Linux / macOS** için Python 3.12 ile bir sanal ortam oluşturun, etkinleştirin ve aynı pip ve app.py komutlarını kullanın. Sayısal ve arayüz kontrolleri Linux, Python 3.12 ve PyQt6 6.12 üzerinde yapılmıştır.

## İlk çözüm

1. Açılışta **örnek tam çevrim** otomatik hesaplanır. Şemada **Hat ve hazne** bloğuna tıklayıp sürekli açık atmosfer orifisini, ölü hacimleri ve hazne bağlantısını görebilirsiniz.
2. **Pilot** bloğunda tankın açma ve geri oturma eşiklerini, eşdeğer pilot çapını ve tepki sürelerini girin. **Ana popet** bloğunda hareketi belirleyen alan, yay, kütle ve strok değerleri yer alır. Bütün basınç girişleri mutlaktır.
3. **Çözümü çalıştır** veya **Ctrl+R** ile yeni girdileri uygulayın. **Pilot / orifis debisi** grafiğinde hatta giren ve atmosfere çıkan debileri, **Hareket** grafiğinde pilot açıklığı ve ana stroku karşılaştırın. **Çevrime yakınlaş** düğmesini kapatınca tüm zaman aralığı görünür.
4. **Olaylar** sekmesi her geçişin zamanını, basınçlarını ve strokunu gösterir. **Ölçümler** süre tanımlarını içerir. Sürekli beslemede birden çok pilot çevrimi oluşursa sağ üstten çevrimi seçin.
5. **Proje → Örnek · yalnız pilot** aynı senaryoda yalnızca atmosfer orifisini büyütür. Ana strokun sıfırda kalmasını iki örneği karşılaştırarak inceleyebilirsiniz.
6. **Proje** menüsünden girdileri JSON olarak saklayabilir, tüm eğrileri veya olayları ayrı CSV dosyalarına aktarabilirsiniz. Çıktı tablosu SI kökenli, başlığında belirtilen mühendislik birimlerini, UTF-8 ve ondalık nokta kullanır. Excel'de gerekirse **Veri → Metinden/CSV'den** ile virgül ayırıcıyı seçin.

Örnek değerler temsili tezgâh verileridir. Fiziksel varsayımlar, ölçüm tanımları ve araştırma kaynakları **Proje → Model ve kaynaklar** altında bulunur.
