"""Character class and signature move adapt to any creator: they are chosen across reels, Shorts
and long-form, by views relative to each format's typical views (not raw views)."""
from conftest import add_post, days_ago


def _tag(db, platform, post_id, pillar, hook):
    db.execute("INSERT INTO content_tags (platform, post_id, pillar, hook_type) VALUES (?,?,?,?)",
               (platform, post_id, pillar, hook))
    db.commit()


def _identity(db):
    from backend.app import game
    return game.character(db)["identity"]


def test_youtube_only_creator_gets_a_class_and_move(db):
    for i in range(8):  # how-to Shorts do 2x the typical Short; storytelling Shorts are typical
        add_post(db, "youtube", f"s{i}", "short", days_ago(i + 2), views=2000)
        _tag(db, "youtube", f"s{i}", "educational", "how_to")
    for i in range(8):
        add_post(db, "youtube", f"t{i}", "short", days_ago(i + 2), views=500)
        _tag(db, "youtube", f"t{i}", "entertainment", "humor")
    ident = _identity(db)
    assert ident["class"]["name"] == "Teacher"
    assert ident["signature_move"]["name"] == "Field Manual"


def test_formats_are_compared_by_index_not_raw_views(db):
    # Reels get far more raw views, but long-form "personal story" videos beat their own format by more.
    for i in range(8):
        add_post(db, "instagram", f"r{i}", "reel", days_ago(i + 2), views=10_000 if i % 2 else 12_000)
        _tag(db, "instagram", f"r{i}", "entertainment", "humor")
    for i in range(8):
        add_post(db, "youtube", f"l{i}", "long", days_ago(i + 2), views=300 if i < 4 else 900)
        _tag(db, "youtube", f"l{i}", "personal_story" if i >= 4 else "entertainment", "question")
    for i in range(4, 12):  # 4 more personal-story long-form videos so that pillar reaches 8
        add_post(db, "youtube", f"m{i}", "long", days_ago(i + 2), views=900)
        _tag(db, "youtube", f"m{i}", "personal_story", "question")
    assert _identity(db)["class"]["name"] == "Observer"


def test_not_enough_tagged_videos_is_a_drifter(db):
    add_post(db, "youtube", "x", "long", days_ago(3), views=100)
    _tag(db, "youtube", "x", "educational", "how_to")
    ident = _identity(db)
    assert ident["class"]["name"] == "Drifter" and ident["signature_move"] is None


def test_every_hook_type_has_a_signature_move():
    from backend.app.game import MOVES
    from backend.app.tagging import HOOK_TYPES

    assert set(MOVES) == set(HOOK_TYPES) - {"unclear"}
    assert HOOK_TYPES[-1] == "unclear" and len(set(HOOK_TYPES)) == len(HOOK_TYPES)


def test_retag_hooks_keeps_other_fields_and_respects_reviews(db, monkeypatch):
    from backend.app import tagging

    add_post(db, "instagram", "a", "reel", days_ago(3), views=10, caption="Stop doing this with your camera")
    add_post(db, "instagram", "b", "reel", days_ago(4), views=10, caption="5 places nobody visits")
    db.execute("""INSERT INTO content_tags (platform, post_id, pillar, hook_type, topic, reviewed, tag_source)
                  VALUES ('instagram','a','educational','bold_claim','camera tips',1,'reviewed'),
                         ('instagram','b','entertainment','place_reveal','hidden spots',0,'claude')""")
    db.commit()
    monkeypatch.setattr(tagging, "get_secret", lambda name: "key")
    monkeypatch.setattr(tagging, "_call", lambda purpose, user, schema, **kw: {"hooks": [
        {"post_id": "a", "hook_type": "myth_or_mistake", "confidence": 0.8},
        {"post_id": "b", "hook_type": "list_or_ranking", "confidence": 0.7}]})

    tagging.retag_hooks()  # reviewed post "a" must stay untouched
    assert tuple(db.execute("SELECT hook_type, reviewed FROM content_tags WHERE post_id='a'").fetchone()) == ("bold_claim", 1)
    assert db.execute("SELECT hook_type FROM content_tags WHERE post_id='b'").fetchone()[0] == "list_or_ranking"

    tagging.retag_hooks(include_reviewed=True)
    row = db.execute("SELECT hook_type, pillar, topic, reviewed FROM content_tags WHERE post_id='a'").fetchone()
    assert tuple(row) == ("myth_or_mistake", "educational", "camera tips", 0)
