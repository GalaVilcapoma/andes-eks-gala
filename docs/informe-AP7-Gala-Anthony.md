% S09 | AP7 – Despliegue de Infraestructura Kubernetes en AWS (Andes Market)
% Curso: Kubernetes y DevOps · Estudiante: Anthony Cesar Gala Vilcapoma
% Repositorio: https://github.com/GalaVilcapoma/andes-eks-gala · Diciembre 2026

\thispagestyle{empty}
\vspace*{3cm}
\begin{center}
{\Huge\bfseries S09 | AP7}\\[0.7cm]
{\LARGE Despliegue de Infraestructura Kubernetes en AWS}\\[0.35cm]
{\Large Andes Market}\\[2cm]
{\large Curso: Kubernetes y DevOps}\\[0.25cm]
{\large Estudiante: Anthony Cesar Gala Vilcapoma}\\[0.25cm]
{\large Repositorio: GalaVilcapoma/andes-eks-gala}\\[0.25cm]
{\large Diciembre 2026}
\end{center}
\newpage

# Alcance, implementación y evidencia

Este informe documenta la configuración presente en el repositorio `andes-eks-gala`, región `us-east-2`. La auditoría local de código no ejecutó comandos contra AWS. Se incorporan tres capturas reales aportadas por el alumno de etapas anteriores (plan de Terraform, nodos EKS y complementos/métricas) y se describen por lo que es visible en cada imagen. El alumno también informa que conserva tres capturas reales de la recta final, señaladas en las fases 8 y 9; se mantienen sus marcadores para insertarlas después. Ninguna de estas evidencias fue verificada de forma independiente contra la cuenta AWS durante esta revisión. Para las demás fases/preguntas se indica cuando no se guardó captura.

El workflow usa GitHub OIDC y `AWS_ROLE_ARN`; no requiere access keys estáticas. EBS CSI, CloudWatch Observability y AWS Load Balancer Controller tienen roles IRSA dedicados. La base de datos se llama `postgres` (pod `postgres-0`) para conservar consistencia con el PVC `data-postgres-0` mencionado en el historial proporcionado. Los Secrets reales se crean fuera de Git. Los nodos, volúmenes y recursos de red llevan tags `Proyecto=AP7` y `Alumno=gala-anthony`.

## Resultado de auditoría de archivos

- Existe la estructura `infra/`, `apps/frontend/`, `apps/api/`, `k8s/`, `.github/workflows/`, `load-test/` y `docs/`; `docs/` ahora incluye este informe y el conversor a PDF.
- No se encontraron cadenas de valores de access key con formato `AKIA…`/`ASIA…`, archivos `.tfstate` en el índice Git ni credenciales reales en los manifiestos revisados. Se añadió exclusión para archivos locales de secretos y planes; el lockfile de Terraform no se excluye para permitir versionarlo.
- El workflow local corregido tiene permiso `id-token: write`, asume el rol `AWS_ROLE_ARN` y no configura access keys estáticas. El commit anterior `11c8f98` guardó referencias a secrets de access keys, pero no se encontraron valores de claves. El historial Git no se reescribió.
- El HPA usa `autoscaling/v2` y `averageUtilization: 60`; `maxUnavailable: 0`, `maxSurge: 1`, probes y requests/limits están presentes. El nombre aplicado al StatefulSet es `postgres`, con pod `postgres-0`, coherente con el volumen histórico referido.
- YAML parsea correctamente y el archivo Python de la API pasa análisis sintáctico. Terraform CLI no está instalado en este entorno, por lo que `terraform fmt`/`validate`, plan, despliegue y pruebas contra EKS siguen pendientes.

## Diagrama de arquitectura

```text
 Usuario / Internet
        |
        v
   ALB público (HTTP :80; / -> frontend, /api -> API)
        |
  +-----+-------------------------- VPC 10.0.0.0/16 --------------------+
  |                                                                       |
  | AZ-a: subnet pública             AZ-b: subnet pública                 |
  |   ruta IGW                         ruta IGW                            |
  |   NAT Gateway único <--------------+                                  |
  |                                                                       |
  | AZ-a: subnet privada             AZ-b: subnet privada                 |
  |   nodo EKS c7i-flex.large           nodo EKS c7i-flex.large           |
  |   frontend (2 réplicas)             frontend/api                      |
  |   API (2–6; HPA CPU 60%)                                              |
  |   postgres-0 (StatefulSet)                                             |
  |       PVC 5 GiB -> EBS gp3, reclaimPolicy Retain                      |
  +-----------------------------------------------------------------------+
       ^                                       ^
       | imágenes                             | identidad temporal OIDC
   Amazon ECR <------ GitHub Actions / Buildx (sin llaves estáticas)
       ^                                       |
       +----------- andes-api / andes-frontend-+
   CloudWatch Observability: logs de contenedores y métricas
```

## Fases y evidencias

En cada fase se listan comandos reproducibles; los textos entre corchetes son campos para la salida auténtica, no resultados simulados.

### Fase 1 — Red base con IaC

La configuración Terraform define VPC `10.0.0.0/16`, dos AZ, dos subredes públicas y dos privadas, Internet Gateway, un solo NAT Gateway y etiquetas de descubrimiento ELB. Los bloques de recursos toman tags comunes `Proyecto=AP7`, `Alumno=gala-anthony`.

```bash
cd infra
terraform init
terraform fmt -check -recursive
terraform validate
terraform plan -out=tfplan
terraform show tfplan
```

**Evidencia gráfica:** plan de Terraform con `75 to add, 0 to change, 0 to destroy`; los valores de varios outputs aún aparecen como `known after apply`. La imagen acredita la salida del plan, no la creación de los recursos.

![Captura real: plan de Terraform para la infraestructura AP7](evidencias/alvaro1.png)

### Fase 2 — Amazon EKS

`andes-eks-gala` usa Kubernetes `1.37` sujeto a disponibilidad/soporte estándar en `us-east-2`, endpoints público y privado, OIDC y node group administrado con dos `c7i-flex.large`, mínimo uno y máximo tres.

```bash
aws eks update-kubeconfig --region us-east-2 --name andes-eks-gala
kubectl get nodes -o wide
aws eks describe-cluster --region us-east-2 --name andes-eks-gala \
  --query 'cluster.[name,version,identity.oidc.issuer,status]' --output table
```

**Evidencia gráfica:** salida de `kubectl get nodes -o wide` con dos nodos en estado `Ready` en `us-east-2`.

![Captura real: nodos EKS en estado Ready](evidencias/alvaro2.png)

### Fase 3 — Add-ons del clúster

Terraform configura EBS CSI y CloudWatch Observability con roles IRSA propios. Helm instala metrics-server y AWS Load Balancer Controller con IRSA.

```bash
kubectl get pods -n kube-system
kubectl get storageclass gp3 -o yaml
kubectl top nodes
kubectl get serviceaccount aws-load-balancer-controller -n kube-system -o yaml
```

**Evidencia gráfica:** pods de complementos de `kube-system` en ejecución y salida de `kubectl top nodes` con métricas de CPU y memoria para los dos nodos.

![Captura real: complementos de kube-system y métricas de nodos](evidencias/alvaro3.png)

### Fase 4 — Imágenes en Amazon ECR

Los Dockerfiles de API y frontend son multi-stage y ejecutan como usuarios no root. El workflow usa Buildx en el runner de GitHub; no requiere construir imágenes localmente. ECR tiene `scan_on_push=true`.

```bash
aws ecr describe-images --region us-east-2 --repository-name andes-api \
  --query 'imageDetails[].imageTags' --output table
aws ecr describe-images --region us-east-2 --repository-name andes-frontend \
  --query 'imageDetails[].imageTags' --output table
aws ecr describe-image-scan-findings --region us-east-2 --repository-name andes-api \
  --image-id imageTag=v1.0.0
```

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### Fase 5 — Aplicación de tres capas

En `andes-prod`, PostgreSQL corre como `StatefulSet/postgres` con PVC de 5 GiB gp3; API en `Deployment/api`, dos réplicas; frontend en `Deployment/frontend`, dos réplicas. API y frontend declaran requests, limits, probes y seguridad no-root. Las credenciales llegan desde Secrets Kubernetes creados fuera del repositorio.

```bash
kubectl get all,pvc -n andes-prod
curl -X POST "http://$ALB_DNS/api/products" -H 'Content-Type: application/json' \
  -d '{"name":"Café de altura","description":"Cusco","price":24.90}'
curl "http://$ALB_DNS/api/products"
```

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### Fase 6 — Ingress con ALB

El Ingress usa `ingressClassName: alb`, `internet-facing` y target type IP. `/api` apunta al servicio API y `/` al frontend.

```bash
kubectl get ingress -n andes-prod
kubectl describe ingress andes-market -n andes-prod
curl -i "http://$ALB_DNS/"
curl -i "http://$ALB_DNS/api/health"
```

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### Fase 7 — Escalado horizontal

HPA `api`: mínimo 2, máximo 6, objetivo CPU 60%. Con `autoscaling/v2`, el campo moderno es `averageUtilization: 60` (equivalente al objetivo porcentual solicitado).

```bash
kubectl get hpa api -n andes-prod -w
BASE_URL="http://$ALB_DNS" k6 run load-test/stress.js
```

El escenario de k6 dura 3 minutos (30 s de subida, 2 min a carga y 30 s de bajada).

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### Fase 8 — Rolling update y rollback

El Deployment API usa `maxUnavailable: 0`, `maxSurge: 1`. La etiqueta de imagen se compila en `APP_VERSION`, de modo que la ejecución manual `v1.1.0` debe exponer ese valor en `/api/health`.

```bash
kubectl rollout history deployment/api -n andes-prod
curl -fsS "http://$ALB_DNS/api/health"
# Para inducir fallo controlado, referencia una etiqueta no publicada:
kubectl set image deployment/api api="<ACCOUNT_ID>.dkr.ecr.us-east-2.amazonaws.com/andes-api:v1.2.0-no-existe" -n andes-prod
kubectl rollout status deployment/api -n andes-prod --timeout=2m || true
kubectl get pods -n andes-prod
kubectl describe pod <POD_FALLIDO> -n andes-prod
kubectl logs <POD_FALLIDO> -n andes-prod
kubectl rollout undo deployment/api -n andes-prod
kubectl rollout history deployment/api -n andes-prod
```

**Captura 1 de 3 — rollout:** el alumno informa que muestra el rollout completado en `andes-prod`: `api` y `frontend` en `1/1 Running`, ambos con 0 reinicios, y `postgres-0` en `1/1 Running`.<br>
[INSERTAR CAPTURA 1 DE 3]

**Captura 2 de 3 — versión e health:** el alumno informa que muestra las imágenes `:v1.1.0` en los Deployments `api` y `frontend`, y `/api/health` responde `{"status":"ok","version":"v1.1.0"}`.<br>
[INSERTAR CAPTURA 2 DE 3]

La captura de fallo inducido `v1.2.0` y del rollback no se guardó; el procedimiento se puede reproducir con los comandos anteriores. [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### Fase 9 — CI/CD, observabilidad y destrucción

El workflow en push a `main` construye y publica frontend/API usando `AWS_ROLE_ARN` con OIDC. Si EKS y los Deployments existen, actualiza imágenes y espera ambos rollouts. CloudWatch Observability envía logs de contenedores; una consulta reproducible:

```bash
kubectl logs deployment/api -n andes-prod
aws logs tail '/aws/otel/containerinsights/andes-eks-gala/application' \
  --since 10m --follow --region us-east-2
```

Para destruir, elimina el Ingress, espera que el ALB se retire, elimina workloads/namespace, identifica y elimina después PV/EBS retenidos según su estado, y ejecuta `terraform destroy` desde `infra/`.

Según la descripción de la captura aportada por el alumno, se eliminaron los recursos Kubernetes de `andes-prod`; `terraform destroy -auto-approve` terminó con `Destroy complete! Resources: 75 destroyed.` También se eliminó el usuario IAM `andes-github-cicd`; la comprobación de su clave devolvió `NoSuchEntity` y la captura indica `Usuario eliminado`. El volumen disponible `vol-03e8e95dc44b3cf2d` (`data-postgres-0`) fue borrado, y la consulta posterior de volúmenes disponibles quedó vacía. Estos resultados se atribuyen a la evidencia descrita por el alumno; no se consultó la cuenta AWS desde esta revisión.<br>
[INSERTAR CAPTURA 3 DE 3]

## Respuestas a las preguntas de comprensión

### 1. Nodos privados y NAT Gateway

Los nodos en subredes privadas no reciben conexiones directas desde Internet; el tráfico de entrada llega al ALB público y se enruta a los pods. El NAT permite que nodos y pods inicien conexiones salientes para obtener paquetes/imágenes y llegar a APIs públicas, sin abrir una ruta de entrada a los nodos. Si se elimina el NAT y no se configuran VPC endpoints, el tráfico que dependa de egress público falla: pulls de registries públicos, actualizaciones y llamadas a servicios externos. La comunicación interna del VPC y las respuestas del ALB hacia targets existentes no desaparecen automáticamente, aunque pueden degradarse operaciones del clúster y de la aplicación.

```bash
kubectl get nodes -o wide
aws ec2 describe-nat-gateways --region us-east-2 --filter Name=vpc-id,Values=<VPC_ID>
```

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### 2. HPA sin requests de CPU

El objetivo HPA es porcentaje de CPU respecto del `requests.cpu` de los contenedores. Si se quita ese request, Kubernetes no puede calcular utilización porcentual para la métrica Resource del API; el HPA suele mostrar `<unknown>/60%` y no puede escalar a partir de ese objetivo. Metrics-server por sí solo no resuelve la falta de denominador. Debe restaurarse el request y verificarse que metrics-server publica datos.

```bash
kubectl describe hpa api -n andes-prod
kubectl top pods -n andes-prod
```

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### 3. Borrar el pod PostgreSQL

Si se borra `postgres-0`, el StatefulSet crea de nuevo el pod con la misma identidad y vuelve a montar su PVC estable; los datos permanecen en el PV respaldado por EBS. En esta configuración, `StorageClass/gp3` usa EBS CSI y `reclaimPolicy: Retain`; borrar el PVC deja el PV/EBS retenido para recuperación manual, en vez de borrarlo automáticamente. El PVC/PV no sustituye copias de seguridad: borrar manualmente el volumen, volver a formatearlo o purgar sus datos sí los pierde.

```bash
kubectl delete pod postgres-0 -n andes-prod
kubectl get pod,pvc -n andes-prod -w
kubectl get pv
```

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### 4. Readiness y liveness

`readinessProbe` indica si el contenedor debe recibir tráfico; si falla, el pod se quita temporalmente de los endpoints del Service sin reiniciarlo. `livenessProbe` detecta un proceso bloqueado; al fallar repetidamente Kubernetes reinicia el contenedor. Una readiness demasiado estricta interrumpe tráfico aunque el proceso sirva; una liveness demasiado agresiva causa reinicios y puede generar `CrashLoopBackOff`. Las probes actuales consultan `/api/health` y `/healthz`.

```bash
kubectl describe pod -l app.kubernetes.io/name=api -n andes-prod
kubectl get endpointslice -n andes-prod
```

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### 5. IRSA/OIDC frente a access keys

IRSA vincula una cuenta de servicio específica a un rol AWS mediante un token OIDC de vida corta; Pod Identity ofrece un mecanismo administrado alternativo. GitHub Actions obtiene una identidad temporal con `id-token: write` y un trust policy limitado al repositorio/rama. No hay llaves IAM permanentes que copiar a Secrets, rotar manualmente o exponer en logs. La política de workflow separa publicación ECR de acceso de clúster y el acceso Kubernetes está limitado al namespace `andes-prod`.

```bash
aws iam get-role --role-name andes-eks-gala-github-actions
kubectl get serviceaccount aws-load-balancer-controller -n kube-system -o yaml
```

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

### 6. Estimación mensual y ahorro

Estimación ilustrativa para 730 h/mes, Linux On-Demand, sin descuentos, con dos nodos, un promedio de 1 LCU de ALB, 10 GB procesados por NAT y 10 GB de salida a Internet. Tarifas referenciales a revisar en AWS Pricing Calculator antes de entregar:

| Componente | Supuesto mensual | USD aproximados |
|---|---:|---:|
| EKS control plane estándar | 730 h × $0.10/h | 73.00 |
| 2 × `c7i-flex.large` | 2 × 730 h × ~$0.0848/h | 123.81 |
| NAT Gateway | 730 h × $0.045/h | 32.85 |
| NAT processing | 10 GB × $0.045/GB | 0.45 |
| ALB | 730 h × $0.0225 + 1 LCU promedio × $0.008/h | 22.27 |
| IPv4 públicas | NAT 1 + ALB 2 × 730 h × $0.005/h | 10.95 |
| EBS gp3 | 5 Gi PVC + 2 × 20 Gi root, $0.08/GiB-mo | 3.60 |
| Internet egress | supuesto de 10 GB × $0.09/GB | 0.90 |
| **Total de referencia** | antes de impuestos/créditos | **267.83** |

El total real varía con tarifa EC2 por tenancy/OS, LCUs y tráfico del ALB, tráfico cruzado de AZ, NAT, cuota de datos transferidos, logs/métricas de CloudWatch, snapshots y volumen de root del AMI. No presupone créditos ni descuentos; CloudWatch no está incluido. La tarifa EC2 de la tabla es un valor referencial no contractual para `us-east-2` (consultado en una tabla pública de [precios regionales](https://instances.usage.ai/aws/ec2/region/us-east-2)); confírmala con el [AWS Pricing Calculator](https://calculator.aws/) antes de entregar. AWS factura EKS $0.10/h en soporte estándar; el NAT de Ohio cuesta $0.045/h más procesamiento; ALB añade horas y LCU; gp3 se cobra por GiB-mes. Ver [EKS](https://aws.amazon.com/eks/pricing/), [VPC/NAT](https://aws.amazon.com/vpc/pricing/), [ALB](https://aws.amazon.com/elasticloadbalancing/pricing/) y [EBS gp3](https://aws.amazon.com/ebs/pricing/).

Dos medidas concretas: (1) destruir VPC/EKS/NAT/ALB al terminar jornadas o pruebas, y recrearlos solo para capturas/demostración; (2) dejar node group en un nodo durante periodos sin carga y escalar a dos antes de HPA/demo, respetando réplicas mínimas y capacidad disponible. Un bucket gateway endpoint para S3 puede reducir parte del tráfico que atraviesa NAT, si el ahorro supera su costo/configuración.

**Evidencia gráfica:** [Sin captura guardada en su momento — respaldo por código en el repositorio y comandos/salidas registrados]

## Problemas detectados y correcciones

1. **Credenciales del workflow:** se encontraron referencias a access keys estáticas. Se cambiaron por `role-to-assume: ${{ secrets.AWS_ROLE_ARN }}` con `id-token: write`; si el secret no está configurado, el preflight omite el acceso a AWS.
2. **Persistencia:** el StorageClass `gp3` especifica `reclaimPolicy: Retain` para reducir el riesgo de borrar datos al eliminar PVC; el EBS retenido debe limpiarse manualmente tras verificar que no tenga adjuntos ni datos necesarios.
3. **Actualización de imágenes:** el pipeline usa `kubectl set image` mediante acciones de runner. Si una sustitución manual de JSON/PowerShell falla por escape/formato, crea un archivo JSON UTF-8 válido y usa `kubectl patch --type=strategic --patch-file`; verifica inmediatamente la imagen con `kubectl get deployment api -n andes-prod -o jsonpath='{.spec.template.spec.containers[0].image}'`. No se dispone de una transcripción verificable del error original, por lo que se describe el procedimiento preventivo, no una salida histórica.
4. **Formato de patch y limpieza residual:** ante un error `Invalid JSON` al construir un patch inline desde PowerShell, escribir el JSON en UTF-8 evita problemas de comillas/escapes. Ejemplo para actualizar la imagen (sustituye la cuenta/tag):

   ```json
   {"spec":{"template":{"spec":{"containers":[{"name":"api","image":"<ACCOUNT_ID>.dkr.ecr.us-east-2.amazonaws.com/andes-api:v1.1.0"}]}}}}
   ```

   ```powershell
   $json = @'
   {"spec":{"template":{"spec":{"containers":[{"name":"api","image":"<ACCOUNT_ID>.dkr.ecr.us-east-2.amazonaws.com/andes-api:v1.1.0"}]}}}}
   '@
   $utf8NoBom = New-Object System.Text.UTF8Encoding -ArgumentList $false
   [System.IO.File]::WriteAllText("$PWD\patch-api.json", $json, $utf8NoBom)
   kubectl patch deployment api -n andes-prod --type=strategic --patch-file .\patch-api.json
   kubectl get deployment api -n andes-prod -o jsonpath='{.spec.template.spec.containers[0].image}'
   ```

   El alumno describe la evidencia gráfica de la fase 9 en el marcador 3 de 3; la revisión de código no accedió a AWS para volver a consultar esos recursos.

## Fuentes y conversión a PDF

- [Amazon EKS pricing](https://aws.amazon.com/eks/pricing/) · [AWS VPC pricing](https://aws.amazon.com/vpc/pricing/) · [Elastic Load Balancing pricing](https://aws.amazon.com/elasticloadbalancing/pricing/) · [EBS gp3 pricing](https://aws.amazon.com/ebs/pricing/).
- Comando: `powershell -ExecutionPolicy Bypass -File docs/convertir-informe.ps1` (requiere Python y `pip install -r docs/requirements.txt`; el generador incluye las capturas locales y detiene la generación si supera 12 páginas).
