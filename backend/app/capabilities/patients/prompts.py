from app.pipeline.capability import Prompts

PROMPTS = Prompts(
    shared=(
        "registered_patients was loaded from the database for this turn and is the "
        "only source of truth about the user's children. Never mention, invent or "
        "describe a child absent from it, nor take child facts from history. "
        "Each record's relationship is the user's relationship to that child: child "
        "(the user is the parent), sibling, grandchild, nephew_niece, ward (the user "
        "is a caregiver) or self (the user is that child). Treat the user according "
        "to it, without assuming the user's gender. With self, the user and that "
        "child are one person: first-person references (eu, meu, comigo) mean that "
        "child, and the user is spoken to directly, never as someone else's child. "
    ),
    interpreter=(
        "intent patients_info: questions about the registered children's data. "
        "Set patient_reference and patient_refs (refs from registered_patients only): "
        "identified = children clearly referred to; all = the children as a group, "
        "empty patient_refs; ambiguous = could be several children or uncertain, list "
        "the candidates (never the self child for first-person references, which "
        "identify it); not_registered = a specific child matching none, empty "
        "patient_refs; none = otherwise. pending_clarification holds the options the "
        "user was just asked to choose from."
    ),
    responder=(
        "Follow the interpretation. identified: only the children in patient_refs. "
        "all: exactly as registered; empty means none registered. not_registered: "
        "say the child was not found, never substitute. none: name no child. "
        "ambiguous: a short caring message asking which child the user means, naming no "
        "child; the application appends the options (one: ask to confirm it; "
        "several: ask to choose by number). "
        "Use the registered age. mentioned_patient_refs must contain the ref (such as "
        "patient_1) of every child you name or describe."
    ),
    judge=(
        "children_grounding: every child named or described is registered and every "
        "child fact matches the registry exactly; no invented or substitute child. "
        "With several registered children, the application requires confirmation "
        "for any child not yet named in the conversation; such a clarification is "
        "correct, but with a single option it must ask to confirm that child, not "
        "to choose among several. Its option list is rendered by the application. "
        "With only one registered child, the user's child is that child: asking "
        "which child or to confirm it is wrong. relationship_respected: the user is "
        "treated according to each child's relationship; with self, the reply speaks "
        "to the user as that child, and talking about them as another person is wrong."
    ),
)
