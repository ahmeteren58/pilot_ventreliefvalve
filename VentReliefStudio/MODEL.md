# Model ve kaynaklar

Vent Relief Studio 2.0 · pilot kumandalı vent relief valfi için yığılmış parametreli dinamik model.

## 1. Devre

```
besleme --> TANK --[pilot]--> PILOT CIKIS HATTI --[sabit orifis]--> atmosfer
             |                       |
             |                  (baglanti)
             |                       v
             |                PISTON HAZNESI --> Ap alanindan ana popeti acar
             |
             +--[ana yuva]--> atmosfer
```

Pilot tank basıncını algılar ve açma basıncında tank gazını pilot çıkış hattına verir. Hat, **sürekli açık sabit orifisten** atmosfere boşalır. Orifis pilot debisini taşıyamazsa hat basınçlanır, bu basınç piston alanına etkiyerek ana popeti açar. Pilot kapandığında aynı orifis hazneyi boşaltır ve yay ana popeti kapatır.

Hat ile piston haznesi üç biçimde bağlanabilir.

| Seçenek | Anlamı |
|---|---|
| Ortak hacim | Hat ve hazne tek basınç düğümü |
| Ayrı hazne · orifis | Arada Cd·A ile tanımlı kısıt |
| Ayrı hazne · boru | Arada sürtünmeli boru (boy, çap, λ) |

## 2. Gaz düğümleri

Her düğümde (tank, hat, hazne) kütle ve iç enerji durum değişkenidir.

```
dm/dt = Σ ṁ_giren − Σ ṁ_çıkan
dU/dt = Σ ṁ_giren·cp·T_kaynak − Σ ṁ_çıkan·cp·T − p·dV/dt + h·A·(T_duvar − T)
p = (γ − 1)·U / V          T = U / (m·cv)
```

Duvarla ısı alışverişi üç biçimde ele alınabilir.

| Isıl model | Uygulama |
|---|---|
| Adyabatik | h = 0. Hızlı olayların sınırı |
| İzotermal | T = T_duvar. Yavaş olayların sınırı |
| Duvar ısı geçişi | Sonlu h. Tank alanı eşdeğer küreden, hat alanı 4·V/d, hazne alanı piston yüzleri ve silindir duvarından |

Dolum süresi adyabatik ve izotermal sınırlar arasında yaklaşık γ kat değişir. Ölçülen süreye en yakın sonucu veren h değeri, valfin ısıl davranışını tanımlar.

Gaz ideal ve sabit özgül ısılıdır (N₂, hava, He, O₂, H₂, Ar, CH₄). Her hacimde basınç ve sıcaklık uzaysal ortalamadır.

## 3. Kısıtlardan akış

İzentropik lüle bağıntısı, r = p_alt / p_üst:

```
r_kr = [2/(γ+1)]^(γ/(γ−1))

r > r_kr :  ṁ = Cd·A·p_üst/√(R·T_üst) · √{ 2γ/(γ−1) · [ r^(2/γ) − r^((γ+1)/γ) ] }
r ≤ r_kr :  ṁ = Cd·A·p_üst/√(R·T_üst) · √γ · [2/(γ+1)]^((γ+1)/(2(γ−1)))      (boğulmuş)
```

Akış basınç yönüne göre iki yönlüdür. 1 Pa altındaki farkta debi doğrusal olarak sıfıra iner. Kesitte **M = 1** rozeti kısıtın boğulduğunu gösterir.

Geçiş alanları:

```
pilot     Cd · min(π·d·x_p , π·d²/4)
ana yuva  Cd · min(π·D·x·sin α , π·D²/4)        α: yuva yarım açısı, düz yuvada 90°
```

Boru bağlantısı (izotermal, sürtünmeli; KARI çalışmasındaki boru denklemi biçiminde):

```
ṁ = A · √{ (p₁² − p₂²) / ( R·T·[ λ·L/D + K + 2·ln(p₁/p₂) ] ) }        K = 1.5 (giriş + çıkış)
```

Borunun kendi boğulma oranı 1/r² + 2·ln r = λ·L/D + K + 1 eşitliğinden bulunur. Debi ayrıca kesitin sonik debisiyle sınırlanır.

## 4. Pilot

**Eşik + gecikme.** Ölçülen açma ve geri oturma basınçları doğrudan uygulanır. Etkin açıklık z birinci mertebe gecikmeyle izler:

```
dz/dt = (1 − z)/τ_aç      p_tank ≥ p_açma olduktan sonra
dz/dt = −z/τ_kapa         p_tank ≤ p_geri oturma olduktan sonra
```

**Mekanik (yay–kütle).** Pilot popetinin kuvvet dengesi çözülür:

```
m_p·x_p″ = (p_tank − p_ref)·A_s·[1 + ε·min(x_p/x_h, 1)] − F₀ − k_p·x_p − c_p·x_p′
p_ref = p_atm + β·(p_hat − p_atm)
F₀    = (p_açma − p_atm)·A_s
ε     = (F₀ + k_p·x_h) / [A_s·(p_geri − p_atm)] − 1
c_p   = 2ζ·√(k_p·m_p)
```

ε, açık pilotun etkin alan artışıdır (pop etkisi). x_h pop bölgesinin genişliğidir. Bu iki büyüklük, açık denge kolunun kıvrım noktasını geri oturma basıncına yerleştirir. Böylece girilen açma ve geri oturma basınçları mekanik modelde de yeniden üretilir, bunun üzerine kütle, yay ve sönümün dinamiği eklenir. β = 0 dengelenmiş pilottur. β > 0 olduğunda çıkış hattı basıncı pilotu kapatma yönünde etkiler ve pilot oransal çalışmaya yaklaşır.

## 5. Ana popet

```
M·x″ = A_p·(p_hazne − p_atm) + A_t·(p_tank − p_atm) − F_ön − k·x
       − K_f·CdA(x)·(p_tank − p_atm) − c·x′ − F_s·sgn(x′)
```

Yay ve viskoz sönüm dışındaki terimler:

| Terim | Anlamı |
|---|---|
| A_p | Piston etkin alanı |
| A_t | Tank basıncının dengelenmemiş, işaretli etkin alanı. Dengeli popette 0 |
| K_f | Akış (jet) kuvveti katsayısı. Kapatma yönünde, akış alanı ve basınç farkıyla orantılı |
| F_s | Kuru sürtünme. Hız sıfırken net kuvvet F_s’yi aşmadıkça popet durur (tut–bırak) |

Dayanaklarda hız sıfırlanır (esnek olmayan çarpma). Temas, net kuvvet serbest yöne döndüğünde bırakılır. Hazne hacmi V_ölü + A_p·x, tank hacmi V_tank + A_t·x olarak değişir.

## 6. Çözücü

Model hibrittir: sürekli denklemler LSODA ile (bağıl hata 1e‑7), kesikli geçişler olay kökleriyle çözülür. Yuvadan ayrılma, dayanağa temas, sürtünmede durma ve kayma, pilotun açması ve kapaması, strokun %10 ve %90 geçişleri ve beslemenin kesilmesi birer olaydır. Her olayda integrasyon durur, durum sıfırlanır ve kip güncellenir. Bu nedenle süreler çıktı adımına bağlı değildir.

**Kütle bakiyesi** her çözümde denetlenir: başlangıç kütlesi + giren − çıkan − kalan. Değer sayfanın sağ üstünde görünür.

## 7. Ölçümler

| Ölçüt | Tanım |
|---|---|
| Piston dolum süresi | Pilot açması → ana popetin yuvadan ayrılması |
| Hazne basıncı %10 → %90 | Pilot açıkken hazne basıncının ilk değerinden tepe değerine yükselişinin %10’undan %90’ına geçen süre. Basınç sensörü kaydıyla doğrudan karşılaştırılır |
| Açılma süresi | Pilot açması → strokun %90’ı |
| Pilot → tam strok | Pilot açması → üst dayanağa ilk temas |
| Kapanma gecikmesi | Pilot kapaması → ana popetin üst dayanaktan ayrılması (haznenin orifisten boşalması) |
| Kapanma süresi | Pilot kapaması → ana popetin oturması |
| Tank düşüş noktası | dP_tank/dt’nin ilk kez negatife geçtiği an ve basınç |
| En düşük tank basıncı | Çevrim içindeki minimum |
| Blowdown | (p_açma − p_oturma) / (p_açma − p_atm) |
| Oturma hızı | Ana popetin yuvaya çarpma hızı |

Tam liste **Ölçümler** sekmesindedir. Satırın üzerine gelince tanımı görünür. Çevrim, ana popet yuvadayken pilotun açmasıyla başlar.

Tank etkin alanı pozitif ve büyükse tank basıncı ana popeti pilot açmadan kaldırabilir. Bu durumda pilot açmasından sayılan süreler (dolum, açılma, pilot → tam strok) tanımsızdır ve boş gösterilir; durum satırı “Ana popet pilottan önce açtı” uyarısını verir.

## 8. Statik analiz

Zaman integrasyonu olmadan, açma basıncında:

```
Hat dengesi     ṁ_pilot(p_tank → p_hat) = ṁ_orifis(p_hat → p_atm)
Pilot dengesi   (p_tank − p_ref)·A_s·(1 + ε) = F₀ + k_p·x_p          x_h ≤ x_p ≤ x_p,max
Açma eşiği      p* = p_atm + [F_ön + F_s − A_t·(p_tank − p_atm)] / A_p
Tam strok       p** = p* + [k·x_max + K_f·CdA(x_max)·(p_tank − p_atm)] / A_p
```

Hat basıncı iki dengeyi birlikte sağlayan değerdir. Eşik modelinde pilot tam açık alınır. Mekanik modelde pilot açıklığı kuvvet dengesinden gelir; açma basıncında pilot çoğu zaman tam açık değildir.

**Karşı basınca duyarlı pilot (β > 0).** Hat doldukça p_ref yükselir ve pilot kısılır. Pilot, açık kolun kıvrım noktasının altına inemez; hat basıncı

```
p_hat,sınır = p_atm + (p_tank − p_geri) / β
```

değerine ulaştığında kapanır. Orifis, pilotun en küçük kararlı açıklığındaki debiyi taşıyamıyorsa kararlı bir denge yoktur: pilot **aç–kapa** çalışır ve hat bu sınırın altında salınır. Statik sayfa bu durumda sınır basıncını (hattın tepe değeri) ve zaman ortalaması pilot açıklığını gösterir; sürekli rejim eğrisinde bu bölüm noktalı çizilir. Sınır p* değerinin altındaysa hiçbir orifis çapı ana popeti açamaz ve kritik çap tanımsızdır.

- **Kritik orifis çapı**: hat denge basıncını tam olarak p* yapan çap. Daha büyük orifiste valf yalnız pilottan tahliye eder.
- **Ana popeti açan tank basıncı**: hat denge basıncının p* değerine ulaştığı en düşük tank basıncı. Açma basıncından büyükse tank bu değere kadar basınçlanır. Tank etkin alanı ana popeti pilot kapalıyken kaldırabiliyorsa, p_atm + (F_ön + F_s)/A_t değeri açma basıncının altında kalır ve rejim “Ana popet pilottan önce açar” olur.
- **Kapasite**: iki oran ayrı verilir. *Tam açık kapasite / besleme* ana popet üst dayanaktayken geçebilecek debidir, ana popetin açıp açmadığını söylemez. *Statik strokta tahliye / besleme* açma basıncında ulaşılan strokta gerçekten tahliye edilen debidir; 1’den küçükse tank basıncı açma basıncının üzerine çıkar.
- **Tasarım haritası**: pilot yuva çapı × orifis çapı düzleminde ana popetin statik açıklığı ve iki rejim sınırı.
- **Analitik dolum süresi**: pilot denge açıklığında ve ana popet kapalıyken t = ∫ V / (κ·R·T·ṁ_net) dp, κ = 1 (izotermal) ve κ = γ (adyabatik).
- **Sürekli rejim**: tank basıncına karşı tahliye debisi. Besleme eğrisini kesiyorsa valf kararlı bir açıklıkta durur, kesmiyorsa çevrim yapar.
- **Doğal frekans**: √[(k + γ·p·A_p²/V) / M] / 2π. Yay ve hazne gaz yayı birlikte.

## 9. Doğrulama

`tests/` altındaki fizik denetimleri modeli kapalı çözümlerle ve korunum yasalarıyla karşılaştırır:

- Boğulmuş debi katsayısı (γ = 1.4 için 0.6847), akışın sürekliliği ve simetrisi
- Sabit hacmin izotermal ve adyabatik dolumu (kapalı çözüm)
- Tankın boğulmuş adyabatik boşalması, N₂, He ve CH₄ için (kapalı çözüm)
- Dinamik hat basıncının statik dengeye yakınsaması; kritik orifis çapının iki rejimi ayırması
- Mekanik pilotta β = 0–0.3 için dinamik çözümün hat basıncı ve pilot kalkışının statik pilot dengesine yakınsaması; β = 1’de ana popetin açtığı tank basıncının statik değerle örtüşmesi
- Benzetilen dolum süresinin analitik izotermal–adyabatik sınırlar içinde kalması
- Mekanik pilotun girilen açma ve geri oturma basınçlarını yeniden üretmesi
- Kuru sürtünmede tutunma, ısı geçişinin iki sınır arasında kalması
- Bütün örneklerde kütle korunumu, adım inceltmeye karşı süre kararlılığı
- 1.0 sürümü sonuçlarının aynı girdilerle yeniden elde edilmesi

## 10. Sınırlar

- Yığılmış parametreli modeldir. Hat içi basınç dalgaları, akış ataleti ve akustik rezonans yoktur. Uzun hatlarda (dalga geçiş süresi ≳ dolum süresi) sonuçlar iyimserdir.
- Debi katsayıları sabittir. Gerçek Cd strokla ve basınç oranıyla değişir; CFD veya debi tezgâhı verisiyle ayarlanmalıdır.
- Akış kuvveti tek katsayılı bir yaklaşımdır. Mekanik pilottaki etkin alan artışı, girilen geri oturma basıncından türetilir, geometriden değil.
- Çarpmalar esnek değildir, yuva sızıntısı ve körük histerezisi yoktur. Gaz idealdir; kriyojenik doygun buhar veya iki fazlı akış kapsam dışıdır.
- Örnek değerler temsilidir. Gerçek valf için tank basıncı, hat basıncı ve strok aynı anda ölçülüp **Karşılaştır → Test verisi yükle** ile eğrilerin üzerine bindirilerek model ayarlanmalıdır.

## 11. Kaynaklar

**Bu sürüm hazırlanırken okunan**

- Jang, Koh, Han, Lee. *Analysis of Dynamic Characteristics and Performances of Vent-Relief Valve.* Journal of the Korean Society of Propulsion Engineers 15(6), 70–77, 2011. [Açık erişim](https://koreascience.kr/article/JAKO201110348675498.pdf). AMESim modeli; kuvvet dengesinde sürtünme ve gaz dinamiği kuvveti, adyabatik hacimler, boru ve orifis debi bağıntıları, pilot hattı boyu ile orifis çapının çalışma süresine ve çubuk hızına etkisi. Buradaki boru bağlantısı, kuru sürtünme, akış kuvveti ve oturma hızı ölçütü bu çalışmanın model yapısını izler.
- Hős, C., Champneys, A., Paul, K., McNeely, M. *Dynamic behavior of direct spring loaded pressure relief valves in gas service: model development, measurements and instability mechanisms.* Journal of Loss Prevention in the Process Industries 31, 70–81, 2014. [doi](https://doi.org/10.1016/j.jlp.2014.06.001). Etkin alan kavramı ve blowdown; mekanik pilot modelindeki etkin alan artışının dayanağı.
- ioMosaic. *Analysis of PRV Stability*, pilot kumandalı valfler bölümü. Pilot ve ana valfin iki serbestlik dereceli birleşik modeli.
- NASA Glenn Research Center. [Mass Flow Rate Equations](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/mass-flow-rate-equations/). İzentropik debi ve boğulma.

**1.0 belgesinde anılan, bu depoda bulunmayan ekler**

Aşağıdaki çalışmalar ilk sürümün belgesinde ekleriniz olarak geçiyor. Dosyalar depoya eklenmediği için bu sürümde yeniden okunamadı; künyeler ilk belgeden aktarıldı.

- Jang, Koh, Han, Lee (2010). *Analysis of Dynamic Characteristics and Performances of Vent-Relief Valve.* KSPE Fall Conference, 741–747. Yukarıdaki dergi makalesinin konferans sürümü.
- Jang, Kil, Han. *Design review of fuel vent-relief valve.*
- Koh, Han (2011), Koh (2011), Koh (2017). Vent/relief valfi geliştirme ve iki seviyeli basınç ayarı çalışmaları.
- Wang ve ark. (2025). *Dynamic behaviors of large-diameter pilot-operated pressure safety valves.* [doi](https://doi.org/10.1016/j.flowmeasinst.2024.102752)
