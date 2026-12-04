# andes-eks-gala — Andes Market en Amazon EKS

Repositorio de la práctica S09 | AP7 del curso Kubernetes y DevOps. Infraestructura con Terraform; API FastAPI, frontend Nginx, PostgreSQL y despliegues mediante GitHub Actions y OIDC. Las imágenes se construyen en GitHub Actions con Buildx; no requiere Docker, kind, minikube ni docker-compose local.

**Estudiante:** Anthony Cesar Gala Vilcapoma<br>
**Región:** `us-east-2` (Ohio)<br>
**Namespace:** `andes-prod`

> **Costos:** EKS, los nodos, NAT Gateway, ALB, direcciones IPv4 públicas, EBS y CloudWatch pueden facturar mientras estén activos. Configura un AWS Budget, revisa Billing y destruye el ambiente al terminar.
>
> **Secretos:** No guardes contraseñas, access keys, `terraform.tfstate` ni planes en Git. `.gitignore` excluye esos archivos; los secretos de Kubernetes se crean directamente en el clúster.

## Arquitectura

Terraform crea una VPC `10.0.0.0/16` en dos AZ, dos subredes públicas, dos privadas y un NAT Gateway. Los nodos EKS y PostgreSQL permanecen en privadas. El ALB publica rutas `/` y `/api`. ECR aloja las dos imágenes y GitHub Actions obtiene credenciales temporales con OIDC.

## Requisitos previos

- Cuenta AWS con presupuesto/alerta de gasto y permisos para VPC, EKS, IAM, EC2, ECR, EBS, ELB y CloudWatch.
- AWS CLI v2 configurado en `us-east-2`; Terraform >= 1.6; `kubectl`, Helm 3 y k6.
- Acceso de administración al repositorio GitHub `GalaVilcapoma/andes-eks-gala`.
- Git Bash, WSL o una shell Bash para los comandos de esta guía.

La configuración usa Kubernetes `1.37`; comprueba su disponibilidad en EKS `us-east-2` antes de aplicar. La versión declarada debe permanecer en soporte estándar para evitar el cargo de soporte extendido.

Si aún no tienes una copia del repositorio:

```bash
git clone https://github.com/GalaVilcapoma/andes-eks-gala.git
cd andes-eks-gala
```

## 1. Aprovisionar la infraestructura

Desde la raíz del repositorio:

```bash
aws sts get-caller-identity
cd infra
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform fmt -recursive
terraform validate
terraform plan -out=tfplan
terraform apply tfplan
terraform output
cd ..
```

El plan crea el clúster `andes-eks-gala`, node group `c7i-flex.large` (deseado 2, mínimo 1, máximo 3), ECR `andes-api` y `andes-frontend`, EKS OIDC, roles IRSA para AWS Load Balancer Controller, EBS CSI y CloudWatch Observability, y el IAM role de GitHub Actions. No subas `terraform.tfvars`, `tfplan` ni el state.

Configura `kubectl`:

```bash
aws eks update-kubeconfig --region us-east-2 --name andes-eks-gala
kubectl get nodes -o wide
```

## 2. Habilitar el pipeline OIDC

En GitHub, abre **Settings → Secrets and variables → Actions** y crea el secret de repositorio `AWS_ROLE_ARN` con:

```bash
terraform -chdir=infra output -raw github_actions_role_arn
```

El trust policy limita OIDC a este repositorio y a `refs/heads/main`; la política IAM permite publicar en los dos repositorios ECR, describir el clúster y obtener acceso de edición limitado a `andes-prod`. No crees ni uses `AWS_ACCESS_KEY_ID` o `AWS_SECRET_ACCESS_KEY` para el workflow.

El primer push, antes de tener ese secret, termina sin acceder a AWS. Después de configurarlo, abre **Actions → Build, publish and deploy → Run workflow**, elige `v1.0.0` y publica las imágenes iniciales. Los pushes posteriores a `main` usan el SHA corto como etiqueta; para la fase de actualización ejecuta el workflow manualmente con `v1.1.0`.

## 3. Instalar add-ons y preparar secretos

Terraform instala EBS CSI y CloudWatch Observability con roles IRSA. Instala metrics-server y el Load Balancer Controller; el rol de este último sale de Terraform:

```bash
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/
helm repo add eks https://aws.github.io/eks-charts
helm repo update
helm upgrade --install metrics-server metrics-server/metrics-server -n kube-system
kubectl create serviceaccount aws-load-balancer-controller -n kube-system --dry-run=client -o yaml | kubectl apply -f -
kubectl annotate serviceaccount aws-load-balancer-controller -n kube-system \
  eks.amazonaws.com/role-arn="$(cd infra && terraform output -raw alb_controller_role_arn)" --overwrite
helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
  -n kube-system --set clusterName=andes-eks-gala --set region=us-east-2 \
  --set vpcId="$(cd infra && terraform output -raw vpc_id)" \
  --set serviceAccount.create=false --set serviceAccount.name=aws-load-balancer-controller
kubectl get pods -n kube-system
kubectl top nodes
```

Crea los Secrets desde Bash con una contraseña aleatoria hexadecimal. Así no quedan contraseñas reales en los manifiestos ni en el historial del shell:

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

`k8s/01-secrets.example.yaml` es solo una plantilla con marcadores sin valor de acceso; no la apliques sin sustituirlos. Alternativamente, crea un `k8s/01-secrets.yaml` local (está ignorado por Git).

## 4. Desplegar la aplicación

Después de que la ejecución manual `v1.0.0` termine correctamente, reemplaza el marcador de cuenta en los manifiestos y aplica recursos en orden:

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
sed -i "s/REPLACE_WITH_ACCOUNT_ID/$ACCOUNT_ID/g" k8s/02-api.yaml k8s/03-frontend.yaml
kubectl apply -f k8s/06-storageclass.yaml
kubectl apply -f k8s/01-db.yaml
kubectl apply -f k8s/02-api.yaml
kubectl apply -f k8s/03-frontend.yaml
kubectl apply -f k8s/04-ingress.yaml
kubectl apply -f k8s/05-hpa.yaml
kubectl get all,pvc -n andes-prod
kubectl get ingress -n andes-prod --watch
```

El PVC de PostgreSQL solicita 5 GiB gp3. El `StatefulSet/postgres` produce el pod `postgres-0` y usa los Secrets que creaste. Espera que el Ingress muestre el DNS del ALB antes de probar:

```bash
ALB_DNS=$(kubectl get ingress andes-market -n andes-prod -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
curl "http://$ALB_DNS/api/health"
curl -X POST "http://$ALB_DNS/api/products" -H 'Content-Type: application/json' \
  -d '{"name":"Café de altura","description":"Cusco","price":24.90}'
curl "http://$ALB_DNS/api/products"
```

## 5. Ejecutar y documentar las nueve fases

Guarda salidas reales y capturas en `docs/`; este repositorio no incluye evidencia inventada de AWS.

1. **VPC/IaC:** guarda `terraform plan` y evidencia de VPC, dos AZ, etiquetas de subred `kubernetes.io/role/elb=1` / `kubernetes.io/role/internal-elb=1`, IGW y un NAT Gateway.
2. **EKS:** evidencia de `kubectl get nodes -o wide`, nodos `Ready`, instancia y configuración OIDC.
3. **Add-ons:** evidencia de `kubectl get pods -n kube-system`, `kubectl top nodes`, EBS CSI, StorageClass gp3 y AWS Load Balancer Controller con IRSA.
4. **ECR:** captura los repositorios `andes-api`, `andes-frontend`, tag `v1.0.0` y resultados de `scan_on_push`.
5. **Tres capas:** captura `kubectl get all,pvc -n andes-prod`; prueba POST y GET de productos con los `curl` anteriores.
6. **ALB:** abre `$ALB_DNS`, captura ambas rutas y ejecuta `kubectl describe ingress andes-market -n andes-prod`.
7. **HPA:** en una terminal `kubectl get hpa -n andes-prod -w`; en otra, durante 3 minutos:

   ```bash
   BASE_URL="http://$ALB_DNS" k6 run load-test/stress.js
   ```

   Guarda las salidas de k6 y HPA al subir y bajar réplicas.
8. **Rollout/rollback:** inicia el workflow con `v1.1.0` mientras ejecutas un bucle de `curl` a `/api/health`; confirma `"version":"v1.1.0"`. Para el fallo inducido, publica (o referencia) una etiqueta inexistente `v1.2.0` y captura `kubectl rollout status`, `kubectl describe pod`, `kubectl logs`; luego `kubectl rollout undo deployment/api -n andes-prod` y `kubectl rollout history deployment/api -n andes-prod`.
9. **CI/CD/observabilidad/limpieza:** conserva una ejecución verde de Actions, logs con `kubectl logs deployment/api -n andes-prod` y una consulta de CloudWatch. Destruye y verifica los recursos según la sección siguiente.

## 6. Preguntas de comprensión

Responde en `docs/informe-AP7-Gala-Anthony.md` y añade capturas reales cuando la pregunta las requiera. El informe ya incluye las explicaciones técnicas y marca las evidencias pendientes.

## 7. Destruir y verificar recursos

Elimina primero el Ingress y espera a que el controlador retire el ALB; después elimina workloads, PVC y namespace:

```bash
kubectl delete -f k8s/04-ingress.yaml --ignore-not-found
kubectl delete -f k8s/05-hpa.yaml --ignore-not-found
kubectl delete -f k8s/03-frontend.yaml --ignore-not-found
kubectl delete -f k8s/02-api.yaml --ignore-not-found
kubectl delete -f k8s/01-db.yaml --ignore-not-found
kubectl delete pvc -n andes-prod --all --wait=true
kubectl get pv
kubectl delete namespace andes-prod --wait=true
terraform -chdir=infra destroy
```

La StorageClass usa `reclaimPolicy: Retain`: después de eliminar el PVC, identifica los PV `Released`, confirma que su volumen EBS está separado y que ya no necesitas los datos; luego elimina el EBS verificado y su objeto PV retenido. Verifica en `us-east-2` que no queden clúster EKS, ALB, NAT Gateway, volúmenes EBS, interfaces de red o direcciones IPv4 públicas del proyecto. Comprueba también, de forma explícita, posibles recursos heredados que Terraform actual no administra:

```bash
aws ec2 describe-volumes --region us-east-2 --volume-ids vol-03e8e95dc44b3cf2d \
  --query 'Volumes[0].[VolumeId,State,Attachments,Tags]' --output table
aws iam get-user --user-name andes-github-cicd
```

Si `describe-volumes` confirma que ese EBS es del proyecto, está `available`, no tiene attachments y ya respaldaste/no necesitas sus datos, elimínalo y luego limpia el objeto PV correspondiente:

```bash
aws ec2 delete-volume --region us-east-2 --volume-id vol-03e8e95dc44b3cf2d
kubectl get pv
kubectl delete pv <PV_RETAINED>
```

El identificador de volumen y el usuario IAM anterior se incluyeron por el solicitante, pero no fueron verificados en esta revisión. Borra un volumen solo después de confirmar en la salida que está `available`, sin adjuntos, que pertenece a este proyecto y que no necesitas sus datos. El rol actual de CI usa OIDC; elimina cualquier usuario/llave IAM heredado solo tras confirmar que no lo usan otros procesos y retirar primero sus credenciales, políticas y pertenencias a grupos.

`terraform destroy` elimina los repositorios ECR con imágenes por `force_delete = true`. Protege el state local; si lo necesitas, migra el backend a un bucket cifrado con bloqueo antes de compartir el trabajo.

## Informe PDF

El informe Markdown se encuentra en `docs/informe-AP7-Gala-Anthony.md`. En Windows, instala Python y las dependencias del generador:

```powershell
python -m pip install -r docs/requirements.txt
powershell -ExecutionPolicy Bypass -File docs/convertir-informe.ps1
```

El script genera `docs/informe-AP7-Gala-Anthony.pdf`, incorpora las imágenes de `docs/evidencias/` y detiene la generación si el resultado supera 12 páginas. Revisa el PDF y reemplaza los marcadores de evidencia que aún estén pendientes antes de entregar.

## Video de demostración (5 a 8 minutos)

[Ver video de demostración en Google Drive](https://drive.google.com/drive/folders/1Zm9L6ggw6sIjJ4Z0tyUP9S9YBsBpf9gC?usp=sharing)
