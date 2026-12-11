from dataclasses import dataclass


@dataclass(frozen=True)
class ExampleSummary:
    slug: str
    title: str
    description: str
    planning_date: str
