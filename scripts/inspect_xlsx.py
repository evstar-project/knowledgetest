from pathlib import Path

from openpyxl import load_workbook

for path in sorted(Path("docs/quests").glob("*.xlsx")):
    print("=" * 80)
    print(path, path.stat().st_size)
    workbook = load_workbook(path, read_only=True, data_only=True)
    print("sheets:", workbook.sheetnames)
    for sheet in workbook.worksheets:
        print("-" * 80)
        print("sheet:", sheet.title, "rows:", sheet.max_row, "cols:", sheet.max_column)
        for index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            values = ["" if value is None else str(value).replace("\n", "\\n") for value in row]
            print(index, " | ".join(values)[:600])
            if index >= 12:
                print("...")
                break
    workbook.close()
