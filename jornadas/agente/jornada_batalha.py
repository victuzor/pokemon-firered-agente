"""Policy with battle context and memory of unsuccessful plans."""

from collections import Counter
from dataclasses import replace
from functools import lru_cache
from struct import unpack_from

from .batalhas import BALL, BattleData, Battles
from .exploracao import MAP_NAMES
from .sinais import Opponent

BROCK = 414
RIVAL = {332, 333, 334}
GYM_THREATS = (Opponent(74, 12, 1), Opponent(95, 14, 1))
BRIDGE_THREATS = (Opponent(17, 17, 1), Opponent(19, 15, 1), Opponent(63, 16, 1))
SPECIAL_POWER = {67: 65, 222: 60}
SELF_KO = {120, 153}


class TacticalData(BattleData):
    def attacks(self, attacker, opponent):
        choices = super().attacks(attacker, opponent)
        sustainable = [(damage, slot) for damage, slot in choices if attacker.moves[slot] not in SELF_KO]
        return sustainable or choices

    def stats(self, species):
        offset = 0x254784 + 28 * species
        return self.rom[offset:offset + 6]

    def damage(self, attacker, opponent, identifier):
        power, kind, accuracy, _ = self.move(identifier)
        power = SPECIAL_POWER.get(identifier, power)
        if not power:
            return 0.0
        off, defense = (4, 5) if kind >= 10 else (1, 2)
        base_attack = self.stats(attacker.species)[off]
        base_defense = self.stats(opponent.species)[defense]
        atk = 5 + (2 * base_attack + 15) * attacker.level / 100
        guard = 5 + (2 * base_defense + 15) * opponent.level / 100
        stab = 1.5 if kind in self.types(attacker.species) else 1
        return ((2 * attacker.level / 5 + 2) * power * atk / guard / 50 + 2
                ) * stab * self.effect(kind, opponent.species) * (accuracy or 100) / 100

    def hp_estimate(self, species, level):
        return 10 + level + (self.stats(species)[0] * 2 + 15) * level / 100

    @lru_cache(maxsize=None)
    def learnset(self, species):
        offset = unpack_from("<I", self.rom, 0x25D7B4 + species * 4)[0] - 0x08000000
        learned = []
        for i in range(0, 94, 2):
            value = unpack_from("<H", self.rom, offset + i)[0]
            if value == 0xFFFF:
                break
            learned.append((value >> 9, value & 511))
        return tuple(learned)

    def potential(self, species, level, threats):
        learned = [move for at, move in self.learnset(species) if at <= level + 3 and move not in SELF_KO]
        return sum(max((self.effect(self.move(move)[1], enemy.species) *
                        (self.move(move)[0] if move not in SPECIAL_POWER else SPECIAL_POWER[move])
                        for move in learned), default=0) for enemy in threats) / len(threats)

    def attack_score(self, mon, enemy):
        value = max((d for d, _ in self.attacks(mon, enemy)), default=0)
        return value / self.hp_estimate(enemy.species, enemy.level)


class Tactics(Battles):
    progress_key = "A"
    recover_battle_ui = True

    def __init__(self, *args, remember_losses=True):
        super().__init__(*args)
        self.remember_losses = remember_losses
        self.losses = []
        self.losses_by_goal = Counter()
        self.danger = Counter()
        self.threats = GYM_THREATS
        self.goal = "brock"
        self.last_enemy = None
        self.wins = Counter()

    def play(self):
        trainer = self.signals.trainer_id()
        map_pos = self.signals.position()
        scene = MAP_NAMES.get(map_pos[2:], str(map_pos[2:]))
        key = "brock" if trainer == BROCK else "rival" if trainer in RIVAL else None
        if key:
            self.record("chefe_inicio", detalhe=f"{key}; treinador={trainer}")
        self.last_enemy = None
        outcome = super().play()
        if outcome == "derrota":
            self.losses.append((self.goal, trainer, scene))
            if not self.remember_losses:
                return outcome
            self.danger[scene] += 1
            if key:
                self.losses_by_goal[key] += 1
                if key == "rival" and self.last_enemy and self.last_enemy.species not in {e.species for e in self.threats}:
                    self.threats = (*self.threats, replace(self.last_enemy, health=1))
            self.record("adaptacao", especie=self.last_enemy.species if self.last_enemy else None,
                        detalhe=f"{key or scene}: curar, penalizar risco e reavaliar líder"
                                + ("; elevar preparo antes da revanche" if key else ""))
        elif outcome == "vitoria" and key:
            self.wins[key] += 1
            self.record("chefe_vitoria", detalhe=f"{key}; treinador={trainer}")
        return outcome

    def choose(self, party, active, enemy, trainer, bag, switched, slot):
        self.last_enemy = enemy
        available = self.data.attacks(active, enemy)
        value, attack = max(available, default=(0, 0))
        health = active.hp / active.max_hp if active.max_hp else 0
        needed = enemy.health * self.data.hp_estimate(enemy.species, enemy.level)
        alternatives = [(self.data.attack_score(mon, enemy) * (.45 + .55 * mon.hp / mon.max_hp), i)
                        for i, mon in enumerate(party) if i != slot and mon.hp and mon.max_hp]
        second, new_slot = max(alternatives, default=(0, 0))
        own_score = self.data.attack_score(active, enemy) * (.45 + .55 * health)
        if not trainer and bag.get(BALL) and len(party) < 6 and enemy.species not in {m.species for m in party}:
            bonus = self.data.potential(enemy.species, enemy.level + 4, self.threats)
            best = max(self.data.potential(m.species, m.level + 2, self.threats) for m in party)
            useful = len(party) == 1 or bonus >= max(32, best * .70) or len(party) < 3 and bonus > 15
            if useful and (health > .20 or len(party) == 1):
                if enemy.health <= .55 or max((d for d, _ in available if d > 0), default=needed) >= needed * .85:
                    return "capturar", BALL, f"cobertura={bonus:.0f}; hp_alvo={enemy.health:.2f}"
                return "lutar", attack, "reduzir HP para captura"
        if value < needed * .85:
            if not switched and second > max(.075, own_score * (1.20 if trainer else 1.65)) and (
                    health < .5 or trainer or not value):
                return "trocar", new_slot, "preservar equipe e aproveitar cobertura"
        if not trainer and (not value or health < .24 and not second):
            return "fugir", None, "risco de nocaute ou imunidade"
        return "lutar", attack, "dano estimado por tipo, nível e PP"

    def available(self, active):
        disabled = self.signals.disabled_move()
        if not disabled:
            return active
        return replace(active, pp=tuple(pp if move != disabled else 0
                                        for move, pp in zip(active.moves, active.pp)))

    def reserve(self, reserves, cursor, enemy):
        party = self.signals.party()
        return max(reserves, key=lambda i: (self.data.attack_score(party[i], enemy) *
                                               (party[i].hp / party[i].max_hp), party[i].level))

    def handle_prompt(self):
        if self.signals.evolution():
            self.ui.tap("A", 12)
            return True
        script = self.signals.battle_script()
        if script == 0x081D8A3B:
            self.ui.tap("A", 12)
            return True
        if script != 0x081D8A2C:
            return False
        move = self.signals.move_to_learn()
        party = self.signals.party()
        mon = next((m for m in party if (m.level, move) in self.data.learnset(m.species)), party[0])
        def value(identifier):
            power, kind, _, _ = self.data.move(identifier)
            power = SPECIAL_POWER.get(identifier, power)
            return power * (1.25 if kind in self.data.types(mon.species) else 1) * (
                0.5 + sum(self.data.effect(kind, m.species) for m in self.threats) / len(self.threats))

        worst = min(range(4), key=lambda i: value(mon.moves[i]))
        if value(move) <= value(mon.moves[worst]) + 4:
            self.ui.tap("B", 12)
            return True
        self.ui.tap("A", 11)
        self.ui.task(0x081393D5, advance="A")
        self.ui.press(None, 20)
        self.ui.select_list(self.signals.forget_cursor, worst)
        self.ui.tap("A", 38)
        self.ui.until(lambda: any(move in m.moves for m in self.signals.party()),
                      "aprendizado do golpe", advance="A", attempts=110)
        self.record("golpe_aprendido", especie=mon.species, detalhe=f"golpe={move}; posição={worst}")
        return True
