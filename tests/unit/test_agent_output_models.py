import pytest
from pydantic import ValidationError
from app.application.agents.output_models import SprintOutput, validate_output

def test_structured_agent_output_validates_score_ranges():
    response = '{"sprint_success_percentage":75,"delay_probability":25,"reasons":[],"recommendations":[]}'
    assert validate_output(response, SprintOutput)["sprint_success_percentage"] == 75

def test_structured_agent_output_rejects_invalid_scores_and_unknown_fields():
    response = '{"sprint_success_percentage":140,"delay_probability":-1,"reasons":[],"recommendations":[],"made_up":true}'
    with pytest.raises(ValidationError):
        validate_output(response, SprintOutput)
