"""Match identifiers read off a document to drivers and vehicles.

Vehicles: registration only, compared as letters+digits ("154/HK", "154-HK",
"154 hk" and "154HK" are all 154HK). Arabic Mulkiya plates (154/ح ك) are
converted with the Oman plate letter table first.
Drivers: civil ID (= ROP licence number in Oman), digits only.
"""
import re

# Oman plate letters, Arabic → Latin. Taken from Mulkiya/certificate pairs
# (ح ك = HK, ر أ = RA, د س = DS, م د = MD, ي د = YD, ح و = HW …).
# Unknown letters are left out, so a doubtful plate shows as "no match" in
# review rather than matching the wrong vehicle.
ARABIC_PLATE_LETTERS = {
    'ا': 'A', 'أ': 'A', 'إ': 'A', 'آ': 'A',
    'ب': 'B',
    'ج': 'J',
    'د': 'D',
    'ر': 'R',
    'س': 'S',
    'ص': 'S',
    'ط': 'T',
    'ع': 'E',
    'ك': 'K',
    'ل': 'L',
    'م': 'M',
    'ن': 'N',
    'ح': 'H',
    'ه': 'H', 'ة': 'H',
    'و': 'W',
    'ي': 'Y', 'ى': 'Y',
    'ق': 'Q',
    'ز': 'Z',
}

ARABIC_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')


def normalize_plate(text):
    """'154/ح ك', '154-HK', '154 hk' → '154HK'. Digits first, then letters."""
    if not text:
        return ''
    text = str(text).translate(ARABIC_DIGITS)
    digits = ''.join(ch for ch in text if ch.isdigit())
    letters = []
    for ch in text:
        if ch.isascii() and ch.isalpha():
            letters.append(ch.upper())
        elif ch in ARABIC_PLATE_LETTERS:
            letters.append(ARABIC_PLATE_LETTERS[ch])
    return digits + ''.join(letters)


def normalize_civil_id(text):
    return re.sub(r'\D', '', str(text or '').translate(ARABIC_DIGITS))


def vehicle_index(vehicles):
    return {normalize_plate(v.reg_no): v for v in vehicles}


def driver_index(drivers):
    return {normalize_civil_id(d.civil_id): d for d in drivers if normalize_civil_id(d.civil_id)}


def match_vehicles(plates, index):
    """plates: [{'as_printed', 'latin'}] → [(plate_dict, vehicle or None)], one per distinct plate."""
    seen, out = set(), []
    for plate in plates:
        keys = [normalize_plate(plate.get('latin')), normalize_plate(plate.get('as_printed'))]
        keys = [k for k in keys if k]
        vehicle = next((index[k] for k in keys if k in index), None)
        key = vehicle.id if vehicle else (keys[0] if keys else None)
        if key is None or key in seen:
            continue
        seen.add(key)
        out.append((plate, vehicle))
    return out


def match_driver(civil_ids, index):
    """First civil ID that matches a driver, plus every ID printed (for the review screen)."""
    printed = [normalize_civil_id(c) for c in civil_ids if normalize_civil_id(c)]
    for cid in printed:
        if cid in index:
            return index[cid], printed
    return None, printed
