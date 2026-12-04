import os
import sys

# Expense report generator


def load_data(path):
    rows = []
    f = open(path, 'r')
    lines = f.read().splitlines()
    f.close()
    for i in range(1, len(lines)):
        parts = lines[i].split(',')
        if len(parts) != 4:
            continue
        rows.append(parts)
    return rows


def build_report(rows):
    totals = {}
    for parts in rows:
        category = parts[2].strip()
        amount = parts[3].strip()
        try:
            value = float(amount)
        except Exception:
            pass
        else:
            if category in totals:
                totals[category] = totals[category] + value
            else:
                totals[category] = value
    return totals


def print_report(totals, out_path=None):
    lines = []
    total = 0.0
    for category in sorted(totals):
        lines.append("%s: %.2f" % (category, totals[category]))
        total = total + totals[category]
    if total:
        lines.append("total: %.2f" % total)
    text = "\n".join(lines)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    else:
        print(text)


def main():
    args = sys.argv[1:]
    if len(args) == 0:
        print("usage: expense.py report <file> [--out path]")
        return
    command = args[0]
    if command != "report":
        print("unknown command")
        return
    path = args[1]
    out_path = None
    if "--out" in args:
        out_path = args[args.index("--out") + 1]
    rows = load_data(path)
    totals = build_report(rows)
    print_report(totals, out_path)


main()
