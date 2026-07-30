import os
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'

import re
import RobotHearing
import RobotNavigator
import RobotMovement
import RobotSpeech
import RobotSeeing
import RobotVisionDisplay
import RobotLanguage
import RobotActions

# The robot lies down in this pose at startup, so it looks like a resting
# dog rather than a machine standing to attention.
REST_ACTION = 1

# Calibrated on real hardware: speed=60 for 2.0s produces roughly 90 degrees
# of rotation. Used for the farewell turn.
TURN_90_SPEED = 60
TURN_90_DURATION = 2.0

# Action 13 - waves one front paw.
WAVE_ACTION = 13


def _strip_punctuation(text):
    """
    Removes punctuation that speech-to-text engines add ('לא.' -> 'לא').
    \\w is unicode-aware in Python 3, so Hebrew letters survive.
    """
    return re.sub(r"[^\w\s]", "", text)


def clean_target(raw_text):
    """Strips punctuation and filler words, leaving the object name as spoken."""
    return RobotLanguage.strip_ignore_words(_strip_punctuation(raw_text))


def resolve_target(spoken_target):
    """
    Turns what the user said into an English YOLO class name, since YOLO only
    knows English labels. Returns None if we can't understand or can't detect it.
    """
    if not spoken_target:
        return None
    english = RobotLanguage.to_english_object(spoken_target)
    if english is None or not RobotSeeing.is_valid_target(english):
        return None
    return english


def do_trick(raw_text):
    """
    If the utterance is a dog command ('תשב', 'תיתן יד'), perform it.
    Returns True if a trick was performed.
    """
    result = RobotActions.match_trick(raw_text)
    if result is None:
        return False

    action_id, reply, name = result
    print(f"[Main] Trick: '{name}' (action {action_id})")

    # Stand up first if the robot is currently sitting or resting.
    RobotMovement.handler.stand_up()

    RobotSpeech.speak(reply)

    if name == "sit":
        # Do NOT play the sit ANIMATION (action 12). It only plays and then
        # springs back to standing, and worse, it clobbers the held leg pose if
        # we apply one right after. Instead build the sit purely from the leg
        # pose, which holds on its own until the next command stands it up.
        RobotMovement.handler.hold_sit()
    else:
        RobotMovement.handler.perform_action(
            action_id,
            wait_seconds=RobotActions.action_duration(action_id),
        )

    #RobotSpeech.bark()
    return True


def farewell():
    """
    Ends the session like a dog saying goodbye: turns 90 degrees, waves a
    paw, and barks.
    """
    print("[Main] Farewell sequence.")
    RobotSpeech.speak(RobotLanguage.phrase("goodbye"))

    # Stand up first - the robot may be sitting from an earlier trick, and
    # it can't turn properly from a seated pose.
    RobotMovement.handler.reset()
    RobotMovement.handler.turn_left(speed=TURN_90_SPEED, duration=TURN_90_DURATION)

    RobotMovement.handler.perform_action(
        WAVE_ACTION,
        wait_seconds=RobotActions.action_duration(WAVE_ACTION),
    )
    #RobotSpeech.bark()


def run_robot():
    state = "RESTING"
    target = ""
    # The full "I can find things or do tricks" menu is only useful the first
    # time. After that it just repeats itself, so we switch to a short prompt.
    explained_menu = False

    print(f"[Main] Guide dog robot started (language: {RobotLanguage.LANGUAGE}). "
          f"Press Ctrl+C to stop.")

    RobotSpeech.speak(RobotLanguage.phrase("starting_up"))
    RobotHearing.preload()
    RobotSeeing.preload()
    RobotVisionDisplay.start_server()

    # Settle into a resting pose - the robot should look like a dog lying
    # down waiting to be called, not a machine on standby. rest() holds the
    # pose; a bare action() would spring back to standing after the animation.
    print("[Main] Settling into resting pose.")
    RobotMovement.handler.rest(REST_ACTION)

    # Bark once everything has finished loading. The RESTING loop below listens
    # silently (no cue, since barking every few seconds while waiting would be
    # unbearable), so without this the user has no idea when the robot is
    # actually awake and ready to hear "בוא אליי".
    #RobotSpeech.bark()

    while True:
        try:
            if state == "RESTING":
                # Passively wait to be called. No beep here - the robot is
                # listening on a loop, and beeping every few seconds while
                # it waits would be unbearable.
                print("[Main] Resting. Waiting to be called...")
                raw = RobotHearing.listen_for_command(beep=False)

                if not raw:
                    continue  # heard nothing, keep waiting quietly

                if RobotLanguage.matches_phrase_set(raw, RobotLanguage.CALL_PHRASES):
                    print("[Main] Called by user.")
                    state = "COMING"
                # anything else while resting is ignored - it's asleep

            elif state == "COMING":
                RobotSpeech.speak(RobotLanguage.phrase("coming"))
                # Stand up out of the resting pose, then find and approach
                # the person exactly the way we search for any other object.
                RobotMovement.handler.reset()

                if RobotNavigator.perform_search_pattern("person"):
                    #RobotSpeech.bark()
                    state = "ASK"
                else:
                    # Couldn't find the user - go back to resting and wait to
                    # be called again rather than standing around confused.
                    RobotSpeech.speak(RobotLanguage.phrase("not_found", "person"))
                    RobotMovement.handler.rest(REST_ACTION)
                    explained_menu = False   # new session gets the menu again
                    state = "RESTING"

            elif state == "ASK":
                if explained_menu:
                    RobotSpeech.speak(RobotLanguage.phrase("ask_again"))
                else:
                    RobotSpeech.speak(RobotLanguage.phrase("ask_anything"))
                    explained_menu = True

                raw = RobotHearing.listen_for_command()

                if not raw:
                    RobotSpeech.speak(RobotLanguage.phrase("didnt_catch"))
                    continue

                # 1. Goodbye ends the session.
                if RobotLanguage.matches_phrase_set(raw, RobotLanguage.GOODBYE_PHRASES):
                    state = "FAREWELL"
                    continue

                # 2. A trick command is performed on the spot.
                if do_trick(raw):
                    continue  # stay in ASK, ready for the next instruction

                # 3. Otherwise treat it as a request to find an object.
                spoken = clean_target(raw)
                english = resolve_target(spoken)

                if english is None:
                    # Didn't match a trick, a goodbye, or a findable object.
                    if spoken:
                        RobotSpeech.speak(
                            RobotLanguage.PHRASES["unknown_object"].replace("{target}", spoken)
                        )
                    else:
                        RobotSpeech.speak(RobotLanguage.phrase("not_understood"))
                    continue

                target = english
                print(f"[Main] Target: heard '{spoken}' -> YOLO class '{target}'")
                state = "SEARCH"

            elif state == "SEARCH":
                if RobotNavigator.perform_search_pattern(target):
                    print("[Main] Found target.")
                    #RobotSpeech.bark()
                else:
                    RobotSpeech.speak(RobotLanguage.phrase("not_found", target))
                state = "ASK"

            elif state == "FAREWELL":
                farewell()
                print("[Main] Session ended by user.")
                break

        except KeyboardInterrupt:
            print("\n[Main] Stopped by user.")
            break
        except Exception as e:
            # One bad frame or mic hiccup shouldn't kill the whole run.
            print(f"[Main] ERROR in state '{state}': {e}")
            RobotMovement.handler.stop()
            state = "ASK" if state in ("SEARCH", "COMING") else "RESTING"

    RobotMovement.handler.stop()
    RobotSeeing.release_camera()


if __name__ == "__main__":
    run_robot()