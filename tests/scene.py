"""Build a lakeside test site with vanilla blocks in a disposable flat world."""
from random import Random


def build(scene, x0, z0):
    rng = Random(682513)
    command = scene.command
    # In the default flat preset the top of the grass is Y = -60.
    def xyz(x, y, z):
        return f"{x0 + x} {y - 60} {z0 + z}"

    def block(x, y, z, name):
        command(f"setblock {xyz(x, y, z)} minecraft:{name}")

    def fill(x, y, z, x2, y2, z2, name):
        command(f"fill {xyz(x, y, z)} {xyz(x2, y2, z2)} minecraft:{name}")

    def copy(x, y, z, x2, y2, z2, to):
        command(f"clone {xyz(x,y,z)} {xyz(x2,y2,z2)} {xyz(*to)} masked force")

    # The driver starts with time, weather and spawning frozen.
    command("gamerule minecraft:block_drops false")
    command("gamerule minecraft:random_tick_speed 0")
    command("time set 3500")
    command("weather clear 9999s")
    command("gamemode spectator @p")
    # Build beyond the two players' view distance. The finished chunks
    # then arrive together, without flooding the block change queue.
    command(f"forceload add {x0-56} {z0-32} {x0+56} {z0+55}")
    scene.wait(40)

    # Start with a level grass bank beneath the pond and cabin.
    fill(-24, 0, -14, 25, 12, 28, "air")
    fill(26, 0, -14, 48, 12, 28, "air")
    fill(-24, -1, -14, 48, -1, 28, "grass_block")
    scene.wait(20)

    # Low, irregular headlands break the horizon behind the water.
    for a, b, z, height in [(-52, -18, 12, 7), (-33, -7, 24, 9), (-14, 12, 32, 6),
                            (6, 33, 26, 8), (27, 54, 11, 7), (36, 53, -5, 6)]:
        for y in range(height):
            fill(a + y, y, z + y + rng.randrange(3), b - y, y, 52 - y, "grass_block")

    # The lake is deeper near the middle. Short runs leave a non-square shoreline.
    for z, west, east in [(-4, 4, 8), (-3, -3, 11), (-2, -7, 14), (-1, -8, 16),
                       (0, -9, 17), (1, -11, 18), (2, -12, 19), (3, -12, 20),
                       (4, -11, 20), (5, -8, 21), (6, -6, 22), (7, -4, 22),
                       (8, -3, 23), (9, -2, 24), (10, 0, 25), (11, 1, 25),
                       (12, 2, 25), (13, 3, 24), (14, 4, 23), (15, 4, 21),
                       (16, 5, 19), (17, 7, 18), (18, 8, 17), (19, 10, 15)]:
        fill(west, -2, z, east, -1, z, "water")
        if z % 2:
            block(east + 1, -1, z, "gravel")
        if z > 6 and z % 3 == 0:
            block(west - 1, -1, z, "sand")
    for x, z in [(2, -2), (4, -1), (8, 1), (7, 1), (-4, 3), (-5, 4), (16, 6),
                 (10, 12), (13, 12), (12, 13), (6, 14), (4, 8), (-2, 2)]:
        block(x, 0, z, "lily_pad")

    # Three spruce silhouettes. Clone just their non-air blocks in small groups.
    for index, height in enumerate([8, 11, 15]):
        tx = -21 + index * 10
        tz = -27
        fill(tx, 0, tz, tx, height - 2, tz, "spruce_log")
        for y in range(2 + index, height + 1):
            radius = min((height - y + 2) // 3, 2 + index // 2)
            if (height - y) % 3 == 0:
                radius = max(0, radius - 1)
            if radius == 0:
                if y > height - 2:
                    block(tx, y, tz, "spruce_leaves[persistent=true]")
                continue
            fill(tx - radius, y, tz - radius + 1, tx + radius, y, tz + radius - 1,
                 "spruce_leaves[persistent=true]")
            fill(tx - radius + 1, y, tz - radius, tx + radius - 1, y, tz + radius,
                 "spruce_leaves[persistent=true]")
            if y < height - 1:
                block(tx, y, tz, "spruce_log")

    def pine(x, z, size=1, base=0):
        tx = -21 + size * 10
        copy(tx - 3, 0, -30, tx + 3, [8, 11, 15][size], -24, (x - 3, base, z - 3))

    for x in range(-44, 47, 4):
        pine(x, rng.randrange(33, 39), rng.randrange(2) if 5 < x < 25 else rng.randrange(3), 4)
    for x in range(-33, 34, 4):
        pine(x, rng.randrange(24, 29), 0 if 5 < x < 25 else rng.randrange(3))
    for x, z, size in [(-24, 7, 2), (-19, 7, 1), (-17, 11, 2), (-14, 17, 1), (-9, 20, 2),
                       (-1, 18, 2), (3, 17, 1), (5, 21, 0), (17, 23, 0), (21, 19, 1),
                       (24, 16, 0), (26, 13, 2), (25, 7, 1), (21, 4, 2), (17, -1, 1),
                       (14, -4, 2), (-16, -1, 2), (-14, 3, 1)]:
        pine(x, z, size)

    # Understory, irregular rocks and small flowers along the far bank.
    for x, z in [(-1, 12), (1, 13), (3, 15), (5, 18), (7, 20), (10, 22),
                 (14, 21), (17, 20), (20, 17), (23, 16), (25, 15), (24, 9),
                 (-17, 6), (-15, 8), (-17, 5), (-16, 9), (-16, 4)]:
        block(x, 0, z, "oak_leaves[persistent=true]")
        block(x + 1, 0, z, "azalea_leaves[persistent=true]")
        if rng.random() < .5:
            block(x, 1, z, "oak_leaves[persistent=true]")
        if rng.random() < .4:
            block(x + 1, 1, z, "flowering_azalea_leaves[persistent=true]")
    for x, z in [(1, 12), (4, 15), (7, 18), (6, 18), (12, 20), (18, 17), (24, 14),
                 (26, 9), (-15, 5), (-13, 4), (-2, 10), (-4, 6), (-11, 5)]:
        block(x, 0, z, rng.choice(["fern", "poppy", "azure_bluet", "red_tulip"]))
    for x, z in [(2, 13), (5, 17), (6, 17), (11, 20), (18, 16), (19, 16),
                 (21, 15), (25, 8), (-12, 5), (-13, 3), (-1, 9)]:
        block(x, 0, z, rng.choice(["mossy_cobblestone", "andesite_slab", "stone_slab"]))
    # Timber cottage, glazed gable and a warm entrance.
    fill(-13, 0, 8, -3, 0, 16, "stone_bricks")
    fill(-12, 1, 9, -4, 5, 15, "stripped_birch_wood")
    fill(-11, 1, 10, -5, 4, 14, "air")
    fill(-12, 1, 9, -4, 1, 9, "spruce_planks")
    fill(-12, 4, 9, -4, 4, 9, "spruce_log[axis=x]")
    for x in (-12, -9, -7, -4):
        fill(x, 1, 9, x, 5, 9, "spruce_log")
    for x in (-11, -6):
        fill(x, 2, 9, x + 1, 3, 9, "glass_pane")
        fill(x, 2, 11, x + 1, 3, 11, "ochre_froglight")
        fill(x, 1, 8, x + 1, 1, 8, "spruce_trapdoor[half=top]")
        block(x, 2, 8, "potted_red_tulip")
    fill(-8, 1, 9, -8, 2, 9, "dark_oak_planks")
    block(-8, 2, 8, "stone_button[face=wall,facing=north]")
    block(-8, 3, 9, "ochre_froglight")
    block(-8, 3, 8, "spruce_trapdoor[facing=north,open=true]")
    for level in range(1, 5):
        fill(-12 + level, 5 + level, 9, -4 - level, 5 + level, 15, "spruce_planks")
    fill(-9, 6, 9, -7, 7, 9, "ochre_froglight")
    fill(-9, 6, 8, -7, 7, 8, "orange_stained_glass")
    fill(-8, 6, 8, -8, 7, 8, "spruce_fence")
    fill(-12, 5, 8, -4, 5, 8, "spruce_log[axis=x]")
    for i in range(5):
        for x, face in [(-13 + i, "east"), (-3 - i, "west")]:
            fill(x, 5 + i, 7, x, 5 + i, 16, f"dark_oak_stairs[facing={face}]")
            fill(x, 4 + i, 7, x, 4 + i, 7, f"spruce_stairs[facing={face},half=top]")
    fill(-8, 9, 7, -8, 9, 16, "dark_oak_log[axis=z]")
    fill(-8, 10, 7, -8, 10, 16, "dark_oak_slab")
    fill(-11, 5, 12, -11, 11, 12, "bricks")
    block(-11, 12, 12, "campfire")
    for x, z, face in [(-12, 12, "west"), (-10, 12, "east"), (-11, 11, "north"), (-11, 13, "south")]:
        block(x, 12, z, f"spruce_trapdoor[facing={face},open=true]")
    fill(-12, 0, 6, -4, 0, 8, "spruce_planks")
    for x in (-12, -4):
        fill(x, 1, 6, x, 3, 6, "spruce_fence")
        fill(x, 4, 6, x, 4, 8, "spruce_log[axis=z]")
        block(x, 3, 7, "lantern[hanging=true]")
    fill(-12, 4, 6, -4, 4, 6, "dark_oak_slab")
    fill(-9, 0, 5, -7, 0, 5, "spruce_stairs[facing=south]")
    for x, z in [(-13, 6), (-14, 6), (-4, 7), (-3, 7), (-2, 8), (-1, 10)]:
        block(x, 0, z, "flowering_azalea_leaves[persistent=true]")

    # Short landing, two lanterns and a path along the near bank.
    fill(-9, 0, 0, -7, 0, 4, "spruce_slab")
    for x in (-10, -6):
        for z in (0, 4):
            fill(x, -2, z, x, 0, z, "stripped_spruce_log")
            if z == 0:
                block(x, 1, z, "lantern")
    for z in range(-13, -3):
        a = -4 + abs(z + 6) // 2
        fill(a, -1, z, a + 2, -1, z, rng.choice(["coarse_dirt", "gravel", "dirt_path"]))
        block(a + rng.randrange(3), -1, z, "andesite")
    for x, z in [(-8, -3), (-9, -3), (-10, -3), (-6, -4), (-5, -4), (3, -4),
                 (5, -5), (6, -5), (8, -5), (10, -4), (11, -4), (12, -4)]:
        block(x, 0, z, rng.choice(["fern", "red_tulip", "azure_bluet", "oxeye_daisy", "short_grass"]))
    for x, z in [(-11, 0), (12, -3), (17, -1), (19, 1), (23, 6), (26, 12), (3, 15), (0, 11)]:
        fill(x, 0, z, x, rng.randrange(1, 3), z, "sugar_cane")
    for x, z in [(-9, -4), (-8, -4), (7, -5), (8, -6), (9, -6)]:
        block(x, 0, z, "azalea_leaves[persistent=true]")

    command(f'summon minecraft:spruce_boat {x0+5.5} -60 {z0+5.5} {{Rotation:[54.0f,0.0f]}}')
    # Porch frame at the edge of the camera. Keep the lens facing open sky.
    fill(-5, 0, -12, 6, 0, -6, "spruce_planks")
    fill(4, 0, -5, 4, 6, -5, "dark_oak_log")
    fill(-5, 6, -12, 5, 6, -5, "dark_oak_slab")
    block(3, 5, -5, "iron_chain")
    block(3, 4, -5, "lantern[hanging=true]")
    scene.wait(40)
