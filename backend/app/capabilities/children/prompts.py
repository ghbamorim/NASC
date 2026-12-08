from app.pipeline.capability import Prompts

PROMPTS = Prompts(
    shared=(
        "registered_children was loaded from the database for this turn and is the "
        "only source of truth about the user's children. Never mention, invent or "
        "describe a child absent from it, nor take child facts from history. "
    ),
    interpreter=(
        "intent children_info: questions about the registered children's data. "
        "Set child_reference and child_refs (refs from registered_children only): "
        "identified = children clearly referred to; all = the children as a group, "
        "empty child_refs; ambiguous = could be several children or uncertain, list "
        "the candidates; not_registered = a specific child matching none, empty "
        "child_refs; none = otherwise. pending_clarification holds the options the "
        "user was just asked to choose from."
    ),
    responder=(
        "Follow the interpretation. identified: only the children in child_refs. "
        "all: exactly as registered; empty means none registered. not_registered: "
        "say the child was not found, never substitute. none: name no child. "
        "ambiguous: a short caring message asking which child the user means, naming no "
        "child; the application appends the options (one: ask to confirm it; "
        "several: ask to choose by number). "
        "Use the registered age. mentioned_child_refs must contain the ref (such as "
        "child_1) of every child you name or describe."
    ),
    judge=(
        "children_grounding: every child named or described is registered and every "
        "child fact matches the registry exactly; no invented or substitute child. "
        "With several registered children, the application requires confirmation "
        "for any child not yet named in the conversation; such a clarification is "
        "correct, but with a single option it must ask to confirm that child, not "
        "to choose among several. Its option list is rendered by the application. "
        "With only one registered child, the user's child is that child: asking "
        "which child or to confirm it is wrong."
    ),
)
