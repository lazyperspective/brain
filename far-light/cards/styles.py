# Generic, shareable style prompts for the six Far Light tests.
# Replace [SUBJECT] with your own scene.

STYLES = [
    dict(
        num="01", slug="01-the-visitor", side="left",
        name="Airbrushed Sci-Fi Paperback",
        prompt=(
            "[SUBJECT], painted as a 1970s airbrushed science-fiction paperback cover. "
            "Smooth airbrush gradients; a dusty pastel sky fading from deep teal above to warm peach "
            "at the horizon; hard-edged monumental structures with fine greeble and long linear panel "
            "streaks; soft atmospheric haze that makes distance feel enormous; a tiny lone figure for "
            "scale; a sun-faded palette with one saturated accent colour; faint painted grain. "
            "Quiet, awe-struck, vast."
        ),
        motion="Wind rolling through the foreground, lights blinking on the far structure, dust glinting.",
    ),
    dict(
        num="02", slug="02-the-keeper",
        name="Cobalt Machine Cathedral",
        prompt=(
            "[SUBJECT], as a near-monochrome painting in deep cobalt and cyan. Dense, intricate "
            "mechanical detail (gears, ducts, panels, cables) dissolving into blue darkness; a cool "
            "shaft of light pouring down from above; a few warm amber screens or lamps as the only "
            "warm colour; a small lone figure dwarfed by the structure. Painterly but sharp, "
            "cathedral-scale, hushed."
        ),
        motion="Great gears turning very slowly, dust drifting in the light shaft, one dial ticking.",
    ),
    dict(
        num="03", slug="03-the-pilgrim", side="right",
        name="Engraved Screen Print",
        prompt=(
            "[SUBJECT], as a limited-ink screen print: black linework plus hot vermilion red and sand "
            "orange on warm paper. Dense engraving-style hatching and contour lines describe every "
            "form; the sky is a fine stipple of tiny dots; slight misregistration between ink layers; "
            "visible paper grain. Mythic and dark, with one small flame as the focal glow."
        ),
        motion="Reeds or cloth swaying, the flame flickering, embers rising; the printed texture stays locked.",
    ),
    dict(
        num="04", slug="04-the-yard", side="right",
        name="Two-Ink Risograph",
        prompt=(
            "[SUBJECT], as a two-colour risograph poster in ultramarine blue and fluorescent orange. "
            "Overprinted inks with riso grain and speckled coverage, deep purple-black where both "
            "inks overlap, dense hard-surface detail, orange rim light on blue forms, glittering "
            "orange stardust, a slight registration offset. Bold, graphic, retro sci-fi."
        ),
        motion="Small craft gliding past, sparks flashing, stardust drifting in slow parallax.",
    ),
    dict(
        num="05", slug="05-the-eclipse",
        name="1970s Halftone Print",
        prompt=(
            "[SUBJECT], reproduced like a photograph in a 1970s magazine: a visible halftone dot "
            "screen, saturated cobalt blue and warm white, slightly crushed blacks, a single "
            "saturated orange accent, paper tone and subtle print wear, faint misregistration. "
            "Night, stillness, a lone figure facing something vast."
        ),
        motion="Light shimmering, grass and cloth stirring, stars twinkling; the dot screen stays fixed to the page.",
    ),
    dict(
        num="06", slug="06-the-carter",
        name="Naive Gouache Landscape",
        prompt=(
            "[SUBJECT], as a calm, meticulous naive gouache painting: trees reduced to soft rounded "
            "crowns built from many tiny dabs, rows of thin pale trunks, layered greens and blues, "
            "soft mist pooling in the valleys, a flat decorative composition, fine brush texture, "
            "and one small warm accent such as a red cart or a boat. Peaceful, patient, handmade."
        ),
        motion="Mist drifting through the valleys, petals falling, a small figure walking, birds crossing.",
    ),
]
