"""Wypisuje parametry /deadlock/* z SSM Parameter Store jako NAZWA='wartość' (używa run.sh)."""
import os
import shlex
import sys
import urllib.request

import boto3

PREFIX = os.environ.get("DEADLOCK_SSM_PREFIX", "/deadlock/")


def instance_region():
    token_req = urllib.request.Request(
        "http://169.254.169.254/latest/api/token", method="PUT",
        headers={"X-aws-ec2-metadata-token-ttl-seconds": "60"})
    token = urllib.request.urlopen(token_req, timeout=2).read().decode()
    region_req = urllib.request.Request(
        "http://169.254.169.254/latest/meta-data/placement/region",
        headers={"X-aws-ec2-metadata-token": token})
    return urllib.request.urlopen(region_req, timeout=2).read().decode()


def main():
    region = os.environ.get("AWS_REGION") or instance_region()
    ssm = boto3.client("ssm", region_name=region)
    values = {"AWS_REGION": region, "AWS_DEFAULT_REGION": region}
    for page in ssm.get_paginator("get_parameters_by_path").paginate(
            Path=PREFIX, Recursive=True, WithDecryption=True):
        for param in page["Parameters"]:
            values[param["Name"][len(PREFIX):].replace("/", "_")] = param["Value"]
    if "DJANGO_SECRET_KEY" not in values:
        sys.exit(f"Brak parametru {PREFIX}DJANGO_SECRET_KEY w SSM Parameter Store ({region}).")
    for key, value in sorted(values.items()):
        print(f"{key}={shlex.quote(value)}")


if __name__ == "__main__":
    main()
