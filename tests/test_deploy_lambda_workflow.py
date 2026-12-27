import re
from pathlib import Path
from typing import Any

import yaml

ROOT: Path = Path(__file__).resolve().parent.parent
WORKFLOW_PATH: Path = ROOT / ".github" / "workflows" / "deploy_lambda.yaml"


def _workflow() -> dict[Any, Any]:
    with open(WORKFLOW_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _job() -> dict[str, Any]:
    return _workflow()["jobs"]["deploy-lambda"]


def _commands() -> str:
    return "\n".join(step.get("run", "") for step in _job()["steps"])


def test_only_package_changes_on_develop_start_a_deploy() -> None:
    workflow = _workflow()
    # PyYAML (YAML 1.1) parses the bare key `on` as boolean True.
    triggers = workflow.get("on", workflow.get(True))
    assert set(triggers) == {"push"}
    assert triggers["push"] == {
        "branches": ["develop"],
        "paths": ["ingestion/**", "budget_core/**", "uv.lock", ".github/workflows/deploy_lambda.yaml"],
    }


def test_the_role_trusts_the_branch_that_deploys() -> None:
    workflow = _workflow()
    branch = workflow.get("on", workflow.get(True))["push"]["branches"][0]
    main = (ROOT / "terraform" / "main.tf").read_text(encoding="utf-8")
    assert f":ref:refs/heads/{branch}\"]" in main


def test_package_code_is_tested_before_the_deploy() -> None:
    commands = _commands()
    assert commands.index("pytest tests/ingestion tests/core") < commands.index("build_lambda.sh")


def test_without_the_role_secret_nothing_is_deployed_and_the_run_does_not_fail() -> None:
    steps = {step.get("name"): step for step in _job()["steps"]}
    for name in ("Sign in to AWS", "Upload the package and update the functions"):
        assert steps[name]["if"] == "env.ROLE_ARN != ''"


def test_only_the_deploy_job_can_ask_for_an_oidc_token() -> None:
    assert _workflow()["permissions"] == {"contents": "read"}
    assert _job()["permissions"] == {"contents": "read", "id-token": "write"}


def test_a_running_deploy_is_never_cancelled() -> None:
    assert _workflow()["concurrency"] == {"group": "deploy-lambda", "cancel-in-progress": False}


def test_aws_access_is_a_role_without_keys_and_the_account_stays_hidden() -> None:
    sign_in = next(s for s in _job()["steps"] if "configure-aws-credentials" in s.get("uses", ""))
    assert _job()["env"]["ROLE_ARN"] == "${{ secrets.AWS_LAMBDA_DEPLOY_ROLE_ARN }}"
    assert sign_in["with"]["role-to-assume"] == "${{ env.ROLE_ARN }}"
    assert sign_in["with"]["mask-aws-account-id"] is True
    text = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "access-key" not in text
    assert not re.search(r"\b\d{12}\b", text)


def test_function_settings_do_not_reach_the_public_logs() -> None:
    """update-function-code returns the environment variables, the database password among them."""
    calls = re.findall(r"aws lambda .*", _commands().replace("\\\n", " "))
    assert calls
    for call in calls:
        assert "--query FunctionName --output text" in call


def test_names_match_terraform() -> None:
    names = (ROOT / "terraform" / "locals.tf").read_text(encoding="utf-8")
    main = (ROOT / "terraform" / "main.tf").read_text(encoding="utf-8")
    env = _job()["env"]
    for name in [env["BUCKET"], *env["FUNCTIONS"].split()]:
        middle = name.removeprefix("family-budget-").removesuffix("-prod")
        assert f'"${{var.project_name}}-{middle}-${{var.environment}}"' in names
    assert f'"{env["PACKAGE_KEY"]}"' in main
