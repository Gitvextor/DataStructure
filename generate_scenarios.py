"""Generate default scenario JSON files for fair Gurobi comparisons."""

from scenario_manager import ensure_default_scenarios


if __name__ == "__main__":
    for path in ensure_default_scenarios():
        print(path)
