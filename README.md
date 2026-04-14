# 🚀 DevOps Agent Platform

An intelligent, multi-agent platform for DevOps automation with specialized AI agents for code generation, infrastructure as code, AWS management, CI/CD pipelines, and more.

## 🌟 Features

### 🤖 Multi-Agent Architecture
- **Orchestrator Agent** - Central coordinator that routes requests to specialized agents
- **Code Agent** - Generate, review, and optimize code in multiple languages
- **Infrastructure Agent** - Terraform, CloudFormation, and infrastructure as code
- **AWS Agent** - Full AWS lifecycle management with cost optimization and security audits
- **GitHub DevOps Agent** - CI/CD pipeline management, deployment automation, failure debugging
- **Kubernetes Agent** - Container orchestration and troubleshooting
- **Monitoring Agent** - Observability, metrics, and alerting
- **Security Agent** - Security scanning and compliance checks
- **Incident Agent** - Incident response and root cause analysis
---

## 📋 Prerequisites

- Python 3.10+
- OpenAI API Key
- AWS Credentials (for AWS agent)
- GitHub Personal Access Token (for GitHub agent)

---

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/yourusername/devops-agent-platform.git
cd devops-agent-platform
```

### 2. Set Up Virtual Environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Mac/Linux
python -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Copy `.env.example` to `.env` and fill in your credentials:

```env
# OpenAI
OPENAI_API_KEY=your-openai-api-key

# AWS (optional - for AWS agent)
AWS_ACCESS_KEY_ID=your-aws-access-key
AWS_SECRET_ACCESS_KEY=your-aws-secret-key
AWS_DEFAULT_REGION=us-east-1

# GitHub (optional - for GitHub agent)
GITHUB_TOKEN=your-github-token
```

### 5. Run the Application

```bash
# Start the backend
python run.py

# In a new terminal, start the frontend
cd frontend
python app.py
```

Open your browser at `http://localhost:5000` to access the platform.

---

## 🎯 Agent Capabilities & Examples

### 🤖 Code Agent

Generate code in Python, JavaScript, Go, Rust, Java, and Terraform.

**Examples:**
```python
# Generate Python function
Generate a Python function to calculate Fibonacci numbers

# Generate Terraform module
Generate a Terraform module for an S3 bucket with versioning enabled

# Generate complete application
Create a REST API in Python with FastAPI and PostgreSQL
```

### ☁️ AWS Agent

Full AWS lifecycle management with real-time data.

**EC2 Operations:**
```python
List all my EC2 instances
Show me details of instance i-12345678
Analyze my EC2 usage and find underutilized instances
```

**S3 Operations:**
```python
List all my S3 buckets
Check which S3 buckets have public access
Find S3 cost optimization opportunities
```

**Security Audits:**
```python
Run a complete security audit on my AWS account
Show me all publicly accessible resources
Check IAM users without MFA
```

**Cost Optimization:**
```python
Analyze my AWS costs and find savings opportunities
Find EC2 instances that are over-provisioned
Give me a plan to reduce my AWS bill by 20%
```

**Health Check:**
```python
Give me a complete health check of my AWS account
What are the top 3 issues to fix in my AWS account?
Generate a weekly AWS account health report
```

### 🐙 GitHub DevOps Agent

Manage CI/CD pipelines and deployments.

**Repository Management:**
```python
List all my GitHub repositories
Check the health of sdpk56/go-app
Show me workflows in sdpk56/tax-app
```

**Deployments:**
```python
Deploy sdpk56/tax-app from main branch
Check the status of deployment run 12345
Monitor deployment in sdpk56/go-app
```

**Failure Debugging:**
```python
The last deployment failed. Debug it
Fix and redeploy the failed deployment
Show me why the workflow is failing
```

**Security & Settings:**
```python
Check branch protection rules for sdpk56/tax-app
What secrets are configured in my repository?
Add required secrets to sdpk56/go-app
```

### 🏗️ Infrastructure Agent

Terraform and CloudFormation management.

**Examples:**
```python
Generate Terraform code for an AWS VPC with public and private subnets
Validate this Terraform code
Estimate the cost of this infrastructure
Check for configuration drift
```

### ⚓ Kubernetes Agent

Container orchestration and troubleshooting.

**Examples:**
```python
Show me all pods in the default namespace
Get logs from pod nginx-abc123
Scale deployment web-app to 5 replicas
Why is my pod stuck in pending state?
```

### 📊 Monitoring Agent

Observability and alerting.

**Examples:**
```python
Show me CPU metrics for production instances
Create a CloudWatch alarm for high CPU usage
What metrics should I monitor for my web app?
Check recent alerts in my account
```

### 🔒 Security Agent

Security scanning and compliance.

**Examples:**
```python
Scan my S3 buckets for security issues
Check if I'm compliant with SOC2
Find vulnerabilities in my IAM policies
Generate a security report
```

### 🚨 Incident Agent

Incident response and root cause analysis.

**Examples:**
```python
My database is slow. Help me troubleshoot
Create a runbook for deployment failures
Perform root cause analysis for the outage
Generate an incident report
```

---

## 📁 Project Structure

```
devops-agent-platform/
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   │   ├── __init__.py
│   │   │   ├── orchestrator.py
│   │   │   ├── code_agent.py
│   │   │   ├── enhanced_code_agent.py
│   │   │   ├── github_devops_agent.py
│   │   │   ├── aws_architect_agent_enhanced.py
│   │   │   ├── infra_agent.py
│   │   │   ├── kubernetes_agent.py
│   │   │   ├── monitoring_agent.py
│   │   │   ├── security_agent.py
│   │   │   └── incident_agent.py
│   │   ├── api/
│   │   │   └── routes.py
│   │   └── config.py
│   ├── generated_code/          # All generated code is saved here
│   ├── requirements.txt
│   ├── .env
│   └── run.py
├── frontend/
│   ├── templates/
│   │   └── index.html
│   ├── static/
│   │   ├── css/
│   │   │   └── style.css
│   │   └── js/
│   │       └── app.js
│   ├── app.py
│   └── requirements.txt
└── README.md
```

---

## 🔧 Configuration

### Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `OPENAI_API_KEY` | OpenAI API key | Yes |
| `AWS_ACCESS_KEY_ID` | AWS access key | For AWS agent |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key | For AWS agent |
| `AWS_DEFAULT_REGION` | Default AWS region | For AWS agent |
| `GITHUB_TOKEN` | GitHub personal access token | For GitHub agent |
| `ENABLE_MOCK_MODE` | Use mock data (true/false) | Optional |

### GitHub Token Permissions

For GitHub agent, ensure your token has:
- `repo` (Full control of private repositories)
- `workflow` (Update GitHub Action workflows)

---

## 🧪 Testing

### Test the Backend

```bash
# Test imports
python test_imports.py

# Test AWS connection
python test_aws.py

# Run the server
python run.py
```

### Test the Frontend

```bash
cd frontend
python app.py
```

---

## 📊 Example Workflows

### 1. Complete Infrastructure Deployment

```
# Step 1: Generate Terraform code
Generate a Terraform module for a web application with VPC, EC2, and RDS

# Step 2: Push to GitHub
Push this code to a new GitHub repository

# Step 3: Set up CI/CD
Create a GitHub Actions workflow for this repository

# Step 4: Deploy
Deploy the infrastructure
```

### 2. Cost Optimization Workflow

```
# Step 1: Analyze current costs
Analyze my AWS costs and find savings opportunities

# Step 2: Identify issues
Find underutilized EC2 instances

# Step 3: Get fix commands
Give me commands to downsize these instances

# Step 4: Verify savings
How much will I save after these changes?
```

### 3. Security Remediation Workflow

```
# Step 1: Audit
Run a complete security audit on my AWS account

# Step 2: Prioritize
What are the top 3 security issues to fix?

# Step 3: Fix
How do I fix public access on bucket "data-bucket"?

# Step 4: Verify
Re-check the security status
```

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## 📝 License

This project is licensed under the MIT License.

---

## 🙏 Acknowledgments

- Built with [FastAPI](https://fastapi.tiangolo.com/)
- AI powered by [OpenAI GPT-4](https://openai.com/)
- MCP integration via [Model Context Protocol](https://modelcontextprotocol.io/)

---

## 📞 Support

For issues, questions, or contributions, please open an issue on GitHub.

---

**Happy DevOps Automation! 🚀**
```

This README covers:
- All agent capabilities with examples
- Quick start guide
- Configuration instructions
- Project structure
- Testing guidelines
- Example workflows
- Troubleshooting tips

You can customize it further based on your specific implementation details!