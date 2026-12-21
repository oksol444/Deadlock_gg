# IDS/IPS (GuardDuty jest niedostepny w darmowym planie AWS):
# VPC Flow Logs (odrzucone polaczenia) -> CloudWatch Logs -> Lambda co 10 min (Logs Insights)
# -> wykryte skanery portow -> lista blokad AWS WAF (gdy enable_waf).
# Wlaczany tylko na czas prezentacji: enable_ids = true.

locals {
  ids_active  = var.enable_ids
  ips_active  = var.enable_ids && local.waf_active
  ids_window  = 24 # godziny: tyle trwa blokada od ostatniego skanowania
  ids_lambda  = "${local.name}-ids"
  flow_log_lg = "/${local.name}/vpc-flow-logs"
}

# VPC Flow Logs

resource "aws_cloudwatch_log_group" "flow" {
  count = local.ids_active ? 1 : 0

  name              = local.flow_log_lg
  retention_in_days = 1
}

data "aws_iam_policy_document" "flow_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["vpc-flow-logs.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_iam_role" "flow" {
  count = local.ids_active ? 1 : 0

  name               = "${local.name}-flow-logs"
  assume_role_policy = data.aws_iam_policy_document.flow_assume.json
}

data "aws_iam_policy_document" "flow" {
  count = local.ids_active ? 1 : 0

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogGroups", "logs:DescribeLogStreams"]
    resources = [aws_cloudwatch_log_group.flow[0].arn, "${aws_cloudwatch_log_group.flow[0].arn}:*"]
  }
}

resource "aws_iam_role_policy" "flow" {
  count = local.ids_active ? 1 : 0

  name   = "${local.name}-flow-logs"
  role   = aws_iam_role.flow[0].id
  policy = data.aws_iam_policy_document.flow[0].json
}

resource "aws_flow_log" "vpc" {
  count = local.ids_active ? 1 : 0

  vpc_id                   = aws_vpc.main.id
  traffic_type             = "REJECT"
  log_destination_type     = "cloud-watch-logs"
  log_destination          = aws_cloudwatch_log_group.flow[0].arn
  iam_role_arn             = aws_iam_role.flow[0].arn
  max_aggregation_interval = 60

  tags = { Name = "${local.name}-flow-logs" }

  depends_on = [aws_iam_role_policy.flow]
}

# Lambda: wykrywanie skanerow i blokada w WAF

data "archive_file" "ids" {
  type        = "zip"
  source_file = "${path.module}/lambda/ids.py"
  output_path = "${path.module}/.build/ids.zip"
}

resource "aws_cloudwatch_log_group" "ids" {
  count = local.ids_active ? 1 : 0

  name              = "/aws/lambda/${local.ids_lambda}"
  retention_in_days = 3
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ids" {
  count = local.ids_active ? 1 : 0

  name               = "${local.name}-ids-lambda"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "ids" {
  count = local.ids_active ? 1 : 0

  statement {
    sid       = "WlasneLogi"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.ids[0].arn}:*"]
  }
  statement {
    sid       = "AnalizaFlowLogs"
    actions   = ["logs:StartQuery"]
    resources = [aws_cloudwatch_log_group.flow[0].arn, "${aws_cloudwatch_log_group.flow[0].arn}:*"]
  }
  statement {
    sid       = "WynikiZapytan"
    actions   = ["logs:GetQueryResults"]
    resources = ["*"] # akcja bez zasobu
  }
  dynamic "statement" {
    for_each = local.ips_active ? [1] : []
    content {
      sid       = "ListaBlokadWAF"
      actions   = ["wafv2:GetIPSet", "wafv2:UpdateIPSet"]
      resources = [aws_wafv2_ip_set.blocked[0].arn]
    }
  }
}

resource "aws_iam_role_policy" "ids" {
  count = local.ids_active ? 1 : 0

  name   = "${local.name}-ids"
  role   = aws_iam_role.ids[0].id
  policy = data.aws_iam_policy_document.ids[0].json
}

resource "aws_lambda_function" "ids" {
  count = local.ids_active ? 1 : 0

  function_name    = local.ids_lambda
  description      = "IDS: skanery portow z VPC Flow Logs; IPS: blokada w WAF"
  role             = aws_iam_role.ids[0].arn
  runtime          = "python3.13"
  handler          = "ids.handler"
  filename         = data.archive_file.ids.output_path
  source_code_hash = data.archive_file.ids.output_base64sha256
  timeout          = 90
  memory_size      = 128

  environment {
    variables = {
      FLOW_LOG_GROUP = aws_cloudwatch_log_group.flow[0].name
      WINDOW_HOURS   = tostring(local.ids_window)
      MIN_REJECTS    = tostring(var.ids_min_rejects)
      IP_SET_ID      = local.ips_active ? aws_wafv2_ip_set.blocked[0].id : ""
      IP_SET_NAME    = local.ips_active ? aws_wafv2_ip_set.blocked[0].name : ""
    }
  }

  depends_on = [aws_iam_role_policy.ids, aws_cloudwatch_log_group.ids]
}

resource "aws_cloudwatch_event_rule" "ids" {
  count = local.ids_active ? 1 : 0

  name                = "${local.name}-ids-co-10-min"
  description         = "Uruchamia wykrywanie skanerow"
  schedule_expression = "rate(10 minutes)"
}

resource "aws_cloudwatch_event_target" "ids" {
  count = local.ids_active ? 1 : 0

  rule = aws_cloudwatch_event_rule.ids[0].name
  arn  = aws_lambda_function.ids[0].arn
}

resource "aws_lambda_permission" "ids" {
  count = local.ids_active ? 1 : 0

  statement_id  = "EventBridgeSchedule"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.ids[0].function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.ids[0].arn
}
