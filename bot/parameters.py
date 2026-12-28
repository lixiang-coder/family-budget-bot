"""The bot's secrets in the AWS Parameter Store. The deploy writes them there (.github/scripts/deploy_bot.sh)."""
import os

import boto3

from bot.config import parse_user_ids

TOKEN_PARAMETER = "telegram-token"
USER_IDS_PARAMETER = "allowed-user-ids"


def read_parameters() -> tuple[str, list[int]]:
    """The Telegram token and the allowed user IDs. The first ID is the admin."""
    prefix = os.environ["BOT_PARAMETERS_PREFIX"]
    names = [f"{prefix}/{TOKEN_PARAMETER}", f"{prefix}/{USER_IDS_PARAMETER}"]
    answer = boto3.client("ssm").get_parameters(Names=names, WithDecryption=True)
    if answer["InvalidParameters"]:
        raise RuntimeError(f"Missing in the Parameter Store: {', '.join(answer['InvalidParameters'])}")
    values = {parameter["Name"]: parameter["Value"] for parameter in answer["Parameters"]}
    return values[names[0]].strip(), parse_user_ids(values[names[1]])
