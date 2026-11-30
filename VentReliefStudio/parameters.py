"""User units are stored in project files. Convert to SI once in the solver."""

import math
from dataclasses import dataclass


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


GROUPS = {
    "Tank": [
        Field("volume", "Gaz hacmi", "L", 6, 0.01, 10000, 3),
        Field("initial", "İlk tank basıncı", "bar(a)", 2.65, 0.05, 100, 3),
        Field("ambient", "Atmosfer basıncı", "bar(a)", 1.0, 0.05, 5, 3),
        Field("temp", "Başlangıç / giriş sıcaklığı", "°C", 20, -40, 100, 1),
        Field("supply", "Tanka giriş debisi", "g/s", 4, 0, 2000, 3),
        Field(
            "feed_time",
            "Besleme süresi",
            "s",
            0.60,
            0,
            120,
            3,
            "Sabit debi t = 0 anında başlar. Süre dolunca sıfırlanır.",
        ),
    ],
    "Pilot": [
        Field("set_p", "Açma basıncı", "bar(a)", 3, 0.06, 100, 3),
        Field("reseat_p", "Geri oturma basıncı", "bar(a)", 2.80, 0.05, 100, 3),
        Field("pilot_d", "Tam açık eşdeğer çap", "mm", 1.25, 0.02, 30, 3),
        Field("pilot_cd", "Debi katsayısı", "Cd", 0.76, 0.01, 1, 3),
        Field("tau_on", "Açılma zaman sabiti", "ms", 3, 0.05, 1000, 2),
        Field("tau_off", "Kapanma zaman sabiti", "ms", 4, 0.05, 1000, 2),
    ],
    "Hat ve hazne": [
        Field("line_vol", "Pilot çıkış hattı hacmi", "cm³", 5, 0.05, 5000, 2),
        Field("chamber_vol", "Piston ölü hacmi", "cm³", 5, 0.05, 5000, 2),
        Field(
            "link_area",
            "Ara geçiş etkin alanı",
            "mm²",
            3,
            0.005,
            100,
            3,
            "Cd·A. Yalnızca ayrı hazne seçildiğinde kullanılır.",
        ),
        Field(
            "bleed_d",
            "Atmosfer orifisi çapı",
            "mm",
            0.55,
            0.01,
            30,
            3,
            "Sürekli açık orifis pilot çıkış hattını atmosfere bağlar.",
        ),
        Field("bleed_cd", "Orifis debi katsayısı", "Cd", 0.72, 0.01, 1, 3),
    ],
    "Ana popet": [
        Field("area", "Piston etkin alanı", "mm²", 350, 1, 10000, 2),
        Field(
            "imbalance",
            "Tank etkin alanı (±)",
            "mm²",
            0,
            -2000,
            2000,
            2,
            "Dengelenmiş popet için 0. Pozitif değer tank basıncını açma yönünde ekler.",
        ),
        Field("preload", "Yay ön yükü", "N", 32, 0.01, 5000, 2),
        Field("spring", "Yay katsayısı", "N/mm", 4, 0, 1000, 3),
        Field("mass", "Hareketli kütle", "g", 75, 0.5, 20000, 2),
        Field("damping", "Viskoz sönüm", "N·s/m", 9, 0, 5000, 3),
        Field("stroke", "Maksimum strok", "mm", 2.5, 0.02, 60, 3),
        Field("seat_d", "Yuva çapı", "mm", 14, 0.1, 150, 2),
        Field("main_cd", "Ana yol debi katsayısı", "Cd", 0.75, 0.01, 1, 3),
    ],
    "Çözüm": [
        Field("duration", "Simülasyon süresi", "s", 2, 0.02, 120, 3),
        Field("max_step", "Azami çözücü adımı", "ms", 3, 0.01, 100, 3),
        Field("sample", "Çıktı aralığı", "ms", 0.5, 0.01, 100, 3),
    ],
}
FIELDS = {f.key: f for group in GROUPS.values() for f in group}
GASES = {"Azot": (296.8, 1.4), "Hava": (287.05, 1.4), "Helyum": (2077.1, 5 / 3)}
OPTIONS = {
    "gas": list(GASES),
    "thermal": ["Adyabatik", "İzotermal"],
    "layout": ["Ortak basınç hacmi", "Kısıtlı geçişle ayrı hazne"],
}
DEFAULTS = {
    **{k: f.default for k, f in FIELDS.items()},
    **{k: v[0] for k, v in OPTIONS.items()},
}


def validate(data):
    if not isinstance(data, dict) or data.keys() != DEFAULTS.keys():
        raise ValueError("Proje parametreleri eksik veya sürümle uyumsuz.")
    for k, f in FIELDS.items():
        v = data[k]
        if (
            isinstance(v, bool)
            or not isinstance(v, (float, int))
            or not math.isfinite(v)
            or not f.low <= v <= f.high
        ):
            raise ValueError(
                f"{f.label} {f.low:g}–{f.high:g} {f.unit} aralığında olmalı."
            )
    for k, choices in OPTIONS.items():
        if data[k] not in choices:
            raise ValueError(f"Tanımsız seçenek ({k}).")
    if data["reseat_p"] >= data["set_p"]:
        raise ValueError("Pilot geri oturma basıncı, açma basıncından küçük olmalı.")
    if data["duration"] * 1000 / min(data["max_step"], data["sample"]) > 250000:
        raise ValueError(
            "Çözüm için 250.000 adım sınırı aşılıyor. Süreyi veya adım ayarını değiştirin."
        )
