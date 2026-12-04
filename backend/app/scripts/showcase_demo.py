"""Avis d'experts d'essai pour l'accueil, en attendant les vrais.

    docker compose exec api python -m app.scripts.showcase_demo
    docker compose exec api python -m app.scripts.showcase_demo --remove

Ajoute trois avis fictifs, publiés et marqués « Exemple » (nom et organisation), avec une
photo générée (initiales) enregistrée en base comme une vraie. `--remove` les retire tous ;
les avis saisis dans le back-office ne sont jamais touchés. Les vrais avis se saisissent dans
Back-office > Site public, avec l'accord écrit de chaque personne.
"""

import argparse
import asyncio
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import delete, select

from app.core.db import system_session
from app.models import SiteTestimonial

MARK = "(Exemple)"

SAMPLES = [
    {
        "author_name": f"Amani K. {MARK}",
        "role_fr": "Responsable suivi-évaluation",
        "role_en": "Monitoring and evaluation lead",
        "organization": "ONG partenaire, Goma",
        "quote_fr": "Le cadre logique proposé à partir de notre document de projet nous a fait "
        "gagner plusieurs jours. Nous relisons, ajustons et validons : l'équipe garde la main.",
        "quote_en": "The logframe proposed from our project document saved us several days. "
        "We review, adjust and approve: the team stays in control.",
        "color": (15, 95, 88),
    },
    {
        "author_name": f"Grâce M. {MARK}",
        "role_fr": "Cheffe de projet",
        "role_en": "Project manager",
        "organization": "Consortium humanitaire, Bukavu",
        "quote_fr": "Les agents saisissent sur le téléphone même sans réseau, et le tableau de "
        "bord se met à jour dès leur retour. Les rapports au bailleur partent plus vite.",
        "quote_en": "Field agents enter data on their phones even without network, and the "
        "dashboard updates as soon as they are back. Donor reports go out faster.",
        "color": (229, 154, 47),
    },
    {
        "author_name": f"Patrick N. {MARK}",
        "role_fr": "Consultant évaluateur",
        "role_en": "Evaluation consultant",
        "organization": "Cabinet indépendant, Kinshasa",
        "quote_fr": "Chaque phrase du rapport renvoie à sa source. Pour une évaluation, cette "
        "traçabilité change tout.",
        "quote_en": "Every sentence of the report links back to its source. For an evaluation, "
        "that traceability makes all the difference.",
        "color": (26, 156, 145),
    },
]


def avatar(name: str, color: tuple[int, int, int]) -> bytes:
    """Photo d'essai : initiales blanches sur un disque de couleur, PNG transparent."""
    size = 240
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((0, 0, size - 1, size - 1), fill=(*color, 255))
    initials = "".join(part[0] for part in name.replace(MARK, "").split()[:2]).upper()
    try:
        font: ImageFont.FreeTypeFont | ImageFont.ImageFont = ImageFont.load_default(size=96)
    except TypeError:
        font = ImageFont.load_default()
    draw.text((size / 2, size / 2), initials, fill="white", font=font, anchor="mm")
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


async def main(remove: bool) -> None:
    async with system_session() as session:
        await session.execute(
            delete(SiteTestimonial).where(SiteTestimonial.author_name.like(f"%{MARK}"))
        )
        if remove:
            await session.commit()
            print("Avis d'essai retirés.")
            return
        count = await session.scalar(select(SiteTestimonial.id).limit(1))
        offset = 100 if count else 0
        for index, sample in enumerate(SAMPLES, start=1):
            values = {key: value for key, value in sample.items() if key != "color"}
            session.add(
                SiteTestimonial(
                    **values,
                    photo=avatar(sample["author_name"], sample["color"]),  # type: ignore[arg-type]
                    consent=True,
                    published=True,
                    position=offset + index,
                )
            )
        await session.commit()
    print(f"{len(SAMPLES)} avis d'essai publiés sur l'accueil (marqués « {MARK} »).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--remove", action="store_true", help="retirer les avis d'essai")
    asyncio.run(main(parser.parse_args().remove))
