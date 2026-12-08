# Generic, shareable style prompts for the five Glimmer pieces.
# Replace [SUBJECT] with your own scene. `place` keeps the card off the subject.

COMMON = (
    "On pure black. Thousands of multicoloured glitter points (white, gold, cyan, rose, violet) "
    "with crisp star-filter flares, soft bokeh discs in front, pin-point micro-sparkle behind."
)

STYLES = [
    dict(
        num="01", slug="01-chandelier-meadow", place=("full", "bottom"),
        name="Crystal Glimmer",
        prompt=(
            "[SUBJECT], made of cut crystal, brass and candle-light, glittering on pure black. "
            "Tiered crystal drops of every size throw rainbow prism glints; thousands of tiny "
            "multicoloured sparkles with sharp 4- and 8-point star flares; soft out-of-focus glitter "
            "bokeh in front, pin-point stars behind. Warm gold against cool jewel tones, deep black rest."
        ),
        motion="Gentle sway, drops swinging; a wave of light ignites across the scene; sparkles twinkle at 15 drawings a second.",
    ),
    dict(
        num="02", slug="02-moth-constellation", place=("right", "bottom"),
        name="Swarm Glimmer",
        prompt=(
            "[SUBJECT], formed entirely by a dense swarm of thousands of tiny iridescent moths or "
            "butterflies on pure black, each wing scaled with glitter and eyespots. Holographic "
            "hue-shift across the swarm, star-filter sparkles on the brightest wings, wing dust "
            "drifting down as glitter, soft bokeh moths in the foreground."
        ),
        motion="Every wing beats on its own phase; the whole swarm slowly breathes; glitter trails fall.",
    ),
    dict(
        num="03", slug="03-peacock-nebula", place=("full", "bottom"),
        name="Cosmic Glimmer",
        prompt=(
            "[SUBJECT] whose form dissolves into a spiral galaxy on pure black: iridescent peacock "
            "blues, emeralds and golds, eyespot patterns that become nebulae and star clusters, "
            "star streams for detail, a hot glowing core. Dense glitter with sharp star flares, "
            "soft foreground bokeh, deep-space micro-stars behind."
        ),
        motion="Slow galactic rotation, a shiver through the detail, glints pulsing in a travelling wave.",
    ),
    dict(
        num="04", slug="04-reliquary", place=("full", "bottom"),
        name="Reliquary Glimmer",
        prompt=(
            "[SUBJECT], arranged as a symmetrical cabinet-of-curiosities mandala on black velvet: "
            "jewel beetles, butterflies, shells, flowers and gems in concentric rings, every surface "
            "iridescent and enamel-bright, fine gold dotted borders, glitter and star-flare "
            "sparkles on the glossy edges, soft bokeh around the frame."
        ),
        motion="The specimens are quietly alive: wings open and close, mother-of-pearl ripples, sparkles boil.",
    ),
    dict(
        num="05", slug="05-firework-bouquet", place=("left", "bottom"),
        name="Firework Glimmer",
        prompt=(
            "[SUBJECT], where every bloom is a firework frozen mid-burst on pure black: petals of "
            "sparks and trails, peony, chrysanthemum and willow shapes in ruby, gold, emerald and "
            "ice-white, falling golden sprays, faint smoke. Thousands of star-flared sparkles, "
            "glowing cores, soft foreground bokeh."
        ),
        motion="Each burst slowly opens and folds back on its own cycle; sparks trail and fall; smoke curls.",
    ),
]
