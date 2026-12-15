"""Select the declared FireRed variant before the emulator is launched."""

from hashlib import sha1

CLEAN_SHA1 = "41cb23d8dccc8ebd7c649cd8fbb58eeace6e2fdc"
STARTERS = {"bulbasaur": (1, 8), "charmander": (4, 10), "squirtle": (7, 9), "pikachu": (25, 10)}


def validate_base(path):
    if sha1(path.read_bytes()).hexdigest() != CLEAN_SHA1:
        raise ValueError("Use Pokémon FireRed (EUA/Inglês), revisão 1.0, com SHA-1 indicado no README.")


def pikachu_variant(base, destination):
    data = bytearray(base.read_bytes())
    # The vanilla slot remains 2 so the rival retains his Squirtle branch.
    old_prompt = bytes.fromhex(
        "bbdcab00bdc2bbccc7bbc8bebfcc00dde700ede3e9e600d7dce3ddd7d9adfed3e3e900e7dce3e9e0d800e6d5dde7d900dde800e4d5e8ddd9e2e8e0edadfbcde3b800fd01b800ede3e9b4e6d900d7e0d5dde1dde2db00e8dcd9fec0c3ccbf00cac9c51bc7c9c800bdc2bbccc7bbc8bebfccacff"
    )
    prompt = bytes.fromhex("bd c2 c9 c9 cd bf 00 ca c3 c5 bb bd c2 cf ac ff")  # CHOOSE PIKACHU?
    changes = (
        (0x169DB8, bytes.fromhex("0400"), bytes.fromhex("1900")),
        (0x3F5D30, bytes.fromhex("0400"), bytes.fromhex("1900")),
        (0x18E194, old_prompt, prompt.ljust(len(old_prompt), b"\xff")),
    )
    for offset, old, new in changes:
        if data[offset:offset + len(old)] != old:
            raise ValueError(f"Dados de escolha divergentes no endereço {offset:#x}.")
        data[offset:offset + len(old)] = new
    destination.write_bytes(data)
