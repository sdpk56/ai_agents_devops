## 🐙 **GitHub DevOps Agent - Autonomous Examples to Test**

Here are real prompts to test your GitHub agent's autonomy and context awareness:

---

### **1. Complete Repository Health Check**
```
Check the health of all my repositories and tell me which ones need attention
```
**What it does:** Scans all repos, analyzes branch protection, workflow status, open issues, and provides prioritized list of actions.

---

### **2. Deployment Automation**
```
Deploy sdpk56/tax-app to production and monitor it until completion
```
**What it does:** Triggers deployment, polls status, and reports back when done or if issues occur.

---

### **3. Smart Failure Debugging**
```
The last deployment in sdpk56/tax-app failed. Debug it and tell me what went wrong
```
**What it does:** Fetches logs, analyzes the failure, and provides root cause with suggested fixes.

---

### **4. Auto-Remediation**
```
Fix the failed deployment in sdpk56/go-app and redeploy it
```
**What it does:** 
- Debugs the failure
- Identifies if it's code, secret, or infra issue
- Coordinates with Code Agent to fix code
- Coordinates with Infra Agent to fix infrastructure
- Triggers redeployment
- Monitors until success or failure

---

### **5. Branch Protection Audit**
```
Check branch protection rules for all my repos and show which ones are vulnerable
```
**What it does:** Audits all repos, identifies those without required reviews, status checks, or admin enforcement.

---

### **6. Secrets Management**
```
Check if any of my repositories are missing critical secrets or have old credentials
```
**What it does:** Audits secrets across repos, identifies missing AWS keys, and flags secrets older than 90 days.

---

### **7. Workflow Optimization**
```
Analyze all my GitHub Actions workflows and suggest optimizations to reduce costs and run time
```
**What it does:** Reviews workflow files, suggests caching strategies, parallel job optimizations, and cost-saving improvements.

---

### **8. Intelligent Repository Setup**
```
Create a new repository for my Node.js app with proper CI/CD, branch protection, and secrets ready
```
**What it does:**
- Creates repo with proper structure
- Adds Node.js .gitignore
- Sets up GitHub Actions for test/build/deploy
- Configures branch protection rules
- Creates placeholder for secrets
- Sets up environment branches (dev/staging/prod)

---

### **9. Multi-step Deployment Pipeline**
```
Set up a complete CI/CD pipeline for sdpk56/tax-app with dev, staging, and production environments
```
**What it does:**
- Creates environment-specific workflows
- Sets up environment protection rules
- Configures required approvals for prod
- Creates branch protection for each environment
- Sets up deployment status badges

---

### **10. Proactive Monitoring**
```
Monitor sdpk56/go-app deployments and alert me if anything fails
```
**What it does:** Sets up continuous monitoring, checks every deployment, and reports status changes.

---

### **11. Cross-Repository Analysis**
```
Show me which repositories have the highest failure rate and why
```
**What it does:** Analyzes workflow run history across all repos, identifies patterns, and correlates failures with code changes.

---

### **12. Dependency Security**
```
Check all my repositories for vulnerable dependencies and suggest fixes
```
**What it does:** Scans dependency files, identifies CVEs, and suggests version updates with PR creation.

---

### **13. Environment Synchronization**
```
Sync the staging environment in sdpk56/tax-app to match production
```
**What it does:** Compares environments, identifies differences in config, and creates PR to sync.

---

### **14. Disaster Recovery Drill**
```
Create a backup branch for sdpk56/tax-app and test the deployment process
```
**What it does:** Creates a branch, runs a test deployment, validates everything works, and reports results.

---

### **15. Autonomous PR Review**
```
Review all open PRs in sdpk56/tax-app and identify which ones are ready to merge
```
**What it does:** Checks PRs against required checks, comments, approvals, and provides merge recommendations.

---

## 🔥 **Autonomous Chaining Examples**

These test the agent's ability to chain multiple actions:

### **16. Complete Pipeline Setup**
```
Set up a new repository called "my-awesome-app" with:
- GitHub Actions CI/CD
- Branch protection on main
- Required secrets placeholder
- Deploy to AWS
- Health check endpoint monitoring
```
**What it does:** Multi-step orchestration across repo creation, workflow creation, protection rules, and infrastructure deployment.

---

### **17. Root Cause Analysis Chain**
```
My app has been failing deployments for the last week. Find the root cause and fix it
```
**What it does:**
- Reviews deployment history
- Analyzes failure patterns
- Correlates with code changes
- Identifies the commit that broke it
- Suggests or creates fix
- Recommends preventive measures

---

### **18. Deployment Dashboard**
```
Show me a summary of all deployments across all repositories from the last 7 days
```
**What it does:** Aggregates workflow runs, calculates success rates, and creates a comprehensive dashboard.

---

### **19. Self-Healing Deployment**
```
Enable auto-healing for sdpk56/tax-app - if deployment fails, automatically rollback and notify
```
**What it does:** Sets up monitoring, rollback triggers, and notification system.

---

### **20. Infrastructure Sync**
```
Check if my GitHub repository settings match the infrastructure code in sdpk56/tax-app
```
**What it does:** Compares repo config with Terraform/CloudFormation to ensure consistency.

---

## 📋 **Expected Response Format**

Your GitHub agent should demonstrate:

**Context Awareness:**
```
Remembering: "You're working with sdpk56/tax-app. Last workflow: Python AI PR Review (run #42)
```

**Multi-step Reasoning:**
```
Step 1: Trigger deployment → Status: Running
Step 2: Wait 30s → Checking status...
Step 3: Deployment completed successfully
Step 4: Running health checks...
Step 5: All checks passed
```

**Actionable Commands:**
```
To fix missing required reviews:
1. Go to Settings → Branches → Add rule
2. Set "Require pull request reviews" to 1
3. Enable "Dismiss stale reviews"

Or run: gh api repos/sdpk56/tax-app/branches/main/protection --method PUT --field required_pull_request_reviews='{"required_approving_review_count":1}'
```

**Proactive Suggestions:**
```
Based on your deployment history, I noticed:
- 3 failed deployments last week (all due to missing secrets)
- 2 slow workflows (could be optimized with caching)
- 1 repository has no branch protection (sdpk56/go-app)

Would you like me to:
1. Fix missing secrets in all repos
2. Optimize workflows with caching
3. Set up branch protection for go-app
```

---

## 🧪 **Test the Memory Feature**

Try this sequence to test context awareness:

```
1. "Show me my repositories"
   → Agent lists repos and remembers "sdpk56/tax-app" as current

2. "Check workflows in this one"
   → Agent knows "this one" means sdpk56/tax-app

3. "Run the Python AI PR Review workflow"
   → Agent triggers the correct workflow in the remembered repo

4. "Is it done?"
   → Agent checks the last triggered workflow status

5. "It failed, debug it"
   → Agent debugs the failed run without needing repo/run details
```

These examples will really showcase your GitHub agent's autonomous, context-aware capabilities!
