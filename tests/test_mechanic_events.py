from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.core.database import Base
from src.core.game_persistence import (
    load_mechanic_events,
    record_mechanic_event,
)
from src.core.dm_engine import DungeonMaster


def make_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)()


def test_mechanic_events_are_persisted_newest_last_and_capped():
    db = make_db()

    for idx in range(55):
        record_mechanic_event(
            db,
            "dice_roll",
            f"Roll {idx}",
            f"Rolled {idx}.",
            {"total": idx},
        )

    events = load_mechanic_events(db)
    assert len(events) == 50
    assert events[0]["title"] == "Roll 5"
    assert events[-1]["title"] == "Roll 54"
    assert events[-1]["payload"]["total"] == 54


def test_dm_context_includes_character_perk_and_mechanic_events():
    dm = DungeonMaster(vault=None, llm_router=None)

    context = dm.build_context(
        world_context="The Iron Road is tense.",
        memory_context="No significant past events.",
        history="User: I test the lock.",
        player_input="I open the door.",
        character={
            "name": "Veyra",
            "race": "Tiefling",
            "character_class": "Rogue",
            "level": 1,
            "hp": 8,
            "max_hp": 8,
            "ac": 14,
            "backstory": "A thief with a dangerous ledger.",
            "ally": "Mara",
            "rival": "Odran",
            "signature_perk": {
                "name": "Trouble's Favorite Key",
                "description": "She spots risky shortcuts.",
            },
            "signature_hook": "Pressure the stolen ledger.",
        },
        weapon_name="silvered dagger",
        mechanic_context=(
            "VISIBLE GAME STATE:\n"
            "Equipped items: main_hand: silvered dagger\n"
            "Recent mechanical events:\n"
            "- Stealth check: Stealth succeeded: rolled 17 + 3 = 20 vs DC 15."
        ),
    )

    assert "Signature perk: Trouble's Favorite Key" in context
    assert "Recent mechanical events" in context
    assert "Stealth succeeded" in context
    assert "main_hand: silvered dagger" in context
