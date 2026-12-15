"""Cost search across map connections, ledges, doors and individual cave ladders."""
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count

from .campo import World, MAP_IDS
from .exploracao import MAPS, steps

ARROWS = {0x62: "RIGHT", 0x63: "LEFT", 0x64: "UP", 0x65: "DOWN"}
STAIRS = {0x6C: "RIGHT", 0x6D: "LEFT", 0x6E: "RIGHT", 0x6F: "LEFT"}
DOORS = {0x60, 0x69}
ON_STEP = {0x61, 0x66, 0x67, 0x6A}
PORTALS = {scene: {(p["x"], p["y"]): p for p in data["portas"]} for scene, data in MAPS.items()}


def cell(scene, point):
    x, y = point
    grid = MAPS[scene]["grade"]
    return grid[y][x] if 0 <= y < len(grid) and 0 <= x < len(grid[y]) else "#"


def warp(portal):
    if portal["dest_map"] not in MAP_IDS:
        return None
    scene = MAP_IDS[portal["dest_map"]]
    index = int(portal["dest_warp_id"])
    if not 0 <= index < len(MAPS[scene]["portas"]):
        return None
    dest = MAPS[scene]["portas"][index]
    x, y = dest["x"], dest["y"]
    if dest["comportamento"] in DOORS:
        y += 1
    return scene, (x, y)


@lru_cache(maxsize=None)
def edges(scene, position):
    portal = PORTALS[scene].get(position)
    grid = MAPS[scene]["grade"]
    result = {}
    if portal:
        code = portal["comportamento"]
        direction = ARROWS.get(code) or STAIRS.get(code)
        if direction:
            dest = warp(portal)
            if dest:
                result[direction] = (dest, 2)
    for key, near, _ in steps(scene, position, set(), avoid_grass=False):
        if key in result:
            continue
        portal = PORTALS[scene].get(near)
        if portal and portal["comportamento"] in ON_STEP | DOORS:
            dest = warp(portal)
            if dest:
                result[key] = (dest, 2)
        else:
            result[key] = ((scene, near), 5 if cell(scene, near) in "gc" else 1)
    _, y = position
    x, _ = position
    above = PORTALS[scene].get((x, y-1))
    if above and above["comportamento"] in DOORS and warp(above):
        result["UP"] = (warp(above), 2)
    for link in MAPS[scene]["ligacoes"]:
        other = MAP_IDS.get(link["map"])
        if other is None:
            continue
        key = link["direction"].upper()
        offset = link["offset"]
        dest_grid = MAPS[other]["grade"]
        if key == "UP" and y == 0:
            dest = (x - offset, len(dest_grid)-1)
        elif key == "DOWN" and y == len(grid)-1:
            dest = (x - offset, 0)
        elif key == "LEFT" and x == 0:
            dest = (len(dest_grid[0])-1, y-offset)
        elif key == "RIGHT" and x == len(grid[0])-1:
            dest = (0, y-offset)
        else:
            continue
        if cell(other, dest) != "#":
            result[key] = ((other, dest), 2)
    return tuple((key, dest, cost) for key, (dest, cost) in result.items())


class NoPath(RuntimeError):
    pass


def search(start, goal, blocked, avoid, goal_cost=None):
    order = count()
    queue = [(0, next(order), start)]
    best, prior = {start: 0}, {}
    selected = None
    limit = float("inf")
    while queue:
        cost, _, node = heappop(queue)
        if cost != best[node]:
            continue
        if cost >= limit:
            break
        if goal(*node):
            score = cost + (goal_cost(node) if goal_cost else 0)
            if score < limit:
                selected, limit = node, score
            if not goal_cost:
                break
        for key, dest, weight in edges(*node):
            if (node, key) in blocked or dest in avoid:
                continue
            updated = cost + weight
            if updated < best.get(dest, float("inf")):
                best[dest] = updated
                prior[dest] = (node, key)
                heappush(queue, (updated, next(order), dest))
    if selected is None:
        raise NoPath(f"Sem percurso disponível a partir de {start}.")
    node, path = selected, []
    while node != start:
        previous, direction = prior[node]
        path.append((previous, direction, node))
        node = previous
    return path[::-1], selected, limit


class JourneyWorld(World):
    def __init__(self, *values):
        super().__init__(*values)
        self.blocked = set()
        self.avoid = set()

    def plan(self, goal):
        return search(self.locate(), goal, self.blocked, self.avoid)

    def follow(self, goal, *, stop=None):
        for _ in range(70):
            if stop is not None and stop():
                return False
            path, _, _ = self.plan(goal)
            if not path:
                return True
            for source, key, expected in path:
                if stop is not None and stop():
                    return False
                if self.locate() != source:
                    break
                if not self.move(key):
                    self.blocked.add((source, key))
                    self.record("replanejamento", detalhe=f"{source} {key}")
                    break
                if self.locate() != expected:
                    break
        raise NoPath(f"Limite de replanejamentos em {self.locate()}.")

    def travel(self, goal):
        self.follow(lambda scene, pos: scene == goal)

    def reach(self, scene, goals, **kwargs):
        return self.follow(lambda here, pos: here == scene and pos in goals)

    def train(self, area):
        before = self.battles.wild
        deaths = len(self.battles.losses)
        def lim():
            return self.battles.wild > before or len(self.battles.losses) > deaths

        existing = self.locate()
        self.visits[existing] += 1
        def habitat(scene, place):
            return (scene, place) != existing and scene == area and cell(scene, place) in "gc"

        try:
            _, (target, point), score = search(
                existing, habitat, self.blocked, self.avoid, lambda node: 6 * self.visits[node])
            self.record("explorar", detalhe=f"{target} {point}; custo={score}")
            self.follow(lambda scene, pos: (scene, pos) == (target, point), stop=lim)
        except NoPath:
            self.record("area_reavaliada", detalhe=f"{area}: os destinos de exploração ficaram bloqueados")
            return False
        return True
