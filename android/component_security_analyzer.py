import json
import re
from pathlib import Path


ATTRIBUTE_IDS = {
    "0x01010003": "name",
    "0x01010006": "permission",
    "0x01010007": "readPermission",
    "0x01010008": "writePermission",
    "0x01010010": "exported",
    "0x01010027": "scheme",
    "0x01010028": "host",
    "0x0101002a": "path",
    "0x0101002b": "pathPrefix",
    "0x0101002c": "pathPattern",
}

COMPONENT_TYPES = {"activity", "activity-alias", "service", "receiver", "provider"}
SENSITIVE_TERMS = (
    "payment", "profile", "order", "session",
    "verification", "history", "settings"
)
NON_PRODUCTION_TERMS = ("debug", "dev", "rc", "staging")


def parse_value(raw):
    raw = raw.strip()

    if " (Raw:" in raw:
        raw = raw.split(" (Raw:", 1)[0].strip()

    quoted = re.search(r'"([^"]*)"', raw)
    if quoted:
        return quoted.group(1)

    if "0xffffffff" in raw:
        return True

    if re.search(r"\(type 0x12\)0x0(?:\s|$)", raw):
        return False

    return raw


def attribute_name(line, node_type):
    match = re.search(r"\bandroid:([A-Za-z0-9_]+)\(", line)
    if match:
        return match.group(1)

    match = re.search(r"\(0x([0-9a-fA-F]+)\)", line)
    if match:
        key = "0x" + match.group(1).lower()
        if key in ATTRIBUTE_IDS:
            name = ATTRIBUTE_IDS[key]
            if name == "name" and node_type in ("action", "category"):
                return "name"
            return name

    return None


def parse_manifest(text):
    components = []
    stack = []
    current_component = None

    for line in text.splitlines():
        element = re.match(r"^(\s*)E:\s+([A-Za-z0-9_-]+)", line)

        if element:
            indent = len(element.group(1))
            element_type = element.group(2).lower()

            while stack and stack[-1]["indent"] >= indent:
                closed = stack.pop()

                if closed["type"] == "data":
                    parent = closed.get("parent_filter")
                    if parent and closed["attrs"]:
                        parent["data"].append(dict(closed["attrs"]))

            node = {
                "type": element_type,
                "indent": indent,
                "attrs": {}
            }

            if element_type in COMPONENT_TYPES:
                node["filters"] = []
                components.append(node)
                current_component = node

            elif element_type == "intent-filter" and current_component:
                node["actions"] = []
                node["categories"] = []
                node["data"] = []
                current_component["filters"].append(node)

            elif element_type in ("action", "category", "data"):
                parent_filter = next(
                    (item for item in reversed(stack)
                     if item["type"] == "intent-filter"),
                    None
                )
                if parent_filter:
                    node["parent_filter"] = parent_filter

            stack.append(node)
            continue

        if not line.lstrip().startswith("A:") or not stack:
            continue

        node = stack[-1]
        key = attribute_name(line, node["type"])
        if not key:
            continue

        value_part = line.split("=", 1)
        if len(value_part) != 2:
            continue

        value = parse_value(value_part[1])
        node["attrs"][key] = value

        if node["type"] in ("action", "category", "data"):
            parent = node.get("parent_filter")
            if parent:
                if node["type"] == "action" and key == "name":
                    parent["actions"].append(value)
                elif node["type"] == "category" and key == "name":
                    parent["categories"].append(value)
                elif node["type"] == "data":
                    parent["data"].append({key: value})

    results = []

    for component in components:
        attrs = component["attrs"]
        filters = []

        for item in component["filters"]:
            data = list(item["data"])

            filters.append({
                "actions": item["actions"],
                "categories": item["categories"],
                "data": data
            })

        results.append({
            "type": component["type"],
            "name": attrs.get("name"),
            "exported": attrs.get("exported"),
            "permission": attrs.get("permission"),
            "read_permission": attrs.get("readPermission"),
            "write_permission": attrs.get("writePermission"),
            "intent_filters": filters
        })

    return results


def analyze_components(manifest_text):
    components = parse_manifest(manifest_text)
    findings = []

    for component in components:
        name = component.get("name") or "(unnamed component)"
        exported = component.get("exported")
        permission = component.get("permission")
        read_permission = component.get("read_permission")
        write_permission = component.get("write_permission")

        protected = any((
            permission,
            read_permission,
            write_permission
        ))

        if exported is True and not protected:
            findings.append({
                "id": "EXPORTED_COMPONENT_WITHOUT_PERMISSION",
                "severity": "REVIEW",
                "confidence": "MEDIUM",
                "component": name,
                "evidence": "exported=true; no component permission found",
                "meaning": (
                    "External applications may be able to address this "
                    "component. This does not prove an authorization flaw."
                ),
                "recommendation": (
                    "Review the component's intended exposure and enforce "
                    "authorization for sensitive operations."
                )
            })

        for intent_filter in component["intent_filters"]:
            actions = intent_filter["actions"]
            categories = intent_filter["categories"]
            data = intent_filter["data"]

            is_browsable = (
                "android.intent.action.VIEW" in actions
                and "android.intent.category.BROWSABLE" in categories
            )

            if not is_browsable:
                continue

            route_text = " ".join(
                str(data.get(key, ""))
                for key in ("scheme", "host", "path", "pathPrefix", "pathPattern")
            ).lower()

            findings.append({
                "id": "EXTERNAL_DEEP_LINK",
                "severity": "INFO",
                "confidence": "HIGH",
                "component": name,
                "evidence": {
                    "actions": actions,
                    "categories": categories,
                    "data": data
                },
                "meaning": (
                    "The component declares a browsable external link entry."
                ),
                "recommendation": (
                    "Review input validation, authentication and authorization "
                    "inside the link handler."
                )
            })

            if any(term in route_text for term in SENSITIVE_TERMS):
                findings.append({
                    "id": "SENSITIVE_DEEP_LINK_ROUTE",
                    "severity": "REVIEW",
                    "confidence": "LOW",
                    "component": name,
                    "evidence": data,
                    "meaning": (
                        "The route name suggests access to a potentially "
                        "sensitive application area."
                    ),
                    "recommendation": (
                        "Confirm that the handler and backend independently "
                        "enforce user permissions."
                    )
                })

            host = str(data.get("host", "")).lower()
            if any(term in host for term in NON_PRODUCTION_TERMS):
                findings.append({
                    "id": "NON_PRODUCTION_LINK_HOST",
                    "severity": "REVIEW",
                    "confidence": "LOW",
                    "component": name,
                    "evidence": host,
                    "meaning": (
                        "The host name contains a development or staging marker."
                    ),
                    "recommendation": (
                        "Verify whether this host is intentionally included "
                        "in the production application."
                    )
                })

    return {
        "analyzer": "NASA Component Security Analyzer",
        "version": "1.0",
        "component_count": len(components),
        "exported_count": sum(
            item["exported"] is True for item in components
        ),
        "components": components,
        "findings": findings,
        "limitations": [
            "Static manifest analysis only.",
            "A finding is not proof of an exploitable vulnerability.",
            "Authorization inside application code is not evaluated.",
            "Backend access control is not evaluated.",
            "Multiple data elements in one intent filter are represented "
            "as collected attributes, not reconstructed URI combinations."
        ]
    }


def write_report(report, output_path):
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    return path
