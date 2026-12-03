variable "aws_region" {
  type    = string
  default = "us-east-2"
}
variable "cluster_name" {
  type    = string
  default = "andes-eks-gala"
}
variable "kubernetes_version" {
  type    = string
  default = "1.37"
}
variable "tags" {
  type = map(string)
  default = { Proyecto = "AP7", Alumno = "gala-anthony" }
}
variable "github_repository" {
  description = "GitHub owner/repository allowed to publish images, e.g. GalaVilcapoma/andes-eks-gala"
  type = string
  default = "GalaVilcapoma/andes-eks-gala"
}
variable "github_branch" {
  type    = string
  default = "main"
}
variable "node_instance_type" {
  type    = string
  default = "c7i-flex.large"
}
variable "node_desired_size" {
  type    = number
  default = 2
}
variable "node_min_size" {
  type    = number
  default = 1
}
variable "node_max_size" {
  type    = number
  default = 3
}
