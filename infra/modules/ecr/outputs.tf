output "frontend_repository_url" { value = aws_ecr_repository.frontend.repository_url }
output "api_repository_url" { value = aws_ecr_repository.api.repository_url }
output "frontend_repository_arn" { value = aws_ecr_repository.frontend.arn }
output "api_repository_arn" { value = aws_ecr_repository.api.arn }
