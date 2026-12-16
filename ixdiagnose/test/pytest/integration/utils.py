BASE_REPORT_SCHEMA = {
    "type": "object",
    "properties": {
        "execution_time": {"type": "number"},
        "execution_error": {"type": ["string", "null"]},
        "execution_traceback": {"type": ["string", "null"]},
    },
}

JSON_TYPES = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "number": (int, float),
    "integer": (int,),
    "null": (type(None),),
}


def matches(instance, schema: dict) -> bool:
    """Check `instance` against the "type", "anyOf", "properties" and "items" keywords of a JSON schema."""
    types = schema.get("type", [])
    if isinstance(types, str):
        types = [types]
    # `type()` and not `isinstance()`, so that a bool does not count as a number
    if types and not any(type(instance) in JSON_TYPES[t] for t in types):
        return False
    if "anyOf" in schema and not any(matches(instance, option) for option in schema["anyOf"]):
        return False
    if isinstance(instance, dict):
        for key, subschema in schema.get("properties", {}).items():
            if key in instance and not matches(instance[key], subschema):
                return False
    if isinstance(instance, list) and "items" in schema:
        return all(matches(item, schema["items"]) for item in instance)
    return True
