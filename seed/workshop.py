from datetime import timedelta

from seed.common import NOW, fetch_all, insert_many, random_datetime, weighted_choice

COUNT = 200
LEVELS = ["Beginner", "Intermediate", "Advanced", "Weekend", "Evening", "Introduction to"]
TOPICS = {
    "Pottery": ["Wheel Throwing", "Hand Building", "Glazing Techniques", "Ceramic Mugs"],
    "Painting": ["Watercolor Landscapes", "Acrylic Portraits", "Oil Painting Basics", "Urban Sketching"],
    "Photography": ["Street Photography", "Portrait Lighting", "Night Photography", "Photo Editing"],
    "Woodworking": ["Wooden Spoon Carving", "Build a Bookshelf", "Wood Turning", "Cutting Boards"],
    "Cooking": ["Italian Pasta", "Sourdough Baking", "Thai Cuisine", "French Pastry"],
    "Knitting": ["Knitting Scarves", "Crochet Amigurumi", "Sweater Knitting", "Knitted Socks"],
    "Music": ["Acoustic Guitar", "Piano Basics", "Ukulele", "Songwriting"],
    "Dance": ["Salsa", "Argentine Tango", "Contemporary Dance", "Swing Dance"],
    "Calligraphy": ["Modern Calligraphy", "Brush Lettering", "Gothic Script", "Copperplate"],
    "Gardening": ["Balcony Gardening", "Herb Gardens", "Indoor Plants", "Composting"],
    "Jewelry Making": ["Silver Rings", "Beaded Necklaces", "Wire Wrapping", "Resin Jewelry"],
    "Candle Making": ["Soy Candles", "Scented Candles", "Beeswax Candles", "Container Candles"],
}


# Workshop descriptions are built from short, realistic sentences: one about the level,
# one about the craft and one practical note.
LEVEL_TEXT = {
    "Beginner": "A course for complete beginners: no experience is needed.",
    "Intermediate": "For participants who already know the basics and want to build on them.",
    "Advanced": "For experienced makers who want to refine their technique.",
    "Weekend": "A relaxed weekend course with plenty of time for your own project.",
    "Evening": "Calm evening classes that fit after a working day.",
    "Introduction to": "A friendly first look at the essential tools and techniques.",
}
CATEGORY_TEXT = {
    "Pottery": ["You will work with stoneware clay and take home your fired pieces.",
                "Each session ends with time at the wheel and feedback on your pieces."],
    "Painting": ["We cover colour mixing, composition and layering step by step.",
                 "Every class finishes with a small painting you can take home."],
    "Photography": ["Bring your own camera; a phone camera is fine for the first sessions.",
                    "Sessions combine short demonstrations with photo walks around the city."],
    "Woodworking": ["You will learn to use hand tools safely and finish your own piece.",
                    "All wood and finishing oils are included in the price."],
    "Cooking": ["We cook together in small groups and eat what we make at the end.",
                "You will take home printed recipes for every dish we prepare."],
    "Knitting": ["Yarn and needles are provided, and you keep everything you make.",
                 "We go through the stitches slowly, with one-to-one help when you need it."],
    "Music": ["Instruments are available to borrow during class.",
              "Each session mixes technique, simple songs and playing together."],
    "Dance": ["No partner is needed: we rotate partners during class.",
              "Wear comfortable shoes; each class starts with a short warm-up."],
    "Calligraphy": ["Pens, nibs, ink and practice paper are included.",
                    "You will practise letterforms first and finish with a framed piece."],
    "Gardening": ["We work with real plants and you take a pot home after each class.",
                  "You will learn about soil, light and watering for small spaces."],
    "Jewelry Making": ["All tools and materials are provided, including silver wire and beads.",
                       "You will design and finish a wearable piece in every session."],
    "Candle Making": ["We use natural waxes, cotton wicks and essential oils.",
                      "You will pour and decorate several candles to take home."],
}
GENERIC_TEXT = ["All materials are provided and you keep what you make."]
CLOSING_TEXT = [
    "Groups are small, so the instructor can help everyone.",
    "Classes meet once a week at the same time and place.",
    "Suitable for adults of all ages.",
    "Please arrive ten minutes early for the first session.",
]


def seed(conn, fake, rng, scale):
    instructors = fetch_all(
        conn, "SELECT instructor_id, registered_at FROM Instructor WHERE approval_status = 'APPROVED'"
    )
    categories = fetch_all(conn, "SELECT category_id, name FROM Category")
    admin_ids = [r["admin_id"] for r in fetch_all(conn, "SELECT admin_id FROM Admin")]
    rows = []
    for _ in range(COUNT * scale):
        inst = rng.choice(instructors)
        cat = rng.choice(categories)
        title = f"{rng.choice(LEVELS)} {rng.choice(TOPICS.get(cat['name'], ['Workshop']))}"
        status = weighted_choice(rng, [("APPROVED", 85), ("PENDING", 10), ("REJECTED", 5)])
        published = status == "APPROVED" and rng.random() < 0.9
        level = "Introduction to" if title.startswith("Introduction to") else title.split(" ", 1)[0]
        description = " ".join([
            LEVEL_TEXT[level],
            rng.choice(CATEGORY_TEXT.get(cat["name"], GENERIC_TEXT)),
            rng.choice(CLOSING_TEXT),
        ])
        rows.append((
            inst["instructor_id"],
            cat["category_id"],
            title,
            description,
            round(rng.uniform(150, 2500), 0),
            published,
            status,
            None if status == "PENDING" else rng.choice(admin_ids),
            random_datetime(rng, inst["registered_at"], NOW - timedelta(days=60)),
        ))
    insert_many(
        conn,
        "INSERT INTO Workshop (instructor_id, category_id, title, description, price, is_published, "
        "approval_status, approval_admin_id, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        rows,
    )
