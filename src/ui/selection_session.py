"""State transitions for manual product-selection sessions."""


def clear_provider_selection_state(state, *, preserve_category_mappings=False):
    """Clear product selections and optionally retain category destination choices."""
    state["selection_state"] = {}
    if not preserve_category_mappings:
        state["selection_category_mappings"] = {}
        state["selection_confirmations"] = {}


def update_category_destination(
    state,
    category_key,
    destination,
    *,
    suggestion_status,
    suggested_destination,
):
    """Update a category mapping and invalidate any prior explicit confirmation."""
    state["selection_confirmations"].pop(category_key, None)

    if destination and (
        suggestion_status != "suggested"
        or destination != suggested_destination
    ):
        state["selection_category_mappings"][category_key] = destination
    else:
        state["selection_category_mappings"].pop(category_key, None)

 
def available_category_mappings(mappings, available_destinations):
    """Return only mappings whose destinations exist in the active store reference."""
    available = set(available_destinations or [])
    return {
        category_key: destination
        for category_key, destination in mappings.items()
        if destination in available
    }
