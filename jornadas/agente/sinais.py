"""Structured read-only observations for the Sprint 2 pilot."""

from dataclasses import dataclass
from ctypes import string_at
from math import ceil
from struct import unpack_from
from observador import Observer, ORDERS


@dataclass(frozen=True)
class Member:
    species: int
    level: int
    hp: int
    max_hp: int
    moves: tuple
    pp: tuple
    status: int


@dataclass(frozen=True)
class Opponent:
    species: int
    level: int
    health: float


# Addresses and Thumb callbacks for the SHA-1 checked US FireRed 1.0 build.
ACTION = 0x0802E439
MOVE = 0x0802EA11
SHOP = 0x0809AC11
SHOP_LIST = 0x0809BBC1
SHOP_QUANTITY = 0x0809BD8D
SHOP_CONFIRM = 0x080BF561
BAG = 0x08108F0D
BAG_ACTION = 0x08109BE5
PARTY = 0x0811FB29
PARTY_ACTION = 0x08122C5D
START_MENU = 0x0806F1F1
OPTIONS = 0x08088781


class Signals(Observer):
    def field_ready(self):
        return self.overworld() and self._i(0xEA8) == 2 and not self._i(0xF9C)

    def overworld(self):
        return self._i(0x30F4, 4) == 0x080565B5

    def _i(self, offset, size=1):
        return int.from_bytes(string_at(self.iwram + offset, size), "little")

    def _e(self, offset, size=1):
        return int.from_bytes(string_at(self.ewram + offset, size), "little")

    def tasks(self):
        raw = string_at(self.iwram + 0x5090, 0x280)
        return {unpack_from("<I", raw, i)[0]: unpack_from("<16h", raw, i + 8)
                for i in range(0, len(raw), 40) if raw[i + 4] == 1}

    def has_pokedex(self):
        return self.flag(0x829)

    def flag(self, identifier):
        return bool(self._e(self._i(0x5008, 4) - 0x02000000 + 0xEE0 + identifier // 8)
                    & (1 << (identifier % 8)))

    def variable(self, identifier):
        offset = self._i(0x5008, 4) - 0x02000000 + 0x1000
        return self._e(offset + 2 * (identifier - 0x4000), 2)

    def trainer_id(self):
        return self._e(0x386AE, 2) if self.trainer_battle() else 0

    def rng(self):
        return self._i(0x5000, 4)

    def start_cursor(self):
        return self._e(0x370F4)

    def start_index(self, option):
        size = self._e(0x370F5)
        return string_at(self.ewram + 0x370F6, size).index(option)

    def option_settings(self):
        ptr = self._e(0x39620, 4) - 0x02000000
        return unpack_from("<7HB", string_at(self.ewram + ptr, 15))

    def option_bytes(self):
        ptr = self._i(0x500C, 4) - 0x02000000
        return self._e(ptr + 0x14, 2)

    def swap_cursor(self):
        return self._e(0x3B0AA)

    def position(self):
        return self.snapshot()[0]

    def facing(self):
        obj = self._e(0x3707D)
        return {1: "DOWN", 2: "UP", 3: "LEFT", 4: "RIGHT"}.get(
            self._e(0x36E38 + 36 * obj + 0x18) & 15)

    def in_battle(self):
        return bool(self._i(0x3529) & 2)

    def trainer_battle(self):
        return bool(self._e(0x22B4C, 4) & 8)

    def special_battle(self):
        return bool(self._e(0x22B4C, 4) & ((1 << 9) | (1 << 16)))

    def outcome(self):
        return self._e(0x23E8A)

    def battle_menu(self):
        if not self._e(0x23BC8, 4) & 1:
            return 0
        menu = self._i(0x4FE0, 4)
        return {0x080E763D: ACTION, 0x080E7989: MOVE}.get(menu, menu)

    def active_slot(self):
        return self._e(0x23BCE, 2)

    def disabled_move(self):
        return self._e(0x23E10, 2)

    def wild_replacement_prompt(self):
        return self._e(0x23D74, 4) == 0x081D86D2

    def battle_script(self):
        return self._e(0x23D74, 4)

    def move_to_learn(self):
        return self._e(0x24022, 2)

    def forget_cursor(self):
        return self._e(0x3B16D)

    def evolution(self):
        return self._i(0x30F4, 4) in (0x080CDD19, 0x080CE0E9, 0x080CE711)

    def active(self):
        raw = string_at(self.ewram + 0x23BE4, 0x58)
        return Member(unpack_from("<H", raw)[0], raw[0x2A], unpack_from("<H", raw, 0x28)[0],
                      unpack_from("<H", raw, 0x2C)[0], unpack_from("<4H", raw, 0xC),
                      tuple(raw[0x24:0x28]), unpack_from("<I", raw, 0x4C)[0])

    def opponent(self):
        raw = string_at(self.ewram + 0x23BE4 + 0x58, 0x58)
        species = unpack_from("<H", raw)[0]
        hp, maximum = unpack_from("<HxxH", raw, 0x28)
        # The policy receives a gauge value, not the opponent's exact hit points.
        return Opponent(species, raw[0x2A], ceil(48 * hp / maximum) / 48 if maximum else 1)

    def cursor(self, menu):
        return self._e(0x23FF8 if menu == ACTION else 0x23FFC)

    def party_cursor(self):
        return self._e(0x3B0A9)

    def bag_cursor(self):
        pocket = self._e(0x3AD02, 2)
        return pocket, self._e(0x3AD04 + 2*pocket, 2) + self._e(0x3AD0A + 2*pocket, 2)

    def shop_row(self):
        return self._e(0x39940, 2) + self._e(0x39942, 2)

    def party(self):
        count = string_at(self.ewram + 0x24029, 1)[0]
        if count > 6:
            raise RuntimeError("Tamanho inválido de equipe.")
        result = []
        for i in range(count):
            mon = string_at(self.ewram + 0x24284 + i * 100, 100)
            personality, trainer = unpack_from("<II", mon)
            key = personality ^ trainer
            order = ORDERS[personality % 24]

            def decrypt(part):
                offset = 32 + 12 * order.index(part)
                return b"".join((integer ^ key).to_bytes(4, "little")
                                for integer in unpack_from("<III", mon, offset))

            species = unpack_from("<H", decrypt("G"))[0]
            moves = unpack_from("<HHHHBBBB", decrypt("A"))
            hp, maximum = unpack_from("<HH", mon, 86)
            result.append(Member(species, mon[84], hp, maximum, moves[:4], moves[4:],
                                 unpack_from("<I", mon, 80)[0]))
        return tuple(result)

    def inventory(self):
        first, second = unpack_from("<II", string_at(self.iwram + 0x5008, 8))
        if not all(0x02000000 <= ptr <= 0x0203D000 for ptr in (first, second)):
            raise RuntimeError("A partida ainda não inicializou os blocos de dados.")
        first = self.ewram + first - 0x02000000
        second = self.ewram + second - 0x02000000
        key = unpack_from("<I", string_at(second + 0xF20, 4))[0]
        data = string_at(first, 0x464)
        items = {}
        for start, end in ((0x310, 0x3B8), (0x3B8, 0x430), (0x430, 0x464)):
            items.update((item, amount ^ (key & 0xFFFF)) for offset in range(start, end, 4)
                         for item, amount in (unpack_from("<HH", data, offset),) if item)
        return unpack_from("<I", data, 0x290)[0] ^ key, items
