"""Parameter catalogue. Project files store these user units; the solver converts to SI once."""

import math
from collections.abc import Callable
from dataclasses import dataclass

# Gas constant [J/(kg·K)] and ratio of specific heats near room temperature.
GASES = {
    "n2": ("Azot", 296.8, 1.40),
    "air": ("Hava", 287.05, 1.40),
    "he": ("Helyum", 2077.1, 5 / 3),
    "o2": ("Oksijen", 259.84, 1.40),
    "h2": ("Hidrojen", 4124.2, 1.41),
    "ar": ("Argon", 208.13, 5 / 3),
    "ch4": ("Metan", 518.28, 1.31),
}


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    unit: str
    default: float
    low: float
    high: float
    decimals: int = 2
    help: str = ""
    when: Callable[[dict], bool] | None = None


@dataclass(frozen=True)
class Choice:
    key: str
    label: str
    options: dict
    help: str = ""
    when: Callable[[dict], bool] | None = None

    @property
    def default(self):
        return next(iter(self.options))


def _is(key, *values):
    return lambda s: s[key] in values


_heat = _is("thermal", "heat")
_threshold = _is("pilot_model", "threshold")
_mechanical = _is("pilot_model", "mechanical")

GROUPS = {
    "Tank": [
        Choice("gas", "Akışkan", {k: v[0] for k, v in GASES.items()}),
        Choice(
            "thermal",
            "Isıl model",
            {
                "adiabatic": "Adyabatik",
                "isothermal": "İzotermal",
                "heat": "Duvar ısı geçişi",
            },
            "Adyabatik ve izotermal seçimler dolum süresinin üst ve alt sınırını verir.",
        ),
        Field("volume", "Gaz hacmi", "L", 6, 0.01, 100000, 3),
        Field("initial", "İlk basınç", "bar(a)", 2.65, 0.05, 400, 3),
        Field("ambient", "Atmosfer basıncı", "bar(a)", 1.013, 0.001, 5, 3),
        Field("temp", "Gaz / duvar sıcaklığı", "°C", 20, -260, 400, 1),
        Field(
            "h_tank",
            "Duvar ısı geçiş katsayısı",
            "W/m²K",
            8,
            0,
            5000,
            1,
            "Alan, tank hacmine eşdeğer küreden hesaplanır.",
            _heat,
        ),
    ],
    "Besleme": [
        Choice(
            "source",
            "Kaynak",
            {"flow": "Sabit debi", "pressure": "Basınç kaynağı + orifis"},
        ),
        Field("supply", "Giriş debisi", "g/s", 4, 0, 5000, 3, when=_is("source", "flow")),
        Field(
            "supply_p",
            "Kaynak basıncı",
            "bar(a)",
            10,
            0.05,
            700,
            2,
            when=_is("source", "pressure"),
        ),
        Field(
            "supply_d",
            "Besleme orifisi etkin çapı",
            "mm",
            0.9,
            0,
            100,
            3,
            "Cd·A eşdeğeri. Tank basıncı yükseldikçe debi kendiliğinden azalır.",
            _is("source", "pressure"),
        ),
        Field(
            "feed_time",
            "Besleme süresi",
            "s",
            0.60,
            0,
            3600,
            3,
            "Besleme t = 0 anında başlar. Simülasyon süresinden uzunsa süreklidir.",
        ),
    ],
    "Pilot": [
        Choice(
            "pilot_model",
            "Model",
            {"threshold": "Eşik + gecikme", "mechanical": "Mekanik (yay–kütle)"},
            "Eşik modeli ölçülen açma/kapama basınçlarını doğrudan uygular. "
            "Mekanik model pilot popetinin kuvvet dengesini çözer.",
        ),
        Field("set_p", "Açma basıncı", "bar(a)", 3, 0.06, 400, 3),
        Field("reseat_p", "Geri oturma basıncı", "bar(a)", 2.80, 0.05, 400, 3),
        Field("pilot_d", "Yuva çapı", "mm", 1.25, 0.02, 50, 3),
        Field(
            "pilot_lift",
            "Azami kalkış",
            "mm",
            0.5,
            0.005,
            20,
            3,
            "Geçiş alanı, perde alanı π·d·x ile yuva alanının küçüğüdür.",
        ),
        Field("pilot_cd", "Debi katsayısı", "Cd", 0.76, 0.01, 1, 3),
        Field("tau_on", "Açılma zaman sabiti", "ms", 3, 0.05, 5000, 2, when=_threshold),
        Field("tau_off", "Kapanma zaman sabiti", "ms", 4, 0.05, 5000, 2, when=_threshold),
        Field(
            "pilot_area",
            "Algılama etkin alanı",
            "mm²",
            150,
            0.01,
            20000,
            2,
            "Tank basıncının pilot elemanına (körük, diyafram, piston) etkidiği alan. "
            "Yay ön yükü açma basıncından hesaplanır.",
            _mechanical,
        ),
        Field("pilot_k", "Yay katsayısı", "N/mm", 20, 0.001, 5000, 3, when=_mechanical),
        Field("pilot_mass", "Hareketli kütle", "g", 6, 0.01, 5000, 2, when=_mechanical),
        Field(
            "pilot_zeta",
            "Sönüm oranı",
            "ζ",
            0.6,
            0,
            10,
            3,
            "c = 2ζ√(k·m).",
            _mechanical,
        ),
        Field(
            "pilot_huddle",
            "Pop bölgesi",
            "% strok",
            8,
            0.1,
            100,
            2,
            "Etkin alanın açık değerine ulaştığı kalkış. Geri oturma basıncıyla "
            "birlikte pop davranışını ve histerezisi belirler.",
            _mechanical,
        ),
        Field(
            "pilot_beta",
            "Karşı basınç duyarlılığı",
            "β",
            0,
            0,
            1,
            3,
            "0: dengelenmiş pilot, referans atmosfer. 1: çıkış hattı basıncı "
            "algılama alanının arkasına tam etkir.",
            _mechanical,
        ),
    ],
    "Hat ve hazne": [
        Choice(
            "layout",
            "Hazne bağlantısı",
            {
                "common": "Ortak hacim",
                "orifice": "Ayrı hazne · orifis",
                "pipe": "Ayrı hazne · boru",
            },
            "Pilot çıkış hattı ile piston haznesi arasındaki geçiş.",
        ),
        Field("line_vol", "Pilot çıkış hattı hacmi", "cm³", 5, 0.01, 50000, 2),
        Field("chamber_vol", "Piston ölü hacmi", "cm³", 5, 0.01, 50000, 2),
        Field(
            "bleed_d",
            "Atmosfer orifisi çapı",
            "mm",
            0.55,
            0,
            50,
            3,
            "Sürekli açık orifis pilot çıkış hattını atmosfere bağlar.",
        ),
        Field("bleed_cd", "Orifis debi katsayısı", "Cd", 0.72, 0.01, 1, 3),
        Field(
            "link_area",
            "Ara geçiş etkin alanı",
            "mm²",
            0.6,
            0.0005,
            2000,
            3,
            "Cd·A.",
            _is("layout", "orifice"),
        ),
        Field("line_len", "Boru boyu", "m", 1.0, 0.001, 200, 3, when=_is("layout", "pipe")),
        Field(
            "line_d",
            "Hat iç çapı",
            "mm",
            4,
            0.1,
            200,
            2,
            "Boru direnci ve duvar ısı geçiş alanı için kullanılır.",
            lambda s: s["layout"] == "pipe" or s["thermal"] == "heat",
        ),
        Field(
            "line_f",
            "Sürtünme faktörü",
            "λ",
            0.03,
            0,
            1,
            4,
            "Darcy sürtünme faktörü.",
            _is("layout", "pipe"),
        ),
        Field(
            "h_line",
            "Duvar ısı geçiş katsayısı",
            "W/m²K",
            60,
            0,
            20000,
            1,
            "Hat ve hazne için. Alan 4·V/d ile hesaplanır.",
            _heat,
        ),
    ],
    "Ana popet": [
        Field("area", "Piston etkin alanı", "mm²", 350, 0.1, 200000, 2),
        Field(
            "imbalance",
            "Tank etkin alanı (±)",
            "mm²",
            0,
            -100000,
            100000,
            2,
            "Dengelenmiş popet için 0. Pozitif değer tank basıncını açma yönünde ekler.",
        ),
        Field("preload", "Yay ön yükü", "N", 32, 0, 100000, 2),
        Field("spring", "Yay katsayısı", "N/mm", 4, 0, 10000, 3),
        Field("mass", "Hareketli kütle", "g", 75, 0.1, 200000, 2),
        Field("damping", "Viskoz sönüm", "N·s/m", 9, 0, 100000, 3),
        Field(
            "friction",
            "Kuru sürtünme",
            "N",
            0,
            0,
            10000,
            2,
            "Conta ve kılavuz sürtünmesi. Harekete karşı sabit kuvvet.",
        ),
        Field("stroke", "Azami strok", "mm", 2.5, 0.01, 500, 3),
        Field("seat_d", "Yuva çapı", "mm", 14, 0.1, 1000, 2),
        Field(
            "seat_angle",
            "Yuva yarım açısı",
            "°",
            90,
            5,
            90,
            1,
            "Düz yuva 90°. Perde alanı π·D·x·sin(α).",
        ),
        Field("main_cd", "Debi katsayısı", "Cd", 0.75, 0.01, 1, 3),
        Field(
            "flow_k",
            "Akış kuvveti katsayısı",
            "K",
            0,
            -5,
            5,
            3,
            "F = K·Cd·A(x)·(Ptank − Patm), kapatma yönünde.",
        ),
    ],
    "Çözüm": [
        Field("duration", "Simülasyon süresi", "s", 2, 0.01, 3600, 3),
        Field("max_step", "Azami çözücü adımı", "ms", 3, 0.001, 1000, 3),
        Field("sample", "Çıktı aralığı", "ms", 0.5, 0.005, 1000, 3),
    ],
}

ITEMS = {item.key: item for group in GROUPS.values() for item in group}
FIELDS = {k: v for k, v in ITEMS.items() if isinstance(v, Field)}
CHOICES = {k: v for k, v in ITEMS.items() if isinstance(v, Choice)}
GROUP_OF = {item.key: name for name, group in GROUPS.items() for item in group}
DEFAULTS = {k: v.default for k, v in ITEMS.items()}

PRESETS = {
    "Tam çevrim": {},
    "Yalnız pilot tahliyesi": {"bleed_d": 1.6},
    "Sürekli besleme": {"feed_time": 6, "duration": 6, "max_step": 5, "sample": 1},
    "Mekanik pilot": {"pilot_model": "mechanical", "feed_time": 1.2},
    "Kapalı tank boşalması": {"supply": 0, "initial": 3.4, "duration": 1.5},
}


def visible(key, settings):
    when = ITEMS[key].when
    return when is None or when(settings)


def validate(data):
    if not isinstance(data, dict) or data.keys() != DEFAULTS.keys():
        raise ValueError("Proje parametreleri eksik veya sürümle uyumsuz.")
    for k, c in CHOICES.items():
        if data[k] not in c.options:
            raise ValueError(f"Tanımsız seçenek ({c.label}).")
    for k, f in FIELDS.items():
        v = data[k]
        if (
            isinstance(v, bool)
            or not isinstance(v, (float, int))
            or not math.isfinite(v)
            or not f.low <= v <= f.high
        ):
            raise ValueError(
                f"{GROUP_OF[k]} · {f.label}: {f.low:g}–{f.high:g} {f.unit} aralığında olmalı."
            )
    if data["reseat_p"] >= data["set_p"]:
        raise ValueError("Pilot geri oturma basıncı, açma basıncından küçük olmalı.")
    if data["reseat_p"] <= data["ambient"]:
        raise ValueError("Pilot geri oturma basıncı atmosfer basıncından büyük olmalı.")
    if data["duration"] * 1000 / min(data["max_step"], data["sample"]) > 400000:
        raise ValueError("Çıktı 400.000 noktayı aşıyor. Süreyi kısaltın veya adımı büyütün.")


# v1 project files stored display strings and a slightly different pilot definition.
_V1_OPTIONS = {
    "gas": {"Azot": "n2", "Hava": "air", "Helyum": "he"},
    "thermal": {"Adyabatik": "adiabatic", "İzotermal": "isothermal"},
    "layout": {"Ortak basınç hacmi": "common", "Kısıtlı geçişle ayrı hazne": "orifice"},
}


def migrate_v1(old):
    if not isinstance(old, dict):
        raise ValueError("Proje parametreleri okunamadı.")
    data = dict(DEFAULTS)
    for k, v in old.items():
        if k in _V1_OPTIONS:
            if v not in _V1_OPTIONS[k]:
                raise ValueError(f"Tanımsız seçenek ({k}).")
            data[k] = _V1_OPTIONS[k][v]
        elif k in FIELDS:
            data[k] = v
    # v1 gave the pilot a full-bore equivalent diameter. Any lift above d/4 keeps
    # the curtain from restricting it.
    if isinstance(old.get("pilot_d"), (int, float)):
        data["pilot_lift"] = min(FIELDS["pilot_lift"].high, old["pilot_d"] / 2)
    return data
