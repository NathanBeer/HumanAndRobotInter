"""
RobotActions.py
Maps spoken commands ("תשב", "תיתן יד") to the XGO's built-in action IDs,
so the robot behaves like a dog responding to instructions, not just a
search-and-fetch machine.

The action IDs below were VERIFIED by running discover_actions.py and
watching what the robot actually did - they are not guesses. The xgolib
library exposes actions only by number and documents none of them.

Observed behaviour of every action ID:
    1  - crouches down (lying/prone)
    2  - stands up, taller than idle
    3  - crouches and walks forward
    4  - turns 360 degrees
    5  - walks in place
    6  - quick push-up-like motion
    7  - nods head, body rocking left/right   (roll axis)
    8  - stretches                            (pitch axis)
    9  - looks left and right                 (yaw axis)
    10 - does 7, 8 and 9 combined             (three-axis)
    11 - crouches and shakes a back leg
    12 - SITS (rears its front up, which reads as 'looking up' side-on)
    13 - waves one front paw
    14 - deep stretch
    15 - waves its body
    16 - dances
    17 - lowers back legs only and shakes them (begging)
    18 - like 17 but front legs, then creeps forward
    19 - shakes hand / gives paw
    20 - (not suitable for a demo - deliberately not mapped below)
    21 - push-ups
    22 - rotates body on the y axis
    23 - rotates
    24 - rotates while pushing its head forward
    255 - reset to neutral standing pose
"""

import RobotLanguage

# Action ID -> how long it takes (seconds). Taken from xgolib's ActionTime
# table. We manage this sleep ourselves because xgolib's own action(wait=True)
# is buggy - it raises NameError on a bare `ActionTime` reference.
ACTION_TIMES = {
    1: 3, 2: 3, 3: 5, 4: 5, 5: 4, 6: 4, 7: 4, 8: 4, 9: 4, 10: 7,
    11: 7, 12: 5, 13: 7, 14: 10, 15: 6, 16: 6, 17: 4, 18: 6, 19: 10, 20: 9,
    21: 8, 22: 7, 23: 6, 24: 7, 255: 1,
}

RESET_ACTION = 255

# Actions that leave the robot in a non-standing pose. After these, it must
# be reset to standing before it can walk or turn again - otherwise a search
# would be attempted while the robot is sitting or lying down.
POSED_ACTIONS = {1, 12, 17}


# ---------------------------------------------------------------------------
# Voice command -> action
# ---------------------------------------------------------------------------
TRICKS = {
    "sit": {
        # Verified by watching the robot: 12 is the sitting posture. It was
        # first noted as "looks up" because a sitting dog rears its front
        # end up, which looks like that side-on.
        "action_id": 12,
        "he_words": ["תשב", "שב", "לשבת"],
        "he_reply": "מתיישב.",
        "en_words": ["sit", "sit down"],
        "en_reply": "Sitting.",
    },
    "beg": {
        # 17 - lowers the back legs and shakes them
        "action_id": 17,
        "he_words": ["תתחנן", "תבקש", "בקש"],
        "he_reply": "מתחנן.",
        "en_words": ["beg"],
        "en_reply": "Begging.",
    },
    "shake_hand": {
        "action_id": 19,
        "he_words": ["תלחץ יד" ,"תיתן יד", "תן יד", "לחיצת יד", "יד"],
        "he_reply": "נותן יד.",
        "en_words": ["shake", "give paw", "paw", "hand"],
        "en_reply": "Giving you my paw.",
    },
    "lie_down": {
        "action_id": 1,
        "he_words": ["תשכב", "שכב", "לשכב", "ארצה"],
        "he_reply": "נשכב.",
        "en_words": ["lie down", "lay down", "down"],
        "en_reply": "Lying down.",
    },
    "stand": {
        "action_id": 2,
        "he_words": ["תעמוד", "עמוד", "תקום", "קום"],
        "he_reply": "עומד.",
        "en_words": ["stand", "stand up", "get up"],
        "en_reply": "Standing up.",
    },
    "wave": {
        "action_id": 13,
        # "שלום" is deliberately NOT here - it means both hello and goodbye in
        # Hebrew, so it would clash with the goodbye trigger.
        "he_words": ["נופף יד" ,"תנופף", "נופף", "תגיד שלום"],
        "he_reply": "שלום!",
        "en_words": ["wave", "say hello", "hello"],
        "en_reply": "Hello!",
    },
    "dance": {
        "action_id": 16,
        "he_words": ["תרקוד", "רקוד", "לרקוד"],
        "he_reply": "רוקד!",
        "en_words": ["dance"],
        "en_reply": "Dancing!",
    },
    "stretch": {
        "action_id": 14,
        "he_words": ["תתמתח", "התמתח", "מתיחות"],
        "he_reply": "מתמתח.",
        "en_words": ["stretch"],
        "en_reply": "Stretching.",
    },
    "spin": {
        "action_id": 4,
        "he_words": ["תסתובב", "הסתובב", "סיבוב"],
        "he_reply": "מסתובב!",
        "en_words": ["spin", "turn around"],
        "en_reply": "Spinning!",
    },
    "push_ups": {
        "action_id": 21,
        "he_words": ["שכיבות סמיכה", "תעשה שכיבות סמיכה", "תתאמן"],
        "he_reply": "עושה שכיבות סמיכה.",
        "en_words": ["push up", "push ups", "pushups"],
        "en_reply": "Doing push-ups.",
    },
    "look_around": {
        "action_id": 9,
        "he_words": ["תסתכל", "תסתכל מסביב", "תבדוק"],
        "he_reply": "מסתכל מסביב.",
        "en_words": ["look around", "look"],
        "en_reply": "Looking around.",
    },
    "march": {
        "action_id": 5,
        "he_words": ["תצעד", "צעד במקום"],
        "he_reply": "צועד במקום.",
        "en_words": ["march"],
        "en_reply": "Marching in place.",
    },
    "reset": {
        "action_id": RESET_ACTION,
        "he_words": ["תחזור למקום", "עמידה רגילה", "אתחול"],
        "he_reply": "חוזר למצב רגיל.",
        "en_words": ["reset", "normal", "stand normal"],
        "en_reply": "Resetting.",
    },
}


def _words_for(trick):
    key = "he_words" if RobotLanguage.LANGUAGE == "he" else "en_words"
    return trick[key]


def _reply_for(trick):
    key = "he_reply" if RobotLanguage.LANGUAGE == "he" else "en_reply"
    return trick[key]


def match_trick(text):
    """
    Checks whether the user's utterance is a trick command rather than a
    request to find an object.

    Returns (action_id, reply_text, trick_name) if it matches, else None.

    Longer trigger phrases are checked first, so "תיתן יד" wins over the
    single word "יד", and "שכיבות סמיכה" isn't shadowed by something shorter.
    """
    if not text:
        return None

    text = text.strip()
    words = text.split()

    # Build a flat list of (phrase, trick_name, trick) and sort by phrase
    # length descending, so the most specific command matches first.
    candidates = []
    for name, trick in TRICKS.items():
        for phrase in _words_for(trick):
            candidates.append((phrase, name, trick))
    candidates.sort(key=lambda c: len(c[0]), reverse=True)

    for phrase, name, trick in candidates:
        if phrase in text or phrase in words:
            return trick["action_id"], _reply_for(trick), name

    return None


def action_duration(action_id):
    """How long to wait for an action to finish. Defaults to 5s if unknown."""
    return ACTION_TIMES.get(action_id, 5)


def leaves_robot_posed(action_id):
    """
    True if this action ends with the robot sitting/lying rather than
    standing - meaning it must be reset before it can walk or turn.
    """
    return action_id in POSED_ACTIONS