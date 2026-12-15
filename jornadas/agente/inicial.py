"""Visual closed-loop pilot from New Game through accepting a starter."""

import numpy as np

from .navegacao import adjacent, field_motion, first_step


def is_room(frame):
    # Green rug, orange staircase landing and black left border at the initial view.
    points = ((90, 50, (106, 194, 106)), (142, 72, (106, 194, 106)),
              (180, 20, (230, 137, 98)), (4, 10, (0, 0, 0)))
    return all(np.max(np.abs(frame[y, x].astype(int) - color)) <= 12
               for x, y, color in points)


def has_dialog(frame):
    return (tuple(frame[115, 120]) == (74, 113, 164)
            and tuple(frame[116, 120]) == (164, 210, 230)
            and tuple(frame[135, 8]) == (255, 250, 255))


def is_lab_ready(frame):
    return (tuple(frame[26, 25]) == (255, 250, 255)
            and tuple(frame[82, 160]) == (139, 194, 139)
            and tuple(frame[91, 150]) == (189, 194, 213)
            and not has_dialog(frame))


class StarterAgent:
    def __init__(self, press, observe, record, starter_column):
        self.press = press
        self.observe = observe
        self.record = record
        self.column = starter_column

    def confirm(self, interval=16):
        self.press("A", 2)
        self.press(None, interval - 2)

    def intro(self):
        self.press(None, 10)
        for _ in range(470):
            if is_room(self.observe()):
                self.press(None, 30)
                while has_dialog(self.observe()):
                    self.confirm(32)
                self.record("quarto", "")
                return
            self.confirm()
        raise RuntimeError("Quarto inicial não reconhecido.")

    def go(self, scene, position, target, *, warp=False):
        blocked = set()
        for _ in range(110):
            if position == target:
                return
            key = first_step(scene, position, target, blocked)
            next_pos = adjacent(position, key)
            moved = False
            for _ in range(2):  # The first press can simply turn the character.
                before = self.observe()
                self.press(key, 1)
                self.press(None, 20)
                motion, still, shift = field_motion(before, self.observe(), key)
                self.record("passo", f"{scene} {position} {key} {motion} {still:.2f} {shift:.2f}")
                if motion == "andou":
                    position, moved = next_pos, True
                    break
                if motion == "transicao" and warp and next_pos == target:
                    self.press(None, 45)
                    return
                if motion == "transicao":
                    self.press(None, 32)
                    motion, _, _ = field_motion(before, self.observe(), key)
                    if motion == "andou":
                        position, moved = next_pos, True
                        break
            if not moved:
                blocked.add((position, next_pos))
                self.record("replanejamento", f"{scene} {position} -> {next_pos}")
        raise RuntimeError(f"Sem progresso em {scene} ao buscar {target}.")

    def run_to_lab(self, *, on_room=None):
        self.intro()
        if on_room is not None:
            on_room()
        self.go("quarto", (6, 6), (10, 2), warp=True)
        self.press("LEFT", 18)
        self.press(None, 80)
        self.record("terreo", "")
        self.go("casa", (10, 2), (4, 8), warp=True)
        self.press("DOWN", 18)
        self.press(None, 65)
        self.record("pallet", "")
        self.go("pallet", (6, 8), (12, 1), warp=True)
        self.record("carvalho", "")
        ready = 0
        for _ in range(300):
            frame = self.observe()
            ready = ready + 1 if is_lab_ready(frame) else 0
            if ready == 10:
                self.record("laboratorio", "")
                return
            if has_dialog(frame):
                self.confirm(24)
            else:
                self.press(None, 12)
        raise RuntimeError("O diálogo de Carvalho não terminou no laboratório.")

    def choose_starter(self):
        self.go("laboratorio", (6, 4), (self.column, 5))
        self.press("UP", 1)
        self.press(None, 25)
        self.confirm(34)
        self.record("bola", str(self.column))
        for _ in range(45):
            if has_dialog(self.observe()):
                self.confirm(24)
            else:
                self.press(None, 8)
            # The UI state after confirmation is handled by the caller.
            yield
