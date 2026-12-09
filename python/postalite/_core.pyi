__version__: str

def normalize_whitespace(text: str) -> str: ...
def expand_address(text: str, languages: list[str] | None = None) -> list[str]: ...
def parse_address(
    address: str, language: str | None = None, country: str | None = None
) -> list[tuple[str, str]]: ...

class MatchResult:
    verdict: str
    score: float
    reasons: list[tuple[str, str, str, str]]

def match_addresses(
    a: str,
    b: str,
    country: str | None = None,
    same_threshold: float | None = None,
    different_threshold: float | None = None,
) -> MatchResult: ...
def dedupe(
    addresses: list[str],
    country: str | None = None,
    same_threshold: float | None = None,
    different_threshold: float | None = None,
) -> list[list[int]]: ...
