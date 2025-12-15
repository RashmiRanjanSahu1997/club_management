import json
import re
import xml.etree.ElementTree as ET

def flatten_dict(d, parent_key="", sep="."):
    items = {}
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.update(flatten_dict(v, new_key, sep=sep))
        else:
            items[new_key] = v
    return items

def sanitize_js_to_json(content):
    # 1. Remove single-line comments
    content = re.sub(r"//.*", "", content)

    # 2. Remove multi-line comments
    content = re.sub(r"/\*.*?\*/", "", content, flags=re.DOTALL)

    # 3. Quote unquoted keys
    content = re.sub(r"(\s*)([a-zA-Z0-9_]+)\s*:", r'\1"\2":', content)

    # 4. Normalize strings:
    # - Single-quoted → JSON-safe double-quoted
    # - Double-quoted → keep, but escape inner quotes
    def normalize_string(match):
        s = match.group(0)
        if s.startswith("'") and s.endswith("'"):
            inner = s[1:-1]
            inner = inner.replace('"', '\\"')   # escape inner quotes
            return '"' + inner + '"'
        elif s.startswith('"') and s.endswith('"'):
            inner = s[1:-1]
            inner = inner.replace('"', '\\"')   # escape inner quotes
            return '"' + inner + '"'
        return s

    content = re.sub(r"(\".*?\"|'.*?')", normalize_string, content)

    # 5. Remove trailing commas before } or ]
    content = re.sub(r",(\s*[}\]])", r"\1", content)

    return content


def parse_js_to_dict(file_path, var_name):
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Remove "export const en =" and trailing semicolon
    content = re.sub(rf"^export\s+const\s+{var_name}\s*=\s*", "", content.strip(), flags=re.DOTALL)
    content = content.rstrip(";")

    # Sanitize to valid JSON
    content = sanitize_js_to_json(content)

    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        print("❌ JSON parse failed at:", e)
        print("🔎 Offending snippet:")
        print(content[e.pos-50:e.pos+50])
        raise






def merge_to_xml(en_dict, nl_dict, output_file="translations.xml"):
    root = ET.Element("translations")

    # Get union of keys
    all_keys = set(en_dict.keys()).union(set(nl_dict.keys()))

    for key in sorted(all_keys):
        if key in en_dict:
            en_el = ET.SubElement(root, "string")
            en_el.set("key", key)
            en_el.set("lang", "en")
            en_el.text = str(en_dict[key])

        if key in nl_dict:
            nl_el = ET.SubElement(root, "string")
            nl_el.set("key", key)
            nl_el.set("lang", "nl")
            nl_el.text = str(nl_dict[key])

    tree = ET.ElementTree(root)
    tree.write(output_file, encoding="utf-8", xml_declaration=True)
    print(f"✅ XML generated: {output_file}")

if __name__ == "__main__":
    en_data = parse_js_to_dict("en.js", "en")
    nl_data = parse_js_to_dict("nl.js", "nl")

    en_flat = flatten_dict(en_data)
    nl_flat = flatten_dict(nl_data)

    merge_to_xml(en_flat, nl_flat, "translations.xml")