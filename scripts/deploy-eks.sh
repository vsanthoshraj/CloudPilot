#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

AWS_REGION="${AWS_REGION:-us-east-1}"
AWS_PROFILE="${AWS_PROFILE:-cloudpilot}"
export AWS_PROFILE
EKS_CLUSTER="${EKS_CLUSTER:-cloudpilot-dev}"
KCTX="${EKS_CLUSTER}"
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
ECR_BASE="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
BASE_SHA="$(git rev-parse --short HEAD)"
if [ -n "${IMAGE_TAG:-}" ]; then
  GIT_SHA="${IMAGE_TAG}"
elif ! git diff --quiet || ! git diff --cached --quiet; then
  GIT_SHA="${BASE_SHA}-$(date -u +%Y%m%d%H%M%S)"
else
  GIT_SHA="${BASE_SHA}"
fi

echo "1. Updating kubeconfig for ${EKS_CLUSTER} (${AWS_REGION})..."
aws eks update-kubeconfig --region "${AWS_REGION}" --name "${EKS_CLUSTER}" --alias "${KCTX}"

echo "2. Logging in to ECR ${ECR_BASE}..."
aws ecr get-login-password --region "${AWS_REGION}" \
  | docker login --username AWS --password-stdin "${ECR_BASE}"

echo "3. Building & pushing immutable images (tag: ${GIT_SHA})..."
docker build -t "${ECR_BASE}/cloudpilot-api:${GIT_SHA}" -f infrastructure/docker/api.Dockerfile --target runtime .
docker push "${ECR_BASE}/cloudpilot-api:${GIT_SHA}"

docker build -t "${ECR_BASE}/cloudpilot-builder:${GIT_SHA}" -f apps/builder/Dockerfile .
docker push "${ECR_BASE}/cloudpilot-builder:${GIT_SHA}"

docker build -t "${ECR_BASE}/cloudpilot-web:${GIT_SHA}" apps/web
docker push "${ECR_BASE}/cloudpilot-web:${GIT_SHA}"

echo "4. Fetching RDS & Redis endpoints + RDS master password..."
RDS_HOST="$(aws rds describe-db-instances --region "${AWS_REGION}" --db-instance-identifier cloudpilot-dev-pg --query 'DBInstances[0].Endpoint.Address' --output text)"
RDS_SECRET_ARN="$(aws rds describe-db-instances --region "${AWS_REGION}" --db-instance-identifier cloudpilot-dev-pg --query 'DBInstances[0].MasterUserSecret.SecretArn' --output text)"
PG_PASS="$(aws secretsmanager get-secret-value --region "${AWS_REGION}" --secret-id "${RDS_SECRET_ARN}" --query SecretString --output text | python3 -c 'import json,sys; print(json.load(sys.stdin)["password"])')"
REDIS_HOST="$(aws elasticache describe-replication-groups --region "${AWS_REGION}" --replication-group-id cloudpilot-dev-redis --query 'ReplicationGroups[0].NodeGroups[0].PrimaryEndpoint.Address' --output text)"

read_env_val() {
  python3 - "$ROOT_DIR/.env" "$1" <<'PY'
import sys
path, key = sys.argv[1], sys.argv[2]
val = ""
try:
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key:
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                    v = v[1:-1]
                val = v
except FileNotFoundError:
    pass
print(val, end="")
PY
}

BUILDER_TOKEN_VAL="$(read_env_val BUILDER_TOKEN)"
BUILDER_TOKEN_VAL="${BUILDER_TOKEN_VAL:-$(openssl rand -hex 24)}"

echo "5. Applying namespaces, RBAC, NetworkPolicy, and cloudpilot-secrets..."
kubectl --context "${KCTX}" apply -f infrastructure/k8s/namespaces.yaml
kubectl --context "${KCTX}" apply -f infrastructure/k8s/rbac.yaml
kubectl --context "${KCTX}" apply -f infrastructure/k8s/network-policy.yaml

kubectl --context "${KCTX}" -n cloudpilot-system create secret generic cloudpilot-secrets \
  --from-literal=POSTGRES_HOST="${RDS_HOST}" \
  --from-literal=POSTGRES_PORT="5432" \
  --from-literal=POSTGRES_DB="cloudpilot" \
  --from-literal=POSTGRES_USER="cloudpilot" \
  --from-literal=POSTGRES_PASSWORD="${PG_PASS}" \
  --from-literal=REDIS_URL="rediss://${REDIS_HOST}:6379/0?ssl_cert_reqs=required" \
  --from-literal=VARIABLE_KEY="$(read_env_val VARIABLE_KEY)" \
  --from-literal=GOOGLE_CLIENT_ID="$(read_env_val GOOGLE_CLIENT_ID)" \
  --from-literal=GOOGLE_CLIENT_SECRET="$(read_env_val GOOGLE_CLIENT_SECRET)" \
  --from-literal=GITHUB_CLIENT_ID="$(read_env_val GITHUB_CLIENT_ID)" \
  --from-literal=GITHUB_CLIENT_SECRET="$(read_env_val GITHUB_CLIENT_SECRET)" \
  --from-literal=BUILDER_TOKEN="${BUILDER_TOKEN_VAL}" \
  --dry-run=client -o yaml | kubectl --context "${KCTX}" apply -f -

echo "6. Running Alembic migration Job..."
sed -e "s/ACCOUNT_ID/${ACCOUNT_ID}/g" -e "s/REGION/${AWS_REGION}/g" -e "s/GIT_SHA/${GIT_SHA}/g" \
  infrastructure/k8s/migrate-job.yaml | kubectl --context "${KCTX}" apply -f -
kubectl --context "${KCTX}" -n cloudpilot-system wait --for=condition=complete "job/migrate-${GIT_SHA}" --timeout=180s

echo "7. Deploying api, worker, builder, and web..."
for manifest in api.yaml worker.yaml builder.yaml web.yaml; do
  sed -e "s/ACCOUNT_ID/${ACCOUNT_ID}/g" -e "s/REGION/${AWS_REGION}/g" -e "s/GIT_SHA/${GIT_SHA}/g" \
    "infrastructure/k8s/${manifest}" | kubectl --context "${KCTX}" apply -f -
done

for dep in api worker builder web; do
  kubectl --context "${KCTX}" -n cloudpilot-system rollout status "deployment/${dep}" --timeout=180s
done

echo ""
echo "Deployment complete! Public Web LoadBalancer URL:"
kubectl --context "${KCTX}" -n cloudpilot-system get svc web -o jsonpath='http://{.status.loadBalancer.ingress[0].hostname}{"\n"}'
