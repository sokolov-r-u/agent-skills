"""Operation contracts shared by the Controller and result transports."""

from typing import NamedTuple


class Receipt(NamedTuple):
    arguments: dict | None
    errors: list
    available: bool


TEXT = {"type": "string", "minLength": 1, "pattern": r"\S"}
TOKEN_ERROR = "submission_token: use the token from the current assignment."


def texts(minimum=0):
    return {"type": "array", "items": TEXT, "minItems": minimum}


OPERATIONS = {
    "work": {
        "ready_for_review": {"evidence": TEXT},
        "already_satisfied": {"evidence": TEXT},
        "advice_requested": {"evidence": TEXT, "question": TEXT},
        "human_input_required": {
            "evidence": TEXT, "question": TEXT, "alternatives": texts(1),
            "recommendation": TEXT, "consequences": TEXT,
        },
        "blocked": {"evidence": TEXT},
    },
    "advise": {"advice_reported": {"evidence": TEXT}},
    "review": {"review_reported": {"evidence": TEXT, "tests": TEXT, "checks": TEXT, "required": texts()}},
    "commit": {"commit_reported": {}, "blocked": {"evidence": TEXT}},
}


def properties(choices, outcome):
    fields = choices[outcome]
    return {"outcome": {"type": "string", "const": outcome}, **fields} if len(choices) > 1 else fields


def object_schema(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def schema(operation, outcomes, token):
    choices = {outcome: OPERATIONS[operation][outcome] for outcome in outcomes}
    variants = [
        object_schema({"submission_token": {"type": "string", "const": token}, **properties(choices, outcome)})
        for outcome in choices
    ]
    return variants[0] if len(variants) == 1 else {"type": "object", "oneOf": variants}


def validate(operation, outcomes, token, arguments):
    if not isinstance(arguments, dict):
        return None, ["Submit an object."]
    if arguments.get("submission_token") != token:
        return None, [TOKEN_ERROR]
    choices = {outcome: OPERATIONS[operation][outcome] for outcome in outcomes}
    outcome = next(iter(choices)) if len(choices) == 1 else arguments.get("outcome")
    if not isinstance(outcome, str) or outcome not in choices:
        return None, ["outcome: choose " + ", ".join(choices) + "."]
    fields = properties(choices, outcome)
    errors = []
    for field, rule in fields.items():
        value = arguments.get(field)
        if field not in arguments:
            errors.append(f"{field}: required.")
        elif rule["type"] == "string" and (not isinstance(value, str) or not value.strip()):
            errors.append(f"{field}: must be a nonempty string.")
        elif rule["type"] == "array" and (
            not isinstance(value, list) or len(value) < rule["minItems"]
            or not all(isinstance(item, str) and item.strip() for item in value)
        ):
            errors.append(f"{field}: expected an array of nonempty strings (minimum {rule['minItems']}).")
    if set(arguments) - fields.keys() - {"submission_token"}:
        errors.append("Unexpected fields: use only " + ", ".join(["submission_token", *fields]) + ".")
    if errors:
        return None, errors
    return {**{field: arguments[field] for field in choices[outcome]}, "outcome": outcome}, []
