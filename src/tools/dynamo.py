"""Thin DynamoDB reads. Writes to OceanView tables are not implemented."""

from __future__ import annotations

from typing import Any

import boto3
from boto3.dynamodb.conditions import Key

from src.config.settings import Settings, load_settings


def resource(settings: Settings | None = None) -> Any:
    current = settings or load_settings()
    return boto3.resource("dynamodb", region_name=current.aws_region)


def get_item(table_name: str, key: dict[str, str], settings: Settings | None = None) -> dict[str, Any]:
    table = resource(settings).Table(table_name)
    item = table.get_item(Key=key).get("Item")
    return item if isinstance(item, dict) else {}


def scan_job_types(table_name: str, settings: Settings | None = None) -> list[str]:
    table = resource(settings).Table(table_name)
    names: list[str] = []
    scan: dict[str, Any] = {"ProjectionExpression": "jobType"}
    while True:
        response = table.scan(**scan)
        for item in response.get("Items") or []:
            if isinstance(item, dict) and item.get("jobType"):
                names.append(str(item["jobType"]))
        last = response.get("LastEvaluatedKey")
        if not last:
            return names
        scan["ExclusiveStartKey"] = last


def query_index(
    table_name: str,
    index_name: str,
    key_name: str,
    key_value: str,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    table = resource(settings).Table(table_name)
    rows: list[dict[str, Any]] = []
    query: dict[str, Any] = {
        "IndexName": index_name,
        "KeyConditionExpression": Key(key_name).eq(key_value),
    }
    while True:
        response = table.query(**query)
        for item in response.get("Items") or []:
            if isinstance(item, dict):
                rows.append(item)
        last = response.get("LastEvaluatedKey")
        if not last:
            return rows
        query["ExclusiveStartKey"] = last
