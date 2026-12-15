"""Wait for supported FireRed UI states and operate them through the controller."""

from .sinais import BAG, BAG_ACTION, OPTIONS, PARTY, PARTY_ACTION, SHOP, SHOP_CONFIRM, SHOP_LIST, SHOP_QUANTITY, START_MENU

BAG_OPENING = 0x08108CFD


class Interface:
    def __init__(self, press, signals):
        self.press = press
        self.signals = signals

    def tap(self, key, wait=8):
        self.press(key, 1)
        self.press(None, wait)

    def until(self, condition, description, *, advance=None, attempts=180):
        for _ in range(attempts):
            if condition():
                return
            if advance is None:
                self.press(None, 12)
            else:
                self.tap(advance, 11)
        raise RuntimeError(f"A interface não chegou a {description}.")

    def task(self, identifier, *, advance=None, attempts=160):
        self.until(lambda: identifier in self.signals.tasks(), f"menu {identifier:#x}",
                   advance=advance, attempts=attempts)

    def grid_cursor(self, current, desired):
        if current & 1 != desired & 1:
            self.tap("RIGHT" if desired & 1 else "LEFT", 5)
        if current & 2 != desired & 2:
            self.tap("DOWN" if desired & 2 else "UP", 5)

    def select_list(self, cursor, index, *, maximum=16):
        for _ in range(maximum):
            current = cursor()
            if current == index:
                return
            self.tap("DOWN" if current < index else "UP", 8)
        raise RuntimeError(f"Não foi possível selecionar a posição {index} da lista.")

    def battle_bag(self, item):
        self.until(lambda: BAG in self.signals.tasks() and BAG_OPENING not in self.signals.tasks(),
                   "mochila aberta")
        target_pocket = 2 if item == 4 else 0
        for _ in range(7):
            pocket, _ = self.signals.bag_cursor()
            if pocket == target_pocket:
                break
            self.tap("RIGHT" if pocket < target_pocket else "LEFT", 42)
            self.task(BAG)
        else:
            raise RuntimeError("Bolso da mochila indisponível.")
        _, bag = self.signals.inventory()
        indices = [identifier for identifier in bag if (1 <= identifier <= 12) == (target_pocket == 2)
                   and (target_pocket == 2 or identifier < 259)]
        if item not in indices:
            raise RuntimeError(f"Item {item} ausente da mochila.")
        self.select_list(lambda: self.signals.bag_cursor()[1], indices.index(item))
        self.tap("A")
        self.task(BAG_ACTION, advance="A")
        self.tap("A", 35)

    def battle_party(self, slot):
        self.task(PARTY, advance="A")
        if self.signals.party_cursor() >= 6:
            self.tap("UP")
        self.select_list(self.signals.party_cursor, slot)
        self.tap("A")
        self.task(PARTY_ACTION)
        self.tap("A", 40)

    def buy(self, row, quantity):
        self.task(SHOP, advance=None)
        self.tap("A")
        self.task(SHOP_LIST)
        self.select_list(self.signals.shop_row, row)
        self.tap("A")
        self.task(SHOP_QUANTITY, advance="A")
        for _ in range(quantity - 1):
            self.tap("UP", 6)
        data = self.signals.tasks().get(SHOP_QUANTITY)
        if data is None or data[1] != quantity:
            raise RuntimeError("A loja não confirmou a quantidade selecionada.")
        self.tap("A")
        self.task(SHOP_CONFIRM, advance="A")
        self.tap("A")
        self.task(SHOP_LIST, advance="A")
        self.tap("B")
        self.task(SHOP)
        self.tap("B")

    def start_option(self, option):
        self.tap("START", 16)
        self.task(START_MENU)
        self.select_list(self.signals.start_cursor, self.signals.start_index(option))
        self.tap("A", 35)

    def speed_options(self):
        self.start_option(5)
        self.task(OPTIONS)
        self.press(None, 30)
        for index, value in enumerate((2, 1, 1)):
            if index:
                self.tap("DOWN", 6)
            for _ in range(3):
                if self.signals.option_settings()[index] == value:
                    break
                self.tap("RIGHT", 6)
            if self.signals.option_settings()[index] != value:
                raise RuntimeError("O menu não aplicou a opção esperada.")
        self.tap("B", 50)
        self.until(self.signals.field_ready, "campo após as opções", advance="B", attempts=140)
        if self.signals.option_bytes() & 0x607 != 0x602:
            raise RuntimeError("As opções do ensaio não foram mantidas pelo jogo.")

    def reorder_lead(self, index):
        before = self.signals.party()
        self.start_option(1)
        self.task(PARTY)
        self.press(None, 20)
        if self.signals.party_cursor() >= 6:
            self.tap("UP")
        self.select_list(self.signals.party_cursor, index)
        self.tap("A")
        self.task(PARTY_ACTION)
        self.tap("DOWN", 5)
        self.tap("A")
        self.task(PARTY)
        self.select_list(self.signals.swap_cursor, 0)
        self.tap("A", 45)
        self.task(PARTY)
        if self.signals.party()[0].species != before[index].species:
            raise RuntimeError("O menu não confirmou a troca da posição inicial da equipe.")
        self.tap("B", 55)
        self.until(self.signals.field_ready, "campo após a reorganização", advance="B", attempts=120)
