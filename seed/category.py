"""Seed Category: a fixed list of real hobby categories (not scaled). Owner: Yusuf Taş"""
from seed.common import insert_many

CATEGORIES = [
    ("Pottery", "Hand building and wheel throwing with clay."),
    ("Painting", "Watercolor, acrylic and oil painting techniques."),
    ("Photography", "Camera skills, composition and photo editing."),
    ("Woodworking", "Building small furniture and objects from wood."),
    ("Cooking", "Hands-on cooking and baking classes."),
    ("Knitting", "Knitting and crochet for all levels."),
    ("Music", "Learning to play instruments and music theory."),
    ("Dance", "Salsa, tango, contemporary and other dance styles."),
    ("Calligraphy", "Modern and traditional lettering."),
    ("Gardening", "Growing plants, herbs and vegetables."),
    ("Jewelry Making", "Designing and crafting rings, necklaces and earrings."),
    ("Candle Making", "Making scented and decorative candles."),
]


def seed(conn, fake, rng, scale):
    insert_many(conn, "INSERT INTO Category (name, description) VALUES (%s, %s)", CATEGORIES)
