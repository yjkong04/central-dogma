# Deploying the Central Dogma live demo

This runbook stands up the whole live demo — a Lambda-backed API (via a
Function URL, calling Amazon Bedrock for embeddings + generation) and a
CloudFront-fronted static frontend — from the
[`central-dogma`](https://github.com/yjkong04/central-dogma) repo. It's a
single AWS SAM stack (`deploy/template.yaml`) plus one script
(`deploy/frontend-deploy.sh`).

Run every step below from the repo root unless noted otherwise.

## 1. Sign in to AWS

```bash
aws configure          # access key + secret, or...
aws sso login           # ...SSO, if your org uses IAM Identity Center
```

Confirm you're pointed at the right account/region:

```bash
aws sts get-caller-identity
```

## 2. Check Bedrock model access

The demo calls **Anthropic Claude Haiku 4.5** (generation) and **Amazon
Titan Text Embeddings v2** (embeddings), both in **us-east-2**. AWS turns
model access on by default, so there is nothing to request in each region.

Claude Haiku 4.5 needs one thing first, once per AWS account or organization:
Anthropic's use-case form. If you haven't sent it, open **Bedrock → Model
catalog → Claude Haiku 4.5** in the console, open it in the playground and
fill in the form.

Sending a first message there also starts the account's subscription to the
model. That needs a payment method and AWS Marketplace permissions
(`aws-marketplace:Subscribe` and `aws-marketplace:ViewSubscriptions`), which
the deployed Lambdas don't have. It can take up to 15 minutes, and calls can
fail with an access-denied error until it's done. See
[AWS's guide to model access](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html).

Note: generation calls the **cross-region inference profile**
`us.anthropic.claude-haiku-4-5-20251001-v1:0`, not the bare model id, because
Claude Haiku 4.5 requires it for on-demand use. It may answer from us-east-1,
us-east-2 or us-west-2. The Lambda's IAM policy allows exactly this model and
`amazon.titan-embed-text-v2:0`.

## 3. Build the demo corpus

The demo answers questions over a small, pre-embedded corpus baked into the
Lambda image (no vector DB — see `api/config.py` / `FileVectorStore`).
Build it locally (this calls Bedrock for embeddings, so step 2 must be done
first):

```bash
CENTRALDOGMA_EMBEDDER=bedrock CENTRALDOGMA_EMBEDDING_DIM=1024 \
  python -m scripts.build_demo_corpus
```

This writes `api/data/demo_corpus.json`. Leave it there: git ignores it, and
`sam build` copies it into the Lambda image from your folder. A fresh clone
doesn't have it, so run this step again before deploying from one.

## 4. Deploy the backend stack

```bash
cd deploy
sam build
sam deploy --guided
```

`sam deploy --guided` walks you through stack name, region (use
**us-east-2**, the region the app and scripts use by default), and confirms
the IAM capabilities the template needs (it creates an execution role for
the Lambda). It saves your answers to `deploy/samconfig.toml` for repeat
deploys (`sam deploy` without `--guided` after the first run).

When it finishes, note the four stack outputs — you'll need all of them:

- **`ApiUrl`** — the Lambda Function URL the frontend calls
- **`SiteBucketName`** — the S3 bucket the static frontend syncs to
- **`SiteUrl`** — the CloudFront URL you'll open at the end
- **`SiteDistributionId`** — the CloudFront distribution id, needed to
  invalidate the cache on each frontend deploy

## 5. Deploy the frontend

From the repo root, using the values from step 4:

```bash
API_URL=<ApiUrl> BUCKET=<SiteBucketName> DIST_ID=<SiteDistributionId> \
  deploy/frontend-deploy.sh
```

This builds the Next.js static export with `NEXT_PUBLIC_API_URL` baked in,
syncs it to S3, and invalidates the CloudFront cache so the new build is
served immediately.

## 6. Set the spending limits

The stack caps use per calendar month (UTC), counted in DynamoDB across all
instances: `MonthlyQuestionCap` (300) and `MonthlyPaperCap` (100). Setting either
to 0 removes that limit. Failed papers are not
retried, except when the worker itself crashes.

For an email at 50% and 100% of a monthly budget, pass `AlertEmail` (and
`AlertAmount`, 5 USD by default):

```bash
sam deploy --parameter-overrides AlertEmail=you@example.com
```

AWS updates billing data about once a day, so the alert can arrive late, and it
covers the whole account. The caps don't stop someone from flooding the public
URL with requests that are refused.

## 7. Open the demo

Open **`SiteUrl`** (from step 4) in a browser. The frontend calls `ApiUrl`
directly (browser → Lambda Function URL) — no proxy in the loop. CORS is
handled entirely by the app's own `CORSMiddleware` (`api/main.py`), not the
Function URL, so there's a single CORS layer end-to-end.

## Cost note

Everything here is **AWS free-tier / always-free EXCEPT Bedrock tokens**,
which have **no free tier**:

- **Lambda** — 1M requests + 400k GB-s/mo **always free**. Demo traffic is
  far under this → **$0**.
- **CloudFront** — 1 TB/mo egress + 10M requests **always free**. → **$0**.
- **S3** — pennies for a few MB of static assets (free tier for 12 mo; ~$0
  after).
- **ECR** (Lambda image) — 500 MB/mo storage free tier; image is small →
  ~$0.
- **Bedrock** — **pay per token, no free tier.** At demo scale (small
  retrieved context + 1–2 images per call), Claude Haiku 4.5 is on the
  order of **a fraction of a cent per answer**; Titan embeddings are
  ~$0.00002/1k tokens. A few hundred demo answers ≈ **well under $1**.

**Guardrails so a public endpoint can't run up a bill:**

1. **Monthly caps** on questions and uploaded papers (step 6).
2. **Daily request cap** in the app (`CENTRALDOGMA_DEMO_DAILY_CAP`, default 500),
   best-effort per warm container.
3. **Conservative `max_tokens`** on generation.
4. **Budget alert** by email (step 6).

**If you want literally $0:** the only non-free piece is Bedrock. Swapping
generation for the CPU **cited-extractive** generator (no LLM) makes it
fully free — but the live demo uses the LLM path for answer quality, so
this stack keeps Bedrock with the caps above. This is the one place
"minimal credits" ≠ "exactly zero."

## Aurora vector store (sub-project 2)

First deploy provisions an auto-pausing Aurora Serverless v2 cluster (Data API, min 0 ACU),
but the app is deployed with `StoreBackend=file` (the default) so it never serves from an
empty schema. Cut over to Aurora only after the schema is migrated and seeded:

1. `sam deploy ...` (creates the cluster + secret; the function serves `StoreBackend=file`
   — the default — until you explicitly cut over below)
2. Point the scripts at the cluster, using two of the stack outputs from step 1. The other
   two settings match how the demo corpus was embedded:

   ```bash
   export CENTRALDOGMA_AURORA_CLUSTER_ARN=<AuroraClusterArn>
   export CENTRALDOGMA_AURORA_SECRET_ARN=<AuroraSecretArn>
   export CENTRALDOGMA_EMBEDDER=bedrock CENTRALDOGMA_EMBEDDING_DIM=1024
   python -m scripts.db_migrate     # create extension + tables + HNSW indexes
   python -m scripts.seed_aurora    # load the 18-paper demo corpus
   ```

   If you signed in with `aws login`, run `pip install "botocore[crt]"` first.
3. Run `unset CENTRALDOGMA_EMBEDDER CENTRALDOGMA_EMBEDDING_DIM`, so they don't affect local runs.
4. `sam deploy --parameter-overrides StoreBackend=aurora`   # cut over the function
5. Verify `/ask` returns a grounded answer.

Rollback: `sam deploy --parameter-overrides StoreBackend=file` to instantly revert to the
baked 18-paper demo. First query after idle incurs a ~10-15s Aurora resume (auto-pause) —
the API retries through it and returns a normal answer; if the cluster is still resuming
after retries are exhausted, `/ask` returns `503` (retry shortly) instead of a raw 500.

## Tearing it down

```bash
cd deploy
sam delete
```

This deletes the Lambda, Function URL, CloudFront distribution, and S3
bucket contents created by the stack (empty the bucket first if `sam
delete` complains about a non-empty bucket).
