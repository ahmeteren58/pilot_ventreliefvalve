# Model ve kaynaklar

## Devre ve başlangıç koşulları

Tank basıncı pilotun açma eşiğine geldiğinde pilot etkin geçiş alanı büyür. Gaz, tanktan pilot çıkış hattına girer. Buradaki sabit orifis her an atmosfere açıktır. Ana popetin hareketini hattın piston üzerinde oluşturduğu basınç kuvveti belirler. Ana popet açıldığında tanktan atmosfere ikinci bir tahliye yolu oluşur. Pilot geri oturma eşiğinde besleme yolunu kapatırken sabit orifis hazneyi boşaltmaya devam eder.

Varsayılan **ortak basınç hacminde** pilot çıkış hattı ve piston haznesi aynı statik basıncı görür. Başlangıç hacmi, hat ve piston ölü hacimlerinin toplamıdır. **Kısıtlı geçişle ayrı haznede** hat ve piston haznesi iki gaz hacmi olarak çözülür. Aralarındaki iki yönlü geçişe etkin alan (Cd·A) girilir. Atmosfer orifisi her iki bağlantıda da pilot çıkış hattındadır. Pistonun referans yüzü ile her iki egzozun aşağı akımı sabit atmosfer basıncındadır.

Başlangıçta hat ve hazne atmosfer basıncında, pilot ve ana popet kapalı, hız sıfırdır. Tank başlangıç basıncı açma eşiğinde veya üzerindeyse açma komutu t = 0 anında uygulanır. Eşikler arasındaki başlangıç basıncında pilot ilk yükselen basınç kolunda kabul edilir. Tanka giren gazın sıcaklığı başlangıç sıcaklığıdır. Giriş kütlesel debisi belirtilen süre boyunca sabittir. Süreyi simülasyon süresine eşit veya ondan büyük seçmek sürekli beslemeyi temsil eder.

## Akış ve termodinamik

Her düğüm için **dm/dt = Σṁgiriş − Σṁçıkış** ve **pV = mRT** uygulanır. Ortak hacim için net dolum debisi pilot debisi eksi sürekli açık orifis debisidir. Ayrı haznede bağlantı debisi ayrıca taşınır. Pozitif net debi gaz kütlesini artırır. Basıncın ne kadar değişeceği sıcaklığa ve piston hareketiyle değişen hacme bağlıdır.

Adyabatik seçimde **dU/dt = Σṁgiriş·hüst − Σṁçıkış·hhacim − p·dV/dt** ve **U = m·cv·T** kullanılır. İzotermal seçimde sıcaklık sabit tutulur. Gazlar tek fazlı ve kalorik olarak mükemmel kabul edilir. Basınç ve sıcaklık her hacimde uzaysal ortalamadır. Duvarla sonlu ısı geçişi, boru dalgaları ve akış ataleti kapsam dışıdır.

Her kısıt için üst düğüm, o andaki yüksek basınçlı düğümdür. Hacim hızı ihmal edildiğinden üst düğüm basıncı ve sıcaklığı durma değerlerini temsil eder. r = paşağı / püst ve γ = cp/cv olmak üzere rkritik = [2/(γ+1)]^[γ/(γ−1)] tanımlanır.

- **r > rkritik** için ṁ = Cd·A·püst / √(R·Tüst) × √{2γ/(γ−1) · [r^(2/γ) − r^((γ+1)/γ)]}.
- **r ≤ rkritik** için ṁ = Cd·A·püst / √(R·Tüst) × √γ · [2/(γ+1)]^[(γ+1)/(2(γ−1))].

Eşit basınca yakın 1 Pa'lık bantta debi sıfıra doğrusal yaklaşır. Açık geçişler basınç yönü değiştiğinde ters debi taşıyabilir. Pilotun z etkin alan oranı, açma ve kapamada ayrı zaman sabitleriyle **dz/dt = (komut − z)/τ** eşitliğini izler. Pilot yayı ve pilot stroku bu sürümde ölçülen eşikler ve etkin açılma cevabı ile temsil edilir.

## Ana piston ve temas

**M·x″ = Ap·(Phazne − Patm) + At·(Ptank − Patm) − Fön − k·x − c·x′**

Ap etkin piston alanıdır. At, tankın popet üzerinde dengelemeden kalan işaretli izdüşüm alanıdır. Dengeli ana popette At sıfırdır. Bu durumda ilk hareketin statik eşiği **Phazne = Patm + Fön/Ap** olur. Tank basıncı da etki ediyorsa açma kuvvetine işaretiyle katılır. Birimler model çekirdeğinde SI'dır.

Piston haznesi hacmi Völü + Ap·x, tankın gaz hacmi Vtank,0 + At·x biçimindedir. Popetin etkin akış alanı **Cd·min(π·Dyuva·x, π·Dyuva²/4)** ile temsil edilir. Bu bağıntı düz yuva ve eksenel kaldırma için bir ilk yaklaşımdır. Konik oturma yüzeyi, karakterize edilmiş bir Cv/strok eğrisi, kuru sürtünme ve jet kuvvetleri temsil edilmez. Alt ve üst dayanaklarda hız sıfırlanır. Net kuvvet serbest hareket yönüne döndüğünde temas kalkar.

## Zaman ve basınç ölçümleri

- **Harekete kadar dolum** pilot açma komutundan popetin yuvasından ilk ayrılmasına kadar geçen süredir. Hareket yoksa alan boş kalır. **Hazne basınç yükselişi %10–90** pilot açık komuttayken gözlenen basınç artışının %10 ve %90 geçişleri arasındadır. Yalnızca gözlem penceresindeki tepe referans alınır.
- **Genel açılma** pilot açma komutundan maksimum mekanik stroğun %90'ına kadar geçen süredir. **Pilot → tam strok** fiziksel üst dayanağa ilk teması gösterir. **Genel kapanma** pilot kapama komutundan ana popetin alt yuvaya temasına kadardır. Strok %10–90 ve %90–10 süreleri yalnızca hareket aralığını kapsar.
- **Düşüş başlangıcı** seçili çevrimde tank basıncı türevinin ilk negatif olduğu andır. Sürekli geçişte sıfır türev komşu örnekler arasında enterpole edilir. Besleme kesilmesi gibi ani geçişte olay zamanı kullanılır. Bu düşüş, yalnızca pilot tahliyesiyle de gerçekleşebilir.
- **En düşük tank basıncı**, bu basıncın **zamanı** ve **ana popet oturduğunda tank basıncı** ayrı ölçümlerdir. Devam eden besleme nedeniyle minimum değer mekanik kapanıştan önce görülebilir. Tamamlanmamış çevrimde minimum, o ana kadar kaydedilen örnekler içindir.
- Bir çevrim, pilot açma komutuyla başlar ve sonraki açma komutuna veya simülasyon sonuna kadar sürer. Bir eşik geçilmediyse ilgili süre **—** görünür. Eşik zamanları LSODA çözücüsünün olay köklerinden elde edilir. Basınç yüzdeleri ve ekstremumlar çözücü düğümleri, olaylar ve seçilen çıktı ızgarasından hesaplanır. CSV bu birleşik ızgarayı içerdiği için örnek aralıkları değişebilir.
- **Kütle bakiyesi** tüm zaman noktaları içindeki en büyük mutlak küresel kütle dengesizliğidir. Başlangıç kütlesi, giriş, iki atmosfer yolundan net çıkış ve sistemde kalan gaz birlikte değerlendirilir.

## Çalışmalar ve uygulamadaki karşılıkları

**Jang, Koh, Han ve Lee (2010).** *Analysis of Dynamic Characteristics and Performances of Vent-Relief Valve*, KSPE Fall Conference, s. 741–747 (eklenen KORE VENT RELIEF 3 ve İngilizce kopyası KORE VENT RELIF_3). Çalışma gaz hacimleri, basınca bağlı debi ve mekanik hareketi birleştiriyor. Şekil 2’de harici pilot basıncıyla çalışan vent modu ile körük basıncının tahliye edildiği relief modu ayrılıyor. Buradaki uygulamada otomatik pilot tetiklemesi kullanıcının anlattığı basınçla açılan pistona bağlandı. Yazarların çalışma basınçları, hat ölçüleri ve çevrim süreleri örneğe aktarılmadı.

**Jang, Kil ve Han.** *Design review of fuel vent-relief valve* (KORE VENT RELIEF 2 ve İngilizce kopyası). AMESim modeliyle açılma-kapanma zamanları ve basınçlarının ayrı izlenmesi, bu araçtaki komut, hareket ve basınç ölçütlerine karşılık gelir.

**Koh ve Han (2011)** prototip vent/relief geliştirmesini, **Koh (2017)** iki seviyeli basınç ayarında referans haznesini, **Koh (2011)** ise vent/relief mimarilerinin gelişimini inceler. Eklerdeki özgün ve çeviri belgeleri beş ayrı çalışmayı kapsar.

**Wang ve arkadaşları (2025).** *Dynamic behaviors of large-diameter pilot-operated pressure safety valves*. 1B sistem ile 3B iç akışı eşleştirerek geçici cevabı deneyle karşılaştırıyor. Mevcut araç yığılmış parametreli modeli kullanır. [Yayın](https://doi.org/10.1016/j.flowmeasinst.2024.102752)

**Gas/vapor PRV model validation (2014).** Zamana bağlı disk hareketinin tesisat ve çalışma koşullarıyla değişimini ölçümle karşılaştırır. [Yayın](https://doi.org/10.1016/j.jlp.2014.06.001)

**NASA Glenn Research Center.** İdeal gazın izentropik debisi ve sonik boğulma bağıntısı. [Mass Flow Rate Equations](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/mass-flow-rate-equations/)

## Kendi vananızla karşılaştırma

Önce gaz hacmini, basınç referansını, pilot açma ve geri oturma eşiklerini, atmosfer orifisinin ölçüsünü, piston etkin alanını ve yay ön yükünü girin. Pilot ve orifis Cd değerleri mümkünse debi ölçümünden, yay ve sürtünme girdileri bileşen karakterizasyonundan alınmalıdır. Bir çevrimde tank basıncını, pilot çıkış hattının statik basıncını ve ana stroku senkron ölçmek, dolum gecikmesini mekanik gecikmeden ayırır. Örnek sonuçlar sayısal davranışı gösterir. Gerçek vananın zamanları ve tahliye kapasitesi tezgâh verisiyle doğrulama gerektirir.
