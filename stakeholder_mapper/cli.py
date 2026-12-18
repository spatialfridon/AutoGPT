import argparse
import os

from .mapper import StakeholderMapper


def main() -> None:
    """Command-line interface for the Stakeholder Mapper.

    Reads the Google API credentials from ``GOOGLE_API_KEY`` and
    ``GOOGLE_CSE_ID`` environment variables and prints a ranked list of
    stakeholders for the provided industry.
    """
    parser = argparse.ArgumentParser(description="Map industry stakeholders via Google Custom Search")
    parser.add_argument("industry", help="Target industry to search stakeholders for")
    args = parser.parse_args()

    api_key = os.environ.get("GOOGLE_API_KEY")
    engine_id = os.environ.get("GOOGLE_CSE_ID")
    if not api_key or not engine_id:
        raise SystemExit("GOOGLE_API_KEY and GOOGLE_CSE_ID environment variables must be set")

    mapper = StakeholderMapper(api_key, engine_id)
    stakeholders = mapper.map_stakeholders(args.industry)

    for stakeholder in stakeholders:
        print(f"{stakeholder.name} - {stakeholder.link}")


if __name__ == "__main__":
    main()
