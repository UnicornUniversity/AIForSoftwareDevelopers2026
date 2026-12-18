"""Partner Scout domain package: local corpus, mock mailbox, rules and drafting."""

from .classifier import ReplyClassifier, extract_terms
from .corpus import CorpusAdapter, CorpusError
from .drafter import Drafter
from .mailbox import MailboxAdapter, MailboxError
from .schemas import (
    CampaignCriteria,
    CampaignSpec,
    CarrierProfile,
    Draft,
    Evidence,
    ExtractedTerms,
    LeadCandidate,
    MailMessage,
    ReplyResult,
    RouteOption,
    ScoreBreakdown,
    TargetRoute,
)
from .scoring import ScoringRules

__all__ = [
    "CampaignCriteria",
    "CampaignSpec",
    "CarrierProfile",
    "CorpusAdapter",
    "CorpusError",
    "Draft",
    "Drafter",
    "Evidence",
    "ExtractedTerms",
    "LeadCandidate",
    "MailMessage",
    "MailboxAdapter",
    "MailboxError",
    "ReplyClassifier",
    "ReplyResult",
    "RouteOption",
    "ScoreBreakdown",
    "ScoringRules",
    "TargetRoute",
    "extract_terms",
]
