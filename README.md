# AWS Observability MCP Tools

A read-only [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server that gives AI clients structured access to live AWS operational data. It is built with Python, FastMCP, and boto3 and communicates with MCP clients over standard input/output.

## What It Does

Instead of switching between an AI assistant, the AWS console, and CLI commands, an MCP-compatible client can select and invoke narrowly scoped AWS inspection tools. Every tool returns structured JSON and normalizes AWS SDK errors into model-readable responses.

Example questions:

- "Which AWS identity and region am I using?"
- "List the Lambda functions whose names start with `dispatch`."
- "Show the last 15 minutes of events from this CloudWatch log group."
- "Are the targets in this ALB target group healthy?"

## Architecture

```text
MCP client (Claude Desktop or another compatible client)
                         │
                         │ JSON-RPC over stdio
                         ▼
              FastMCP server (main.py)
                         │
                         │ read-only boto3 calls
                         ▼
           STS · Lambda · CloudWatch Logs · ELBv2
```

## Implemented Tools

| Tool | AWS API | Purpose |
|---|---|---|
| `aws_whoami` | STS `GetCallerIdentity` | Return the active account, ARN, user or role, and resolved region |
| `list_lambda_functions` | Lambda `ListFunctions` | List Lambda names, runtimes, states, and modification times with optional prefix filtering |
| `cloudwatch_log_tail` | CloudWatch Logs `FilterLogEvents` | Return recent events from a log group with bounded time and result limits |
| `describe_alb_target_health` | ELBv2 `DescribeTargetHealth` | Return health state and diagnostic details for targets in an ALB or NLB target group |

All current tools are observational. They do not create, update, restart, or delete AWS resources.

## Safety and Error Handling

- Tool inputs are validated before an AWS request is made.
- Query limits are bounded to avoid unexpectedly large responses.
- AWS `ClientError` and `BotoCoreError` exceptions are converted to structured JSON.
- The server uses the permissions of the selected local AWS profile; use a least-privilege read-only role.
- Credentials are resolved by boto3 and are not stored in this repository.

A minimal IAM policy for all implemented tools needs these actions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "sts:GetCallerIdentity",
        "lambda:ListFunctions",
        "logs:FilterLogEvents",
        "elasticloadbalancing:DescribeTargetHealth"
      ],
      "Resource": "*"
    }
  ]
}
```

Some AWS read APIs do not support resource-level restrictions. In production, combine this policy with controlled profiles, permission boundaries, and organization-level guardrails where appropriate.

## Requirements

- Python 3.10+
- AWS credentials configured through a profile, environment variables, or an attached role
- An MCP-compatible client

## Setup

```bash
git clone https://github.com/jmac052002/aws-observability-mcp-tools.git
cd aws-observability-mcp-tools

python3 -m venv .venv
source .venv/bin/activate
pip install fastmcp boto3
```

Confirm that your AWS identity is available before connecting the server:

```bash
aws sts get-caller-identity
```

## Run the Server

```bash
python main.py
```

The process communicates over stdio, so it will normally be launched and managed by the MCP client rather than run as a standalone web service.

## Claude Desktop Configuration

Add the server to `claude_desktop_config.json` using absolute paths:

```json
{
  "mcpServers": {
    "aws-observability": {
      "command": "/absolute/path/to/aws-observability-mcp-tools/.venv/bin/python",
      "args": [
        "/absolute/path/to/aws-observability-mcp-tools/main.py"
      ]
    }
  }
}
```

Restart Claude Desktop after updating the configuration.

## Tool Parameters

Each tool accepts optional `profile` and `region` arguments. If omitted, boto3 follows its normal credential and region resolution chain. The CloudWatch and Lambda tools also enforce bounded query sizes, and the ALB health tool validates the target-group ARN before calling AWS.

## Project Status

Active learning and portfolio project. The current implementation covers four read-only operational queries. Additional tools should be documented only after they are implemented and verified.

## Author

Joseph McCoy · [GitHub](https://github.com/jmac052002) · [LinkedIn](https://www.linkedin.com/in/joseph-mccoy-68a5591b3)
