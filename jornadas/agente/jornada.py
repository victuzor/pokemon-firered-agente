"""Goal-oriented preparation, progression and recovery from failed attempts."""

from .batalhas import BALL
from .campanha import Campaign
from .jornada_batalha import BRIDGE_THREATS, GYM_THREATS
from .jornada_mapa import NoPath, cell
from .navegacao import adjacent
from .sinais import Opponent

GYM = "PewterCity_Gym"
CENTERS = ("ViridianCity_PokemonCenter_1F", "PewterCity_PokemonCenter_1F",
           "Route4_PokemonCenter_1F", "CeruleanCity_PokemonCenter_1F")
MARTS = ("ViridianCity_Mart", "PewterCity_Mart", "CeruleanCity_Mart")
BROCK_SQUARE = (6, 6)
RIVAL_SQUARES = {(22, 6), (23, 6), (24, 6)}
FOSSILS = {(13, 7), (14, 7)}
EARLY = ("Route1", "Route22", "Route2", "ViridianForest")
LATE = ("Route3", "Route4", "MtMoon_1F", "MtMoon_B2F", "Route5")
FOSSIL_FLAG, BADGE = 0x232, 0x820
RIVAL_SCENE = 0x4052

# The local Pikachu variant retains Charmander's original starter slot.
RIVAL_STARTER = {1: 4, 4: 7, 7: 1, 25: 7}


class Journey(Campaign):
    def __init__(self, world, ui, signals, record, starter):
        super().__init__(world, ui, signals, record)
        self.battle = world.battles
        self.starter = starter
        self.last_loss = 0
        self.explore_visits = {}

    def service(self, candidates, point):
        def goal(scene, pos):
            return scene in candidates and pos == point
        _, (destination, _), _ = self.world.plan(goal)
        return destination

    def heal_near(self):
        scene = self.service(CENTERS, (7, 4))
        self.world.travel(scene)
        before = self.signals.party()
        self.counter(scene, {(7, 4)}, "UP")
        self.world.ready()
        after = self.signals.party()
        hp = sum(new.hp - old.hp for old, new in zip(before, after))
        if hp > 0 or any(new.status != old.status or sum(new.pp) > sum(old.pp)
                         for old, new in zip(before, after)):
            self.record("cura_confirmada", detalhe=f"{hp} HP restaurados")
        elif any(m.hp < m.max_hp for m in after):
            raise RuntimeError("A recuperação da equipe não foi concluída.")

    def restock_balls(self, amount):
        scene = self.service(MARTS, (4, 3))
        self.world.travel(scene)
        money, before = self.signals.inventory()
        price = 200
        amount = min(money // price, amount)
        if amount <= 0:
            return
        self.counter(scene, {(4, 3)}, "LEFT")
        self.ui.buy(0, amount)
        self.world.ready()
        balance, bag = self.signals.inventory()
        if (money - balance, bag.get(BALL, 0) - before.get(BALL, 0)) != (amount * price, amount):
            raise RuntimeError("A compra do plano de preparação divergiu no inventário.")
        self.record("compra_confirmada", detalhe=f"item={BALL}, quantidade={amount}, custo={money-balance}")

    def boss_membership(self, mon):
        data = self.battle.data
        scores = [data.attack_score(mon, enemy) for enemy in self.battle.threats]
        return min(scores) * .7 + sum(scores) / len(scores) * .3

    def lead(self, target_level, *, prospective):
        party = self.signals.party()
        data = self.battle.data
        def priority(mon):
            if not mon.hp:
                return -1
            score = self.boss_membership(mon)
            if prospective:
                future = data.potential(mon.species, max(mon.level, target_level), self.battle.threats)
                score += future / 290
                if self.battle.goal == "rival" and mon.species == self.starter:
                    score += .1
            return score + mon.level / 180 + mon.hp / mon.max_hp / 20

        best = max(range(len(party)), key=lambda i: priority(party[i]))
        if best and party[best].hp:
            self.ui.reorder_lead(best)
            self.world.ready()
            self.record("lider_trocado", especie=party[best].species,
                        detalhe=f"{self.battle.goal}; utilidade={priority(party[best]):.2f}")
        return self.signals.party()[0]

    def weak(self, fraction):
        team = self.signals.party()
        lead = team[0]
        return (lead.hp <= lead.max_hp * fraction or bool(lead.status)
                or sum(lead.pp) < 6 or sum(m.hp > 0 for m in team) < max(1, len(team) // 2))

    def preparation(self, goal, *, min_level, ratio):
        self.battle.goal = goal
        losses = self.battle.losses_by_goal[goal]
        base_level = min_level + 3 * losses
        money, bag = self.signals.inventory()
        if self.battle.remember_losses and len(self.battle.losses) > self.last_loss:
            self.last_loss = len(self.battle.losses)
            if any(m.hp < m.max_hp or m.status for m in self.signals.party()):
                self.heal_near()
                return False
        if self.weak(.56 if goal == "brock" else .64):
            self.heal_near()
            return False

        leader = self.lead(base_level, prospective=True)
        quality = self.boss_membership(leader)
        minimum = base_level + (2 if quality < ratio else 0)
        if leader.level >= minimum and (quality >= ratio or leader.level >= base_level + 5):
            if leader.hp < leader.max_hp or any(m.hp <= m.max_hp * .72 for m in self.signals.party()):
                self.heal_near()
                return False
            return True
        if goal == "brock" and bag.get(BALL, 0) < 2 and money >= 400 and len(self.signals.party()) < 5:
            self.restock_balls(4)
            return False

        scene, _ = self.world.locate()
        if goal == "brock":
            candidates = EARLY
            if scene in ("PewterCity", GYM, "PewterCity_PokemonCenter_1F") and quality > .20:
                candidates = ("Route2", "ViridianForest")
        elif scene in ("CeruleanCity", "CeruleanCity_PokemonCenter_1F", "CeruleanCity_Mart", "Route5"):
            candidates = ("Route4", "Route5")
        else:
            candidates = LATE[:4] if self.signals.flag(BADGE) else EARLY
        reachable = []
        for area in candidates:
            try:
                _, _, cost = self.world.plan(lambda name, pos: name == area and cell(area, pos) in "gc")
            except NoPath:
                continue
            risk = self.battle.danger[area]
            cycle = self.explore_visits.get(area, 0)
            diversity = 0
            if quality < .25 and goal == "brock":
                diversity = min(210, cycle * cycle * 4)
            reachable.append((cost + risk * 32 + diversity, area))
        if not reachable:
            raise NoPath("Não há área de treino alcançável para a equipe atual.")
        _, target = min(reachable)
        self.explore_visits[target] = self.explore_visits.get(target, 0) + 1
        self.record("preparo", detalhe=f"{goal}; treino={target}; nível={leader.level}; "
                    f"meta={minimum}; cobertura={quality:.2f}; derrotas={losses}")
        if not self.world.train(target):
            self.battle.danger[target] += 1
        return False

    def walk_until(self, goal, *, after_loss=True):
        count = len(self.battle.losses)
        return self.world.follow(goal, stop=lambda: after_loss and len(self.battle.losses) > count)

    def pick_fossil(self):
        if self.signals.flag(FOSSIL_FLAG):
            return
        for _ in range(4):
            reachable = [(adjacent(fossil, key), key) for fossil in FOSSILS for key in ("UP", "RIGHT", "DOWN", "LEFT")
                         if cell("MtMoon_B2F", adjacent(fossil, key)) != "#"]
            spots = {position for position, _ in reachable}
            if not self.walk_until(lambda scene, pos: scene == "MtMoon_B2F" and pos in spots):
                return
            _, current = self.world.locate()
            key = next(key for position, key in reachable if position == current)
            face = {"UP": "DOWN", "DOWN": "UP", "RIGHT": "LEFT", "LEFT": "RIGHT"}[key]
            self.world.face(face)
            self.ui.tap("A", 12)
            self.world.ready()
            if self.signals.flag(FOSSIL_FLAG):
                self.record("fossil_recebido")
                return
        raise RuntimeError("O evento do fóssil não foi concluído.")

    def run(self, _=None):
        self.world.ready(cancel=True)
        self.ui.speed_options()
        self.world.ready()
        self.record("opcoes_configuradas", detalhe="texto rápido, animações desligadas, estilo Set")
        self.opening()
        self.battle.threats = GYM_THREATS
        for _ in range(500):
            if self.signals.flag(BADGE):
                self.record("insignia_brock")
                break
            if not self.preparation("brock", min_level=11, ratio=.28):
                continue
            if self.walk_until(lambda scene, pos: scene == GYM and pos == BROCK_SQUARE):
                if not self.weak(.66):
                    self.world.face("UP")
                    self.ui.tap("A", 14)
                    self.world.ready()
        else:
            raise RuntimeError("Limite de decisões antes da Insígnia da Rocha.")

        self.battle.threats = (*BRIDGE_THREATS, Opponent(RIVAL_STARTER[self.starter], 18, 1))
        self.battle.goal = "rival"
        self.world.avoid.update(("CeruleanCity", point) for point in RIVAL_SQUARES)
        while not self.signals.flag(FOSSIL_FLAG):
            if self.weak(.55):
                self.heal_near()
            self.pick_fossil()
        if not self.walk_until(lambda scene, _: scene == "CeruleanCity"):
            # A defeat can send the player back to the last Center.
            self.walk_until(lambda scene, _: scene == "CeruleanCity", after_loss=False)
        self.record("chegada_cerulean")
        for _ in range(700):
            if self.signals.variable(RIVAL_SCENE) == 1 and self.battle.wins["rival"]:
                self.record("rival_ponte_derrotado")
                return
            if not self.preparation("rival", min_level=20, ratio=.28):
                continue
            self.world.avoid.difference_update(("CeruleanCity", point) for point in RIVAL_SQUARES)
            self.walk_until(lambda scene, pos: scene == "CeruleanCity" and pos in RIVAL_SQUARES
                            or self.signals.variable(RIVAL_SCENE) == 1)
            self.world.avoid.update(("CeruleanCity", point) for point in RIVAL_SQUARES)
        raise RuntimeError("Limite de decisões antes da vitória em Cerulean.")
