# Deployment & Cloud Architecture Guide (Docker + AWS)

This guide covers containerization and AWS deployment preparation for the **Agriculture Logistics Optimization System**.

> **Note:** No live AWS deployment has been executed automatically. Follow the steps below to deploy to your AWS account.

## 1. Local Multi-Service Run (Docker Compose)

Create a `.env` file in the project root (never commit real credentials):

```env
MONGODB_URI=mongodb+srv://<user>:<password>@<cluster>.mongodb.net/agriculture_logistics
INTERNAL_SERVICE_API_KEY=<strong-random-shared-secret>
GEMINI_API_KEY=<your-gemini-api-key>
AWS_REGION=ap-south-1
AWS_S3_BUCKET=<your-s3-bucket-name>
```

Start all services:

```bash
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Node.js API Gateway: `http://localhost:5000/api/health`
- Python FastAPI Service: `http://localhost:8000/health`

## 2. AWS Architecture

- **AWS EC2**: Host `docker-compose.yml` on an EC2 instance (e.g. `t3.medium` or larger) behind an Application Load Balancer (HTTPS/TLS).
- **MongoDB Atlas**: Cloud database shared by Node.js (`Mongoose`) and Python (`PyMongo`). Restrict Network Access to the EC2 Elastic IP / VPC peering.
- **AWS S3**: Stores raw/processed CSV datasets (`datasets/raw/`, `datasets/processed/`) and trained Scikit-learn `.joblib` artifacts (`artifacts/`).
- **AWS IAM**: Attach an IAM Instance Profile to the EC2 instance instead of storing static `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`.

### Recommended Least-Privilege IAM Policy (S3 + CloudWatch)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:ListBucket"],
      "Resource": [
        "arn:aws:s3:::YOUR_BUCKET_NAME",
        "arn:aws:s3:::YOUR_BUCKET_NAME/*"
      ]
    },
    {
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "*"
    }
  ]
}
```

## 3. AWS CloudWatch Logging

`PythonServices` emits structured JSON logs to `stdout` when `ENABLE_JSON_LOGS=true`. Configure the Docker `awslogs` log driver or CloudWatch Agent on EC2 to stream container `stdout` directly into CloudWatch Log Groups.

## 4. API & Testing Verification

- **Backend unit tests**: `node Backend/scratch/test_*.js`
- **Python pytest suite**: `cd PythonServices && python -m pytest -v`
- **Frontend production build**: `cd Frontend && npm run build`
