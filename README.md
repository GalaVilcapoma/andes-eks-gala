# andes-eks-gala

Despliegue de Andes Market en Amazon EKS para S09 / AP7. Infraestructura en Terraform; imágenes construidas y publicadas por GitHub Actions con BuildKit y OIDC. No se necesita Docker, kind, minikube ni docker-compose en la máquina de desarrollo.

> **Costos:** EKS, dos nodos `c7i-flex.large`, el NAT Gateway, el ALB y EBS generan cargos. La guía de la práctica estima alrededor de USD 5 por día con todo encendido. Configura alertas de facturación y ejecuta `terraform destroy` al terminar.
>
> **Secretos:** Las imágenes de los manifiestos usan `REPLACE_WITH_ACCOUNT_ID`; reemplaza ese marcador antes del despliegue. No guardes contraseñas reales, credenciales AWS ni archivos de estado en Git.

## Requisitos para aprovisionar

- Cuenta AWS con créditos vigentes, AWS CLI v2 autenticado en `us-east-2` y permisos para crear VPC, EKS, IAM, ECR y recursos relacionados.
- Terraform >= 1.6 en el equipo que aprovisiona (no se usa para construir contenedores).
- Repositorio GitHub `GalaVilcapoma/andes-eks-gala` y permisos para configurar Actions secrets.
- `kubectl` compatible con la versión de EKS; Helm 3 para los add-ons; `k6` para la prueba de carga.

## 1. Crear infraestructura AWS

Desde `infra/`, valida que AWS ofrezca EKS 1.37 en tu cuenta y región, confirma los nombres y aplica. EKS 1.37 está en soporte estándar a la fecha de esta guía; la disponibilidad puede variar por región:

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars
aws sts get-caller-identity
terraform init
terraform validate
terraform plan -out=tfplan
terraform apply tfplan
terraform output
```

La infraestructura incluye VPC `10.0.0.0/16`, dos AZ, dos subredes públicas y dos privadas, un solo NAT Gateway, EKS `andes-eks-gala`, dos nodos `c7i-flex.large` (escala 1–3), ECR, CloudWatch Observability y roles OIDC. Verifica que AWS ofrezca esa versión en tu región antes de aplicar.

Configura `kubectl` en el equipo operador (no hace falta Docker local):

```bash
aws eks update-kubeconfig --region us-east-2 --name andes-eks-gala
kubectl get nodes -o wide
```

## 2. Configurar GitHub Actions OIDC

Obtén `github_actions_role_arn` con `terraform output -raw github_actions_role_arn`. En GitHub, abre **Settings → Secrets and variables → Actions → New repository secret** y crea el secreto `AWS_ROLE_ARN` con ese ARN. El rol solo confía en `GalaVilcapoma/andes-eks-gala` desde la rama `main`, permite publicar en los dos repositorios ECR y tiene acceso EKS limitado al namespace `andes-prod`.

El workflow corre al hacer push a `main`; también puedes iniciar **Actions → Build, publish and deploy → Run workflow** con `image_tag=v1.0.0`. En pushes normales usa el SHA corto como etiqueta. Las imágenes se construyen en el runner de GitHub mediante Buildx y se envían a ECR. Si el secreto `AWS_ROLE_ARN` aún no está creado, el workflow informa el requisito y omite el acceso a AWS; el primer push del repositorio puede ocurrir antes de aprovisionar infraestructura.

## 3. Preparar el clúster y el secreto de base de datos

Instala metrics-server y el AWS Load Balancer Controller. El rol IRSA para el controller está disponible en `terraform output -raw alb_controller_role_arn`.

```bash
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/
helm repo add eks https://aws.github.io/eks-charts
helm repo update
helm upgrade --install metrics-server metrics-server/metrics-server -n kube-system
kubectl create serviceaccount aws-load-balancer-controller -n kube-system --dry-run=client -o yaml | kubectl apply -f -
kubectl annotate serviceaccount aws-load-balancer-controller -n kube-system eks.amazonaws.com/role-arn="$(cd infra && terraform output -raw alb_controller_role_arn)" --overwrite
helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
  -n kube-system --set clusterName=andes-eks-gala \
  --set region=us-east-2 --set vpcId="$(cd infra && terraform output -raw vpc_id)" \
  --set serviceAccount.create=false --set serviceAccount.name=aws-load-balancer-controller
kubectl top nodes
```

Después de haber creado el secreto `AWS_ROLE_ARN`, inicia una ejecución manual de GitHub Actions con `image_tag=v1.0.0` para publicar las imágenes antes de desplegar los manifiestos.

Los add-ons EBS CSI y CloudWatch Observability se instalan por Terraform; el último envía logs de contenedores y métricas a CloudWatch usando permisos IAM del node group. Antes de aplicar los recursos de aplicación, crea una contraseña aleatoria segura y crea los Secrets directamente en el clúster. Este comando usa la misma contraseña para PostgreSQL y la API; no la escribas en el repositorio:

```bash
kubectl apply -f k8s/00-namespace.yaml
DB_PASSWORD=$(openssl rand -hex 20)
kubectl create secret generic postgres-credentials -n andes-prod \
  --from-literal=POSTGRES_DB=andes --from-literal=POSTGRES_USER=andes_app \
  --from-literal=POSTGRES_PASSWORD="$DB_PASSWORD" --dry-run=client -o yaml | kubectl apply -f -
kubectl create secret generic api-database-credentials -n andes-prod \
  --from-literal=DB_PASSWORD="$DB_PASSWORD" --dry-run=client -o yaml | kubectl apply -f -
unset DB_PASSWORD
```

Los Secrets se crean directamente en el clúster para no guardar credenciales en Git. Sustituye `REPLACE_WITH_ACCOUNT_ID` por el ID de cuenta AWS en las dos imágenes y aplica:

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
sed -i "s/REPLACE_WITH_ACCOUNT_ID/$ACCOUNT_ID/g" k8s/02-api.yaml k8s/03-frontend.yaml
kubectl apply -f k8s/06-storageclass.yaml
kubectl apply -f k8s/01-db.yaml
kubectl apply -f k8s/02-api.yaml
kubectl apply -f k8s/03-frontend.yaml
kubectl apply -f k8s/04-ingress.yaml
kubectl apply -f k8s/05-hpa.yaml
```

El primer push de GitHub Actions debe publicar las etiquetas correspondientes antes de que los pods puedan iniciar. Tras publicar, el workflow actualiza los Deployments si ya existen. Espera la dirección del ALB con `kubectl get ingress -n andes-prod`.

## 4. Ejecutar las nueve fases y reunir evidencias

1. **Red IaC:** conserva el plan Terraform y evidencia de VPC, subredes etiquetadas y NAT Gateway.
2. **EKS:** captura `kubectl get nodes -o wide`; confirma los dos nodos `Ready`.
3. **Add-ons:** captura `kubectl get pods -n kube-system` y `kubectl top nodes`.
4. **ECR:** primero inicia el workflow manual con `image_tag=v1.0.0` para que las imágenes que referencian los YAML existan. Guarda evidencia de las dos imágenes versionadas y del escaneo al subir.
5. **Aplicación:** comprueba `kubectl get all -n andes-prod`, `kubectl get pvc -n andes-prod`, crea un producto con `curl -X POST` a la URL ALB `/api/products` y luego lista con `curl` a `/api/products`.
6. **Ingress:** abre la URL del ALB y conserva `kubectl describe ingress andes-market -n andes-prod`.
7. **HPA:** en una terminal ejecuta `kubectl get hpa -n andes-prod -w`; en otra corre `BASE_URL=http://<DNS-ALB> k6 run load-test/stress.js`. El escenario dura 3 minutos. Guarda ambas salidas.
8. **Rollout y rollback:** deja un bucle `while true; do curl -fsS "http://<DNS-ALB>/api/health" || echo ERROR; sleep 1; done` ejecutándose. Dispara manualmente el workflow con `image_tag=v1.1.0`, comprueba que no aparezcan errores y consulta `kubectl rollout history deployment/api -n andes-prod`. Para reproducir un fallo controlado, ejecuta `kubectl set image deployment/api api="<ID>.dkr.ecr.us-east-2.amazonaws.com/andes-api:v1.2.0-does-not-exist" -n andes-prod`, observa `kubectl rollout status deployment/api -n andes-prod --timeout=2m || true`, y revisa `kubectl get pods -n andes-prod`, `kubectl describe pod <pod-fallido> -n andes-prod` y `kubectl logs <pod-fallido> -n andes-prod`. Luego ejecuta `kubectl rollout undo deployment/api -n andes-prod` y captura `kubectl rollout history`. Detén el bucle `curl` al terminar.
9. **CI/CD, logs y limpieza:** conserva la ejecución de Actions, captura `kubectl logs deployment/api -n andes-prod` y revisa los logs enviados a CloudWatch con `aws logs tail "/aws/otel/containerinsights/andes-eks-gala/application" --since 10m --follow --region us-east-2`. Destruye toda la infraestructura al final.

Comandos útiles de verificación:

```bash
curl "http://<DNS-ALB>/api/health"
curl -X POST "http://<DNS-ALB>/api/products" -H 'Content-Type: application/json' \
  -d '{"name":"Café de altura","description":"Cusco","price":24.90}'
curl "http://<DNS-ALB>/api/products"
```

## 5. Limpieza total

Primero borra el Ingress y espera que AWS libere el ALB; elimina workloads y PVC; después destruye Terraform. Verifica también NAT Gateways, volúmenes EBS y balanceadores en la consola de AWS:

```bash
kubectl delete -f k8s/04-ingress.yaml --ignore-not-found
kubectl delete -f k8s/05-hpa.yaml --ignore-not-found
kubectl delete -f k8s/03-frontend.yaml --ignore-not-found
kubectl delete -f k8s/02-api.yaml --ignore-not-found
kubectl delete -f k8s/01-db.yaml --ignore-not-found
kubectl delete pvc -n andes-prod --all --wait=true
kubectl delete namespace andes-prod --wait=true
cd infra
terraform destroy
```

`force_delete = true` elimina los repositorios ECR y sus imágenes durante `terraform destroy`. Comprueba que no quede EKS, ALB, NAT Gateway ni ningún EBS huérfano. Protege `infra/terraform.tfstate`; aunque esté ignorado por Git, contiene datos de infraestructura y debe almacenarse de forma segura.

## Entrega

- Informe PDF (máximo 12 páginas) y diagrama: `docs/`.
- Video (5–8 minutos, YouTube no listado o Google Drive): **Enlace:** `PEGAR_AQUÍ_EL_ENLACE_DEL_VIDEO`.
- No olvides enviar el enlace al repositorio al docente según las instrucciones de la práctica.
