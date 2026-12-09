# Generic, shareable style prompts for the six Far Light II tests.
# Replace [SUBJECT] with your own scene. `place` = (side, vertical) keeps the card off
# the figure: side is full | left | right; vertical is top | bottom | a 0..1 centre height.

STYLES = [
    dict(
        num="01", slug="01-the-dam", place=("full", "bottom"),
        name="Art Deco Travel Poster",
        prompt=(
            "[SUBJECT], as a 1930s Art Deco stone-lithograph travel poster. Large flat areas of "
            "colour with smooth airbrushed gradients, streamlined geometric simplification, bold "
            "sun rays fanning from behind the focal point, a restrained palette of deep teal, cream, "
            "burnt orange and slate with one gold, crisp shapes, litho grain and slightly worn paper "
            "with a cream margin. Heroic, monumental, optimistic; a tiny figure for scale."
        ),
        motion="Rays slowly breathing, spray or smoke billowing, birds circling, a coat hem stirring.",
    ),
    dict(
        num="02", slug="02-the-diver", place=("full", 0.532),
        name="Coloured Pencil on Toned Paper",
        prompt=(
            "[SUBJECT], as a highly finished coloured-pencil drawing on mid-blue toned paper. "
            "Visible layered directional pencil strokes, waxy burnished passages, paper tooth "
            "showing through the lighter layers, white pencil for highlights, a cool palette of "
            "blues and teals with warm brass and coral accents. Patient, careful, illustrative."
        ),
        motion="Plants swaying, light shafts rippling, bubbles rising; the pencil texture stays on the paper.",
    ),
    dict(
        num="03", slug="03-the-iceberg", place=("full", "bottom"),
        name="Autochrome Photograph",
        prompt=(
            "[SUBJECT], as an autochrome glass-plate colour photograph from around 1910. Soft, "
            "dreamy, low-contrast colour built from a fine grain of red-orange, green and violet "
            "starch specks; muted pastel greens, dusty rose and pale blue; focus softening toward "
            "the edges; warm vignetting, browned plate edges, faint dust and scratches. A real "
            "old photograph, not a painting."
        ),
        motion="Fog drifting, gentle swell and reflections, a boat bobbing; the plate grain never moves.",
    ),
    dict(
        num="04", slug="04-the-monolith", place=("right", "bottom"),
        name="Ligne-Claire Comic Panel",
        prompt=(
            "[SUBJECT], as a European clean-line (ligne claire) comic panel. Uniform confident black "
            "outlines of even weight, flat colour with no hatching, a soft gradient only in the sky, "
            "a bright clear palette of sky blue, sand, white and pink-orange, meticulous "
            "architectural detail and a big calm sky. No lettering."
        ),
        motion="Waterfalls and clouds flowing, a scarf rippling, a creature shifting its weight.",
    ),
    dict(
        num="05", slug="05-the-sleeper", place=("full", "bottom"),
        name="Pointillist Painting",
        prompt=(
            "[SUBJECT], as a Neo-Impressionist pointillist oil painting. The whole image built from "
            "small separate dabs of pure colour laid side by side, complementary pairs vibrating "
            "(orange against blue, violet against yellow), visible canvas weave, luminous "
            "shimmering summer light, careful stillness."
        ),
        motion="Sea glittering, waves washing in, a kite dipping, grass swaying; every moving thing repainted in dabs.",
    ),
    dict(
        num="06", slug="06-the-serpent", place=("full", "top"),
        name="Delft Blue Tile Panel",
        prompt=(
            "[SUBJECT], painted as a large panel of hand-painted Delft tiles. Cobalt blue on milky "
            "white tin glaze, loose confident brushwork in washes and fine lines, a visible grid of "
            "square tiles with grout lines and slightly uneven edges, glaze sheen, fine crackle, "
            "soft bleed where the blue sank into the glaze. One colour in many tones."
        ),
        motion="Windmill sails turning, waves rolling, gulls wheeling; the tiles, grout and crackle stay fixed.",
    ),
]
