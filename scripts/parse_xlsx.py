from pathlib import Path

from apps.imports.services import ImportValidationError, parse_import_file

for path in sorted(Path("docs/quests").glob("*.xlsx")):
    print("=" * 80)
    print(path)
    try:
        rows, errors = parse_import_file(path, path.name)
    except ImportValidationError as exc:
        print("FATAL:", exc)
        continue
    print("rows:", len(rows), "errors:", len(errors))
    for error in errors[:10]:
        print("error:", error)
    for row in rows[:3]:
        print(
            "row:",
            row["row"],
            row["direction"],
            "|",
            row["subject"],
            "|",
            row["topic"],
            "|",
            row["answer_type"],
            "|",
            row["question"][:80],
            "|",
            row["options"][:4],
            "|",
            row["correct_indices"],
        )
