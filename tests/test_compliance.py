import pytest

from engine.compliance import check_text, passes
from engine.config import DEFAULT_KNOWLEDGE_BASE
from engine.knowledge import load_knowledge_base

# Special characters by code point (the repo bans literal em dashes).
EM, EN, NB_HYPHEN, TWO_EM, APOS = chr(0x2014), chr(0x2013), chr(0x2011), chr(0x2E3A), chr(0x2019)


@pytest.mark.parametrize(
    "text,rule",
    [
        # Em dashes and their stand-ins
        (f"Answered fast {EM} every time.", "em-dash"),
        ("Answered fast -- every time.", "em-dash"),
        ("fast---every time", "em-dash"),
        ("fast-- every time", "em-dash"),
        ("fast --every time", "em-dash"),
        ("Answered fast --", "em-dash"),
        (f"fast {TWO_EM} every", "em-dash"),
        (f"Answered fast {EN} every time.", "em-dash"),
        # "AI" in every shape social copy uses
        ("An AI receptionist for your spa.", "ai-word"),
        ("Our A.I. answers calls.", "ai-word"),
        ("Powered by artificial intelligence.", "ai-word"),
        ("Artificial Intelligence for med spas", "ai-word"),
        ("ARTIFICIAL INTELLIGENCE", "ai-word"),
        ("#AI #medspa", "ai-word"),
        ("your new ai front desk", "ai-word"),
        ("Ai receptionist", "ai-word"),
        ("AIs answer calls", "ai-word"),
        ("#AIReceptionist", "ai-word"),
        ("#AIassistant", "ai-word"),
        ("#MedSpaAI", "ai-word"),
        ("#medspaAI", "ai-word"),
        ("Built on GenAI", "ai-word"),
        ("AIpowered front desk", "ai-word"),
        ("#AiReceptionist", "ai-word"),
        # Booked, confirmed, books appointments
        ("Your client is booked for Tuesday.", "booked-confirmed"),
        ("Appointment confirmed!", "booked-confirmed"),
        ("No waiting and you're booked.", "booked-confirmed"),  # negation too far away
        ("It books appointments while you sleep.", "books-appointments"),
        ("We book appointments for you.", "books-appointments"),
        ("It books every appointment.", "books-appointments"),
        ("It books new appointments.", "books-appointments"),
        ("It confirms bookings.", "books-appointments"),
        # 24/7 booking in any wording
        ("24/7 booking for your practice", "24-7-booking"),
        ("24/7 online booking", "24-7-booking"),
        ("24/7 appointment booking", "24-7-booking"),
        ("Booking 24/7", "24-7-booking"),
        ("24-7 booking", "24-7-booking"),
        # Replacing people
        ("It replaces your receptionist.", "replaces-staff"),
        ("Finally, replace the front desk.", "replaces-staff"),
        ("Replaces your receptionists", "replaces-staff"),
        ("Replaces your front-desk team", "replaces-staff"),
        ("Replace receptionists today", "replaces-staff"),
        ("a replacement for your receptionist", "replaces-staff"),
        ("replaces your provider", "replaces-staff"),
        # HIPAA
        ("Fully HIPAA compliant.", "hipaa"),
        ("HIPAA-compliant answering", "hipaa"),
        (f"HIPAA{NB_HYPHEN}compliant answering", "hipaa"),
        ("Compliant with HIPAA.", "hipaa"),
        # Guarantees, the untraced figure, prices, places left
        ("Guaranteed revenue every month.", "guaranteed"),
        ("79% of callers book elsewhere.", "untraced-stat"),
        ("79 percent of callers book elsewhere.", "untraced-stat"),
        ("Now ~~$99~~ $79 a month", "struck-price"),
        ("Only 3 places left at this price", "places-left"),
        ("12 introductory spots remaining", "places-left"),
        ("only three places left", "places-left"),
        ("12 places are left", "places-left"),
        ("Was $99, now $79.", "two-prices"),
    ],
)
def test_each_banned_thing_is_caught(text, rule):
    assert rule in {v.rule for v in check_text(text)}, check_text(text)


@pytest.mark.parametrize(
    "text",
    [
        "Stop losing bookings to voicemail.",  # "booking(s)" is fine; "booked" is not
        "She said the email was maintained daily.",  # 'ai' inside words is not the word AI
        "SAID, MAIL, BRAIN and TRAINING in capitals.",
        "Callers pick a time you are free. You approve it in one click.",
        "$79 a month, month to month, no setup fee.",
        "A virtual assistant that answers the calls your med spa cannot take.",
        "Your team gets a confirmation text when you approve.",  # "confirmation" is fine
        "3" + EN + "5 ideas a day.",  # an unspaced en dash in a range is not an em dash
        # The brand voice says plainly what it does not do: these must pass.
        "It does not replace your front desk.",
        "It never replaces your receptionist.",
        f"It doesn{APOS}t replace your team.",
        "Not booked until you approve it.",
        "Nothing is confirmed until you say so.",
        "It never books appointments by itself.",
        "Guarantees nothing it cannot do.",
        "Covers 79% of the time you are busy.",
    ],
)
def test_ordinary_copy_passes(text):
    assert passes(text), check_text(text)


def test_the_knowledge_bases_own_example_lines_pass():
    # The Brand section's example lines are approved copy: the checks must never refuse them.
    kb = load_knowledge_base(DEFAULT_KNOWLEDGE_BASE)
    brand = kb.sections["Brand"]
    lines = [line.strip()[3:-1] for line in brand.splitlines() if line.strip().startswith('- "')]
    assert len(lines) >= 3
    for line in lines:
        assert passes(line), (line, check_text(line))


def test_violations_say_where_and_in_order():
    found = check_text(f"Booked! And it is HIPAA compliant {EM} truly.")
    assert [v.rule for v in found] == ["booked-confirmed", "hipaa", "em-dash"]
    assert "HIPAA compliant" in found[1].excerpt
