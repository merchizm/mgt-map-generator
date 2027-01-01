"""Names for generated sea regions: (name, lon, lat, rough radius in degrees)."""
import math

SEAS = [
    ("North Sea", 3, 56, 4), ("Norwegian Sea", 2, 67, 6), ("Barents Sea", 40, 73, 8), ("White Sea", 38, 65.5, 2),
    ("Baltic Sea", 18.5, 56.5, 3), ("Gulf of Bothnia", 20, 62.5, 2.5), ("Gulf of Finland", 26, 59.8, 1.5), ("Kattegat", 11.3, 57, 1.2),
    ("Skagerrak", 9, 58, 1), ("English Channel", -2, 50, 2), ("Irish Sea", -5, 53.5, 1.5), ("Celtic Sea", -8, 50, 2.5),
    ("Bay of Biscay", -4.5, 45.3, 3), ("Greenland Sea", -8, 76, 7), ("Denmark Strait", -27, 66.5, 3), ("Hebridean Sea", -8, 57.5, 2),
    ("Gulf of Cadiz", -7.5, 36.3, 1.3), ("Alboran Sea", -3.2, 36, 1.5), ("Balearic Sea", 2, 40.3, 1.5), ("Gulf of Lion", 4.3, 42.7, 1),
    ("Algerian Sea", 5, 38, 2.5), ("Ligurian Sea", 9, 43.6, 1), ("Tyrrhenian Sea", 12.2, 40, 2), ("Strait of Sicily", 12, 36.5, 1.5),
    ("Adriatic Sea", 16, 43, 2), ("Ionian Sea", 18.8, 38, 2), ("Gulf of Sidra", 18, 32, 1.8), ("Libyan Sea", 22.5, 33.8, 2),
    ("Aegean Sea", 25, 38.7, 1.8), ("Sea of Crete", 24.8, 36, 0.9), ("Levantine Sea", 30.5, 33.8, 2.8), ("Gulf of Iskenderun", 35.7, 36.4, 0.5),
    ("Sea of Marmara", 28.2, 40.7, 0.5), ("Black Sea", 34, 43.3, 4), ("Sea of Azov", 36.7, 46.1, 1), ("Caspian Sea", 50.7, 42, 4),
    ("Red Sea", 38, 21, 5), ("Gulf of Suez", 33, 28.6, 0.6), ("Gulf of Aqaba", 34.7, 28.7, 0.5), ("Gulf of Aden", 48, 12.3, 3),
    ("Persian Gulf", 51.5, 27, 3), ("Gulf of Oman", 58.5, 25, 1.5), ("Arabian Sea", 64, 16, 8), ("Laccadive Sea", 75, 8.5, 3),
    ("Bay of Bengal", 88, 14, 6), ("Andaman Sea", 96, 11, 3), ("Strait of Malacca", 100, 4, 2), ("Gulf of Thailand", 101.5, 9.5, 2.5),
    ("South China Sea", 113, 13, 6), ("Gulf of Tonkin", 107.8, 19.8, 1.5), ("Java Sea", 110.5, -5, 3.5), ("Celebes Sea", 122, 3.5, 3),
    ("Sulu Sea", 120, 8.5, 2), ("Banda Sea", 127, -5.5, 3), ("Flores Sea", 120.5, -7.3, 1.8), ("Timor Sea", 127, -11, 3),
    ("Arafura Sea", 135, -9.5, 3.5), ("Gulf of Carpentaria", 139, -14, 2.5), ("Coral Sea", 153, -17, 6), ("Solomon Sea", 153, -8, 3),
    ("Bismarck Sea", 148, -3.8, 2), ("Tasman Sea", 160, -37, 7), ("Great Australian Bight", 131, -35, 6), ("Bass Strait", 146, -40, 1.5),
    ("Philippine Sea", 133, 19, 8), ("East China Sea", 125, 29, 3.5), ("Yellow Sea", 123, 36, 2.5), ("Bohai Sea", 119.8, 38.7, 1.2),
    ("Sea of Japan", 135, 40, 5), ("Sea of Okhotsk", 149, 54, 6), ("Bering Sea", 178, 58, 8), ("Bering Sea", -172, 59, 7),
    ("Kara Sea", 75, 74, 8), ("Laptev Sea", 125, 76, 8), ("East Siberian Sea", 160, 73, 8), ("Chukchi Sea", -169, 69, 5),
    ("Beaufort Sea", -139, 72, 7), ("Gulf of Alaska", -146, 57, 6), ("Hudson Bay", -85, 59.5, 5), ("Hudson Strait", -71, 61.8, 2),
    ("Baffin Bay", -67, 73, 6), ("Davis Strait", -57, 65.5, 4), ("Labrador Sea", -53, 57.5, 5), ("Gulf of Saint Lawrence", -61.5, 48, 2.5),
    ("Gulf of Maine", -68.5, 43, 1.7), ("Sargasso Sea", -62, 29, 8), ("Gulf of Mexico", -90, 25, 6), ("Caribbean Sea", -74, 15, 7),
    ("Gulf of California", -111, 27, 2), ("Gulf of Panama", -79.5, 7.5, 1.5), ("Argentine Sea", -62, -43, 6), ("Drake Passage", -65, -58, 6),
    ("Scotia Sea", -48, -56, 8), ("Gulf of Guinea", 2, 2.5, 6), ("Mozambique Channel", 41, -18, 5),
    ("North Atlantic", -40, 46, 20), ("Central Atlantic", -38, 20, 20), ("Equatorial Atlantic", -24, 0, 14), ("South Atlantic", -15, -25, 20),
    ("Southern Atlantic", -10, -48, 16), ("Macaronesian Atlantic", -19, 32, 8), ("Icelandic Atlantic", -19, 60, 7),
    ("Western Indian Ocean", 62, -8, 14), ("Central Indian Ocean", 80, -18, 16), ("Eastern Indian Ocean", 100, -20, 13),
    ("Southern Indian Ocean", 75, -45, 25), ("North Pacific", 170, 42, 20), ("North Pacific", -155, 42, 20),
    ("Central Pacific", -160, 15, 20), ("Western Pacific", 162, 12, 14), ("Eastern Pacific", -115, 8, 18), ("South Pacific", -125, -28, 28),
    ("Southern Pacific", -140, -52, 28), ("Polynesian Pacific", -160, -15, 14), ("Melanesian Pacific", 174, -14, 10), ("New Zealand Pacific", 179, -42, 8),
    ("Humboldt Pacific", -80, -25, 9), ("Arctic Ocean", 0, 84, 15), ("Arctic Ocean", -120, 82, 15), ("Arctic Ocean", 120, 84, 15),
]


def sea_name(lon, lat):
    """The sea whose centre is nearest, measured in multiples of its own radius."""
    def score(sea):
        _, sea_lon, sea_lat, radius = sea
        dx = (lon - sea_lon) * math.cos(math.radians((lat + sea_lat) / 2))
        return math.hypot(dx, lat - sea_lat) / radius
    return min(SEAS, key=score)[0]
