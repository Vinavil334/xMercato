import io

from PIL import Image

from xmercato import share_card


def _size(png: bytes) -> tuple[int, int]:
    img = Image.open(io.BytesIO(png))
    assert img.format == "PNG"
    return img.size


def test_player_card_is_a_1200x630_png():
    name = "Un Nome Molto Lungo Per Vedere Se Si Restringe Bene"
    stats = [("Valore", "15 mln"), ("Minuti", "72%")]
    assert _size(share_card.player(name, "Roma", "Centravanti, 24 anni", stats)) == (1200, 630)
    assert _size(share_card.player("X", "Nessuno", "", [])) == (1200, 630)


def test_club_card_is_a_portrait_png():
    needs = [("Terzino destro", [("Nome Lunghissimo " * 4, "Club, 24 anni " * 6)])] * 3
    stats = [("Posto previsto", "4°"), ("Va in Champions", "55%"), ("Valore", "310 mln")]
    assert _size(share_card.club("Juventus", "Mercato di gennaio 2027", stats, needs)) == (
        1080,
        1350,
    )
