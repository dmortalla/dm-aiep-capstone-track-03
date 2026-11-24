# Deployment: Docker, private GHCR and Azure Container Apps

> **Status: prepared (D1), not executed.** Nothing here has been run against Azure or
> GitHub Packages. Every step marked **[D2]** needs explicit human authorization first.
> The security model is in [PUBLIC_DEMO_SECURITY.md](PUBLIC_DEMO_SECURITY.md).

## Target topology

```
Recruiter browser --HTTPS--> Azure Container Apps ingress (port 8501 only)
                                   |
                         one Container App, one replica at most
                         +-----------------------------------------+
                         | ui  : Streamlit :8501  (public)          |
                         | api : FastAPI   :8000  (no ingress)      |
                         |       the ui calls http://127.0.0.1:8000 |
                         +-----------------------------------------+
                                   ^ image pulled by digest from private GHCR
```

- One image, two containers in one app. They share a network namespace, so the UI
  reaches the API on `127.0.0.1:8000`. Ingress targets **8501 only**; there is no
  additional port mapping, so port 8000 has no route from outside the app.
- The environment is dedicated to this app; no other app shares it.
- Public visitors need no Azure or GitHub account and no sign-in. The image itself stays
  **private** in GHCR.
- The deployment runs `KNOWLEDGE_RAG_MODE=offline` with `KNOWLEDGE_RAG_PUBLIC_DEMO=true`.
  The service then refuses any other mode, refuses caller-supplied documents, and
  preloads the approved samples. No Azure AI Search or Azure OpenAI setting or secret
  is configured, so no paid provider can be reached.

## Environment variables

| Variable | Container | Image default | Notes |
|---|---|---|---|
| `KNOWLEDGE_RAG_MODE` | api | `offline` | `offline` or `live`. Any other value means not ready. Never falls back. |
| `KNOWLEDGE_RAG_PUBLIC_DEMO` | api | `true` | `true` or `false`. With `true`, only `offline` is accepted. Any other value is not ready. |
| `KNOWLEDGE_RAG_API_URL` | ui | `http://127.0.0.1:8000` | Backend origin. HTTP(S), no credentials, path, query or fragment. |
| `KNOWLEDGE_RAG_HEALTH_ROLE` | ui | unset | `ui` makes the Docker `HEALTHCHECK` probe Streamlit instead of the API. |
| `STREAMLIT_BROWSER_GATHER_USAGE_STATS` | ui | `false` | Streamlit usage statistics stay off. |
| `AZURE_*` | api | none | LIVE only. **Never set in the public deployment.** See "Private LIVE deployment". |

`/ready` returns 503 with the *names* (never values) of missing live settings, and 503
for any invalid mode or public-demo combination.

## Local Docker (no cloud)

```powershell
docker build -t knowledge-rag:local .
```

```powershell
docker network create krag-net
```

```powershell
docker run -d --rm --name krag-api --network krag-net -p 127.0.0.1:8000:8000 knowledge-rag:local
```

```powershell
docker run -d --rm --name krag-ui --network krag-net -p 127.0.0.1:8501:8501 -e KNOWLEDGE_RAG_HEALTH_ROLE=ui -e KNOWLEDGE_RAG_API_URL=http://krag-api:8000 knowledge-rag:local streamlit run streamlit_app.py --server.address=0.0.0.0 --server.port=8501
```

Open <http://127.0.0.1:8501>. The image defaults to the public demo. For local
development with document ingestion, add `-e KNOWLEDGE_RAG_PUBLIC_DEMO=false` to the API
container. To clean up: `docker stop krag-ui krag-api` and `docker network rm krag-net`.

The accepted C05 MCP server is a separate read-only stdio entry point. It is not started
in the container and has no HTTP surface. Run it locally with
`python -m knowledge_rag.mcp --demo-corpus`.

## Proposed Azure resources (D2)

| Item | Name | Notes |
|---|---|---|
| Subscription | `9bd68cf3-de9e-47ae-aee5-2c2aac5057bc` | Verified by the preflight. |
| Tenant | `46cf37a8-5075-4f4d-9c50-caf38777ba5a` | Verified by the preflight. |
| Resource group | `rg-darrellmortalla-4021` (`centralus`) | Existing. Reused. |
| Budget | `budget-taie-m11-t3-demo` | USD 10 per month, alerts only. **Not a spending cap.** |
| Container Apps environment | `cae-taie-m11-t3-demo` | Consumption. `--logs-destination none`, so no Log Analytics ingestion. |
| Container App | `ca-taie-m11-t3-demo` | Two containers, 0.75 vCPU and 1.5 GiB in total, `minReplicas 0`, `maxReplicas 1`. |
| Unchanged | `taie-m11-t3-search` and the Azure OpenAI resource | Not referenced by the public deployment. |

All new resources carry the tags `project=taie-m11-t3` and `purpose=d1-public-demo`, used
later for cost reconciliation.

## Private GHCR

### Publication [D2, human-run]

The package is `ghcr.io/dmortalla/knowledge-rag`. GitHub makes a package private on first
publication. If it already exists, confirm its visibility is private in the package
settings **before** pushing. Confirm the package is linked to the intended private
repository and review inherited package access. The image's source label identifies
that repository.

Use a separately authorized classic personal access token with `write:packages` for this
manual publish. GitHub documents classic tokens for local registry login and
`GITHUB_TOKEN` for Actions. Keep the publisher token out of the deployment,
and avoid the `repo` scope. Start in a fresh PowerShell session in the repository
root with no existing GHCR Docker login. Run these blocks in order and stop if any fails.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if ($PSVersionTable.PSVersion -lt [version]'7.4') { throw 'PowerShell 7.4 or later is required.' }
$Commit = git rev-parse HEAD
$ApprovedCommit = Read-Host 'Full, separately approved publication commit SHA'
if ($ApprovedCommit -cnotmatch '^[a-f0-9]{40}$' -or $Commit -cne $ApprovedCommit) {
    throw 'HEAD must match the approved commit.'
}
if (git --no-optional-locks status --porcelain=v1 --untracked-files=all) {
    throw 'Publication requires a clean checkout of the approved commit.'
}
$Repository = 'ghcr.io/dmortalla/knowledge-rag'
$Tag = "$($Repository):d1-$($Commit.Substring(0,12))"
git archive --format=tar $Commit | docker build --pull=false --platform linux/amd64 --label "org.opencontainers.image.revision=$Commit" -t $Tag -
$local = docker image inspect $Tag --format '{{.Os}}/{{.Architecture}} {{index .Config.Labels "org.opencontainers.image.revision"}}'
if ($local -ne "linux/amd64 $Commit") { throw 'Image platform or commit differs.' }
```

Repeat the approved local container smoke against `$Tag` before publishing. The build context comes from the Git archive of the approved commit.

```powershell
$secret = Read-Host 'GHCR classic publisher token' -AsSecureString
try {
    [System.Net.NetworkCredential]::new('', $secret).Password |
        docker login ghcr.io --username dmortalla --password-stdin
    $pushed = docker push $Tag
    $digests = @($pushed | ForEach-Object {
        if ($_ -match 'digest: (sha256:[0-9a-f]{64})\s+size:') { $Matches[1] }
    })
    if ($digests.Count -ne 1) { throw 'Could not identify a unique published manifest digest.' }
    $ImageRef = "$Repository@$($digests[0])"
    docker pull --platform linux/amd64 $ImageRef
    $verified = docker image inspect $ImageRef --format '{{.Id}}'
    $built = docker image inspect $Tag --format '{{.Id}}'
    if ($verified -ne $built) { throw 'Published digest did not resolve to the verified local image.' }
    $ImageRef
} finally {
    $secret.Dispose()
    docker logout ghcr.io
}
```

Record the full commit and `$ImageRef`. Deploy that digest to both containers.

### Verify the package is private [D2]

Check `Private` in the GitHub package settings after the push. With Docker logged out,
also verify that an anonymous pull from a clean Docker client fails with
`unauthorized` or `denied`. A network error or a missing manifest is inconclusive.
Run the following after publication and before setting the Azure registry secret.

```powershell
$PSNativeCommandUseErrorActionPreference = $false
try {
    $anonymous = docker pull $ImageRef 2>&1
    $anonymousExit = $LASTEXITCODE
} finally {
    $PSNativeCommandUseErrorActionPreference = $true
}
if ($anonymousExit -eq 0 -or ($anonymous -join ' ') -notmatch '\b(unauthorized|denied)\b') {
    throw 'Anonymous GHCR access check failed or was inconclusive.'
}
```

### Pull credential [D2, human-created]

Use a separate classic token with **`read:packages` only**, from an account with read
access to the private package. Set an expiry of at most 90 days and revoke it when the
demo ends. The scope covers packages the account can read. Restrict the account's
package access to this package when practical.

Azure stores it as the app's `ghcr-pull-token` secret, referenced by
`registries[].passwordSecretRef`. Only the platform's private-image pull needs the
credential. The public app has no managed identity or Azure AI credentials.

### Rotation, expiry and pull failure

- Rotate before expiry. In the Azure portal, edit the existing `ghcr-pull-token`
  secret in the Container App, then restart its active revision. Validate readiness
  and a successful private-image pull, revoke the old token, and repeat the cold-start
  check. Keep the registry secret reference unchanged.
- An expired token or GHCR outage can make cold starts fail. Use
  `az containerapp logs show --name ca-taie-m11-t3-demo --resource-group rg-darrellmortalla-4021 --type system`
  to check for image-pull failures. Review logs for sensitive content before saving
  evidence. Use a known good digest for rollback if the failure is image-specific.

[GitHub Container registry authentication](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).
[Azure Container Apps secrets](https://learn.microsoft.com/en-us/azure/container-apps/manage-secrets).

## Executable D2 procedure

Run the steps in order, in PowerShell 7.4 or later, from the repository root, signed in
with `az login`. Run one block at a time and stop on any error. Keep Azure CLI debug,
PowerShell tracing and transcription off for credential entry. Never list secret values.

### Step 0: preflight (read-only)

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if ($PSVersionTable.PSVersion -lt [version]'7.4') { throw 'PowerShell 7.4 or later is required.' }
$Sub = '9bd68cf3-de9e-47ae-aee5-2c2aac5057bc'
$Tenant = '46cf37a8-5075-4f4d-9c50-caf38777ba5a'
$Rg = 'rg-darrellmortalla-4021'
$Location = 'centralus'
$EnvName = 'cae-taie-m11-t3-demo'
$App = 'ca-taie-m11-t3-demo'
$BudgetName = 'budget-taie-m11-t3-demo'
$Tags = @('project=taie-m11-t3', 'purpose=d1-public-demo')
$ImageRef = '<IMAGE_REF>'  # paste the digest reference from the publication step

$account = az account show --output json | ConvertFrom-Json
if ($account.id -ne $Sub) { throw "Wrong subscription: $($account.id). Run az account set first." }
if ($account.tenantId -ne $Tenant) { throw "Wrong tenant: $($account.tenantId)." }
$group = az group show --name $Rg --output json | ConvertFrom-Json
if ($group.location -ne $Location) { throw "Resource group location is $($group.location), not $Location." }
foreach ($ns in 'Microsoft.App', 'Microsoft.Consumption') {
    $state = az provider show --namespace $ns --query registrationState --output tsv
    if ($state -ne 'Registered') { throw "$ns is '$state'. Registering it is a change: get approval first." }
}
if ($ImageRef -notmatch '^ghcr\.io/dmortalla/knowledge-rag@sha256:[0-9a-f]{64}$') {
    throw 'ImageRef must be the digest-pinned GHCR reference, not a tag.'
}
$clash = az resource list --resource-group $Rg --query "[?name=='$App' || name=='$EnvName'].name" --output tsv
if ($clash) { throw "Already exists: $clash. Use the rollback or update path, not create." }
'PREFLIGHT PASS'
```

### Step 1: budget alert [D2]

In Azure Cost Management, open Budgets for the exact resource group and confirm the
cost currency is USD before entering amount 10. If this scope uses another currency
or cannot create budgets, stop and get the threshold or scope approved before deploying.
The alert emails the owner at 50% and 100% of actual spend and at 100% of forecast spend.
It does not stop spending. Use Step 8 if an alert requires a shutdown.

```powershell
if ((Read-Host 'Currency displayed at the approved Cost Management scope') -cne 'USD') {
    throw 'Confirm USD billing units before deploying.'
}
$OwnerEmail = Read-Host 'Budget alert email'
if (-not $OwnerEmail) { throw 'An alert recipient is required.' }
$today = [DateTime]::UtcNow.Date
$first = $today.AddDays(1 - $today.Day)
$start = $first.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'")
$end = $first.AddMonths(3).AddDays(-1).ToString("yyyy-MM-dd'T'HH:mm:ss'Z'")
$rule = { param($t, $type) @{ enabled = $true; operator = 'GreaterThanOrEqualTo'; threshold = $t; thresholdType = $type; contactEmails = @($OwnerEmail) } }
$body = @{ properties = @{ category = 'Cost'; amount = 10; timeGrain = 'Monthly'; timePeriod = @{ startDate = $start; endDate = $end }
    notifications = @{ actual50 = (& $rule 50 'Actual'); actual100 = (& $rule 100 'Actual'); forecast100 = (& $rule 100 'Forecasted') } } }
$scope = "https://management.azure.com/subscriptions/$Sub/resourceGroups/$Rg/providers/Microsoft.Consumption"
$version = '2024-08-01'
$existing = az rest --method get --url "$scope/budgets?api-version=$version" --query value[].name --output tsv
if ($BudgetName -in $existing) { throw 'Budget already exists. Verify it before any change.' }
$budgetUrl = "$scope/budgets/$($BudgetName)?api-version=$version"
$bodyFile = New-TemporaryFile
try {
    $body | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $bodyFile.FullName -Encoding utf8
    az rest --method put --url $budgetUrl --body "@$($bodyFile.FullName)" --output none
} finally {
    Remove-Item -LiteralPath $bodyFile.FullName -Force
}
$budget = az rest --method get --url $budgetUrl --query properties --output json | ConvertFrom-Json
if ($budget.amount -ne 10 -or $budget.timeGrain -ne 'Monthly' -or
    $budget.notifications.actual50.threshold -ne 50 -or $budget.notifications.actual50.thresholdType -ne 'Actual' -or
    $budget.notifications.actual100.threshold -ne 100 -or $budget.notifications.actual100.thresholdType -ne 'Actual' -or
    $budget.notifications.forecast100.threshold -ne 100 -or $budget.notifications.forecast100.thresholdType -ne 'Forecasted' -or
    @($budget.notifications.PSObject.Properties | Where-Object { $_.Value.enabled }).Count -ne 3) {
    throw 'Budget amount, period or enabled alerts differ from the approved setup.'
}
'BUDGET PASS'
```

Review the expiration ahead of time if the demo will run beyond the budget period.
[Budgets API 2024-08-01](https://learn.microsoft.com/en-us/rest/api/consumption/budgets/create-or-update?view=rest-consumption-2024-08-01).
[Azure Cost Management budgets](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets).

### Step 2: prepare the dedicated pull credential [D2]

Have the separately authorized, read-only classic token ready for the hidden prompt
in Step 4.

### Step 3: Container Apps environment [D2]

```powershell
az containerapp env create --name $EnvName --resource-group $Rg --location $Location --logs-destination none --tags $Tags --output none
$EnvId = az containerapp env show --name $EnvName --resource-group $Rg --query id --output tsv
```

`--logs-destination none` avoids Log Analytics ingestion charges. Console and system logs
remain available through `az containerapp logs show` streaming.

### Step 4: create the app, restricted to the owner [D2]

The app is created with external HTTPS ingress, but an ingress rule allows **only the
owner's IP address**. The security checks in Step 5 run before anyone else can reach it.

The specification is the single `yaml` block below. The script extracts it from this
file, substitutes the placeholders, and refuses to continue if any placeholder remains.

```yaml
location: centralus
tags:
  project: taie-m11-t3
  purpose: d1-public-demo
properties:
  environmentId: <ENVIRONMENT_ID>
  workloadProfileName: Consumption
  configuration:
    activeRevisionsMode: Single
    ingress:
      external: true
      targetPort: 8501
      transport: auto
      allowInsecure: false
      traffic:
        - latestRevision: true
          weight: 100
      ipSecurityRestrictions:
        - name: owner-preflight
          description: Owner-only access until the security checks pass
          ipAddressRange: <OWNER_IP>/32
          action: Allow
    secrets:
      - name: ghcr-pull-token
        value: <GHCR_PULL_SECRET>
    registries:
      - server: ghcr.io
        username: dmortalla
        passwordSecretRef: ghcr-pull-token
  template:
    containers:
      - name: api
        image: <IMAGE_REF>
        resources:
          cpu: 0.25
          memory: 0.5Gi
        env:
          - name: KNOWLEDGE_RAG_MODE
            value: offline
          - name: KNOWLEDGE_RAG_PUBLIC_DEMO
            value: "true"
        probes:
          - type: Liveness
            httpGet:
              path: /health
              port: 8000
            periodSeconds: 30
          - type: Readiness
            httpGet:
              path: /ready
              port: 8000
            periodSeconds: 10
      - name: ui
        image: <IMAGE_REF>
        command:
          - streamlit
        args:
          - run
          - streamlit_app.py
          - --server.address=0.0.0.0
          - --server.port=8501
        resources:
          cpu: 0.5
          memory: 1Gi
        env:
          - name: KNOWLEDGE_RAG_API_URL
            value: http://127.0.0.1:8000
          - name: KNOWLEDGE_RAG_HEALTH_ROLE
            value: ui
        probes:
          - type: Liveness
            httpGet:
              path: /_stcore/health
              port: 8501
            periodSeconds: 30
          - type: Readiness
            httpGet:
              path: /_stcore/health
              port: 8501
            periodSeconds: 10
    scale:
      minReplicas: 0
      maxReplicas: 1
      rules:
        - name: http
          http:
            metadata:
              concurrentRequests: "50"
```

The API container's readiness probe is `/ready`. A misconfigured mode makes it return
503, so the revision never becomes ready and never receives traffic.

Use a private workstation whose temporary folder is accessible only to your account
and system administrators. The CLI needs a file for this YAML. The token is in that
file only during the command, outside the repository, and the file is removed in
`finally`. Local file deletion does not guarantee erasure. Keep transcripts and
debug output off. The script suppresses secret-bearing CLI output and returns a
sanitized failure. Use the system logs and Azure provisioning state for diagnosis.

```powershell
function Set-DemoSpec {
    param([ValidateSet('create','update')][string]$Operation = 'create')
    if ($ImageRef -cnotmatch '^ghcr\.io/dmortalla/knowledge-rag@sha256:[0-9a-f]{64}$') { throw 'Invalid image reference.' }
    if ($EnvId -ine "/subscriptions/$Sub/resourceGroups/$Rg/providers/Microsoft.App/managedEnvironments/$EnvName") {
        throw 'Unexpected environment ID.'
    }
    $OwnerIp = Read-Host 'Your current public IPv4 address'
    $parsed = $null
    if (-not [System.Net.IPAddress]::TryParse($OwnerIp, [ref]$parsed) -or
        $parsed.AddressFamily -ne 'InterNetwork' -or $parsed.ToString() -ne $OwnerIp) { throw 'Enter a dotted IPv4 address.' }
    $doc = Get-Content -Raw -LiteralPath docs/DEPLOYMENT.md
    $fence = [string]::new([char]96, 3)
    $blocks = [regex]::Matches($doc, '(?m)^' + $fence + 'yaml\r?\n([\s\S]*?)^' + $fence + '\s*$')
    if ($blocks.Count -ne 1) { throw 'Expected exactly one deployment YAML block.' }
    $yaml = $blocks[0].Groups[1].Value.Replace('<ENVIRONMENT_ID>', $EnvId).Replace('<IMAGE_REF>', $ImageRef).Replace('<OWNER_IP>', $OwnerIp)
    $specFile = $null
    $secure = Read-Host 'GHCR classic read:packages token' -AsSecureString
    try {
        $plain = [System.Net.NetworkCredential]::new('', $secure).Password
        if ($plain -cnotmatch '^ghp_[A-Za-z0-9]{20,}$') { throw 'Unexpected token format.' }
        $yaml = $yaml.Replace('<GHCR_PULL_SECRET>', $plain)
        if ($yaml -match '<[A-Z_]+>') { throw 'Unresolved deployment placeholder.' }
        $specFile = New-TemporaryFile
        Set-Content -LiteralPath $specFile.FullName -Value $yaml -Encoding utf8
        try {
            az containerapp $Operation --name $App --resource-group $Rg --subscription $Sub --yaml $specFile.FullName --only-show-errors --output none *> $null
            if ($LASTEXITCODE -ne 0) { throw 'Azure CLI failed.' }
        } catch {
            throw 'Container App operation failed. Check the provisioning state without displaying secret values.'
        }
    } finally {
        $plain = $null
        $yaml = $null
        $secure.Dispose()
        if ($null -ne $specFile) { Remove-Item -LiteralPath $specFile.FullName -Force }
    }
    $script:DemoOwnerIp = $OwnerIp
}
Set-DemoSpec -Operation create
$Fqdn = az containerapp show --name $App --resource-group $Rg --query properties.configuration.ingress.fqdn --output tsv
if (-not $Fqdn) { throw 'Ingress hostname is missing.' }
"https://$Fqdn"
```

[Container Apps YAML reference](https://learn.microsoft.com/en-us/azure/container-apps/azure-resource-manager-api-spec).
[Container Apps resource schema](https://learn.microsoft.com/en-us/azure/templates/microsoft.app/containerapps).

### Step 5: security validation while restricted [D2]

Run every check before Step 6. If a check fails, keep the restriction in place or
disable ingress via Step 8.

```powershell
$show = az containerapp show --name $App --resource-group $Rg --query '{identity:identity.type, profile:properties.workloadProfileName, ingress:properties.configuration.ingress, template:properties.template}' --output json | ConvertFrom-Json
$ing = $show.ingress
if (-not $ing.external -or $ing.targetPort -ne 8501 -or $ing.allowInsecure -ne $false -or $ing.transport -ne 'Auto') {
    throw 'Ingress differs from the approved HTTPS setup.'
}
$rules = @($ing.ipSecurityRestrictions | Where-Object { $_ })
if ($rules.Count -ne 1 -or $rules[0].name -ne 'owner-preflight' -or $rules[0].action -ne 'Allow' -or
    $rules[0].ipAddressRange -ne "$DemoOwnerIp/32") { throw 'Owner ingress restriction is missing or incorrect.' }
if ($ing.additionalPortMappings -or $ing.exposedPort) { throw 'Unexpected extra port exposure.' }
if ($show.identity -and $show.identity -ne 'None') { throw 'Unexpected managed identity.' }
if ($show.profile -ne 'Consumption' -or $show.template.scale.maxReplicas -ne 1 -or
    $show.template.scale.minReplicas -ne 0) { throw 'Consumption or scale bounds differ.' }
$containers = $show.template.containers
if (@($containers).Count -ne 2 -or (($containers.name | Sort-Object) -join ',') -ne 'api,ui' -or
    @($containers | Where-Object { $_.image -cne $ImageRef }).Count) { throw 'Container names or image digests differ.' }
$api = $containers | Where-Object { $_.name -eq 'api' }
$ui = $containers | Where-Object { $_.name -eq 'ui' }
$apiEnv = @{}
$api.env | ForEach-Object { $apiEnv.Add($_.name, $_.value) }
$uiEnv = @{}
$ui.env | ForEach-Object { $uiEnv.Add($_.name, $_.value) }
if ($apiEnv.Count -ne 2 -or $apiEnv['KNOWLEDGE_RAG_MODE'] -cne 'offline' -or
    $apiEnv['KNOWLEDGE_RAG_PUBLIC_DEMO'] -cne 'true' -or $uiEnv.Count -ne 2 -or
    $uiEnv['KNOWLEDGE_RAG_API_URL'] -cne 'http://127.0.0.1:8000' -or
    $uiEnv['KNOWLEDGE_RAG_HEALTH_ROLE'] -cne 'ui') { throw 'Container environment differs.' }
$probeShape = { param($container) ($container.probes | ForEach-Object {
    "$($_.type):$($_.httpGet.port):$($_.httpGet.path)"
} | Sort-Object) -join ',' }
if ((& $probeShape $api) -ne 'Liveness:8000:/health,Readiness:8000:/ready' -or
    (& $probeShape $ui) -ne 'Liveness:8501:/_stcore/health,Readiness:8501:/_stcore/health') {
    throw 'Liveness or readiness probes differ.'
}
$secretNames = az containerapp secret list --name $App --resource-group $Rg --query '[].name' --output tsv
if ((@($secretNames) -join ',') -ne 'ghcr-pull-token') { throw 'Unexpected secret names.' }
```

From the owner's machine, require a working HTTPS health endpoint, an HTTP redirect
and no FastAPI response through public ingress. Check port 8000 at the TCP layer.

```powershell
$health = curl.exe --fail --silent --show-error --max-time 120 "https://$Fqdn/_stcore/health"
if (($health -join '').Trim() -ne 'ok') { throw 'Unexpected Streamlit health response.' }
$redirect = curl.exe --silent --show-error --max-time 30 --output NUL --write-out '%{http_code} %{redirect_url}' "http://$Fqdn/"
if ($redirect -notmatch ('^(301|302|307|308) https://' + [regex]::Escape($Fqdn) + '/$')) {
    throw 'Expected HTTP to HTTPS redirect.'
}
$route = curl.exe --silent --show-error --max-time 30 --write-out '\n%{http_code}' "https://$Fqdn/api/v1/status"
if ($route[-1] -notin '200','404' -or ($route -join " ") -match '"api_version"\s*:') {
    throw 'Unexpected response on the public API path.'
}
if (Test-NetConnection -ComputerName $Fqdn -Port 8000 -InformationLevel Quiet) {
    throw 'Port 8000 is reachable from outside.'
}
```

In a private browser window, check:

1. The page opens without sign-in.
2. The sidebar shows `OFFLINE deterministic evidence`, `Ready: yes` and **Public demo**.
3. The index has 3 chunks before any action.
4. **Ask** returns the refund answer citing `refund_policy.md`.
5. **Agent** shows `final_answer` with 1 tool call.
6. **Orchestration** shows `verified_answer`.
7. **Evaluation** shows 10 cases, 8 passed and 2 known limitations, labelled OFFLINE.
8. The Deploy button and the developer menu are absent.

Finally prove that another network gets HTTP 403 for the same HTTPS health URL while
the owner's network still receives 200. Save these nonsecret results before activation.

### Step 6: public activation [D2]

```powershell
if ((Read-Host 'Type VERIFIED only after every Step 5 check passes and public exposure is approved') -cne 'VERIFIED') {
    throw 'Keep the owner-only restriction.'
}
az containerapp ingress access-restriction remove --name $App --resource-group $Rg --rule-name owner-preflight --output none
$rules = az containerapp ingress access-restriction list --name $App --resource-group $Rg --output json | ConvertFrom-Json
if ($rules) { throw 'Unexpected remaining ingress rules.' }
```

With no rules, all traffic is allowed. Repeat the browser checklist
from a device on a different network, with no Azure or GitHub session.

### Step 7: cold start and scale-to-zero [D2]

1. Close every browser tab on the demo. An open Streamlit tab holds a WebSocket and
   keeps the replica alive.
2. Wait at least 10 minutes: the 300-second cooldown plus margin.
3. Check that no replica is running:

   ```powershell
   $revision = az containerapp show --name $App --resource-group $Rg --query properties.latestReadyRevisionName --output tsv
   if (-not $revision) { throw 'No ready revision to check.' }
   $replicas = az containerapp replica list --name $App --resource-group $Rg --revision $revision --query 'length(@)' --output tsv
   if ($replicas -ne '0') { throw 'Replica has not scaled to zero.' }
   ```

   Expect `0`.
4. Time a cold start:

   ```powershell
   Measure-Command {
       $health = curl.exe --fail --silent --show-error --max-time 180 "https://$Fqdn/_stcore/health"
       if (($health -join '').Trim() -ne 'ok') { throw 'Cold-start health check failed.' }
   }
   ```

   Record the duration. Recruiters may wait this long on the first visit.

### Step 8: kill switch, rollback and teardown [D2]

**Kill switch** to remove the external ingress:

```powershell
az containerapp ingress disable --name $App --resource-group $Rg --output none
$external = az containerapp show --name $App --resource-group $Rg --query properties.configuration.ingress.external --output tsv
if ($external -eq 'true') { throw 'External ingress remains enabled.' }
```

Confirm the public URL stops serving the application and check that the replica scales
down. Ingress disablement alone does not verify immediate replica termination. If usage
must stop immediately or the replica persists, delete the app as shown below.

**Restore or roll back:** select a previously approved, verified private GHCR digest
and assign it to `$ImageRef`. If using a fresh shell, load the same variables and
`Set-DemoSpec` function from Steps 0, 3 and 4, retrieving the environment ID
read-only. Skip create-only commands and the name-clash guard for the existing app.
Disable ingress first. Then apply the owner-restricted spec, using the current pull
token, and reacquire the Azure hostname.

```powershell
Set-DemoSpec -Operation update
$Fqdn = az containerapp show --name $App --resource-group $Rg --query properties.configuration.ingress.fqdn --output tsv
if (-not $Fqdn) { throw 'Ingress hostname is missing.' }
```

Repeat Steps 5 and 7 while restricted and obtain D2 activation approval through Step 6 before sharing
the URL again. To run a cold-start check while restricted, use the owner's network.

**Teardown:** delete the dedicated app first, then the environment. Verify the exact
names, subscription and group before deleting, and stop if other workloads use the
environment. Revoke the GHCR pull token after deletion. Package retention and any
version deletion are separate decisions.

```powershell
az containerapp delete --name $App --resource-group $Rg --subscription $Sub --yes
az containerapp env delete --name $EnvName --resource-group $Rg --subscription $Sub --yes
```

Keep the budget until cost reconciliation is complete. Cost data is delayed. Check
Cost Management for the resource group three days after teardown and again after the
month closes. Check Container Apps and bandwidth meters. When reconciliation is done,
delete the demo budget using the exact URL constructed in Step 1.

```powershell
az rest --method delete --url $budgetUrl
```

[Azure Container Apps ingress](https://learn.microsoft.com/en-us/azure/container-apps/ingress-how-to).
[Ingress access restrictions CLI](https://learn.microsoft.com/en-us/cli/azure/containerapp/ingress/access-restriction).

## Private LIVE deployment (separate authorization; not part of D1)

LIVE mode and caller-supplied documents are privileged. They read paid providers and
write to the shared Search index, so they **must never run in the public app**. If they
are authorized later:

- deploy a separate app with `KNOWLEDGE_RAG_PUBLIC_DEMO=false` and
  `KNOWLEDGE_RAG_MODE=live`;
- use `secretref:` for the `AZURE_*` keys;
- restrict that app with Container Apps built-in authentication (Microsoft Entra ID,
  assigned users only) or private ingress.

The public app's server-side restrictions do not depend on that boundary, and that
boundary must not be removed.
