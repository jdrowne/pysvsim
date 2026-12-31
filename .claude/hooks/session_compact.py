import rules

FORGOTTEN = (
    "No clause counts as shown any more, so show each again before citing it, and no clause is"
    " declared for a change, so declare again with python3 .claude/scripts/lrm.py work before"
    " changing src/, lib/ or test/. The rules for a change arrive again with that declaration."
)


def main() -> None:
    data = rules.read_input()
    if rules.from_agent(data):
        return
    rules.clear_stamps(data)
    if data.get("source") == "compact":
        print(FORGOTTEN)


if __name__ == "__main__":
    main()
