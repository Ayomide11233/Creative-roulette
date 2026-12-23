"""Seed taxonomy for the brief engine.

This module is the *seed*, not the runtime source of truth: `app/db/init_db.py`
writes these rows into `taxonomy_terms`, and the engine reads from the database.
Adding a new location, constraint or project type is an INSERT, not a deploy.
"""

SIZES = {
    "quick": {"label": "Quick", "minutes": 30, "range": "15–30 min", "deliverable_count": 1},
    "standard": {"label": "Standard", "minutes": 120, "range": "1–2 hours", "deliverable_count": 3},
    "deep": {"label": "Deep dive", "minutes": 60 * 24 * 3, "range": "3–7 days", "deliverable_count": 5},
}

INDUSTRIES = [
    {"slug": "fashion", "label": "Fashion", "payload": {"mediums": ["photography", "typography", "texture"]}},
    {"slug": "music", "label": "Music", "payload": {"mediums": ["typography", "texture", "illustration"]}},
    {"slug": "food", "label": "Food & drink", "payload": {"mediums": ["photography", "illustration", "texture"]}},
    {"slug": "art", "label": "Art", "payload": {"mediums": ["typography", "texture", "geometry"]}},
    {"slug": "film", "label": "Film", "payload": {"mediums": ["photography", "typography", "motion"]}},
    {"slug": "technology", "label": "Technology", "payload": {"mediums": ["geometry", "typography", "motion"]}},
    {"slug": "architecture", "label": "Architecture", "payload": {"mediums": ["photography", "geometry"]}},
    {"slug": "beauty", "label": "Beauty", "payload": {"mediums": ["photography", "texture", "typography"]}},
    {"slug": "culture", "label": "Culture", "payload": {"mediums": ["typography", "photography", "texture"]}},
    {"slug": "sport", "label": "Sport", "payload": {"mediums": ["photography", "typography", "motion"]}},
    {"slug": "publishing", "label": "Publishing", "payload": {"mediums": ["typography", "photography"]}},
]

CLIENT_TYPES = [
    {
        "slug": "independent-fashion-label", "label": "Independent fashion label",
        "payload": {
            "industries": ["fashion"], "scale": "small",
            "tone": ["rebellious", "raw", "elegant", "experimental"],
            "projects": ["brand-identity", "fashion-campaign", "lookbook", "packaging", "social-campaign"],
            "names": ["ATELIER {word}", "{word} STUDIO", "MAISON {word}", "{word} & SONS"],
            "values": ["material honesty", "slow production", "a point of view before a product"],
            "needs": ["a first real season", "a rebrand after outgrowing a logo made in a bedroom"],
        },
    },
    {
        "slug": "musician", "label": "Musician",
        "payload": {
            "industries": ["music"], "scale": "solo",
            "tone": ["raw", "spiritual", "rebellious", "energetic", "quiet"],
            "projects": ["album-artwork", "poster-campaign", "social-campaign", "motion-project", "merch"],
            "names": ["{word}", "{word} {word2}", "THE {word}S"],
            "values": ["the record sounding like the artwork looks", "control over their own image"],
            "needs": ["a debut release with no label behind it", "a second album that has to sound different"],
        },
    },
    {
        "slug": "restaurant", "label": "Restaurant",
        "payload": {
            "industries": ["food"], "scale": "small",
            "tone": ["warm", "raw", "elegant", "quiet"],
            "projects": ["brand-identity", "packaging", "editorial", "website", "poster-campaign", "menu-system"],
            "names": ["{word}", "CASA {word}", "{word} ROOM", "BAR {word}"],
            "values": ["the room over the logo", "sourcing", "regulars, not tourists"],
            "needs": ["opening in a neighbourhood that does not know them yet", "moving from a stall into a room"],
        },
    },
    {
        "slug": "film-studio", "label": "Film studio",
        "payload": {
            "industries": ["film"], "scale": "medium",
            "tone": ["experimental", "rebellious", "quiet", "elegant"],
            "projects": ["poster-campaign", "brand-identity", "motion-project", "editorial", "exhibition"],
            "names": ["{word} PICTURES", "STUDIO {word}", "{word} FILMS"],
            "values": ["the frame", "directors over franchises"],
            "needs": ["a festival run", "a back catalogue nobody is watching"],
        },
    },
    {
        "slug": "museum", "label": "Museum",
        "payload": {
            "industries": ["art", "culture", "architecture"], "scale": "institution",
            "tone": ["quiet", "spiritual", "elegant", "experimental"],
            "projects": ["exhibition", "poster-campaign", "brand-identity", "editorial", "signage"],
            "names": ["MUSEUM OF {word}", "{word} INSTITUTE", "KUNSTHALLE {word}"],
            "values": ["access", "the work, never the wrapper", "public money spent visibly"],
            "needs": ["a show that must reach people who never enter museums"],
        },
    },
    {
        "slug": "startup", "label": "Startup",
        "payload": {
            "industries": ["technology", "food", "beauty"], "scale": "small",
            "tone": ["energetic", "experimental", "quiet"],
            "projects": ["brand-identity", "website", "social-campaign", "packaging", "motion-project"],
            "names": ["{word}", "{word}LY", "{word} LABS"],
            "values": ["clarity", "shipping", "not looking like every other tech company"],
            "needs": ["a launch with no budget for media", "a rebrand before a funding round"],
        },
    },
    {
        "slug": "magazine", "label": "Magazine",
        "payload": {
            "industries": ["publishing", "culture", "fashion", "art"], "scale": "small",
            "tone": ["rebellious", "elegant", "experimental", "raw"],
            "projects": ["editorial", "brand-identity", "poster-campaign", "website", "social-campaign"],
            "names": ["{word}", "THE {word} REVIEW", "{word} QUARTERLY"],
            "values": ["long reads", "photographers who get paid", "print that survives"],
            "needs": ["issue one", "a redesign after twelve issues of drift"],
        },
    },
    {
        "slug": "artist", "label": "Artist",
        "payload": {
            "industries": ["art"], "scale": "solo",
            "tone": ["spiritual", "raw", "experimental", "quiet"],
            "projects": ["exhibition", "poster-campaign", "editorial", "brand-identity", "website"],
            "names": ["{word} {word2}", "{word}"],
            "values": ["ambiguity", "being read slowly"],
            "needs": ["a first solo show", "a studio that needs to be findable"],
        },
    },
    {
        "slug": "cultural-organisation", "label": "Cultural organisation",
        "payload": {
            "industries": ["culture", "art", "music"], "scale": "institution",
            "tone": ["spiritual", "energetic", "quiet", "raw"],
            "projects": ["brand-identity", "poster-campaign", "exhibition", "signage", "social-campaign"],
            "names": ["{word} FOUNDATION", "CENTRE {word}", "{word} COLLECTIVE"],
            "values": ["the neighbourhood it sits in", "programmes over buildings"],
            "needs": ["a festival that has to fill a room three nights running"],
        },
    },
    {
        "slug": "sports-brand", "label": "Sports brand",
        "payload": {
            "industries": ["sport", "fashion"], "scale": "medium",
            "tone": ["energetic", "rebellious", "raw"],
            "projects": ["brand-identity", "poster-campaign", "social-campaign", "packaging", "motion-project", "merch"],
            "names": ["{word}", "{word} ATHLETIC", "{word} CLUB"],
            "values": ["the amateur before the pro", "the local pitch"],
            "needs": ["a kit launch", "a club that wants to look like its city"],
        },
    },
    {
        "slug": "beauty-brand", "label": "Beauty brand",
        "payload": {
            "industries": ["beauty"], "scale": "small",
            "tone": ["quiet", "elegant", "experimental", "spiritual"],
            "projects": ["packaging", "brand-identity", "editorial", "social-campaign", "website"],
            "names": ["{word}", "{word} SKIN", "MAISON {word}"],
            "values": ["ingredients you can pronounce", "not selling insecurity"],
            "needs": ["a first three products on a shelf next to giants"],
        },
    },
    {
        "slug": "architecture-practice", "label": "Architecture practice",
        "payload": {
            "industries": ["architecture"], "scale": "small",
            "tone": ["quiet", "elegant", "experimental"],
            "projects": ["brand-identity", "editorial", "website", "signage", "exhibition"],
            "names": ["{word} & PARTNERS", "STUDIO {word}", "{word} ARCHITEKTEN"],
            "values": ["drawings over renders", "the plan"],
            "needs": ["a monograph", "winning public commissions against bigger practices"],
        },
    },
]

NAME_WORDS = [
    "ODEON", "KOVA", "SABLE", "NOVA", "HALO", "MERIDIAN", "OBSIDIAN", "ARBOR", "KESTREL",
    "LUMEN", "TERRA", "VESPER", "ORACLE", "PALM", "FERRO", "SALT", "INDIGO", "ASTRA",
    "BRUTAL", "MIRA", "CANTO", "NOOR", "ZELLIGE", "ADOBE", "HOLLOW", "PRISM", "TANDEM",
]
NAME_WORDS_2 = ["OKOYE", "DELACROIX", "TANAKA", "MBEKI", "VARGA", "NWOSU", "KOVÁCS", "SERRA", "BJÖRK", "AMARI"]

LOCATIONS = [
    {"slug": "lagos", "label": "Lagos", "payload": {"industries": ["music", "fashion", "art", "technology", "culture"], "texture": "a city that never negotiates its own volume"}},
    {"slug": "paris", "label": "Paris", "payload": {"industries": ["fashion", "art", "publishing", "food", "beauty"], "texture": "history that expects to be argued with"}},
    {"slug": "tokyo", "label": "Tokyo", "payload": {"industries": ["fashion", "technology", "food", "art", "publishing"], "texture": "precision at street level"}},
    {"slug": "london", "label": "London", "payload": {"industries": ["music", "publishing", "fashion", "film", "sport"], "texture": "everything happening at once, badly lit"}},
    {"slug": "new-york", "label": "New York", "payload": {"industries": ["publishing", "fashion", "film", "food", "sport"], "texture": "nine million people in a hurry"}},
    {"slug": "accra", "label": "Accra", "payload": {"industries": ["music", "fashion", "art", "culture"], "texture": "colour used without apology"}},
    {"slug": "marseille", "label": "Marseille", "payload": {"industries": ["food", "music", "culture", "film"], "texture": "port city, salt on everything"}},
    {"slug": "berlin", "label": "Berlin", "payload": {"industries": ["music", "art", "technology", "architecture", "culture"], "texture": "cheap space and long nights, both disappearing"}},
    {"slug": "johannesburg", "label": "Johannesburg", "payload": {"industries": ["music", "fashion", "art", "sport", "culture"], "texture": "gold under everything, distance between everything"}},
    {"slug": "debrecen", "label": "Debrecen", "payload": {"industries": ["culture", "food", "architecture", "sport", "publishing"], "texture": "a quiet Hungarian city with a very loud past"}},
    {"slug": "mexico-city", "label": "Mexico City", "payload": {"industries": ["food", "art", "architecture", "culture"], "texture": "a sinking city with the best street corners in the world"}},
    {"slug": "seoul", "label": "Seoul", "payload": {"industries": ["beauty", "technology", "music", "fashion"], "texture": "trend cycles measured in weeks"}},
    {"slug": "milan", "label": "Milan", "payload": {"industries": ["fashion", "architecture", "publishing", "beauty"], "texture": "fog, grids and tailoring"}},
    {"slug": "copenhagen", "label": "Copenhagen", "payload": {"industries": ["architecture", "food", "beauty", "technology"], "texture": "restraint treated as a moral position"}},
]

PROJECTS = [
    {
        "slug": "brand-identity", "label": "Brand identity",
        "payload": {
            "industries": ["fashion", "food", "technology", "culture", "art", "sport", "beauty", "publishing", "architecture", "music"],
            "mediums": ["typography", "geometry"], "sizes": ["standard", "deep"],
            "deliverables": [
                {"label": "Primary logotype", "detail": "One lockup that survives at 16px and at 4 metres"},
                {"label": "Type and colour system", "detail": "Show it as a single specimen sheet"},
                {"label": "Three applications", "detail": "Pick the three that matter most to this client"},
                {"label": "One motion or interaction moment", "detail": "Optional but shown as a storyboard if you skip animating"},
                {"label": "One-page rationale", "detail": "Written, not designed"},
            ],
        },
    },
    {
        "slug": "poster-campaign", "label": "Poster campaign",
        "payload": {
            "industries": ["music", "film", "culture", "art", "sport", "food", "fashion"],
            "mediums": ["typography", "photography", "texture"], "sizes": ["quick", "standard", "deep"],
            "deliverables": [
                {"label": "Three posters", "detail": "A3 or B2, one system, three different pieces of content"},
                {"label": "One street photograph or mockup", "detail": "In context, badly lit on purpose"},
                {"label": "One adaptation to a phone screen", "detail": "Same idea, not the same crop"},
                {"label": "Poster four: the one you would not show the client", "detail": ""},
                {"label": "Grid or system note", "detail": "One image explaining how it repeats"},
            ],
        },
    },
    {
        "slug": "album-artwork", "label": "Album artwork",
        "payload": {
            "industries": ["music"], "mediums": ["photography", "texture", "typography", "illustration"],
            "sizes": ["quick", "standard", "deep"],
            "deliverables": [
                {"label": "Front cover", "detail": "3000×3000px, works at thumbnail size"},
                {"label": "Back cover with tracklist", "detail": "Typography carries it"},
                {"label": "One single cover from the same system", "detail": ""},
                {"label": "Vinyl label or inner sleeve", "detail": ""},
                {"label": "Animated cover loop or storyboard", "detail": "4 seconds, silent"},
            ],
        },
    },
    {
        "slug": "editorial", "label": "Editorial spread",
        "payload": {
            "industries": ["publishing", "culture", "fashion", "art", "architecture", "food"],
            "mediums": ["typography", "photography"], "sizes": ["standard", "deep"],
            "deliverables": [
                {"label": "Opening spread", "detail": "Headline, standfirst, first column"},
                {"label": "Two interior spreads", "detail": "One image-led, one text-led"},
                {"label": "Cover", "detail": "Same system, louder"},
                {"label": "Pull-quote treatment", "detail": ""},
                {"label": "Typographic specimen", "detail": "Sizes, leading, measure — real numbers"},
            ],
        },
    },
    {
        "slug": "website", "label": "Website",
        "payload": {
            "industries": ["technology", "architecture", "publishing", "art", "food", "beauty"],
            "mediums": ["typography", "geometry", "motion"], "sizes": ["standard", "deep"],
            "deliverables": [
                {"label": "Home screen, desktop", "detail": "Full scroll, not a hero crop"},
                {"label": "Home screen, mobile", "detail": "375px wide"},
                {"label": "One interior page", "detail": "The page that does the actual work"},
                {"label": "Navigation and one interaction state", "detail": ""},
                {"label": "Type and spacing scale", "detail": "Real values"},
            ],
        },
    },
    {
        "slug": "packaging", "label": "Packaging",
        "payload": {
            "industries": ["food", "beauty", "fashion", "music", "sport"],
            "mediums": ["typography", "texture", "illustration"], "sizes": ["standard", "deep"],
            "deliverables": [
                {"label": "Primary pack, flat artwork", "detail": "With dieline visible"},
                {"label": "Pack in 3D or photographed mockup", "detail": ""},
                {"label": "Range of three variants", "detail": "One system, three products"},
                {"label": "Secondary packaging or shipper", "detail": ""},
                {"label": "Shelf test", "detail": "Your pack among five competitors"},
            ],
        },
    },
    {
        "slug": "exhibition", "label": "Exhibition graphics",
        "payload": {
            "industries": ["art", "culture", "architecture", "film"],
            "mediums": ["typography", "geometry", "photography"], "sizes": ["standard", "deep"],
            "deliverables": [
                {"label": "Title wall", "detail": "At scale, with a human figure for reference"},
                {"label": "Wall text and label system", "detail": "Readable at 60cm"},
                {"label": "Exterior banner or facade", "detail": ""},
                {"label": "Printed guide cover and one spread", "detail": ""},
                {"label": "Wayfinding element", "detail": ""},
            ],
        },
    },
    {
        "slug": "fashion-campaign", "label": "Fashion campaign",
        "payload": {
            "industries": ["fashion", "beauty", "sport"],
            "mediums": ["photography", "typography", "texture"], "sizes": ["standard", "deep"],
            "deliverables": [
                {"label": "Key image with campaign line", "detail": ""},
                {"label": "Two supporting images", "detail": "Same shoot logic"},
                {"label": "Vertical cut for stories", "detail": "1080×1920"},
                {"label": "Outdoor 48-sheet", "detail": "Read it at 30 metres"},
                {"label": "Campaign line typeset three ways", "detail": ""},
            ],
        },
    },
    {
        "slug": "social-campaign", "label": "Social campaign",
        "payload": {
            "industries": ["music", "food", "sport", "technology", "beauty", "culture", "fashion"],
            "mediums": ["typography", "geometry", "photography", "motion"], "sizes": ["quick", "standard"],
            "deliverables": [
                {"label": "Launch graphic", "detail": "1080×1350"},
                {"label": "Three-post sequence", "detail": "Reads as one idea across the grid"},
                {"label": "Story frame", "detail": "1080×1920, one message"},
                {"label": "Profile and highlight set", "detail": ""},
                {"label": "Motion loop or storyboard", "detail": "3 seconds"},
            ],
        },
    },
    {
        "slug": "motion-project", "label": "Motion piece",
        "payload": {
            "industries": ["film", "music", "technology", "sport"],
            "mediums": ["motion", "typography", "geometry"], "sizes": ["standard", "deep"],
            "deliverables": [
                {"label": "10-second title sequence or ident", "detail": "Storyboard accepted in place of animation"},
                {"label": "Three keyframes as stills", "detail": ""},
                {"label": "End frame", "detail": "Holds on its own as a poster"},
                {"label": "Type in motion study", "detail": ""},
                {"label": "Sound note", "detail": "One sentence on what it sounds like"},
            ],
        },
    },
    {
        "slug": "signage", "label": "Signage & wayfinding",
        "payload": {
            "industries": ["architecture", "culture", "food", "sport"],
            "mediums": ["typography", "geometry"], "sizes": ["standard", "deep"],
            "deliverables": [
                {"label": "Directory sign", "detail": "At scale"},
                {"label": "Directional sign, two states", "detail": ""},
                {"label": "Numbering or lettering system", "detail": ""},
                {"label": "Facade or entrance", "detail": ""},
                {"label": "Material and finish note", "detail": ""},
            ],
        },
    },
    {
        "slug": "menu-system", "label": "Menu system",
        "payload": {
            "industries": ["food"], "mediums": ["typography"], "sizes": ["quick", "standard"],
            "deliverables": [
                {"label": "Main menu", "detail": "One sheet, readable in low light"},
                {"label": "Daily insert", "detail": "Cheap to reprint"},
                {"label": "Drinks list", "detail": ""},
                {"label": "Exterior board", "detail": ""},
                {"label": "Typographic rationale", "detail": "Two sentences"},
            ],
        },
    },
    {
        "slug": "lookbook", "label": "Lookbook",
        "payload": {
            "industries": ["fashion", "beauty"], "mediums": ["photography", "typography"], "sizes": ["standard", "deep"],
            "deliverables": [
                {"label": "Cover", "detail": ""},
                {"label": "Four spreads", "detail": "Sequence matters more than any single page"},
                {"label": "Index or line sheet", "detail": "Prices and codes included"},
                {"label": "Back cover", "detail": ""},
                {"label": "Digital version, one screen", "detail": ""},
            ],
        },
    },
    {
        "slug": "merch", "label": "Merch capsule",
        "payload": {
            "industries": ["music", "sport", "fashion", "culture"], "mediums": ["typography", "illustration", "texture"], "sizes": ["quick", "standard"],
            "deliverables": [
                {"label": "T-shirt graphic", "detail": "Front and back"},
                {"label": "One other garment or object", "detail": ""},
                {"label": "Print-ready artwork", "detail": "Spot colours named"},
                {"label": "Product shot or mockup", "detail": ""},
                {"label": "Drop announcement graphic", "detail": ""},
            ],
        },
    },
]

MOODS = [
    {"slug": "raw", "label": "Raw", "payload": {"mediums": ["photography", "texture", "typography"], "avoid_mediums": []}},
    {"slug": "elegant", "label": "Elegant", "payload": {"mediums": ["typography", "photography"], "avoid_mediums": []}},
    {"slug": "spiritual", "label": "Spiritual", "payload": {"mediums": ["photography", "texture", "geometry"]}},
    {"slug": "rebellious", "label": "Rebellious", "payload": {"mediums": ["typography", "texture", "illustration"]}},
    {"slug": "quiet", "label": "Quiet", "payload": {"mediums": ["typography", "photography", "geometry"]}},
    {"slug": "energetic", "label": "Energetic", "payload": {"mediums": ["typography", "motion", "geometry", "illustration"]}},
    {"slug": "experimental", "label": "Experimental", "payload": {"mediums": ["typography", "geometry", "texture", "motion"]}},
    {"slug": "warm", "label": "Warm", "payload": {"mediums": ["photography", "illustration", "texture"]}},
    {"slug": "clinical", "label": "Clinical", "payload": {"mediums": ["geometry", "typography"]}},
]

VISUAL_LANGUAGES = [
    {"slug": "editorial-photography", "label": "Editorial photography", "payload": {"medium": "photography", "moods": ["elegant", "quiet", "raw", "warm"]}},
    {"slug": "documentary-imagery", "label": "Documentary imagery", "payload": {"medium": "photography", "moods": ["raw", "spiritual", "warm", "rebellious"]}},
    {"slug": "oversized-typography", "label": "Oversized typography", "payload": {"medium": "typography", "moods": ["rebellious", "energetic", "experimental", "raw"]}},
    {"slug": "quiet-typography", "label": "Quiet typographic systems", "payload": {"medium": "typography", "moods": ["quiet", "elegant", "clinical"]}},
    {"slug": "physical-textures", "label": "Physical textures", "payload": {"medium": "texture", "moods": ["raw", "warm", "spiritual", "experimental"]}},
    {"slug": "geometric-forms", "label": "Geometric forms", "payload": {"medium": "geometry", "moods": ["clinical", "experimental", "energetic", "quiet"]}},
    {"slug": "hand-drawn", "label": "Hand-drawn mark-making", "payload": {"medium": "illustration", "moods": ["raw", "warm", "rebellious", "spiritual"]}},
    {"slug": "collage", "label": "Collage and cut paper", "payload": {"medium": "texture", "moods": ["rebellious", "experimental", "raw", "energetic"]}},
    {"slug": "archive-material", "label": "Archive material", "payload": {"medium": "photography", "moods": ["spiritual", "quiet", "warm", "experimental"]}},
    {"slug": "kinetic-type", "label": "Kinetic type", "payload": {"medium": "motion", "moods": ["energetic", "experimental", "rebellious"]}},
]

ENERGIES = [
    {"slug": "quiet-to-explosive", "label": "Quiet → explosive"},
    {"slug": "minimal-to-chaotic", "label": "Minimal → chaotic"},
    {"slug": "soft-to-aggressive", "label": "Soft → aggressive"},
    {"slug": "still-to-restless", "label": "Still → restless"},
    {"slug": "heavy-to-weightless", "label": "Heavy → weightless"},
    {"slug": "cold-to-human", "label": "Cold → human"},
]

ERAS = [
    {"slug": "1970s", "label": "1970s"},
    {"slug": "1980s", "label": "1980s"},
    {"slug": "1990s", "label": "1990s"},
    {"slug": "2000s", "label": "2000s"},
    {"slug": "contemporary", "label": "Contemporary"},
    {"slug": "near-future", "label": "Near future"},
]

# tier 1 = opening constraint, tiers 2-4 arrive through MAKE IT HARDER
CONSTRAINTS = [
    {"slug": "black-plus-one", "label": "Black + one colour", "payload": {"tier": 1, "text": "Black, white and exactly one other colour. Name the colour.", "blocks": [], "conflicts": ["duotone", "no-colour"]}},
    {"slug": "two-typefaces", "label": "Maximum two typefaces", "payload": {"tier": 1, "text": "No more than two typefaces, weights included in the count.", "conflicts": ["one-typeface"]}},
    {"slug": "one-typeface", "label": "One typeface only", "payload": {"tier": 2, "text": "A single typeface family. Weight and size are your only variables.", "conflicts": ["two-typefaces"]}},
    {"slug": "photography-only", "label": "Photography only", "payload": {"tier": 1, "text": "Every image is a photograph. No illustration, no 3D, no generated imagery.", "requires_medium": "photography", "conflicts": ["no-photography", "geometry-only", "illustration-only"]}},
    {"slug": "no-photography", "label": "No photography", "payload": {"tier": 1, "text": "Not a single photograph anywhere in the work.", "blocks_medium": "photography", "conflicts": ["photography-only", "found-image"]}},
    {"slug": "geometry-only", "label": "Only geometric shapes", "payload": {"tier": 2, "text": "Circles, squares, triangles and lines. Nothing drawn freehand.", "conflicts": ["photography-only", "hand-made", "illustration-only"]}},
    {"slug": "illustration-only", "label": "Drawn imagery only", "payload": {"tier": 2, "text": "All imagery is drawn by hand or by cursor. No photography.", "blocks_medium": "photography", "conflicts": ["photography-only", "geometry-only"]}},
    {"slug": "no-gradients", "label": "No gradients", "payload": {"tier": 2, "text": "Flat colour only. No blurs, no glows, no soft shadows."}},
    {"slug": "no-logo", "label": "No conventional logo", "payload": {"tier": 2, "text": "The identity cannot rest on a mark in a corner. Find another carrier."}},
    {"slug": "poster-and-post", "label": "Poster and Instagram post", "payload": {"tier": 1, "text": "The same idea must survive at B2 and at 1080×1350."}},
    {"slug": "one-image", "label": "One image, reused", "payload": {"tier": 3, "text": "A single image across every deliverable. Crop it, don't replace it."}},
    {"slug": "type-only", "label": "Typography only", "payload": {"tier": 3, "text": "No imagery of any kind. Letters, rules and space.", "blocks_medium": "photography", "conflicts": ["photography-only", "illustration-only", "one-image", "found-image"]}},
    {"slug": "found-image", "label": "Found imagery only", "payload": {"tier": 2, "text": "Nothing shot for this project. Archive, scan, screenshot, street.", "conflicts": ["no-photography", "type-only"]}},
    {"slug": "hand-made", "label": "One element made off-screen", "payload": {"tier": 2, "text": "At least one element is made physically, then scanned or photographed.", "conflicts": ["geometry-only"]}},
    {"slug": "no-white", "label": "No white space left empty", "payload": {"tier": 3, "text": "Every surface carries something. Silence has to come from contrast instead."}},
    {"slug": "duotone", "label": "Two colours, no black", "payload": {"tier": 3, "text": "Two colours only, and neither may be black or white.", "conflicts": ["black-plus-one", "no-colour"]}},
    {"slug": "no-colour", "label": "Greyscale only", "payload": {"tier": 3, "text": "No colour at all.", "conflicts": ["black-plus-one", "duotone"]}},
    {"slug": "one-format", "label": "One format, no exceptions", "payload": {"tier": 3, "text": "Every deliverable is the same aspect ratio."}},
    {"slug": "language-barrier", "label": "Fewer than twelve words", "payload": {"tier": 4, "text": "The whole campaign carries fewer than twelve words of copy in total."}},
    {"slug": "cheap-print", "label": "Single-pass risograph", "payload": {"tier": 4, "text": "It has to print on one riso pass: one spot colour on uncoated stock."}},
    {"slug": "no-centre", "label": "Nothing centred", "payload": {"tier": 4, "text": "No centred alignment anywhere, including the small print."}},
    {"slug": "upside-down", "label": "Readable from two directions", "payload": {"tier": 4, "text": "The main composition must work rotated 180°."}},
]

AUDIENCE_TEMPLATES = [
    {"slug": "aud-scene", "label": "scene", "payload": {"industries": ["music", "art", "culture"], "template": "{age} people building a {industry_word} scene in {location} with no institutional money behind them"}},
    {"slug": "aud-newcomers", "label": "newcomers", "payload": {"industries": ["food", "beauty", "fashion"], "template": "people who moved to {location} in the last two years and are still deciding where they belong"}},
    {"slug": "aud-practitioners", "label": "practitioners", "payload": {"industries": ["art", "architecture", "publishing", "film"], "template": "working {industry_word} practitioners in {location} who are tired of being marketed to"}},
    {"slug": "aud-teens", "label": "teenagers", "payload": {"industries": ["sport", "music", "fashion", "technology"], "template": "teenagers in {location} who find everything first and abandon it fastest"}},
    {"slug": "aud-regulars", "label": "regulars", "payload": {"industries": ["food", "sport", "culture"], "template": "people who live within fifteen minutes of the door and would come weekly if they had a reason"}},
    {"slug": "aud-sceptics", "label": "sceptics", "payload": {"industries": ["technology", "beauty", "publishing"], "template": "people in {location} who have been disappointed by this category before and expect to be again"}},
    {"slug": "aud-diaspora", "label": "diaspora", "payload": {"industries": ["music", "food", "culture", "fashion"], "template": "the {location} diaspora abroad, who want it to look like home without looking like a postcard"}},
    {"slug": "aud-first-timers", "label": "first-timers", "payload": {"industries": ["art", "culture", "film"], "template": "people in {location} who have never walked into a place like this and assume it isn't for them"}},
    {"slug": "aud-independents", "label": "independents", "payload": {"industries": ["music", "fashion", "art", "publishing"], "template": "young independent {industry_word} people trying to establish themselves in {location}"}},
]

INDUSTRY_WORDS = {
    "fashion": "fashion", "music": "music", "food": "food", "art": "art", "film": "film",
    "technology": "tech", "architecture": "architecture", "beauty": "beauty", "culture": "cultural",
    "sport": "sport", "publishing": "editorial",
}

PROBLEM_TEMPLATES = [
    {"slug": "prob-invisible", "label": "invisible", "payload": {"template": "{client} is good and nobody knows. They need {project_lower} that makes {audience_short} stop scrolling and physically turn up."}},
    {"slug": "prob-outgrown", "label": "outgrown", "payload": {"template": "{client} has outgrown the identity it built for itself. The work is better than the way it looks, and in {location} that gap is now costing them."}},
    {"slug": "prob-launch", "label": "launch", "payload": {"template": "{client} launches in {location} in six weeks with no media budget. The {project_lower} has to do the work that money usually does."}},
    {"slug": "prob-wrong-crowd", "label": "wrong crowd", "payload": {"template": "{client} is attracting the wrong crowd. The {project_lower} has to speak clearly to {audience_short} and quietly close the door on everyone else."}},
    {"slug": "prob-competition", "label": "competition", "payload": {"template": "Three competitors opened in {location} this year and all of them look identical. {client} needs {project_lower} that cannot be copied by next season."}},
    {"slug": "prob-return", "label": "return", "payload": {"template": "{client} disappeared for two years. This {project_lower} is how they come back, and it cannot look like nostalgia."}},
]

HEADLINES = [
    "The brief chose you.",
    "Constraints first. Ideas second.",
    "This is the problem. You are the solution.",
    "No committee. No moodboard. Go.",
]
