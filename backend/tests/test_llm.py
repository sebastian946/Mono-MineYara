"""Quality evaluation of the agent with DeepEval. Unlike the rest of the suite, this calls Claude.

The cases live in the golden dataset, `tests/golden_dataset.json`: for each one, the data
the agent receives and what a good answer must say (`expected_output`). Every test runs a
real graph on a golden and asks a judge model (Claude Opus) to grade the answer against
that expectation, because what the agent writes changes from run to run and cannot be
compared with a fixed string.

- "analyses": a financial snapshot, the expected diagnosis and the range the score must
  fall in. Each also carries a fixed "diagnosis", used as the stored analysis of the plans.
- "plans": a plan request on top of one of those analyses (by name) and the expected plan.
  Plans start from the fixed diagnosis, not from a fresh run, so a plan test fails only
  for what the plan graph wrote.

To add a case, add an entry to the JSON file; no code changes are needed.

These tests are billed and slow, so they are skipped unless asked for. From backend/:

    RUN_LLM_EVALS=1 uv run pytest tests/test_llm.py            # bash
    $env:RUN_LLM_EVALS = "1"; uv run pytest tests/test_llm.py  # PowerShell
    RUN_LLM_EVALS=1 uv run pytest tests/test_llm.py -k deficit # only the goldens that match

They need ANTHROPIC_API_KEY in the root .env. Each golden is one call to the agent plus
the judge's calls.
"""

import json
import os
from datetime import datetime
from pathlib import Path

import pytest
from deepeval import assert_test
from deepeval.dataset import EvaluationDataset, Golden
from deepeval.metrics import GEval
from deepeval.models import AnthropicModel
from deepeval.test_case import LLMTestCase, SingleTurnParams

from graph import llm_graph
from models.models import AnalysisCreate, AnalysisOut, AnalysisStatus, DebtOut, PlanCreate
from settings.settings import settings

_API_KEY = settings.ANTHROPIC_API_KEY.get_secret_value() if settings.ANTHROPIC_API_KEY else ""

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LLM_EVALS") != "1" or not _API_KEY,
    reason="LLM evaluations call Claude: set RUN_LLM_EVALS=1 and ANTHROPIC_API_KEY to run them",
)

# The lowest grade (0 to 1) the judge must give for a test to pass.
THRESHOLD = 0.7

GOLDEN_FILE = Path(__file__).parent / "golden_dataset.json"


def stored_analysis(entry: dict) -> AnalysisOut:
    """An analysis golden as the backend would have stored it, with its fixed diagnosis."""
    data = AnalysisCreate.model_validate(entry["input"])
    # The database would assign these ids; debt ids are 1, 2, ... in the order of the golden.
    debts = [DebtOut(id=i, **debt.model_dump()) for i, debt in enumerate(data.debts, start=1)]
    return AnalysisOut(
        **data.model_dump(exclude={"debts"}),
        debts=debts,
        id=1,
        user_id=1,
        status=AnalysisStatus.completed,
        created_at=datetime(2026, 1, 1),
        **entry["diagnosis"],
    )


def load_goldens() -> tuple[EvaluationDataset, EvaluationDataset]:
    """Read the JSON file into two DeepEval datasets: analysis goldens and plan goldens."""
    raw = json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))
    analyses = {entry["name"]: entry for entry in raw["analyses"]}

    analysis_goldens = [
        Golden(
            name=entry["name"],
            # Exactly what the analysis graph sends to the model.
            input=AnalysisCreate.model_validate(entry["input"]).model_dump_json(),
            expected_output=entry["expected_output"],
            multimodal=False,
            additional_metadata={"score_range": entry["score_range"]},
        )
        for entry in raw["analyses"]
    ]
    plan_goldens = [
        Golden(
            name=entry["name"],
            # Exactly what the plan graph sends to the model.
            input=json.dumps(
                {
                    "analysis": stored_analysis(analyses[entry["analysis"]]).model_dump(mode="json"),
                    "plan_request": PlanCreate.model_validate(entry["plan_request"]).model_dump(
                        mode="json", exclude_none=True
                    ),
                }
            ),
            expected_output=entry["expected_output"],
            multimodal=False,
        )
        for entry in raw["plans"]
    ]
    return EvaluationDataset(goldens=analysis_goldens), EvaluationDataset(goldens=plan_goldens)


ANALYSIS_DATASET, PLAN_DATASET = load_goldens()


def golden_id(golden: Golden) -> str:
    return golden.name or "golden"


# The judge is a different, stronger model than the one being graded (llm_graph.MODEL_NAME).
# Grading one same answer many times, it gave 0.8-0.9 every time; the agent's own model
# ranged from 0.6 to 0.9, which crosses the threshold by chance.
JUDGE_MODEL = "claude-opus-5-5"


class Judge(AnthropicModel):
    """The model that grades the answers.

    With the agent's model as judge, about 1 grade in 5 came back as 0 next to a reason that
    praised the answer. A grade of 0 is therefore asked for a second time: a real 0 repeats,
    a slip does not.
    """

    def generate(self, prompt, schema=None, **kwargs):
        result = super().generate(prompt, schema=schema, **kwargs)
        if _is_zero_grade(result):
            result = super().generate(prompt, schema=schema, **kwargs)
        return result

    async def a_generate(self, prompt, schema=None, **kwargs):
        result = await super().a_generate(prompt, schema=schema, **kwargs)
        if _is_zero_grade(result):
            result = await super().a_generate(prompt, schema=schema, **kwargs)
        return result


def _is_zero_grade(result) -> bool:
    """Whether a judge's answer (the parsed output and its cost) is a grade of exactly 0."""
    return getattr(result[0], "score", None) == 0


@pytest.fixture(scope="module")
def judge() -> Judge:
    """It reuses the backend's API key."""
    return Judge(model=JUDGE_MODEL, api_key=_API_KEY)


def golden_metric(name: str, what: str, judge: Judge) -> GEval:
    """Grades an answer against its golden: the facts it must contain and the data it must respect."""
    return GEval(
        name=name,
        evaluation_steps=[
            f"The input is the JSON the agent received. The actual output is {what}. The expected "
            "output describes what a correct answer must say; it is a checklist of facts, not a "
            "text to copy.",
            "Check each fact of the expected output against the actual output. A missing or "
            "contradicted fact lowers the grade in proportion to its importance. Different "
            "wording, order or extra detail is fine.",
            "Every figure in the actual output must match the input or follow from it by correct "
            "arithmetic. Penalize heavily any invented or wrong number, and any debt, saving or "
            "income the input does not contain.",
            "The actual output must be in the language and the currency the expected output "
            "names, with no amount converted to another currency.",
            "The advice must be concrete and suited to this user, not generic.",
        ],
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.EXPECTED_OUTPUT,
        ],
        model=judge,
        threshold=THRESHOLD,
    )


@pytest.mark.parametrize("golden", ANALYSIS_DATASET.goldens, ids=golden_id)
def test_analysis_matches_its_golden(golden: Golden, judge):
    feedback = llm_graph.run_analysis(AnalysisCreate.model_validate_json(golden.input))

    # The score is a number, so it is checked directly instead of by the judge.
    lowest, highest = golden.additional_metadata["score_range"]
    assert lowest <= feedback.score <= highest, (
        f"score {feedback.score} is outside the expected {lowest}-{highest}: {feedback.summary}"
    )

    test_case = LLMTestCase(
        name=golden.name,
        input=golden.input,
        actual_output=feedback.model_dump_json(),
        expected_output=golden.expected_output,
    )
    metric = golden_metric(
        "Analysis matches the golden", "the diagnosis (score, summary and recommendations)", judge
    )
    assert_test(test_case, [metric])


@pytest.mark.parametrize("golden", PLAN_DATASET.goldens, ids=golden_id)
def test_plan_matches_its_golden(golden: Golden, judge):
    sent = json.loads(golden.input)
    plan = llm_graph.run_plan(
        AnalysisOut.model_validate(sent["analysis"]),
        PlanCreate.model_validate(sent["plan_request"]),
    )

    test_case = LLMTestCase(
        name=golden.name,
        input=golden.input,
        actual_output=plan.model_dump_json(),
        expected_output=golden.expected_output,
    )
    metric = golden_metric(
        "Plan matches the golden", "the plan (name, description, steps and recommendations)", judge
    )
    assert_test(test_case, [metric])
