# Employee Management System

Flask + MySQL + Nginx app deployed with Docker Compose, built and shipped by Jenkins to AWS EC2.

## Features
Add, list, edit and delete employees (name, email, department, position, salary). `/health` checks the database.

## Architecture
- Nginx (port 80) -> Flask `web` (port 5000) -> MySQL `db` (named volume)

## Run locally
```
cp .env.example .env
docker build -t najil123/flask-mysql-notes:latest .
docker compose up -d
```
Open `http://localhost` and `http://localhost/health`.

## Jenkins credentials
- `dockerhub-creds` (username/password)
- `ec2-ssh-key` (SSH private key)
- `ec2-host` (secret text: EC2 public IP)
- `ems-env-file` (secret file: your filled `.env`)

The pipeline pulls the image on EC2 (`docker compose pull web`), then runs `docker compose up -d`.
