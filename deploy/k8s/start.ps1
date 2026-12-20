param([string]$Context = 'kind-eventops-lab', [string]$Namespace = 'eventops-demo',
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9._:/@-]*$')][string]$Image = 'eventops:dev')
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Push-Location (Join-Path $PSScriptRoot '../..')
try {
    $kube = @('--context', $Context, '--namespace', $Namespace)
    kubectl --context $Context create namespace $Namespace --dry-run=client -o yaml | kubectl --context $Context apply -f -
    kubectl @kube create configmap eventops-nginx --from-file=deploy/nginx/default.conf --dry-run=client -o yaml | kubectl @kube apply -f -
    $existing = kubectl @kube get secret eventops-db --ignore-not-found -o name
    if (!$existing) {
        $password = [Guid]::NewGuid().ToString('N')
        kubectl @kube create secret generic eventops-db --from-literal=POSTGRES_USER=eventops --from-literal=POSTGRES_DB=eventops --from-literal=POSTGRES_PASSWORD=$password
    } else {
        $encoded = kubectl @kube get secret eventops-db -o 'jsonpath={.data.POSTGRES_PASSWORD}'
        $password = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
    }
    $url = "postgresql+psycopg://eventops:${password}@db:5432/eventops"
    kubectl @kube create secret generic eventops-api --from-literal=EVENTOPS_DATABASE_URL=$url --dry-run=client -o yaml | kubectl @kube apply -f -
    kubectl @kube apply -f deploy/k8s/config.yaml
    (Get-Content deploy/k8s/stack.yaml -Raw).Replace('image: eventops:dev', "image: $Image") | kubectl @kube apply -f -
    foreach ($object in 'statefulset/db','deployment/redis','deployment/api','deployment/worker','deployment/nginx') {
        kubectl @kube rollout status $object --timeout=180s
    }
}
finally {
    Pop-Location
}
