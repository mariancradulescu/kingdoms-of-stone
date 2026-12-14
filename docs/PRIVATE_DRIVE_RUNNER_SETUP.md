# Private Drive → GitHub Actions runner (owner-controlled, read only)

## Purpose and scope

Continue the existing project. Do not copy the large archives through the ChatGPT conversation container; use Google's Drive API directly from an ephemeral GitHub-hosted runner. This public repository contains only code, prior public-source archive names/sizes/hashes, and aggregate verification. Never store original assets, file IDs, credentials, extracted content, screenshots of protected assets, or reusable archive URLs in Git, public Actions logs, artifacts, releases, or caches.

The five complete client archives are pinned to the original private custody receipt (Remastered, Armonia2, GoodTimes, Hyperion2, Hardcore). The first qualification should select ARMONIA2. The script checks metadata (exact name, bytes, SHA-256, canDownload), streams 1 MiB at a time, verifies total size/SHA-256 and magic, and removes all temporary bytes after the same job. No game executable launched. The script refuses redirect and avoids printing response bodies/private URLs. No whole-file connector or fragmentation step. No proof of legal adaptation rights or clear inner format support. This increment is the private transport gate, not the import of actual artwork; add eligible local processing within the same temporary-directory scope only after authorization and transport proof.

## Authentication requires the owner-controlled administration boundary

The connected ChatGPT Drive authorization cannot be passed to another service or recovered as a token. GitHub connector can write code and PRs, but exposes no Actions environment/secret creation or workflow dispatch; Google Cloud IAM administration is not connected. Do not use anonymous Drive URLs or broaden existing sharing. Configure a new dedicated service account and short-lived Google OIDC federation; no service account JSON key, personal access token in chat, or domain-wide delegation. No billable setup or change to repository visibility without separate owner approval.

References (official):
- https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines
- https://github.com/google-github-actions/auth
- https://developers.google.com/workspace/drive/api/guides/manage-downloads

In an authenticated Google Cloud admin environment, choose an existing owner-approved project with appropriate permissions; ensure the IAM, STS, IAM Credentials, Resource Manager and Drive APIs are enabled. Create a dedicated service account (e.g. kos-drive-reader), a dedicated workload identity pool and GitHub OIDC provider. Do not grant the service account general Cloud project roles; grant it Viewer access only on each explicitly selected archive file in Drive, starting with Armonia2. No access to other Drive folders or files. If the owner/admin has not granted that share, obtain approval; no public links. A dedicated pool is important so its principalSet cannot include another provider. Restrict its admission to immutable repository ID 1491299728, main, the exact workflow and manual event. Suggested gcloud commands (run once only after the project is selected and owner authorizes identity setup; check existing resources before creation):

```bash
set -euo pipefail
: "${PROJECT_ID:?Set the existing approved Google Cloud project ID}"
REPO=mariancradulescu/kingdoms-of-stone
POOL=kos-drive-only
PROVIDER=github-kos-drive
SA="kos-drive-reader@${PROJECT_ID}.iam.gserviceaccount.com"
gcloud services enable iam.googleapis.com sts.googleapis.com iamcredentials.googleapis.com cloudresourcemanager.googleapis.com drive.googleapis.com --project="$PROJECT_ID"
gcloud iam service-accounts create kos-drive-reader --project="$PROJECT_ID"
gcloud iam workload-identity-pools create "$POOL" --location=global --project="$PROJECT_ID" --display-name="KOS private Drive"
gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --project="$PROJECT_ID" --location=global --workload-identity-pool="$POOL" --issuer-uri="https://token.actions.githubusercontent.com" --attribute-mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id,attribute.repository=assertion.repository,attribute.ref=assertion.ref,attribute.workflow_ref=assertion.workflow_ref,attribute.event_name=assertion.event_name" --attribute-condition="assertion.repository_id == '1491299728' && assertion.repository == '$REPO' && assertion.ref == 'refs/heads/main' && assertion.workflow_ref == '$REPO/.github/workflows/private-drive-runner.yml@refs/heads/main' && assertion.event_name == 'workflow_dispatch'"
POOL_RESOURCE="$(gcloud iam workload-identity-pools describe "$POOL" --location=global --project="$PROJECT_ID" --format='value(name)')"
gcloud iam service-accounts add-iam-policy-binding "$SA" --project="$PROJECT_ID" --role=roles/iam.workloadIdentityUser --member="principalSet://iam.googleapis.com/$POOL_RESOURCE/attribute.repository_id/1491299728"
gcloud iam workload-identity-pools providers describe "$PROVIDER" --location=global --workload-identity-pool="$POOL" --project="$PROJECT_ID" --format='value(name)'
```

Share only the approved individual archive(s) as Viewer to the service account email. Confirm no change to link sharing. In GitHub Settings → Environments create **kos-private-drive-read**, restrict deployment branches to main and require owner approval (enable prevent self-review if another approved reviewer exists; otherwise owner must approve a separately initiated deployment). Set the following **environment secrets**, never repository files, PR comments or chat:
- KOS_DRIVE_WIF_PROVIDER: full provider resource name from describe above
- KOS_DRIVE_SERVICE_ACCOUNT: service account email
- KOS_DRIVE_ARMONIA2_ID: actual private Drive file ID (selected from private custody folder)
- KOS_DRIVE_REMASTERED_ID, KOS_DRIVE_GOODTIMES_ID, KOS_DRIVE_HYPERION2_ID, KOS_DRIVE_HARDCORE_ID only when sharing the corresponding individual archives is approved.

After merging the workflow into main and verifying environment protection, run Actions → Private Drive runner intake → Run workflow → main → ARMONIA2, approve the environment gate. The auth action pinned to v3.0.0 commit 7c6bc770dae815cd3e89ee6cdf493a5fab2cc093 requests only drive.readonly for an OAuth token. Check aggregate markers KOS_DRIVE_METADATA_MATCH and KOS_PRIVATE_DRIVE_RUNNER_TRANSFER_PASS; expected Armonia2 byte count 2044740087, SHA-256 38b4bae6c23d2756e86ea6bbf5e85a8abfe71e24ee19b6fc59a40766ca2979e8. No retained archive on GitHub between jobs. Keep Drive as the permanent private source. Do not enable schedules or automatic private intake on pushes/PRs. To revoke access remove individual Viewer shares, environment secrets and service account binding; no changes to original archives.

## Qualification and status

PR tests have no identity token permission or secrets; stream 257 MiB generated fixture bytes on GitHub without the ChatGPT file bridge, verify SHA-256, refuse redirect/denied access/short/oversized/corrupt response and missing authorization. This proves local streaming logic only, not Google authentication. Real direct Drive intake remains unverified pending admin setup and approved run. PR112 completed five workflows successfully and was merged f38b05bca646c5c0c375ed37210b1e2137bd6742; no further renderer-only features while the corpus access gate is prioritized.


## Same-job archive qualification

The manual intake now runs the established bounded RAR reader or ZIP reader before the verified temporary original is removed. No protected inner pack contents are decoded. The runner consumes each eligible outer EIX member to its CRC boundary, classifies header format and protection, and counts loose media/model and Lycan-named candidates. This is classification, not asset rights proof or visual import. Non-EIX private formats are not automatically treated as EterPack. No archive member name or original bytes leave the job. Aggregate markers: KOS_PRIVATE_DRIVE_ORIGINAL_BYTES_VERIFIED, KOS_PRIVATE_DRIVE_ARCHIVE_QUALIFIED, KOS_PRIVATE_DRIVE_RUNNER_TRANSFER_PASS. A verified transfer can succeed even if content qualification fails; distinguish the markers. Clear index candidates are not proof that the corresponding data files are unprotected. Native import remains a separate authorization and compatibility gate. The fixture workflow exercises real ZIP reads without accessing user data. Live credentials and an owner-approved manual run remain necessary; do not claim them configured.

## Local corpus access and alternate pack names (2026-12-14)

When an archive has already been retrieved through the existing Drive connection, run the same inspection directly, with no Cloud project or GitHub authentication setup:

```sh
python3 -m tools.qualify_private_drive_archive /local/client.zip
```

The report distinguishes EIX/EPK and INDEX/DATA pairs, reads complete outer index members to their CRC boundary, and does not infer that differently named packs can be decoded. In a locally reassembled Tieru client update 2.0.169 (555,665,861 bytes, SHA-256 8525f0d69e53dfb8f877242ab0467eaeae3c55fad268f220e30ac14f8761fe49 matching the original receipt), the ZIP directory contains 26 INDEX/DATA pairs; all 26 index headers are MCOZ with a nonzero protected length. No inner payload decoded. The companion Tieru server update 2.2.168 (178,797,723 bytes, SHA-256 9844dde0b3cb54060526a707eed07fca11e587d43ebcbf9f41fcfaf1751a5bba, receipt match) contains 10,077 outer entries. Its separate cape-stage-one group and collection tables contain 120 and 31 distinct definitions respectively; they are source-specific and not a proof of official modern behavior. The accompanying NOTICE limits redistribution of modified modern packages; do not copy them into the public repo. Existing local inspection proves access to those archive bytes, not a transfer to GitHub Actions, a complete modern client, or native visual import. Continue with complementary eligible sources, preserve original files in Drive. No new IAM infrastructure.
