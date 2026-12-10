# Deployment: Docker, private GHCR and Azure Container Apps

> **Status:**
> - The D1 image was published and the owner-restricted D2 app was created (Step 32,
>   2026-11-24).
> - **The branded C07 release is live.** Commit `672daed` (image
>   `ghcr.io/dmortalla/knowledge-rag@sha256:15705b5d...9368`, revision
>   `ca-taie-m11-t3-demo--0000006`) was deployed, restored to dual-mode and publicly
>   reactivated in Step 64 (2026-12-08 to 2026-12-09), and the human accepted the public
>   branded demo. See "Current public release" below.
> - The previous dual-mode release (commit `e46974d`, image `3b5c71e1...`, historical
>   revision `0000004`) was deployed owner-restricted (Step 54), public from Step 60 to
>   Step 64, and is now the **immediate rollback baseline**. Its hosted LIVE acceptance
>   is recorded in Step 54, and Step 55 accepted it independently.
> - The corrected Step 6 budget guard was published in commit `4c1b3db` (Step 57). That
>   commit changes only this document and a test. It built no image and created no
>   revision.
> - **Public activation was performed on 2026-12-08 (Step 60).** The human authorized
>   it (O3, O4, O5). It ran in one fresh shell through Step 0, Step 5 with
>   `$ExpectByok = $true`, and Step 6, whose three confirmations were typed by the human.
>   The only Azure change was removing the `owner-preflight` rule. Revision `0000004`
>   and image `3b5c71e1...` are unchanged, and the human accepted the public demo from
>   an independent cellular network.
> - The repository and the GHCR package remain **private**. Public repository
>   publication has not been authorized or performed.
>
> Every step marked **[D2]** needs explicit human authorization first. This includes
> registry credentials, image publication, cloud changes, deployment, public ingress,
> credential rotation, spending and destructive actions. The security model is in
> [PUBLIC_DEMO_SECURITY.md](PUBLIC_DEMO_SECURITY.md). Milestone status is in
> [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Current public release

These values come from the Step 64 release evidence (the branded release and public
reactivation, closed 2026-12-09T06:19Z) and the earlier Step 54, 55, 56.1 and 60
records. They were established in Step 64. Step 65 made no new cloud observation, so
confirm the current state read-only before relying on them.

| Item | Value |
|---|---|
| Public URL | <https://ca-taie-m11-t3-demo.livelysmoke-66bd643b.centralus.azurecontainerapps.io> |
| Product | Agentic Knowledge Intelligence System: AI Search Using Retrieval Augmented Generation on Microsoft Azure, with the integrated DM AI Engineering branding and Module 10 theme |
| Release commit | `672daed27c4b0ef09b3cf8e0c098a4d4d5822699` (private `main`), "feat(c07): release branded Track 3 UI and academic closeout deliverables", 17 paths, accepted candidate binding `b530136c80d3881618944fcd1fe480eb` (Steps 62.1, 63 and 64) |
| Image (both containers) | `ghcr.io/dmortalla/knowledge-rag@sha256:15705b5d12b0f66fab20e354c05b6bc1296c8bc0511c7ee390969310ad269368` (private GHCR; tag `rel-672daed27c4b0ef09b3cf8e0c098a4d4d5822699`) |
| Image contents (Step 64) | 23 runtime files, each byte-equal to the committed blob; user `10001`; no `.git`, `.env`, `docs/`, `tests/`, presentation or evidence files |
| Revision | `ca-taie-m11-t3-demo--0000006`, sole active revision, 100 percent traffic (Step 64). Step 64 created `0000005` (owner-restricted OFFLINE) and `0000006` (BYOK restored); `0000006` was public from Step 6. |
| Immediate rollback baseline | Image `ghcr.io/dmortalla/knowledge-rag@sha256:3b5c71e1ea2d8de769b5edb3d961b3698f3ca3495502baac639c61d4d86cbf85` (commit `e46974d`, the unbranded dual-mode release), historical revision `ca-taie-m11-t3-demo--0000004`. Redeploying it creates a new revision with a new identifier. See "Rollback or suspension". |
| Configuration | `KNOWLEDGE_RAG_MODE=offline`, `KNOWLEDGE_RAG_PUBLIC_DEMO=true`, `KNOWLEDGE_RAG_BYOK_ENABLED=true`; no owner AI credentials; no ingress access-restriction rules (public since Step 60; the `owner-preflight` /32 rule was removed); Consumption, 0 to 1 replicas; `ghcr-pull-token` the only secret |
| Hosted acceptance (Step 54) | OFFLINE workflows; LIVE Validate, Ask, Agent and Orchestration with the human's own Azure resources; Clear Credentials with server-side revocation; End LIVE Session back to OFFLINE; human UI acceptance |
| Security verification | Per-caller limits enforced across sessions. Forged and prefixed forwarding headers ignored (Step 54). Repeated forwarding fields consume the owner's budget (Step 56.0.2). Two networks have separate caller budgets (O1, Step 56). Second-network denial observed. HTTP redirects to HTTPS, there is no public FastAPI route and port 8000 is unreachable. |
| Independent acceptance | Step 55 accepted the exact commit, image and revision (O2 closed). Step 56.1 accepted the activation preflight (terminal ACCEPT). |
| Activation guard | Corrected Step 6 budget guard published in commit `4c1b3dbd488d050e946a46ff41b32a0ae0306e1b`, binding `b18c1050f40f12135b366da24d48eac4` (Step 57). It is documentation and tests only, with no new image or revision. |
| Scaling observations | Scale-to-zero was demonstrated about 5.5 minutes after the last activity (Step 54). Cold start took 54.9 seconds to an HTTPS response and about 57 seconds to a usable UI. Later, one replica was seen running about 11 minutes after the last known activity (Step 56.1); its cause is not proven. Scale-down to zero is therefore demonstrated but not guaranteed. |
| Rollback target (owner-restricted only) | Historical revision `ca-taie-m11-t3-demo--0000003`, image `ghcr.io/dmortalla/knowledge-rag@sha256:e71c1218c3e8ac2ee763d4d7bb57951b8211a9be63aa581f342c8d68ab0f7a58`. This is the dual-mode baseline accepted in Step 52. It was built before the per-caller admission release `e46974d`, and it has no independent acceptance for public activation. See "Rollback or suspension". |
| Branded release and reactivation (Step 64) | Private Git publication (fast-forward, no force), image build and private GHCR publication with digest verification (anonymous access refused), human digest acceptance, owner-restricted redeployment, secure LIVE BYOK restoration, cellular denial (HTTP 403) while restricted, guarded Step 6 reactivation with the human's three typed confirmations, bounded public verification (HTTPS health, HTTP 301 to HTTPS, no FastAPI route, port 8000 unreachable, branded OFFLINE cited answer, LIVE panel masked with consents unticked), and human acceptance from an independent cellular network. Azure mutations: exactly three (update, BYOK enablement, Step 6). Budget unchanged. Paid provider calls: 0. |
| Hosted LIVE evidence | The paid hosted LIVE sequence (Validate, Ask, Agent, Orchestration, revocation) is the Step 54 evidence, independently accepted in Steps 55 and 56.1. It was **not** re-executed on revision `0000006`. It remains relevant because C07 changed only presentation, packaging and documentation; the runtime AI and security code under `src/` is byte-identical to the accepted inputs. Public LIVE availability and consent gating on `0000006` were observed without credentials. |
| Public activation (Step 60) | Performed and accepted (Step 60, 2026-12-08). The only mutation was removing the `owner-preflight` rule. The Step 6 guards all passed. Agent checks from the owner network: HTTPS health, HTTP 301 to HTTPS, no FastAPI route, port 8000 unreachable, OFFLINE Ask, the LIVE form and consent gate. Human acceptance came from an independent cellular network. Step 7 was not repeated after activation. |
| Restoring owner-only access | Re-add the exact `owner-preflight` Allow rule for the owner's `/32`, or use the Step 8 kill switch for full containment |

### Release lessons from Step 64

**Reproducible build input (CRLF).** The original Step 64 build ran `git archive` under
the system-wide `core.autocrlf=true` configuration of Git for Windows. That produced CRLF
versions of 20 runtime text files, so the first image did not match the committed blobs
(the accepted image `3b5c71e1...` contains LF bytes). That image was not published.
The byte-exact rebuild used `git -c core.autocrlf=false archive` together with the
established release-tag convention `rel-<full commit>`, and it passed verification of all
23 runtime file identities. On a Windows host, use the command-specific override
`git -c core.autocrlf=false archive` for the publication build, and check the image
contents against the committed blobs before publishing. Do not change the global Git
configuration. The executable publication block above is unchanged. Apply the override as
a recorded, separately reviewed deviation, as Step 64 did, rather than editing that block
silently.

**Transient revision overlap in Step 5.** After the update created revision `0000005`,
Step 5 first stopped at its first check ("The expected latest revision is not the sole
active ready revision") because the previous revision stayed active for a few seconds
after the new one became ready. A read-only check then showed `0000005` as the sole active
revision, and the unchanged Step 5 rerun passed. No Azure mutation was associated with
that retry. This is an observation, not a required delay or retry procedure: if Step 5
stops at that check, verify the revision state read-only and rerun it unchanged.

**Budget-alert monitoring and containment (O3, established in Step 60).** The
`budget-taie-m11-t3-demo` budget (USD 10 per month) emails the configured recipients at
actual 50 percent, actual 100 percent and forecast 100 percent. It alerts and does not cap
spending. Check Azure Cost Management for the resource group periodically (suggested:
weekly and after sharing the link), including the Container Apps and bandwidth meters.
An optional read-only replica count for the active revision should read 0 when idle. Close
demo browser tabs after use, because an open Streamlit session can keep a replica running.
Contain with the Step 8 kill switch for any unexpected alert, a persistent replica that
cannot be explained while spend rises, or evidence of owner-funded AI, LIVE running without
consent, an exposed API or abuse. Suspending LIVE only ("Disable or roll back" under
"Owner-restricted hosted enablement") needs separate authorization. Containment does not
need an image rollback. The USD 0 spend recorded in Step 64 was an observation at that
checkpoint, not a guarantee of future charges.

## Existing hosted deployment (historical record)

These values were recorded at deployment time (Step 32). They describe the earlier
OFFLINE-only D1 deployment and are superseded by "Current public release"
above. Do not use them as the current state or as a rollback target for the dual-mode
release.

| Item | Value |
|---|---|
| Owner-restricted URL | <https://ca-taie-m11-t3-demo.livelysmoke-66bd643b.centralus.azurecontainerapps.io> |
| Revision | `ca-taie-m11-t3-demo--fqd37pa` |
| Image (both containers) | `ghcr.io/dmortalla/knowledge-rag@sha256:086a4f0da5f017114158fc54e4f61e19dae648e8e4c9d801def0fdcc9841ea33` |
| Source commit | `6c771b3` (D1). Earlier than the enhanced UI-01 and LIVE-01 candidate. |
| Configuration | OFFLINE public demo, BYOK flag absent, one `owner-preflight` /32 Allow rule, Consumption, 0 to 1 replicas, `ghcr-pull-token` the only secret |
| Verified then | HTTPS health 200, HTTP 301 to HTTPS, no FastAPI response on the public path, port 8000 unreachable, both containers ready |
| Not yet verified (at Step 32) | Second-network denial, cold start and scale-to-zero, human browser acceptance |

The Step 32 ingress policy allowed only the owner's IPv4 address. Step 52 later
accepted second-network denial and both operating modes on owner-restricted revision
`ca-taie-m11-t3-demo--0000003`. Step 54 replaced it with revision `0000004`, and
measured scale-to-zero and cold start there.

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
  preloads the approved samples. The historical D1 deployment had no Azure AI Search
  or Azure OpenAI settings. Public activation of the dual-mode release keeps
  `KNOWLEDGE_RAG_BYOK_ENABLED=true` for visitor-funded LIVE BYOK. It requires the
  acceptance contract in [PUBLIC_DEMO_SECURITY.md](PUBLIC_DEMO_SECURITY.md), enforced by
  Step 6.

## Environment variables

| Variable | Container | Image default | Notes |
|---|---|---|---|
| `KNOWLEDGE_RAG_MODE` | api | `offline` | `offline` or `live`. Any other value means not ready. Never falls back. |
| `KNOWLEDGE_RAG_PUBLIC_DEMO` | api | `true` | `true` or `false`. With `true`, only `offline` is accepted. Any other value is not ready. |
| `KNOWLEDGE_RAG_API_URL` | ui | `http://127.0.0.1:8000` | Backend origin. HTTP(S), no credentials, path, query or fragment. |
| `KNOWLEDGE_RAG_BYOK_ENABLED` | api | unset (`false`) | `true` enables LIVE BYOK (user-supplied Azure keys). Any other value leaves it off. Not user authentication. Public enablement only under the acceptance contract and Step 6. See "LIVE BYOK enablement". |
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

## Azure resources (D2)

The environment, budget and app below exist (Step 32). The table is the approved
specification that later steps verify against.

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

Steps 0 to 4 describe first-time creation. Step 32 reused the approved budget and
environment and created the app. The create preflight refuses existing resources.
For a new image on the existing app, use the enhanced release procedure below.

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
$PreflightOperation = 'create'  # change to 'update' for an approved existing-app update or rollback
$ExpectedOwnerRange = $null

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
switch -CaseSensitive ($PreflightOperation) {
    'create' {
        $clash = az resource list --resource-group $Rg --query "[?name=='$App' || name=='$EnvName'].name" --output tsv
        if ($clash) { throw "Already exists: $clash. Use the approved existing-resource procedure." }
    }
    'update' {
        $expectedApp = "/subscriptions/$Sub/resourceGroups/$Rg/providers/Microsoft.App/containerApps/$App"
        $expectedEnv = "/subscriptions/$Sub/resourceGroups/$Rg/providers/Microsoft.App/managedEnvironments/$EnvName"
        $EnvId = az containerapp env show --subscription $Sub --name $EnvName --resource-group $Rg --query id --output tsv
        $existing = az containerapp show --subscription $Sub --name $App --resource-group $Rg --query '{id:id, environment:properties.environmentId, legacyEnvironment:properties.managedEnvironmentId}' --output json | ConvertFrom-Json
        $appEnvironment = $existing.environment ?? $existing.legacyEnvironment
        if ($existing.id -ine $expectedApp -or $EnvId -ine $expectedEnv -or $appEnvironment -ine $EnvId) {
            throw 'Existing app or environment identity differs from the approved target.'
        }
    }
    default { throw 'Preflight operation must be create or update.' }
}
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
    if ($ExpectedOwnerRange -and "$OwnerIp/32" -cne $ExpectedOwnerRange) {
        throw 'Owner IPv4 differs from the existing approved ingress rule.'
    }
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

For the initial OFFLINE checks, leave `$ExpectByok` unset or false. The
owner-restricted enablement block below sets it to true for the hosted BYOK checks.

```powershell
$Step5CheckedRelease = $null
$show = az containerapp show --name $App --resource-group $Rg --query '{identity:identity.type, profile:properties.workloadProfileName, mode:properties.configuration.activeRevisionsMode, latest:properties.latestRevisionName, ready:properties.latestReadyRevisionName, ingress:properties.configuration.ingress, registries:properties.configuration.registries, template:properties.template}' --output json | ConvertFrom-Json
$active = @(az containerapp revision list --name $App --resource-group $Rg --query '[?properties.active].name' --output tsv)
if ($show.mode -ne 'Single' -or -not $show.ready -or $show.latest -ne $show.ready -or
    $active.Count -ne 1 -or $active[0] -ne $show.ready) { throw 'The expected latest revision is not the sole active ready revision.' }
$ing = $show.ingress
$traffic = @($ing.traffic)
if ($traffic.Count -ne 1 -or $traffic[0].latestRevision -ne $true -or $traffic[0].weight -ne 100) {
    throw 'Ingress traffic differs from the approved latest-revision routing.'
}
$registry = @($show.registries)
if ($registry.Count -ne 1 -or $registry[0].server -ne 'ghcr.io' -or
    $registry[0].username -ne 'dmortalla' -or $registry[0].passwordSecretRef -ne 'ghcr-pull-token' -or
    $registry[0].identity) { throw 'Private registry configuration differs.' }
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
if ($api.resources.cpu -ne 0.25 -or $api.resources.memory -ne '0.5Gi' -or
    $ui.resources.cpu -ne 0.5 -or $ui.resources.memory -ne '1Gi') { throw 'Container resource allocations differ.' }
$scaleRules = @($show.template.scale.rules)
if ($scaleRules.Count -ne 1 -or $scaleRules[0].name -ne 'http' -or
    $scaleRules[0].http.metadata.concurrentRequests -ne '50') { throw 'HTTP scaling rule differs.' }
$apiEnv = @{}
$api.env | ForEach-Object { $apiEnv.Add($_.name, $_.value) }
$uiEnv = @{}
$ui.env | ForEach-Object { $uiEnv.Add($_.name, $_.value) }
$expectedApiEnvCount = if ($ExpectByok -eq $true) { 3 } else { 2 }
if ($apiEnv.Count -ne $expectedApiEnvCount -or $apiEnv['KNOWLEDGE_RAG_MODE'] -cne 'offline' -or
    $apiEnv['KNOWLEDGE_RAG_PUBLIC_DEMO'] -cne 'true' -or $uiEnv.Count -ne 2 -or
    $uiEnv['KNOWLEDGE_RAG_API_URL'] -cne 'http://127.0.0.1:8000' -or
    $uiEnv['KNOWLEDGE_RAG_HEALTH_ROLE'] -cne 'ui') { throw 'Container environment differs.' }
if ($ExpectByok -eq $true -and $apiEnv['KNOWLEDGE_RAG_BYOK_ENABLED'] -cne 'true') {
    throw 'Restricted BYOK flag is missing.'
}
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
$Step5CheckedRelease = [pscustomobject]@{ Revision = $show.ready; Image = $ImageRef; Byok = $ExpectByok }
```

In a private browser window, check:

1. The page opens without sign-in.
2. The page shows the `OFFLINE deterministic evidence` badge, the `Ready` status `yes`
   and the **Public demo** notice.
3. The index has 3 chunks before any action.
4. **Ask** returns the refund answer citing `refund_policy.md`.
5. **Agent** shows `final_answer` with 1 tool call.
6. **Orchestration** shows `verified_answer`.
7. **Evaluation** shows 10 cases, 8 passed and 2 known limitations, labelled OFFLINE.
8. The Deploy button and the developer menu are absent.

Finally prove that another network gets HTTP 403 for the same HTTPS health URL while
the owner's network still receives 200. Save these nonsecret results before activation.

### Step 6: public activation [D2]

Step 6 enforces the "Public activation acceptance contract" in PUBLIC_DEMO_SECURITY.md.
The checks run in this order:

1. Every Step 5 check has passed with `$ExpectByok = $true`, including the browser
   checklist, the LIVE disclosure, second-network denial and a hosted LIVE
   Validate, Ask, Agent, Orchestration, Clear Credentials and End LIVE Session run.
   The evidence also records caller throttling across sessions and ingress handling
   of repeated and prefixed forwarding headers for the checked revision and digest.
2. The independent technical acceptance names the image digest.
3. A separate, explicit human authorization for public activation exists.

None of these is implied by the others. Run Step 6 in the same shell as Steps 0 and 5
(it uses `$Sub`, `$Rg`, `$App`, `$BudgetName` and `$DemoOwnerIp`). Each check stops
before the rule is removed. Do not run it unless activation is authorized.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if ($PSVersionTable.PSVersion -lt [version]'7.4') { throw 'PowerShell 7.4 or later is required.' }
$account = az account show --subscription $Sub --query '{id:id,tenant:tenantId}' --output json | ConvertFrom-Json
if ($account.id -ne $Sub -or $account.tenant -ne $Tenant) { throw 'Wrong subscription or tenant.' }
if ((Read-Host 'Type VERIFIED only after every Step 5 check passes with $ExpectByok = $true and independent acceptance is recorded') -cne 'VERIFIED') {
    throw 'Keep the owner-only restriction.'
}
if ((Read-Host 'Type ACTIVATE PUBLIC DUAL-MODE only with separate explicit human authorization') -cne 'ACTIVATE PUBLIC DUAL-MODE') {
    throw 'Public activation is not authorized. Keep the owner-only restriction.'
}
$AcceptedImageRef = Read-Host 'Image digest reference from the independent acceptance record'
if ($AcceptedImageRef -cnotmatch '^ghcr\.io/dmortalla/knowledge-rag@sha256:[0-9a-f]{64}$' -or
    $Step5CheckedRelease.Byok -isnot [bool] -or -not $Step5CheckedRelease.Byok -or
    $Step5CheckedRelease.Image -cne $AcceptedImageRef) {
    throw 'Step 5 must have checked the independently accepted digest with BYOK enabled.'
}
$release = az containerapp show --name $App --resource-group $Rg --subscription $Sub --query '{identity:identity.type, profile:properties.workloadProfileName, mode:properties.configuration.activeRevisionsMode, latest:properties.latestRevisionName, ready:properties.latestReadyRevisionName, ingress:properties.configuration.ingress, secretNames:properties.configuration.secrets[].name, template:properties.template}' --output json | ConvertFrom-Json
$active = @(az containerapp revision list --name $App --resource-group $Rg --subscription $Sub --query '[?properties.active].name' --output tsv)
if ($release.mode -ne 'Single' -or -not $release.ready -or $release.latest -ne $release.ready -or
    $active.Count -ne 1 -or $active[0] -ne $release.ready -or $release.ready -ne $Step5CheckedRelease.Revision) {
    throw 'The revision checked in Step 5 must still be the sole active ready revision.'
}
# Contract 4 and 11: both containers run the independently accepted image, which carries
# the session, per-caller, API and LIVE limits.
$containers = @($release.template.containers)
$api = @($containers | Where-Object { $_.name -eq 'api' })
$ui = @($containers | Where-Object { $_.name -eq 'ui' })
if ($containers.Count -ne 2 -or $api.Count -ne 1 -or $ui.Count -ne 1 -or
    @($containers | Where-Object { $_.image -cne $AcceptedImageRef }).Count) {
    throw 'Both containers must run the independently accepted image digest.'
}
# Contract 1 and 3: OFFLINE default plus visitor-funded BYOK, and no owner credentials.
$apiEnv = @{}
$api[0].env | ForEach-Object { $apiEnv[$_.name] = $_.value }
if ($apiEnv.Count -ne 3 -or $apiEnv['KNOWLEDGE_RAG_MODE'] -cne 'offline' -or
    $apiEnv['KNOWLEDGE_RAG_PUBLIC_DEMO'] -cne 'true' -or $apiEnv['KNOWLEDGE_RAG_BYOK_ENABLED'] -cne 'true') {
    throw 'Public activation requires the dual-mode API: OFFLINE public demo plus the BYOK flag, and nothing else.'
}
$uiEnv = @{}
$ui[0].env | ForEach-Object { $uiEnv.Add($_.name, $_.value) }
if (@($containers | ForEach-Object { $_.env } | Where-Object { $_.name -like 'AZURE_*' -or $_.secretRef }).Count -or
    $release.template.initContainers -or $release.template.volumes) {
    throw 'Owner credentials and secret references must not reach the containers.'
}
if (@($api[0].env).Count -ne 3 -or $uiEnv.Count -ne 2 -or
    $uiEnv['KNOWLEDGE_RAG_API_URL'] -cne 'http://127.0.0.1:8000' -or
    $uiEnv['KNOWLEDGE_RAG_HEALTH_ROLE'] -cne 'ui' -or $api[0].command -or $api[0].args -or
    $ui[0].command -isnot [array] -or $ui[0].command.Count -ne 1 -or
    $ui[0].command[0] -cne 'streamlit' -or $ui[0].args -isnot [array] -or
    ($ui[0].args -join "`n") -cne "run`nstreamlit_app.py`n--server.address=0.0.0.0`n--server.port=8501") {
    throw 'The container entry points or UI-to-API configuration differ from the checked release.'
}
if ($release.identity -and $release.identity -ne 'None') { throw 'Unexpected managed identity.' }
if ($release.secretNames -isnot [array] -or $release.secretNames.Count -ne 1 -or
    $release.secretNames[0] -cne 'ghcr-pull-token') { throw 'Unexpected secret names.' }
# Contract 7 and 8: HTTPS-only ingress to Streamlit, with no route to the API.
$ing = $release.ingress
$traffic = @($ing.traffic)
if ($ing.external -isnot [bool] -or -not $ing.external -or $ing.targetPort -ne 8501 -or
    $ing.allowInsecure -isnot [bool] -or $ing.allowInsecure -ne $false -or
    $ing.transport -ne 'Auto' -or $ing.additionalPortMappings -or $ing.exposedPort) {
    throw 'Ingress must be HTTPS-only on port 8501 with no other exposed port.'
}
if ($traffic.Count -ne 1 -or $traffic[0].latestRevision -isnot [bool] -or
    -not $traffic[0].latestRevision -or $traffic[0].weight -ne 100 -or $traffic[0].label -or
    $ing.customDomains) { throw 'Expected direct ingress to the sole checked revision.' }
# Contract 9: bounded hosting consumption and an active budget alert.
$scale = $release.template.scale
$scaleRules = @($scale.rules)
if ($release.profile -ne 'Consumption' -or $scale.minReplicas -ne 0 -or $scale.maxReplicas -ne 1 -or
    $api[0].resources.cpu -ne 0.25 -or $api[0].resources.memory -ne '0.5Gi' -or
    $ui[0].resources.cpu -ne 0.5 -or $ui[0].resources.memory -ne '1Gi' -or
    $scaleRules.Count -ne 1 -or $scaleRules[0].name -cne 'http' -or
    $scaleRules[0].http.metadata.concurrentRequests -ne '50' -or
    $scaleRules[0].custom -or $scaleRules[0].tcp -or $scaleRules[0].azureQueue) {
    throw 'Hosting resources differ from the approved bounds.'
}
$budgetUrl = "https://management.azure.com/subscriptions/$Sub/resourceGroups/$Rg/providers/Microsoft.Consumption/budgets/$($BudgetName)?api-version=2024-08-01"
$budget = az rest --method get --url $budgetUrl --subscription $Sub --query properties --output json | ConvertFrom-Json
$now = [DateTime]::UtcNow
$dateFormat = '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,7})?(Z|[+-]\d{2}:\d{2})$'
$validDate = { param($value) $value -is [DateTime] -or $value -is [DateTimeOffset] -or
    ($value -is [string] -and $value -cmatch $dateFormat) }
if ($budget -isnot [pscustomobject] -or
    ($budget.amount -isnot [long] -and $budget.amount -isnot [double]) -or $budget.amount -ne 10 -or
    $budget.currentSpend -isnot [pscustomobject] -or $budget.currentSpend.unit -isnot [string] -or
    $budget.currentSpend.unit -cne 'USD' -or $budget.category -isnot [string] -or $budget.category -cne 'Cost' -or
    $budget.timeGrain -isnot [string] -or $budget.timeGrain -cne 'Monthly' -or
    ($null -ne $budget.filter -and ($budget.filter -isnot [pscustomobject] -or
        @($budget.filter.PSObject.Properties).Count -ne 0)) -or
    $budget.timePeriod -isnot [pscustomobject] -or
    -not (& $validDate $budget.timePeriod.startDate) -or -not (& $validDate $budget.timePeriod.endDate) -or
    ([DateTimeOffset]$budget.timePeriod.startDate).UtcDateTime -gt $now -or
    ([DateTimeOffset]$budget.timePeriod.endDate).UtcDateTime -le $now) {
    throw 'The approved budget alert is missing, expired or changed.'
}
# Azure may return an empty filter object and use different notification keys.
# GreaterThan alerts on threshold breach. GreaterThanOrEqualTo also alerts on equality.
$notifications = @($budget.notifications.PSObject.Properties)
if ($budget.notifications -isnot [pscustomobject] -or $notifications.Count -ne 3) {
    throw 'Expected three approved budget notifications.'
}
$requiredAlerts = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
$requiredAlerts.UnionWith([string[]]@('Actual:50', 'Actual:100', 'Forecasted:100'))
foreach ($notification in $notifications) {
    $alert = $notification.Value
    if ($alert -isnot [pscustomobject] -or $alert.enabled -isnot [bool] -or -not $alert.enabled -or
        ($alert.threshold -isnot [long] -and $alert.threshold -isnot [double]) -or
        $alert.thresholdType -isnot [string] -or $alert.operator -isnot [string] -or
        $alert.operator -cnotin @('GreaterThan', 'GreaterThanOrEqualTo') -or
        $alert.contactEmails -isnot [array] -or @($alert.contactEmails).Count -lt 1 -or
        @($alert.contactEmails | Where-Object { $_ -isnot [string] -or $_ -notmatch '^[^@\s]+@[^@\s]+$' }).Count -or
        -not $requiredAlerts.Remove("$($alert.thresholdType):$($alert.threshold)")) {
        throw 'The approved budget thresholds or email recipients are missing or changed.'
    }
}
$rules = @($ing.ipSecurityRestrictions | Where-Object { $_ })
if (-not $DemoOwnerIp -or $rules.Count -ne 1 -or $rules[0].name -ne 'owner-preflight' -or
    $rules[0].action -ne 'Allow' -or $rules[0].ipAddressRange -ne "$DemoOwnerIp/32") {
    throw 'Expected exactly the owner-only rule before activation.'
}
az containerapp ingress access-restriction remove --name $App --resource-group $Rg --subscription $Sub --rule-name owner-preflight --output none
$ruleJson = az containerapp ingress access-restriction list --name $App --resource-group $Rg --subscription $Sub --output json
if (-not ($ruleJson -join '').Trim()) { throw 'Missing ingress rule response.' }
$rules = ConvertFrom-Json -InputObject ($ruleJson -join "`n") -NoEnumerate -ErrorAction Stop
if ($rules -isnot [array] -or $rules.Count -ne 0) { throw 'Ingress rules are not confirmed empty.' }
```

With no rules, all traffic is allowed. If the rule check fails after removal and
exposure cannot be confirmed, use the approved Step 8 kill switch. After a successful
activation, repeat the browser checklist from another network without an Azure or
GitHub session. Confirm that both execution modes are offered, that LIVE stays disabled
until both consents are ticked, and that the LIVE disclosure is shown. Do not enter
credentials during this check.

To suspend LIVE while staying public, remove the BYOK flag ("Disable or roll back"
under "Owner-restricted hosted enablement"); the OFFLINE demo keeps serving. To stop
everything, use the Step 8 kill switch.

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

**Contain exposure immediately.** If exposure is unexpected, use the kill switch above
and verify closure. If owner-only ingress has already been restored, confirm the sole
approved `/32` Allow rule and second-network denial. Containment can proceed while image
rollback and LIVE restoration await their applicable authorization.

**Restore the owner-restricted image.** When an image update is separately authorized,
assign the full verified private GHCR digest reference from the table above to `$ImageRef`
and run Step 0 with `$PreflightOperation = 'update'`. Load only the `Set-DemoSpec`
function definition from Step 4. The preflight retrieves the environment ID and verifies
the existing app. Disable ingress first, if still enabled. Apply the owner-restricted spec
using the authorized owner IPv4 and current pull token, then reacquire the Azure hostname.

```powershell
Set-DemoSpec -Operation update
$Fqdn = az containerapp show --name $App --resource-group $Rg --query properties.configuration.ingress.fqdn --output tsv
if (-not $Fqdn) { throw 'Ingress hostname is missing.' }
```

**Which digest to restore.** Use the full references in "Current public release".

- **Current branded release:** `...@sha256:15705b5d...9368`, deployed on revision
 `0000006` (Step 64). Keep this image if restoring owner-only ingress or disabling
 ingress is sufficient.
- **Immediate rollback baseline:** `...@sha256:3b5c71e1...cbf85`, the unbranded dual-mode
 release accepted on historical revision `0000004` (Steps 55 and 60). Redeploying it
 produces a new revision identifier. Record and verify the actual ready revision.
- **Owner-restricted rollback baseline:** `...@sha256:e71c1218...7a58`, accepted with
 both modes on revision `0000003` in Step 52. That revision identifies the historical
 deployment. Record and verify the actual ready revision after redeployment.
- **Step 32 historical image:** `...@sha256:086a4f0d...` predates LIVE BYOK and is
 suitable only as OFFLINE historical evidence.

**Verify OFFLINE, then restore both modes.** `Set-DemoSpec` omits the BYOK flag for
either digest. While restricted, run Step 5 with `$ExpectByok` unset or false. Verify
the deployed digest and actual ready revision, the OFFLINE browser checklist, and
owner-only ingress. After separate authorization, use "Owner-restricted hosted
enablement" to restore the BYOK flag. Record the new ready revision, rerun Step 5
with `$ExpectByok = $true`, and verify hosted Validate, Ask, Agent and Orchestration,
Clear Credentials and server-side revocation, and End LIVE Session back to OFFLINE.
Use the authorized tester's own Azure resources through the BYOK form. Run Step 7
from the owner's network. Until those checks pass, record recovery as partial.

Keep `e71c1218` owner-restricted. Public activation requires independent acceptance of
the exact then-deployed release, the Step 6 prerequisites and separate explicit
authorization.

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

## LIVE BYOK enablement (LIVE-01; separate authorization)

LIVE BYOK lets a user run against their own Azure resources with their own keys. BYOK
defaults to off. Step 52 separately authorized and accepted it on the owner-restricted
revision. **Public LIVE BYOK requires the "Public activation acceptance contract"**
(PUBLIC_DEMO_SECURITY.md) and a separate human authorization. Step 6 refuses public
activation unless the flag is present together with every other contract condition. It
must not be replaced by a weaker check.

### Consolidated release order

| # | Stage | State |
|---|---|---|
| 1 | LIVE-01 implementation, independent review and reciprocal acceptance | Done (Step 46.2) |
| 2 | Local real LIVE verification (below) | Done: 4 of 4 (Steps 41 and 47) |
| 3 | Release documentation acceptance | Done (Step 48.2) |
| 4 | Private Git release of the combined UI-01 and LIVE-01 candidate | Done (commit `a83d8a3`, 16 paths). Later releases: `5b4b76f`, the per-caller release `e46974d` (Step 54) and the guard correction `4c1b3db` (Step 57), then the branded C07 release `672daed` (Step 64) |
| 5 | One immutable image build and private GHCR publication (Private GHCR, above) | Done. Image `3b5c71e1...` from `e46974d` (Step 54, now the rollback baseline) and the current image `15705b5d...9368` from `672daed` (Step 64). `4c1b3db` built no image |
| 6 | Update the existing app to the new digest, owner-only rule kept | Done. Revision `0000003` (Step 52), `0000004` (Step 54), then `0000005` and `0000006` (Step 64) |
| 7 | Hosted OFFLINE checks (Step 5, browser checklist, Step 7) and personal hosted verification | Done on `0000004` (Step 54). Scale-to-zero was demonstrated and cold start measured |
| 8 | Optional owner-restricted BYOK enablement and hosted real LIVE verification (below) | Done. BYOK accepted in Step 52. Hosted LIVE 4 of 4 plus revocation in Step 54. Independent acceptance in Step 55. O1 and forwarding fields in Steps 56 and 56.0.2. Terminal ACCEPT in Step 56.1 |
| 9 | Keep the BYOK flag, repeat Step 5 with `$ExpectByok = $true` on the independently accepted image, then public activation through Step 6 under the acceptance contract, with separate approval. | Done (Step 60, 2026-12-08). O3, O4 and O5 authorized. Steps 0, 5 and 6 passed in one fresh shell, and the only mutation was removing the `owner-preflight` rule |
| 10 | Post-activation verification: browser checklist from another network, Step 7, and budget-alert monitoring | Done in part (Step 60): bounded checks and human acceptance from an independent cellular network. Step 7 was not repeated (the Step 54 measurements stand). Budget-alert monitoring is ongoing under O3 |
| 11 | C07 branded release (approved artwork, Module 10 theme) | **Done (Step 64).** Commit `672daed`, image `15705b5d...9368`, revision `0000006`, public reactivation and human acceptance. See "C07 branded release" below |

### Enhanced release procedure [D2; each stage separately authorized]

1. **Verify the exact accepted candidate.** From the release checkout, use PowerShell
   7.4 or later. Supply a local text copy of the final accepted manifest with exactly
   seven rows in report order (`SHA-256`, byte count, repository-relative path, separated
   by spaces, with no headings or annotations). Take the approved binding from the
   authenticated review evidence. The block reads the checkout and checks each digest
   and byte count before comparing the aggregate binding.

   ```powershell
   $paths = 'docs/DEPLOYMENT.md', 'docs/PUBLIC_DEMO_SECURITY.md',
       'src/knowledge_rag/byok.py', 'streamlit_app.py', 'tests/test_byok.py',
       'tests/test_public_demo_security.py', 'tests/test_streamlit_app.py'
   $ErrorActionPreference = 'Stop'
   $root = git rev-parse --show-toplevel
   if ($LASTEXITCODE -ne 0 -or -not $root) { throw 'Run inside the release checkout.' }
   $approvedRows = @(Get-Content -LiteralPath (Read-Host 'Path to the authenticated candidate manifest') -ErrorAction Stop)
   $approvedBinding = Read-Host 'Approved candidate binding from the review evidence'
   if ($approvedRows.Count -ne $paths.Count -or $approvedBinding -cnotmatch '^[a-f0-9]{32}$') {
       throw 'Expected seven manifest rows and a full approved binding.'
   }
   $lines = for ($i = 0; $i -lt $paths.Count; $i++) {
       $p = $paths[$i]
       $row = [regex]::Match($approvedRows[$i], '^([a-f0-9]{64}) +([0-9]+) +(\S+)$')
       if (-not $row.Success -or $row.Groups[3].Value -cne $p) {
           throw "Invalid manifest row or order at $p."
       }
       $bytes = [IO.File]::ReadAllBytes((Join-Path $root $p))
       $digest = [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($bytes)).ToLowerInvariant()
       if ($bytes.LongLength -ne [long]$row.Groups[2].Value -or $digest -cne $row.Groups[1].Value) {
           throw "Candidate size or SHA-256 differs at $p."
       }
       '{0}  {1}' -f $digest, $p
   }
   $manifest = [System.Text.Encoding]::UTF8.GetBytes((($lines -join "`n") + "`n"))
   $binding = [Convert]::ToHexString([System.Security.Cryptography.MD5]::HashData($manifest)).ToLowerInvariant()
   if ($binding -cne $approvedBinding) { throw 'Candidate binding differs from the approved binding.' }
   'CANDIDATE PASS'
   ```

2. **Private Git release** (separately authorized). Commit exactly the accepted paths to
   `main`. Check that the diff from the approved base contains exactly the seven manifest
   paths. From the repository root, repeat the candidate check against the approved
   manifest. In the same session, verify the commit's file bytes (Git checkout filters
   and line-ending conversion can affect the working copy):

   ```powershell
   $ReleaseCommit = git rev-parse --verify HEAD
   if ($LASTEXITCODE -ne 0 -or $ReleaseCommit -cnotmatch '^[a-f0-9]{40}$') { throw 'Cannot resolve the release commit.' }
   foreach ($p in $paths) {
       $raw = git hash-object --no-filters -- $p
       if ($LASTEXITCODE -ne 0 -or $raw -cnotmatch '^[a-f0-9]{40}$') { throw "Cannot hash $p." }
       $blob = git rev-parse --verify "${ReleaseCommit}:$p"
       if ($LASTEXITCODE -ne 0 -or $blob -cne $raw) { throw "Commit bytes differ at $p." }
   }
   ```

   Push the verified commit to the private repository and confirm the pushed commit ID.
   Build from a clean checkout at that commit.
3. **Image publication.** Run "Private GHCR" with the new commit, then "Verify the package
   is private". Record the full commit and the new `$ImageRef` digest.
4. **Owner-restricted update.** In a fresh shell at the repository root, run Step 0 with
   the new digest and `$PreflightOperation = 'update'`. Confirm the existing budget and
   its alert period through an approved read-only check. Load only the `Set-DemoSpec`
   function definition from Step 4. Keep the existing owner rule and use the current
   separately authorized pull credential. Stop if the approved owner IP or pull
   credential needs to change.

   ```powershell
   $existingRules = @(az containerapp ingress access-restriction list --name $App --resource-group $Rg --subscription $Sub --output json | ConvertFrom-Json)
   if ($existingRules.Count -ne 1 -or $existingRules[0].name -ne 'owner-preflight' -or
       $existingRules[0].action -ne 'Allow' -or $existingRules[0].ipAddressRange -notmatch '^\d{1,3}(\.\d{1,3}){3}/32$') {
       throw 'Expected the existing owner-only IPv4 rule.'
   }
   $ExpectedOwnerRange = $existingRules[0].ipAddressRange
   Set-DemoSpec -Operation update
   $Fqdn = az containerapp show --name $App --resource-group $Rg --subscription $Sub --query properties.configuration.ingress.fqdn --output tsv
   if (-not $Fqdn) { throw 'Ingress hostname is missing.' }
   ```

   The spec keeps the owner-only restriction and deploys the OFFLINE sample demo
   with the BYOK flag absent.
5. **Configuration invariance and health.** With `$ExpectByok` unset, run every Step 5
   check:
   - the new revision is the sole active ready revision and both containers use the new digest;
   - the environment variables, probes, resource allocation, scale rules and registry reference;
   - no managed identity;
   - HTTPS health, the HTTP redirect, no FastAPI response on the public path, and port
     8000 unreachable.
6. **Hosted human acceptance.** Run the Step 5 browser checklist on the owner's network,
   and prove second-network denial. Then run Step 7 (cold start and scale-to-zero).
   Record nonsecret results only.
7. **Hosted BYOK** under "Owner-restricted hosted enablement" (below). Keep the flag
   for dual-mode public activation, or remove it to suspend LIVE. Then repeat Step 5.
8. **Public activation** only through Step 6, under the acceptance contract and with
   separate approval. The BYOK flag must be present.

**Rollback or suspension:**

- The kill switch and "Restore the owner-restricted image" are in Step 8.
- The current branded image is `15705b5d...9368` (revision `0000006`, Step 64). The
  immediate rollback baseline is the previous accepted dual-mode image `3b5c71e1...`
  (historical revision `0000004`). The older owner-restricted baseline is `e71c1218...`
  (revision `0000003`, Step 52).
  The Step 32 image is historical OFFLINE-only evidence. Follow Step 8 for immediate
  containment, owner-restricted image restoration, and verification of both modes.

**Credential rotation and teardown:** follow "Rotation, expiry and pull failure" and Step 8.
Revoke any publisher token after publication. Revoke the pull token after teardown.

#### C07 branded release [completed in Step 64; kept as the procedure of record]

Stages 1 to 7 below were carried out in Step 64 and accepted by the human; stage 8 is
the documentation closeout recorded by this document. The procedure is retained
unchanged for any later branded release.

The C07 candidate changes only the presentation and its packaging: `streamlit_app.py`,
the theme in `.streamlit/config.toml`, three approved artwork files under `assets/`,
and one `COPY` line in the `Dockerfile`. No backend, provider, limit or security logic
changes. It still needs a new immutable image, so it follows the release order above.
It uses only the accepted procedures in this document. Nothing here adds a command.

1. **Independent acceptance** of the exact C07 candidate: file manifest and binding,
   quality gates and the responsive browser checks.
2. **Private Git publication** of exactly the accepted paths, fast-forward to private
   `main`, then verify the remote ref.
3. **One image build and private GHCR publication** from that commit ("Publication
   [D2, human-run]", with `$ApprovedCommit` set to the C07 commit). Verify the digest
   and that an anonymous manifest request is refused.
4. **Independent acceptance of the exact image digest** (acceptance contract
   condition 11), including that `/app/assets/*.png` match the approved hashes.
5. **Redeployment through the accepted path.** In one fresh shell, run Step 0
   (`$PreflightOperation = 'update'`, new `$ImageRef`), then `Set-DemoSpec -Operation
   update`. **This re-applies the owner-only rule and omits the BYOK flag, so public
   access is withdrawn until step 7.** Then run Step 5 with `$ExpectByok` unset,
   "Owner-restricted hosted enablement" to restore the BYOK flag, and Step 5 with
   `$ExpectByok = $true`. Check branding in both modes from the owner network.
6. **Human visual acceptance** of the branded UI at mobile, desktop and ultra-wide sizes.
7. **Public re-activation** through Step 6 with the human's three confirmations and the
   new digest, then the bounded post-activation checks and an independent-network check.
8. **Docs-only commit** recording the new digest, revision and acceptance in
   README.md, PROJECT_STATUS.md and this document. Docs are not in the image.

Why not swap the image in place while the app is public? It would expose an image that
had not been accepted under the contract, and it would need new, unreviewed runbook
commands. The accepted path costs a short owner-only window instead.

Rollback: the kill switch (Step 8) for containment. Otherwise restore `3b5c71e1...`
(publicly accepted, historical revision `0000004`) by the same stages 5 to 7; the
redeployment creates a new revision identifier. No new
infrastructure, resource change or owner-funded AI is involved.

### Local real LIVE verification [separately authorized; billable]

Run the app locally as in "Local Docker", or with uvicorn and Streamlit, adding
`KNOWLEDGE_RAG_BYOK_ENABLED=true` to the **API** process only. The human enters their
own endpoints and keys in the LIVE panel; nobody else reads or records them. Use a
Search **query** key against an existing index in the C01 schema.

1. Validate the connection (1 embedding, 1 search, 1 chat completion).
2. Run Ask, Agent and Orchestration once each with the refund question.
3. Click Clear Credentials, confirm that the key fields are empty, and confirm that Run
   is disabled. Confirm the explicit server-side revocation acknowledgement before
   stopping the API. End LIVE Session and confirm the UI returns to OFFLINE.
4. Record only non-secret evidence: resource hosts, index and deployment names, outcomes,
   citation sources and timings. Never record keys, tokens or raw provider responses.

The four operations make at most 14 provider calls, with a combined chat output cap
of 1,516 tokens. Validate followed by Orchestration alone makes at most 8 calls with a
516-token cap. Stop on unexpected results and diagnose before authorizing repeats.
These are call and output-token limits. Verify the actual deployment pricing and
input-token usage separately before any billable run.

**Results (actual local Azure, accepted):**

- Step 41: Validate, Ask and Agent PASS. Orchestration withheld its answer (FAIL).
- Step 45A: Validate PASS. Orchestration `retrieval_failed` with `citation_error`
  (FAIL). Explicit revocation acknowledgement unconfirmed.
- Step 47, after the Orchestration generation-contract correction: Validate PASS.
  Orchestration `verified_answer`, with the refund sentence cited to `refund_policy.md`
  chunk 0.
  - 8 provider calls, derived from the code paths.
  - Revocation explicitly acknowledged.

Cumulative: **4 of 4**. Token usage and billed cost were not measured.

**Hosted LIVE (owner-restricted, Step 54):** on revision `0000004` the human ran Validate,
Ask, Agent and Orchestration once each against their own Azure resources, and all four
passed. Clear Credentials revoked the authorization on the server, and End LIVE Session
returned the UI to OFFLINE. There were no retries. Token usage and billed cost were
not measured.

### Owner-restricted hosted enablement [D2; separately authorized]

Confirm that ingress is still owner-restricted, then add the flag to the API container
only. This creates a new revision.

```powershell
$rules = @(az containerapp ingress access-restriction list --name $App --resource-group $Rg --output json | ConvertFrom-Json)
if (-not $DemoOwnerIp -or $rules.Count -ne 1 -or $rules[0].name -ne 'owner-preflight' -or
    $rules[0].action -ne 'Allow' -or $rules[0].ipAddressRange -ne "$DemoOwnerIp/32") {
    throw 'Ingress is not owner-restricted. BYOK must not be enabled.'
}
az containerapp update --name $App --resource-group $Rg --container-name api --set-env-vars KNOWLEDGE_RAG_BYOK_ENABLED=true --output none
$apiEnv = az containerapp show --name $App --resource-group $Rg --query "properties.template.containers[?name=='api'].env[]" --output json | ConvertFrom-Json
if (($apiEnv | Where-Object { $_.name -eq 'KNOWLEDGE_RAG_BYOK_ENABLED' }).value -cne 'true') {
    throw 'BYOK flag was not applied.'
}
if (@($apiEnv | Where-Object { $_.name -like 'AZURE_*' }).Count) { throw 'AZURE_* settings must not exist.' }
$ExpectByok = $true
```

With the flag set, Step 5's API environment check expects three variables: the two
public-demo variables plus `KNOWLEDGE_RAG_BYOK_ENABLED=true`. Then, from the owner's
network, repeat the local real LIVE steps through the hosted URL.

**Disable or roll back:** remove the flag; the next revision serves OFFLINE only.

```powershell
az containerapp update --name $App --resource-group $Rg --container-name api --remove-env-vars KNOWLEDGE_RAG_BYOK_ENABLED --output none
$ExpectByok = $false
```

Disabling BYOK makes the backend refuse every LIVE route immediately in the new revision.
Server-side authorizations live only in the old process and disappear with it. For a full
stop, use the kill switch in Step 8.

## Private LIVE deployment (separate authorization; not part of D1)

Owner-credential LIVE mode (`KNOWLEDGE_RAG_MODE=live`) and caller-supplied documents are
privileged. They use the owner's paid providers and write to the shared Search index,
so they **must never run in the public app**. Visitor-funded LIVE BYOK is a different
path, never uses owner credentials, and is governed by Step 6. If they
are authorized later:

- deploy a separate app with `KNOWLEDGE_RAG_PUBLIC_DEMO=false` and
  `KNOWLEDGE_RAG_MODE=live`;
- use `secretref:` for the `AZURE_*` keys;
- restrict that app with Container Apps built-in authentication (Microsoft Entra ID,
  assigned users only) or private ingress.

The public app's server-side restrictions do not depend on that boundary, and that
boundary must not be removed.
