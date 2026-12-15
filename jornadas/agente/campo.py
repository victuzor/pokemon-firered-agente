"""Field control through real directional inputs and contextual interactions."""

from collections import Counter, deque

from .exploracao import MAPS, MAP_NAMES, boundary, reachable, toward
from .inicial import has_dialog
from .navegacao import adjacent

MAP_IDS = {data["id"]: name for name, data in MAPS.items()}
DOOR_DIRECTIONS = {0x65: "DOWN", 0x64: "UP", 0x62: "RIGHT", 0x63: "LEFT"}


def connections(scene):
    data = MAPS[scene]
    for link in data["ligacoes"]:
        if link["map"] in MAP_IDS:
            yield MAP_IDS[link["map"]], link
    for door in data["portas"]:
        if door["dest_map"] in MAP_IDS and door["comportamento"] in (0x69, *DOOR_DIRECTIONS):
            yield MAP_IDS[door["dest_map"]], door


def next_link(start, goal, excluded):
    pending = deque([(start, None)])
    visited = {start}
    while pending:
        scene, first = pending.popleft()
        if scene == goal:
            return first
        for other, link in connections(scene):
            if other not in visited and (scene, other) not in excluded:
                visited.add(other)
                pending.append((other, first or (other, link)))
    raise RuntimeError(f"Não há ligação navegável entre {start} e {goal}.")


class World:
    def __init__(self, ui, signals, screen, battles, record):
        self.ui = ui
        self.signals = signals
        self.screen = screen
        self.battles = battles
        self.record = record
        self.visits = Counter()
        self.areas = Counter()
        self.seen_scenes = set()

    def locate(self):
        x, y, group, number = self.signals.position()
        scene = MAP_NAMES.get((group, number))
        if scene is None:
            raise RuntimeError(f"Mapa fora da área da Sprint 2: {group}, {number}.")
        return scene, (x, y)

    def ready(self, *, cancel=False):
        for _ in range(680):
            if self.signals.in_battle():
                self.battles.play()
            elif self.signals.field_ready():
                return
            elif self.signals.overworld() or self.signals.evolution() or has_dialog(self.screen()):
                self.ui.tap("B" if cancel else "A", 11)
            else:
                self.ui.press(None, 12)
        raise RuntimeError("O jogo não devolveu o controle de campo.")

    def move(self, direction):
        before = self.locate()
        for _ in range(2):
            self.ui.tap(direction, 34)
            self.ready()
            now = self.locate()
            if now != before:
                self.visits[now] += 1
                self.record("passo_campo", detalhe=direction)
                new_scene = now[0]
                if new_scene != before[0]:
                    self.record("transicao", detalhe=f"{before[0]} -> {new_scene}")
                if new_scene not in self.seen_scenes:
                    self.seen_scenes.add(new_scene)
                    self.record("mapa_visitado", detalhe=new_scene)
                return True
        return False

    def reach(self, scene, goals, *, avoid_grass=True, max_steps=220):
        blocked = set()
        for _ in range(max_steps):
            current, start = self.locate()
            if current != scene:
                return False
            targets = goals - {cell for cell in goals if cell != start and not self.inside(scene, cell)}
            _, key = toward(scene, start, targets, blocked, avoid_grass=avoid_grass)
            if key is None:
                return True
            if not self.move(key):
                blocked.add((start, key))
                self.record("replanejamento", detalhe=f"{scene} {start} {key}")
        raise RuntimeError(f"Limite de passos no mapa {scene}.")

    @staticmethod
    def inside(scene, cell):
        x, y = cell
        grid = MAPS[scene]["grade"]
        return 0 <= y < len(grid) and 0 <= x < len(grid[y]) and grid[y][x] != "#"

    def travel(self, goal):
        excluded = set()
        for _ in range(24):
            current, old_pos = self.locate()
            if current == goal:
                return
            destination, link = next_link(current, goal, excluded)
            if "direction" in link:
                heading = link["direction"].upper()
                possible = boundary(current, heading, destination, link["offset"])
            else:
                x, y = link["x"], link["y"]
                behavior = link["comportamento"]
                heading = "UP" if behavior == 0x69 else DOOR_DIRECTIONS[behavior]
                possible = {(x, y+1) if behavior == 0x69 else (x, y)}
            try:
                if self.reach(current, possible):
                    self.move(heading)
            except RuntimeError:
                if self.locate() == (current, old_pos):
                    raise
                if self.locate()[0] != current:
                    continue
                raise
            if self.locate()[0] == current:
                excluded.add((current, destination))
        raise RuntimeError(f"Limite de transições até {goal}.")

    def face(self, direction):
        if self.signals.facing() != direction:
            self.ui.tap(direction, 12)
        # During interaction the direction is also enforced by the counter tile.

    def grass(self, areas):
        scene, _ = self.locate()

        def area_score(area):
            if area == scene:
                travel = 0
            else:
                link = next_link(scene, area, set())
                travel = 2 if link[0] == area else 5
            return 6 - travel - 3 * self.areas[area]

        area = max(areas, key=area_score)
        self.areas[area] += 1
        self.record("explorar", detalhe=f"{area}; utilidade={area_score(area) + 3:.1f}")
        first_battle = self.battles.wild
        self.travel(area)
        if self.locate()[0] != area:
            return
        blocked = set()
        for _ in range(34):
            now, pos = self.locate()
            if now != area or self.battles.wild > first_battle:
                return
            choices = [(12 - cost - 2.5 * self.visits[(now, cell)], key)
                       for cell, key, cost in reachable(now, pos, blocked, avoid_grass=False)
                       if key and MAPS[now]["grade"][cell[1]][cell[0]] == "g"]
            if not choices:
                return
            _, key = max(choices, key=lambda row: row[0])
            if not self.move(key):
                blocked.add((pos, key))
