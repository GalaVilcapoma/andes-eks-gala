module "network" {
  source = "./modules/network"
  name   = var.cluster_name
  tags   = var.tags
}

module "ecr" {
  source = "./modules/ecr"
  tags   = var.tags
}

module "eks" {
  source              = "./modules/eks"
  cluster_name        = var.cluster_name
  kubernetes_version  = var.kubernetes_version
  private_subnet_ids  = module.network.private_subnet_ids
  node_instance_type  = var.node_instance_type
  node_desired_size   = var.node_desired_size
  node_min_size       = var.node_min_size
  node_max_size       = var.node_max_size
  github_role_arn     = module.github_oidc.role_arn
  tags                = var.tags
}

module "github_oidc" {
  source            = "./modules/github-oidc"
  github_repository = var.github_repository
  github_branch     = var.github_branch
  aws_region        = var.aws_region
  ecr_repository_arns = [module.ecr.frontend_repository_arn, module.ecr.api_repository_arn]
  cluster_name      = var.cluster_name
  tags              = var.tags
}

output "cluster_name" { value = module.eks.cluster_name }
output "cluster_endpoint" { value = module.eks.cluster_endpoint }
output "ecr_frontend_url" { value = module.ecr.frontend_repository_url }
output "ecr_api_url" { value = module.ecr.api_repository_url }
output "github_actions_role_arn" { value = module.github_oidc.role_arn }
output "vpc_id" { value = module.network.vpc_id }
output "private_subnet_ids" { value = module.network.private_subnet_ids }
output "alb_controller_role_arn" { value = module.eks.alb_controller_role_arn }
