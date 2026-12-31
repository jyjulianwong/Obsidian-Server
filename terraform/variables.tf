variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "eu-west-2"
}

variable "aws_account_id" {
  description = "AWS account ID to deploy into — Terraform will refuse to apply if the active credentials resolve to a different account"
  type        = string
}

variable "project" {
  description = "Short project identifier used to namespace resource names"
  type        = string
  default     = "jyjulianwong-obsidian"
}

variable "domain_name" {
  description = "Fully-qualified custom domain for the auth service. Must be a domain you control in Cloudflare."
  type        = string
  default     = "auth.jyjwong.com"
}

variable "allowed_origins" {
  description = "Comma-separated extra origins allowed to call the auth service via CORS. Every https://<subdomain>.jyjwong.com origin (and the apex) is already allowed unconditionally by server/main.py's allow_origin_regex, so this is only for origins outside that pattern, e.g. http://localhost:3000 for local dev."
  type        = string
  default     = ""
}

variable "jwks_domain_name" {
  description = "Public custom domain that serves only GET /.well-known/jwks.json, with no mTLS truststore attached — API Gateway can't exempt a single route from a domain's mTLS requirement, so resource servers without a device certificate need this separate domain to fetch Obsidian's public signing key. Must be a domain you control in Cloudflare."
  type        = string
  default     = "jwks.jyjwong.com"
}

variable "token_ttl_seconds" {
  description = "Lifetime of issued access tokens, in seconds"
  type        = number
  default     = 3600
}

variable "ca_cert_path" {
  description = "Path to the Obsidian device CA's public certificate (ca.crt), uploaded to S3 as the mTLS truststore. Generate it with scripts/generate_ca.sh."
  type        = string
  default     = "../ca/ca.crt"
}

variable "allowed_audiences" {
  description = "Identifiers of the resource servers Obsidian may issue tokens for. Each becomes a possible `aud` claim; a resource server must reject any token whose `aud` is not its own identifier, so a token minted for one service can't be replayed against another."
  type        = list(string)
  default     = ["investment-news-analysis-ai"]
}

variable "auth_throttle_rate_limit" {
  description = "Steady-state requests per second allowed on the mTLS auth API (/auth/token) before API Gateway returns 429"
  type        = number
  default     = 5
}

variable "auth_throttle_burst_limit" {
  description = "Burst capacity on the mTLS auth API"
  type        = number
  default     = 10
}

variable "jwks_throttle_rate_limit" {
  description = "Steady-state requests per second allowed on the public JWKS API before API Gateway returns 429"
  type        = number
  default     = 20
}

variable "jwks_throttle_burst_limit" {
  description = "Burst capacity on the public JWKS API"
  type        = number
  default     = 40
}

variable "alarm_email" {
  description = "Email address subscribed to the SNS topic that receives CloudWatch alarm notifications. Leave empty to create the topic and alarms without an email subscription."
  type        = string
  default     = ""
}

variable "denied_request_alarm_threshold" {
  description = "Number of 4xx responses (or revoked-device token attempts) within 5 minutes that triggers an alarm — a spike suggests probing or a leaked certificate"
  type        = number
  default     = 10
}
