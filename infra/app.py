"""AWS CDK app entrypoint for Project Brahmastra small-scale deployment."""

import os

import aws_cdk as cdk
from stacks.brahmastra_stack import BrahmastraStack

app = cdk.App()

BrahmastraStack(
    app,
    "BrahmastraSmallScaleStack",
    env=cdk.Environment(
        account=os.getenv("CDK_DEFAULT_ACCOUNT"),
        region=os.getenv("CDK_DEFAULT_REGION", "ap-south-1"),
    ),
)

app.synth()
