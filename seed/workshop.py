"""Seed Workshop: 200 x scale listings owned by approved instructors. Owner: Yahya Ara"""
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
        description = (
            f"A hands-on {cat['name'].lower()} workshop. {fake.paragraph(nb_sentences=3)}"
        )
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
