"""Search through available tiles and replan when the game blocks a move."""

from heapq import heappop, heappush
from itertools import count
import json
from pathlib import Path

from .navegacao import DIRECTIONS, adjacent

MAPS = json.loads(Path(__file__).with_name("mundo.json").read_text(encoding="utf-8"))
MAP_NAMES = {tuple(info["mapa"]): name for name, info in MAPS.items()}
OPPOSITE = {"UP": "v", "DOWN": "^", "LEFT": ">", "RIGHT": "<"}
LEDGES = {"UP": "^", "DOWN": "v", "LEFT": "<", "RIGHT": ">"}


def steps(scene, position, blocked, *, avoid_grass):
    grid = MAPS[scene]["grade"]
    for key in DIRECTIONS:
        near = adjacent(position, key)
        x, y = near
        if not (0 <= y < len(grid) and 0 <= x < len(grid[y])):
            continue
        tile = grid[y][x]
        if tile in "#^v<>":
            if tile != LEDGES[key]:
                continue
            x, y = adjacent(near, key)
            if not (0 <= y < len(grid) and 0 <= x < len(grid[y])) or grid[y][x] == "#":
                continue
        elif grid[position[1]][position[0]] == OPPOSITE[key]:
            continue
        if (position, key) not in blocked:
            yield key, (x, y), 6 if avoid_grass and tile == "g" else 1


def reachable(scene, start, blocked, *, avoid_grass=True):
    serial = count()
    heap = [(0, next(serial), start, None)]
    best = {start: 0}
    while heap:
        cost, _, position, first = heappop(heap)
        if cost != best[position]:
            continue
        yield position, first, cost
        for key, cell, delta in steps(scene, position, blocked, avoid_grass=avoid_grass):
            value = cost + delta
            if value < best.get(cell, float("inf")):
                best[cell] = value
                heappush(heap, (value, next(serial), cell, first or key))


def toward(scene, start, targets, blocked, *, avoid_grass=True):
    for position, key, _ in reachable(scene, start, blocked, avoid_grass=avoid_grass):
        if position in targets:
            return position, key
    raise RuntimeError(f"Sem destino alcançável em {scene} a partir de {start}.")


def boundary(scene, direction, destination, offset):
    grid, other = MAPS[scene]["grade"], MAPS[destination]["grade"]
    if direction in ("UP", "DOWN"):
        y = 0 if direction == "UP" else len(grid) - 1
        other_y = len(other) - 1 if direction == "UP" else 0
        return {(x, y) for x in range(len(grid[y]))
                if 0 <= x-offset < len(other[other_y]) and other[other_y][x-offset] != "#"}
    x = 0 if direction == "LEFT" else len(grid[0]) - 1
    other_x = len(other[0])-1 if direction == "LEFT" else 0
    return {(x, y) for y in range(len(grid))
            if 0 <= y-offset < len(other) and other[y-offset][other_x] != "#"}
