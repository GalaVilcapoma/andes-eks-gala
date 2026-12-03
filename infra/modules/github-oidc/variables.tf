variable "github_repository" { type = string }
variable "github_branch" { type = string }
variable "ecr_repository_arns" { type = list(string) }
variable "cluster_name" { type = string }
variable "aws_region" { type = string }
variable "tags" { type = map(string) }
