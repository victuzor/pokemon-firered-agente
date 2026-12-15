"""Minimal libretro frontend for the mGBA core. The game sees joypad inputs."""

from ctypes import (CDLL, CFUNCTYPE, POINTER, Structure, addressof, byref, c_bool,
                    c_char_p, c_int, c_int16, c_size_t, c_uint, c_uint64, c_void_p,
                    create_string_buffer, string_at)
from pathlib import Path

import numpy as np

BUTTONS = dict(zip(("B", "SELECT", "START", "UP", "DOWN", "LEFT", "RIGHT", "A", "L", "R"),
                   (0, 2, 3, 4, 5, 6, 7, 8, 10, 11)))

Environment = CFUNCTYPE(c_bool, c_uint, c_void_p)
Video = CFUNCTYPE(None, c_void_p, c_uint, c_uint, c_size_t)
Audio = CFUNCTYPE(None, c_int16, c_int16)
AudioBatch = CFUNCTYPE(c_size_t, c_void_p, c_size_t)
Poll = CFUNCTYPE(None)
Input = CFUNCTYPE(c_int16, c_uint, c_uint, c_uint, c_uint)


class GameInfo(Structure):
    _fields_ = [("path", c_char_p), ("data", c_void_p), ("size", c_size_t), ("meta", c_char_p)]


class MemoryDescriptor(Structure):
    _fields_ = [("flags", c_uint64), ("ptr", c_void_p), ("offset", c_size_t),
                ("start", c_size_t), ("select", c_size_t), ("disconnect", c_size_t),
                ("length", c_size_t), ("addrspace", c_char_p)]


class MemoryMap(Structure):
    _fields_ = [("descriptors", POINTER(MemoryDescriptor)), ("count", c_uint)]


class MGBA:
    def __init__(self, core: Path, rom: Path):
        self.lib = CDLL(str(core.resolve()))
        self.rom = rom.resolve()
        self.frames = 0
        self.keys = 0
        self.pixel_format = 0
        self.raw = None
        self.ram_banks = {}
        self.callbacks = {
            "environment": Environment(self._environment),
            "video_refresh": Video(self._video),
            "audio_sample": Audio(lambda left, right: None),
            "audio_sample_batch": AudioBatch(lambda data, length: length),
            "input_poll": Poll(lambda: None),
            "input_state": Input(self._input),
        }
        for name, callback in self.callbacks.items():
            setter = getattr(self.lib, f"retro_set_{name}")
            setter.argtypes = [type(callback)]
            setter.restype = None
            setter(callback)
        self.lib.retro_load_game.argtypes = [POINTER(GameInfo)]
        self.lib.retro_load_game.restype = c_bool
        self.lib.retro_init()
        self.rom_buffer = create_string_buffer(self.rom.read_bytes())
        info = GameInfo(str(self.rom).encode(), addressof(self.rom_buffer), len(self.rom_buffer) - 1, None)
        if not self.lib.retro_load_game(byref(info)):
            self.lib.retro_deinit()
            raise RuntimeError(f"mGBA não carregou {self.rom}")

    def _environment(self, command, data):
        if command == 3:  # GET_CAN_DUPE
            c_bool.from_address(data).value = True
            return True
        if command == 10:  # SET_PIXEL_FORMAT
            self.pixel_format = c_int.from_address(data).value
            return self.pixel_format in (0, 1, 2)
        if command == (36 | 0x10000):  # SET_MEMORY_MAPS, for read-only measurements
            memory = MemoryMap.from_address(data)
            self.ram_banks = {
                item.start: (item.ptr + item.offset, item.length)
                for item in memory.descriptors[:memory.count]
                if item.ptr and item.start in (0x02000000, 0x03000000)
            }
            return True
        return False

    def _video(self, data, width, height, pitch):
        if data:
            pixel_bytes = 4 if self.pixel_format == 1 else 2
            dtype = np.uint32 if pixel_bytes == 4 else np.uint16
            self.raw = np.frombuffer(string_at(data, height * pitch), dtype=dtype).reshape(
                height, pitch // pixel_bytes)[:, :width]

    def _input(self, port, device, index, button):
        return int(port == 0 and device == 1 and index == 0 and bool(self.keys & (1 << button)))

    def step(self, button=None, frames=1):
        self.keys = 1 << BUTTONS[button] if button else 0
        for _ in range(frames):
            self.lib.retro_run()
            self.frames += 1

    def screenshot(self):
        if self.raw is None:
            raise RuntimeError("O mGBA ainda não entregou um quadro.")
        if self.pixel_format == 1:
            shifts, masks, scales = (16, 8, 0), (255, 255, 255), (255, 255, 255)
        elif self.pixel_format == 2:
            shifts, masks, scales = (11, 5, 0), (31, 63, 31), (31, 63, 31)
        else:
            shifts, masks, scales = (10, 5, 0), (31, 31, 31), (31, 31, 31)
        colors = [(self.raw >> shift & mask).astype(np.uint16) * 255 // scale
                  for shift, mask, scale in zip(shifts, masks, scales)]
        return np.stack(colors, axis=2).astype(np.uint8)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.lib.retro_unload_game()
        self.lib.retro_deinit()
