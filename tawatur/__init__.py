"""tawatur -- a cognitive middleware layer for LLM-generated interfaces.

    from tawatur import TawaturEngine

    engine = TawaturEngine()          # no model required
    result = engine.run("a calm dashboard for on-call engineers")
    print(result.report())

The public surface is deliberately small:

``lattice``       Grade, Claim, compute_lfp_grade, check_mutawatir
``abstractor``    EssenceAccidentDecomposer
``qiyas_memory``  IsnadMemoryStore, find_cross_domain_analogy
``verifier``      BurhanVerifier, VerifyResult
``controller``    MujahidUIController, Decision
``llm_adapter``   BaseLLMAdapter and providers
``engine``        TawaturEngine
"""

from .abstractor import Decomposition, EssenceAccidentDecomposer
from .catalogue import BASELINE_ACCIDENTS, BANNED_FONTS
from .controller import (
    Candidate,
    ControllerState,
    Decision,
    ExplorationDirection,
    MujahidUIController,
    complexity_loss,
)
from .engine import RunConfig, RunResult, TawaturEngine
from .fallback import build_minimal_ui
from .findings import Finding, FindingSet
from .lattice import (
    Claim,
    Corroboration,
    Grade,
    Ground,
    GroundKind,
    MutawatirResult,
    check_mutawatir,
    compute_lfp_grade,
    grade_from_grounds,
)
from .llm_adapter import (
    AdapterError,
    AdapterUnavailable,
    AnthropicAdapter,
    BaseLLMAdapter,
    CompletionRequest,
    CompletionResult,
    Message,
    OpenAIAdapter,
    ScriptedAdapter,
)
from .qiyas_memory import (
    AestheticReference,
    IsnadMemoryStore,
    QiyasResult,
    load_default_store,
)
from .types import (
    Accidents,
    BannedPattern,
    Color,
    DesignTokens,
    Essence,
    FontChoice,
    Illah,
    Stakes,
    g_min,
    stakes_policy,
)
from .verifier import BurhanVerifier, Invariant, VerifyResult

__version__ = "0.2.0"

__all__ = [
    "__version__",
    # lattice
    "Grade",
    "Ground",
    "GroundKind",
    "Claim",
    "Corroboration",
    "MutawatirResult",
    "check_mutawatir",
    "compute_lfp_grade",
    "grade_from_grounds",
    # types
    "Stakes",
    "Essence",
    "Accidents",
    "BannedPattern",
    "Illah",
    "DesignTokens",
    "Color",
    "FontChoice",
    "g_min",
    "stakes_policy",
    # abstractor
    "EssenceAccidentDecomposer",
    "Decomposition",
    # qiyas
    "IsnadMemoryStore",
    "AestheticReference",
    "QiyasResult",
    "load_default_store",
    # verifier
    "BurhanVerifier",
    "VerifyResult",
    "Invariant",
    "Finding",
    "FindingSet",
    # controller
    "MujahidUIController",
    "ControllerState",
    "Candidate",
    "Decision",
    "ExplorationDirection",
    "complexity_loss",
    # engine
    "TawaturEngine",
    "RunConfig",
    "RunResult",
    # adapters
    "BaseLLMAdapter",
    "OpenAIAdapter",
    "AnthropicAdapter",
    "ScriptedAdapter",
    "Message",
    "CompletionRequest",
    "CompletionResult",
    "AdapterError",
    "AdapterUnavailable",
    # misc
    "BASELINE_ACCIDENTS",
    "BANNED_FONTS",
    "build_minimal_ui",
]
