"""
RobotLanguage.py
Central place for everything language-related: which language the robot
speaks/listens in, all the phrases it says, and the Hebrew -> English
translation of object names.

WHY A TRANSLATION LAYER IS NEEDED:
YOLO only knows English class names ("person", "chair", "tv"). If the user
speaks Hebrew, speech-to-text gives us Hebrew words, which would never match
YOLO's English labels. So we translate the user's Hebrew object name into
the English COCO class name before searching, and translate it back into
Hebrew when speaking about it.

TO SWITCH LANGUAGES: change LANGUAGE below to "he" or "en".
"""

import re

LANGUAGE = "he"   # "he" for Hebrew, "en" for English

# Language codes for the speech services.
# gTTS uses "iw" for Hebrew in older versions and "he" in newer ones -
# RobotSpeech tries "he" first and falls back to "iw" automatically.
GTTS_LANG = {"he": "he", "en": "en"}[LANGUAGE]
# Google speech recognition language tag.
STT_LANG = {"he": "he-IL", "en": "en-US"}[LANGUAGE]


# ---------------------------------------------------------------------------
# Hebrew -> English object names (YOLO/COCO classes)
# ---------------------------------------------------------------------------
# Only the classes you'd realistically demo with are here. Add more as needed -
# the English side MUST exactly match a name in RobotSeeing.COCO_CLASSES.
#
# NOTE: I'm confident about the common ones (person/chair/bottle/etc), but you
# should sanity-check the less common translations yourself - you're the native
# speaker here, and a wrong word means the robot silently won't understand it.
HEBREW_TO_ENGLISH = {
    # people & animals
    "אדם": "person",
    "איש": "person",
    "בנאדם": "person",
    "אנשים": "person",
    "חתול": "cat",
    "כלב": "dog",
    "ציפור": "bird",

    # furniture
    "כיסא": "chair",
    "כסא": "chair",
    "כיסאות": "chair",
    "ספה": "couch",
    "מיטה": "bed",
    "שולחן": "dining table",
    "אסלה": "toilet",
    "עציץ": "potted plant",

    # electronics
    "טלוויזיה": "tv",
    "מסך": "tv",
    "מחשב": "laptop",
    "לפטופ": "laptop",
    "מקלדת": "keyboard",
    "עכבר": "mouse",
    "טלפון": "cell phone",
    "פלאפון": "cell phone",
    "נייד": "cell phone",
    "שלט": "remote",
    "שעון": "clock",

    # kitchen
    "בקבוק": "bottle",
    "כוס": "cup",
    "מזלג": "fork",
    "סכין": "knife",
    "כף": "spoon",
    "קערה": "bowl",
    "מיקרוגל": "microwave",
    "תנור": "oven",
    "מקרר": "refrigerator",
    "כיור": "sink",
    "טוסטר": "toaster",

    # food
    "בננה": "banana",
    "תפוח": "apple",
    "תפוז": "orange",
    "פיצה": "pizza",
    "עוגה": "cake",
    "גזר": "carrot",
    "כריך": "sandwich",

    # misc objects
    "ספר": "book",
    "תיק": "backpack",
    "מזוודה": "suitcase",
    "מטריה": "umbrella",
    "מספריים": "scissors",
    "אגרטל": "vase",
    "דובי": "teddy bear",
    "כדור": "sports ball",
    "מברשת שיניים": "toothbrush",
    "אופניים": "bicycle",
    "מכונית": "car",
    "אוטו": "car",
}

# Reverse map, for speaking an object's name back to the user in Hebrew.
# Where several Hebrew words map to the same English class, the first one
# listed above wins as the "preferred" word to say out loud.
ENGLISH_TO_HEBREW = {}
for _he, _en in HEBREW_TO_ENGLISH.items():
    if _en not in ENGLISH_TO_HEBREW:
        ENGLISH_TO_HEBREW[_en] = _he


# Words to strip out of a heard command before looking for the object name.
# Hebrew: "תמצא את הכיסא" -> "כיסא"
IGNORE_WORDS = {
    "he": {"תמצא", "מצא", "חפש", "תחפש", "את", "בבקשה", "לי", "אני", "רוצה", "צריך", "שתמצא"},
    "en": {"find", "a", "the", "please", "look", "for", "me", "my"},
}[LANGUAGE]

AFFIRMATIVE_WORDS = {
    "he": {"כן", "בטח", "אוקיי", "אוקי", "בסדר", "יאללה"},
    "en": {"yes", "yeah", "yep", "sure", "please", "okay", "ok"},
}[LANGUAGE]

NEGATIVE_WORDS = {
    "he": {"לא", "מספיק", "סיימתי", "די", "תפסיק", "עצור"},
    "en": {"no", "nope", "nah", "negative", "done", "stop"},
}[LANGUAGE]

# What wakes the robot from its resting pose and makes it come find the user.
CALL_PHRASES = {
    "he": ["בוא אליי", "בוא אלי", "בוא הנה", "תבוא הנה", "בוא", "תבוא"],
    "en": ["come here", "come to me", "come"],
}[LANGUAGE]

# What ends the session. Deliberately does NOT include "שלום", because that
# means both hello and goodbye in Hebrew and would clash with the wave trick.
GOODBYE_PHRASES = {
    "he": ["לך לנוח", "תלך לנוח", "לך תנוח", "לנוח", "תנוח", "לך לישון", "תלך לישון", "לישון", "תישן"],
    "en": ["go rest", "go to sleep", "rest"],
}[LANGUAGE]


# ---------------------------------------------------------------------------
# Phrases the robot says
# ---------------------------------------------------------------------------
# {target} is replaced with the object name (in Hebrew when LANGUAGE == "he").
PHRASES = {
    "he": {
        "starting_up": "מתחיל לפעול, רגע בבקשה.",
        "ask_target": "איזה חפץ תרצה שאמצא?  ",
        "didnt_catch": "סליחה, לא הבנתי. נסה שוב בבקשה.",
        "no_object_heard": "לא שמעתי שם של חפץ. נסה שוב בבקשה.",
        "unknown_object": "סליחה, אני לא יודע לחפש {target}. תוכל לחזור על זה?",
        "searching": "מחפש {target}.",
        "found_walking": "מצאתי את ה{target}. הולך לכיוונו.",
        "not_found": "לא הצלחתי למצוא {target}. בוא ננסה שוב.",
        "anything_else": "מצאתי את ה{target}. יש עוד משהו שתרצה שאמצא?  ",
        "shutting_down": "בסדר, מכבה. להתראות!",
        "coming": "אני בא!",
        "ask_anything": "מה תרצה שאעשה? אני יכול למצוא חפץ או לעשות תרגיל.",
        "ask_again": "מה אתה רוצה שאעשה עכשיו?",
        "goodbye": "להתראות! היה כיף.",
        "not_understood": "לא הבנתי מה ביקשת. תוכל לחזור על זה?",
        "obstacle_named": "יש {target} בדרך. אני עוצר.",
        "obstacle_generic": "יש מכשול בדרך. אני עוצר.",
        "path_clear": "הדרך פנויה, אני ממשיך.",
        "avoiding": "זהירות, אני מנסה לעקוף.",
        "shall_not_pass": "אני לא מצליח לעבור. בוא ננסה משהו אחר.",
        "listening": "אני מקשיב"
    },
    "en": {
        "starting_up": "Starting up, please wait a moment.",
        "ask_target": "What object would you like me to find?",
        "didnt_catch": "Sorry, I didn't catch that. Please try again.",
        "no_object_heard": "I didn't hear an object name. Please try again.",
        "unknown_object": "Sorry, I don't know how to look for {target}. Could you say that again?",
        "searching": "Searching for {target}.",
        "found_walking": "I found the {target}. Walking toward it.",
        "not_found": "I could not find the {target}. Let's try again.",
        "anything_else": "I found the {target}. Is there anything else you'd like me to find?",
        "shutting_down": "Okay, shutting down. Goodbye!",
        "coming": "I'm coming!",
        "ask_anything": "What would you like me to do? I can find an object or do a trick.",
        "ask_again": "What would you like me to do now?",
        "goodbye": "Goodbye! That was fun.",
        "not_understood": "I didn't understand that. Could you say it again?",
        "obstacle_named": "There's a {target} in the way. Stopping.",
        "obstacle_generic": "There's an obstacle in the way. Stopping.",
        "path_clear": "The path is clear, continuing.",
        "avoiding": "Careful, I'm trying to go around.",
        "shall_not_pass": "I can't get past. Let's try something else.",
        "listening": "I'm listening"
    },
}[LANGUAGE]


def phrase(key, target=None):
    """Returns a phrase in the current language, with {target} filled in."""
    text = PHRASES[key]
    if target is not None:
        text = text.replace("{target}", display_name(target))
    return text


def display_name(english_name):
    """
    Converts an English YOLO class name into the word the robot should
    SAY out loud. In Hebrew mode that means translating it back; if we
    have no Hebrew word for it, we fall back to the English name rather
    than saying nothing.
    """
    if LANGUAGE == "en":
        return english_name
    return ENGLISH_TO_HEBREW.get(english_name, english_name)


def _normalize_hebrew(word):
    """
    Strips the definite article prefix and common leading letters so that
    "הכיסא" matches "כיסא". Hebrew attaches these directly to the noun,
    so without this the dictionary lookup would miss constantly.
    Also strips niqqud (vowel marks) if any sneak in.
    """
    word = re.sub(r"[\u0591-\u05C7]", "", word)  # remove niqqud/cantillation
    word = word.strip()
    # Try the word as-is first (handled by caller); here we produce the
    # version with a leading ה / ל / ב / כ / ו / ש stripped.
    if len(word) > 2 and word[0] in "הלבכוש":
        return word[1:]
    return word


def to_english_object(spoken_target):
    """
    Translates a spoken object name into the English YOLO class name.

    Returns the English class name, or None if we have no translation for
    it (which the caller should treat as "I don't know that object").

    In English mode this is a pass-through.
    """
    if LANGUAGE == "en":
        return spoken_target

    spoken_target = spoken_target.strip()
    if not spoken_target:
        return None

    # Try the whole phrase first (handles multi-word entries like "מברשת שיניים")
    if spoken_target in HEBREW_TO_ENGLISH:
        return HEBREW_TO_ENGLISH[spoken_target]

    normalized_phrase = " ".join(_normalize_hebrew(w) for w in spoken_target.split())
    if normalized_phrase in HEBREW_TO_ENGLISH:
        return HEBREW_TO_ENGLISH[normalized_phrase]

    # Otherwise try each individual word - the user may have said extra words
    # we didn't strip, e.g. "כיסא אדום" (red chair) should still find "chair".
    for word in spoken_target.split():
        if word in HEBREW_TO_ENGLISH:
            return HEBREW_TO_ENGLISH[word]
        normalized = _normalize_hebrew(word)
        if normalized in HEBREW_TO_ENGLISH:
            return HEBREW_TO_ENGLISH[normalized]

    return None


def matches_word_set(text, word_set):
    """
    Checks whether any word in `text` is in `word_set`, accounting for
    Hebrew prefixes. Used for the yes/no check.
    """
    for word in text.split():
        if word in word_set:
            return True
        if LANGUAGE == "he" and _normalize_hebrew(word) in word_set:
            return True
    return False


def strip_ignore_words(text):
    """Removes filler words, leaving (hopefully) just the object name."""
    words = [w for w in text.split() if w not in IGNORE_WORDS]
    return " ".join(words).strip()


def matches_phrase_set(text, phrases):
    """
    True if any phrase in `phrases` appears in `text`. Used for multi-word
    triggers like "בוא אליי" that wouldn't survive being split into words.
    Longest phrases are checked first so a specific phrase wins over a
    shorter one contained inside it.
    """
    if not text:
        return False
    text = text.strip()
    for phrase in sorted(phrases, key=len, reverse=True):
        if phrase in text:
            return True
    return False