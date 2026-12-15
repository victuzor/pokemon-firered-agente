"""Sprint 2 field objectives selected from quest, health, supplies, and exploration."""

from .batalhas import BALL, POTION

LAB = "PalletTown_ProfessorOaksLab"
MART = "ViridianCity_Mart"
CENTER = "ViridianCity_PokemonCenter_1F"
AREAS = ("Route1", "Route22", "Route2")
PARCEL = 349


class Campaign:
    def __init__(self, world, ui, signals, record):
        self.world = world
        self.ui = ui
        self.signals = signals
        self.record = record

    def counter(self, scene, positions, facing):
        self.world.travel(scene)
        if not self.world.reach(scene, set(positions)):
            raise RuntimeError(f"O agente saiu de {scene} antes de chegar ao balcão.")
        self.world.face(facing)
        self.ui.tap("A", 12)

    def take_parcel(self):
        self.world.travel(MART)
        # The original shop may hand over the parcel at the door.
        self.world.ready()
        if not self.signals.inventory()[1].get(PARCEL):
            self.counter(MART, {(4, 3)}, "LEFT")
            self.world.ready()
        if not self.signals.inventory()[1].get(PARCEL):
            raise RuntimeError("A loja não entregou a encomenda.")
        self.record("encomenda_recebida")

    def deliver_parcel(self):
        self.counter(LAB, {(6, 4)}, "UP")
        self.world.ready()
        if not self.signals.has_pokedex() or self.signals.inventory()[1].get(PARCEL):
            raise RuntimeError("Carvalho não registrou a entrega da encomenda.")
        self.record("pokedex_recebida")

    def heal(self):
        self.world.travel(CENTER)
        before = self.signals.party()
        self.counter(CENTER, {(7, 4)}, "UP")
        self.world.ready()
        after = self.signals.party()
        recovered = sum(new.hp - old.hp for old, new in zip(before, after))
        if recovered > 0 or any(sum(new.pp) > sum(old.pp) or old.status != new.status
                                for old, new in zip(before, after)):
            self.record("cura_confirmada", detalhe=f"{recovered} HP restaurados")
        elif any(mon.hp < mon.max_hp for mon in after):
            raise RuntimeError("O Centro Pokémon não completou a recuperação.")

    def buy(self, item, row, amount, price):
        self.world.travel(MART)
        money, before = self.signals.inventory()
        amount = min(amount, money // price)
        if amount <= 0:
            return
        self.counter(MART, {(4, 3)}, "LEFT")
        self.ui.buy(row, amount)
        self.world.ready()
        balance, after = self.signals.inventory()
        actual = after.get(item, 0) - before.get(item, 0)
        if actual != amount or money - balance != price * amount:
            raise RuntimeError(f"Compra divergente para o item {item}.")
        self.record("compra_confirmada", detalhe=f"item={item}, quantidade={amount}, custo={money-balance}")

    def opening(self):
        self.world.ready(cancel=True)
        self.world.travel("PalletTown")
        for _ in range(12):
            if self.signals.has_pokedex():
                break
            if self.signals.inventory()[1].get(PARCEL):
                self.deliver_parcel()
            else:
                self.take_parcel()
        else:
            raise RuntimeError("A progressão inicial não chegou à Pokédex.")

    def run(self, encounters):
        self.opening()
        initial = self.world.battles.wild
        for _ in range(encounters * 4):
            if self.world.battles.wild - initial >= encounters:
                return
            party = self.signals.party()
            money, bag = self.signals.inventory()
            if (min(mon.hp / mon.max_hp for mon in party) <= .62 or any(mon.status for mon in party)
                    or all(not sum(mon.pp) for mon in party)):
                self.heal()
            elif bag.get(POTION, 0) < 1 and money >= 300:
                self.buy(POTION, 1, 2 if money > 1500 else 1, 300)
            elif bag.get(BALL, 0) < 2 and len(party) < 3 and money >= 200:
                self.buy(BALL, 0, 3 if money >= 800 else 1, 200)
            else:
                self.world.grass(AREAS)
        raise RuntimeError("Limite de decisões de exploração antes dos encontros previstos.")
