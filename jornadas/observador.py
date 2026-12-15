"""Read-only experiment measurements. Imported by the runner, not the agent."""

from ctypes import string_at
from itertools import permutations
from struct import unpack, unpack_from

ORDERS = tuple(permutations("GAEM"))


class Observer:
    def __init__(self, bank_addresses):
        self.ewram, ewram_size = bank_addresses.get(0x02000000, (0, 0))
        self.iwram, iwram_size = bank_addresses.get(0x03000000, (0, 0))
        if ewram_size < 0x40000 or iwram_size < 0x8000:
            raise RuntimeError("O núcleo mGBA expôs bancos de memória GBA incompletos.")

    def snapshot(self):
        save = unpack("<I", string_at(self.iwram + 0x5008, 4))[0] - 0x02000000
        pos = None
        if 0 <= save <= 0x3FFF0:
            x, y, group, number = unpack("<hhBB", string_at(self.ewram + save, 6))
            pos = (x, y, group, number)
        count = string_at(self.ewram + 0x24029, 1)[0]
        if count != 1:
            return pos, count, None, None
        mon = string_at(self.ewram + 0x24284, 100)
        personality, trainer = unpack_from("<II", mon)
        index = ORDERS[personality % 24].index("G")
        species = (unpack_from("<I", mon, 32 + 12 * index)[0] ^ personality ^ trainer) & 0xFFFF
        return pos, count, species, mon[84]
