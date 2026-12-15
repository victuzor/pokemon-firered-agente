"""Local navigation for the Pallet pilot, with movement verified from video."""

from heapq import heappop, heappush

import numpy as np

DIRECTIONS = {"UP": (0, -1), "RIGHT": (1, 0), "DOWN": (0, 1), "LEFT": (-1, 0)}

# Local grid coordinates and collisions transcribed from the FireRed map data.
GRIDS = {
    "quarto": (
        "############", "############", "#.......##..", "#.......##..",
        "#.....#.....", "#.....#.....", "#.#.........", "#...........", "#...........",
    ),
    "casa": (
        "#############", "#############", "#..........##", "#............",
        "#.....##.....", "#.....##.....", "#............", "##..........#",
        "#............", "#############",
    ),
    "pallet": (
        "############..##########", "############..##########", "##....................##",
        "##....................##", "##...#####....#####...##", "##...#####....#####...##",
        "##...#####....#####...##", "##..######...######...##", "##....................##",
        "##....................##", "##...........#######..##", "##...#####...#######..##",
        "##...........#######..##", "##...........#######..##", "##...#................##",
        "##....................##", "##...........######...##", "##....................##",
        "##....................##", "##....................##",
    ),
    "laboratorio": (
        "#############", "#############", ".............", "#............",
        "###.....###..", ".##..........", ".............", ".............",
        "#####...#####", ".............", ".............", ".............",
        "#...........#", "#############",
    ),
}


def adjacent(pos, key):
    dx, dy = DIRECTIONS[key]
    return pos[0] + dx, pos[1] + dy


def first_step(scene, start, target, blocked):
    grid = GRIDS[scene]
    frontier = [(0, 0, 0, start, None)]
    distances = {start: 0}
    order = 0
    while frontier:
        _, cost, _, pos, first = heappop(frontier)
        if cost != distances[pos]:
            continue
        if pos == target:
            return first
        for key in DIRECTIONS:
            next_pos = adjacent(pos, key)
            x, y = next_pos
            if not (0 <= y < len(grid) and 0 <= x < len(grid[y]) and grid[y][x] == "."):
                continue
            if (pos, next_pos) in blocked or cost + 1 >= distances.get(next_pos, float("inf")):
                continue
            distances[next_pos] = cost + 1
            order += 1
            priority = cost + 1 + abs(x - target[0]) + abs(y - target[1])
            heappush(frontier, (priority, cost + 1, order, next_pos, first or key))
    raise RuntimeError(f"Sem caminho em {scene} de {start} a {target}")


def field_motion(before, after, key):
    """Compare a stationary scene with one shifted by one tile in the camera."""
    dx, dy = DIRECTIONS[key]
    y, x = np.mgrid[18:106:2, 24:216:2]
    background = (x < 101) | (x > 139) | (y < 51) | (y > 90)
    y, x = y[background], x[background]
    sample = after[y, x]
    fixed = np.mean(np.all(before[y, x] == sample, axis=1))
    shifted = np.mean(np.all(before[y + 16 * dy, x + 16 * dx] == sample, axis=1))
    if shifted >= .84 and shifted >= fixed + .04:
        return "andou", fixed, shifted
    if fixed >= .84:
        return "parado", fixed, shifted
    return "transicao", fixed, shifted
