from dataclasses import dataclass
from typing import List

from .google_search import search_industry_stakeholders


@dataclass
class Stakeholder:
    """Represents a stakeholder identified by the mapper."""

    name: str
    link: str
    snippet: str


class StakeholderMapper:
    """Map and rank stakeholders for a given industry.

    This class helps business developers discover and organise stakeholders
    using Google search results. Results are returned as a ranked list, which
    can support prospecting, market research, or competitor analysis.
    """

    def __init__(self, api_key: str, engine_id: str):
        self.api_key = api_key
        self.engine_id = engine_id

    def map_stakeholders(self, industry: str) -> List[Stakeholder]:
        """Retrieve and rank stakeholders for ``industry``."""
        raw = search_industry_stakeholders(industry, self.api_key, self.engine_id)
        stakeholders = [
            Stakeholder(name=item["title"], link=item["link"], snippet=item["snippet"])
            for item in raw
        ]
        return self.rank_stakeholders(stakeholders)

    @staticmethod
    def rank_stakeholders(stakeholders: List[Stakeholder]) -> List[Stakeholder]:
        """Rank stakeholders using a simple alphabetical sort.

        In a production setting, this could be replaced with more advanced
        ranking logic using domain authority, relevance scoring, or other
        business metrics.
        """
        return sorted(stakeholders, key=lambda s: s.name)
