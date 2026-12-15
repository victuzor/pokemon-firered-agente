"""Utility policy for real, single-battle FireRed interfaces."""

from .sinais import ACTION, MOVE, PARTY

BALL, POTION = 4, 13
OUTCOMES = {1: "vitoria", 2: "derrota", 3: "empate", 4: "fuga", 6: "adversario_fugiu", 7: "captura"}


class BattleData:
    def __init__(self, rom):
        self.rom = rom.read_bytes()
        chart = iter(self.rom[0x24F050:0x24F050 + 1024])
        self.chart = {}
        for attack, defense, value in zip(chart, chart, chart):
            if attack == 255:
                break
            if attack != 254:
                self.chart[attack, defense] = value / 10

    def types(self, species):
        offset = 0x254784 + species * 28 + 6
        return frozenset(self.rom[offset:offset+2])

    def move(self, identifier):
        offset = 0x250C04 + identifier * 12
        return tuple(self.rom[offset + 1:offset + 5])

    def effect(self, kind, target):
        score = 1.0
        for defensive in self.types(target):
            score *= self.chart.get((kind, defensive), 1)
        return score

    def damage(self, attacker, opponent, identifier):
        power, kind, accuracy, _ = self.move(identifier)
        if not power:
            return 0.0
        # A rough early-game estimate with equal attack and defense.
        value = (2 * attacker.level / 5 + 2) * power / 50 + 2
        bonus = 1.5 if kind in self.types(attacker.species) else 1
        return value * bonus * self.effect(kind, opponent.species) * (accuracy or 100) / 100

    def attacks(self, attacker, opponent):
        return [(self.damage(attacker, opponent, move), slot)
                for slot, (move, pp) in enumerate(zip(attacker.moves, attacker.pp)) if move and pp]


class Battles:
    progress_key = "B"
    recover_battle_ui = False

    def __init__(self, ui, signals, data, record):
        self.ui = ui
        self.signals = signals
        self.data = data
        self.record = record
        self.wild = 0

    def decide(self, party, active, enemy, trainer, balls, switched, slot):
        powers = self.data.attacks(active, enemy)
        estimated_hp = enemy.health * (10 + enemy.level * 1.9)
        duplicates = {mon.species for mon in party}
        coverage = set().union(*(self.data.types(mon.species) for mon in party))
        novelty = len(self.data.types(enemy.species) - coverage)
        viable = [(power, index) for power, index in powers if power > 0]
        if not trainer and balls and enemy.species not in duplicates and len(party) < 6:
            # Scarce resources favor gaps in type coverage and lower opponent HP.
            need = max(0, 3 - len(party))
            capture = 6 * need + 4 * novelty + 10 * (1 - enemy.health)
            weakest = min((power for power, _ in viable), default=100)
            risk = weakest >= estimated_hp * .82
            if capture >= 9 and (enemy.health <= .63 or risk or active.hp <= active.max_hp * .42):
                return "capturar", BALL, f"novos_tipos={novelty}; hp_alvo={enemy.health:.2f}"
            if capture >= 9 and viable:
                gentle = [(power, index) for power, index in viable if power < estimated_hp * .82]
                if gentle:
                    return "lutar", max(gentle)[1], "enfraquecer para captura"

        if not switched:
            alternatives = []
            for index, mon in enumerate(party):
                if index == slot or not mon.hp or not any(p > 0 for p, _ in self.data.attacks(mon, enemy)):
                    continue
                full = mon.hp / mon.max_hp
                safe = not trainer and enemy.level <= mon.level + 1 and full >= .65
                urgency = active.hp / active.max_hp <= .55 and full > active.hp / active.max_hp
                growth = safe and enemy.health < .9 and mon.level + 1 < active.level
                if urgency or growth:
                    alternatives.append((full + .08 * mon.level, index, "preservar HP" if urgency else "treinar reserva"))
            if alternatives:
                _, index, reason = max(alternatives)
                return "trocar", index, reason

        if not viable and not trainer:
            return "fugir", None, "sem golpe com dano e PP"
        return "lutar", max(powers, default=(0, 0))[1], "dano esperado"

    def choose(self, party, active, enemy, trainer, bag, switched, slot):
        return self.decide(party, active, enemy, trainer, bag.get(BALL, 0), switched, slot)

    def available(self, active):
        return active

    def reserve(self, reserves, cursor, enemy):
        return cursor if cursor in reserves else reserves[0]

    def handle_prompt(self):
        return False

    def select_menu_action(self, menu, option):
        for _ in range(4):
            self.ui.grid_cursor(self.signals.cursor(menu), option)
            if self.signals.cursor(menu) == option:
                self.ui.tap("A")
                if self.signals.battle_menu() != menu:
                    return
            self.ui.press(None, 12)
        raise RuntimeError(f"O menu de batalha não confirmou a seleção {option}.")

    def wait_for_move(self, active):
        try:
            self.ui.until(lambda: self.signals.battle_menu() == MOVE or self.signals.battle_menu() == 0
                          and not any(active.pp), "seleção de golpe", attempts=75)
        except RuntimeError:
            # The game can resolve the turn without opening the move menu.
            if self.recover_battle_ui and (not self.signals.in_battle()
                                          or not self.signals.active().hp
                                          or not self.signals.opponent().health):
                return False
            raise
        return True

    def play(self):
        start_size = len(self.signals.party())
        trainer = self.signals.trainer_battle()
        special = self.signals.special_battle()
        enemy_id = None
        pending = None
        switched = False
        replacement_answered = False
        for _ in range(2800):
            if not self.signals.in_battle():
                break
            menu = self.signals.battle_menu()
            if pending is not None and self.signals.active().species == pending:
                self.record("troca_confirmada", especie=pending)
                pending = None
            if special:
                self.ui.tap("A", 10)
            elif menu == ACTION:
                active = self.available(self.signals.active())
                enemy = self.signals.opponent()
                party = self.signals.party()
                active_slot = self.signals.active_slot()
                if enemy_id is None:
                    enemy_id = enemy.species
                    self.record("batalha_iniciada", especie=enemy_id, alvo_nivel=enemy.level,
                                detalhe="treinador" if trainer else "selvagem")
                _, bag = self.signals.inventory()
                action, option, reason = self.choose(party, active, enemy, trainer, bag, switched, active_slot)
                if action in ("capturar", "trocar", "fugir"):
                    self.record(action, especie=enemy.species, alvo_nivel=enemy.level, detalhe=reason)
                index = {"lutar": 0, "capturar": 1, "trocar": 2, "fugir": 3}[action]
                self.select_menu_action(ACTION, index)
                if action == "trocar":
                    pending = party[option].species
                    self.ui.battle_party(option)
                    switched = True
                elif action == "capturar":
                    self.ui.battle_bag(option)
                    self.ui.until(lambda: self.signals.inventory()[1].get(BALL, 0) < bag.get(BALL, 0),
                                  "consumo da Pokébola", attempts=100)
                    self.record("arremesso_confirmado", especie=enemy.species, alvo_nivel=enemy.level)
                elif action == "lutar":
                    if not self.wait_for_move(active):
                        continue
                    if self.signals.battle_menu() == MOVE:
                        self.select_menu_action(MOVE, option)
                    self.record("golpe", especie=enemy.species, alvo_nivel=enemy.level,
                                detalhe=f"{active.moves[option]} ({reason})")
            elif self.signals.wild_replacement_prompt():
                enemy = self.signals.opponent()
                reserve = any(mon.hp > mon.max_hp * .30 and any(
                    power > 0 for power, _ in self.data.attacks(mon, enemy))
                    for mon in self.signals.party())
                if not replacement_answered:
                    self.record("apos_desmaio", especie=enemy.species,
                                detalhe="continuar com reserva" if reserve else "tentar fuga")
                    replacement_answered = True
                self.ui.tap("A" if reserve else "B", 11)
            elif PARTY in self.signals.tasks():
                if self.recover_battle_ui and self.signals.active().hp:
                    if pending is not None:
                        self.record("troca_recusada", especie=pending)
                        pending = None
                    self.ui.tap("B", 11)
                    continue
                replacement_answered = False
                cursor = self.signals.party_cursor()
                reserves = [i for i, mon in enumerate(self.signals.party()) if mon.hp]
                if not reserves:
                    raise RuntimeError("O jogo abriu o menu de equipe sem reserva utilizável.")
                self.ui.battle_party(self.reserve(reserves, cursor, self.signals.opponent()))
                self.record("substituicao_obrigatoria", detalhe="após desmaio")
            elif not self.handle_prompt():
                replacement_answered = False
                self.ui.tap(self.progress_key, 11)
        else:
            raise RuntimeError("Limite de quadros durante uma batalha.")
        outcome = OUTCOMES.get(self.signals.outcome(), str(self.signals.outcome()))
        if not special:
            self.wild += not trainer
            self.record("batalha_encerrada", especie=enemy_id, detalhe=outcome)
            if len(self.signals.party()) > start_size and outcome == "captura":
                self.record("captura_confirmada", especie=self.signals.party()[-1].species)
            if pending is not None and self.signals.active().species == pending:
                self.record("troca_confirmada", especie=pending)
        return outcome
