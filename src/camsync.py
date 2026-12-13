TOGGLE_GAP = 0.5


def camera_request(controller_on, use_mod, state, now, last_request, gap=TOGGLE_GAP):
    """True when the app should ask the mod to flip its mouse camera."""
    if not use_mod or not state["loaded"] or not state["camera"]:
        return False
    if controller_on == state["active"]:
        return False
    return now - last_request >= gap
