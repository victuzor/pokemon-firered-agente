"""Extract semantic walkability data from an upstream pokefirered source tarball."""
import json
from pathlib import Path
import re
import struct
import sys
import tarfile

AREAS = {"PalletTown", "PalletTown_PlayersHouse_1F", "PalletTown_ProfessorOaksLab", "Route1", "ViridianCity",
         "ViridianCity_Mart", "ViridianCity_PokemonCenter_1F", "Route2", "Route22", "ViridianForest",
         "Route2_ViridianForest_SouthEntrance", "Route2_ViridianForest_NorthEntrance",
         "PewterCity", "PewterCity_Gym", "PewterCity_PokemonCenter_1F", "PewterCity_Mart",
         "Route3", "Route4", "Route4_PokemonCenter_1F", "MtMoon_1F", "MtMoon_B1F", "MtMoon_B2F",
         "CeruleanCity", "CeruleanCity_PokemonCenter_1F", "CeruleanCity_Mart", "Route5",
         "PalletTown_PlayersHouse_2F"}


def extract(archive):
    with tarfile.open(archive) as source:
        prefix = source.getnames()[0].strip("/") + "/"

        def read(path):
            return source.extractfile(prefix + path).read()

        maps = json.loads(read("data/maps/map_groups.json"))
        layouts = {row["id"]: row for row in json.loads(read("data/layouts/layouts.json"))["layouts"]
                   if "id" in row}
        tile_source = read("src/data/tilesets/metatiles.h").decode()
        tile_paths = dict(re.findall(r'(gMetatileAttributes_\w+)\[\]\s*=\s*INCBIN_U32\("(.+?)"\)', tile_source))
        result = {}
        for group, key in enumerate(maps["group_order"]):
            for number, name in enumerate(maps[key]):
                if name not in AREAS:
                    continue
                scene = json.loads(read(f"data/maps/{name}/map.json"))
                layout = layouts[scene["layout"]]
                width, height = layout["width"], layout["height"]
                primary = read(tile_paths[layout["primary_tileset"].replace("gTileset_", "gMetatileAttributes_")])
                secondary = read(tile_paths[layout["secondary_tileset"].replace("gTileset_", "gMetatileAttributes_")])
                total_primary = len(primary) // 4
                tiles = struct.unpack(f"<{width*height}H", read(layout["blockdata_filepath"]))
                def behavior(word):
                    tile = word & 1023
                    attrs = primary if tile < total_primary else secondary
                    offset = tile if tile < total_primary else tile - total_primary
                    return struct.unpack_from("<I", attrs, offset*4)[0] & 511

                grid = []
                for index in range(0, len(tiles), width):
                    row = []
                    for word in tiles[index:index+width]:
                        code = behavior(word)
                        if 0x38 <= code <= 0x3B:
                            kind = "><^v"[code - 0x38]
                        elif (word >> 10) & 3:
                            kind = "#"
                        elif code == 2:
                            kind = "g"
                        elif code in (8, 0x2B):
                            kind = "c"
                        else:
                            kind = "."
                        row.append(kind)
                    grid.append("".join(row))
                result[name] = {"mapa": [group, number], "id": scene["id"], "grade": grid,
                                "ligacoes": scene.get("connections") or [],
                                "portas": [{k: warp[k] for k in ("x", "y", "dest_map", "dest_warp_id")}
                                           | {"comportamento": behavior(tiles[warp["y"]*width + warp["x"]])}
                                           for warp in scene["warp_events"]]}
        return result


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(json.dumps(extract(sys.argv[1]), indent=2) + "\n", encoding="utf-8")
