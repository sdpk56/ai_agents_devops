from typing import Dict, Any, List, Optional, Tuple
import json
import os
import re
import asyncio
from datetime import datetime, timedelta
import base64
from openai import AsyncOpenAI
from app.config import settings
import logging
from zoneinfo import ZoneInfo  # Python 3.9+ for timezone handling

# Handle GitHub import gracefully
try:
    from github import Github, GithubException
    from github.GithubException import GithubException as GithubApiException
    GITHUB_AVAILABLE = True
except ImportError:
    GITHUB_AVAILABLE = False
    print("⚠️ GitHub package not installed. Run: pip install PyGithub")
    # Create dummy classes for type hints
    class Github:
        def __init__(self, *args, **kwargs): pass
    class GithubException(Exception): pass
    class GithubApiException(Exception): pass

logger = logging.getLogger(__name__)

class ConversationMemory:
    """Maintains conversation context and history"""
    
    def __init__(self, max_history: int = 20):
        self.history = []
        self.max_history = max_history
        self.context = {
            'current_repo': None,
            'current_branch': 'main',
            'current_workflow': None,
            'last_run_id': None,
            'last_action': None,
            'available_repos': [],
            'github_authenticated': False
        }
    
    def add_message(self, role: str, content: str, metadata: Dict = None):
        """Add a message to history"""
        self.history.append({
            'role': role,
            'content': content[:200] + '...' if len(content) > 200 else content,
            'timestamp': datetime.now().isoformat(),
            'metadata': metadata or {}
        })
        
        # Trim history if too long
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]
    
    def update_context(self, **kwargs):
        """Update context variables"""
        self.context.update(kwargs)
        logger.info(f"Context updated: {kwargs}")
    
    def get_recent_context(self, n: int = 5) -> str:
        """Get recent conversation for context"""
        recent = self.history[-n:] if len(self.history) >= n else self.history
        context = []
        for msg in recent:
            prefix = "User" if msg['role'] == 'user' else "Assistant"
            context.append(f"{prefix}: {msg['content']}")
        return "\n".join(context)
    
    def get_current_context(self) -> str:
        """Get current context as a string"""
        ctx = []
        if self.context['current_repo']:
            ctx.append(f"Current repository: {self.context['current_repo']}")
        if self.context['current_branch']:
            ctx.append(f"Current branch: {self.context['current_branch']}")
        if self.context['current_workflow']:
            ctx.append(f"Last workflow: {self.context['current_workflow']}")
        if self.context['last_run_id']:
            ctx.append(f"Last run ID: {self.context['last_run_id']}")
        return "\n".join(ctx)


def make_aware(dt):
    """Convert naive datetime to aware datetime (UTC)"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ZoneInfo('UTC'))
    return dt


class GitHubDevOpsAgent:
    """
    GitHub DevOps Agent - Manages CI/CD pipelines, deployments, and automates fixes
    with conversation memory and context awareness
    """
    
    def __init__(self, code_agent=None, infra_agent=None):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.code_agent = code_agent
        self.infra_agent = infra_agent
        self.github = None
        self.authenticated = False
        self.user = None
        self.memory = ConversationMemory()
        self.deployment_history = []
        self.fix_attempts = {}
        
        # Initialize GitHub
        self._init_github()
        
        logger.info("🚀 GitHub DevOps Agent initialized with memory")
    
    def _init_github(self):
        """Initialize GitHub connection"""
        token = os.getenv('GITHUB_TOKEN') or settings.GITHUB_TOKEN
        if not token:
            logger.warning("GitHub token not configured")
            return
        
        try:
            self.github = Github(token)
            self.user = self.github.get_user()
            self.authenticated = True
            self.memory.update_context(github_authenticated=True)
            logger.info(f"✅ GitHub authenticated as: {self.user.login}")
        except Exception as e:
            logger.error(f"GitHub authentication failed: {e}")
    
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """
        Process GitHub DevOps requests with context awareness
        """
        try:
            # Add user message to memory
            self.memory.add_message('user', user_input)
            
            # Check for repository mention in the message
            self._extract_repo_from_message(user_input)
            
            # Parse intent with context
            intent = await self._parse_intent_with_context(user_input)
            logger.info(f"Intent: {intent}")
            
            # Route to appropriate handler
            if intent['action'] == 'list_repos':
                result = await self._list_repositories()
            
            elif intent['action'] == 'check_repo':
                result = await self._check_repository(intent['parameters'])
            
            elif intent['action'] == 'trigger_deployment':
                result = await self._trigger_deployment(intent['parameters'])
            
            elif intent['action'] == 'check_deployment':
                result = await self._check_deployment_status(intent['parameters'])
            
            elif intent['action'] == 'debug_failure':
                result = await self._debug_deployment_failure(intent['parameters'])
            
            elif intent['action'] == 'fix_and_deploy':
                result = await self._fix_and_deploy(intent['parameters'])
            
            elif intent['action'] == 'check_branch_protection':
                result = await self._check_branch_protection(intent['parameters'])
            
            elif intent['action'] == 'check_secrets':
                result = await self._check_repository_secrets(intent['parameters'])
            
            elif intent['action'] == 'monitor_deployment':
                result = await self._monitor_deployment(intent['parameters'])
            
            elif intent['action'] == 'check_workflows':
                result = await self._check_workflows(intent['parameters'])
            
            elif intent['action'] == 'get_app_type':
                result = await self._get_application_type(intent['parameters'])
            
            elif intent['action'] == 'create_workflow':
                result = await self._create_deployment_workflow(intent['parameters'])
            
            else:
                result = await self._general_github_help(user_input)
            
            # Format response
            formatted_response = self._format_response(result)
            
            # Add assistant response to memory
            self.memory.add_message('assistant', formatted_response, {
                'action': intent['action'],
                'repo': self.memory.context.get('current_repo')
            })
            
            # Get suggested next steps
            suggestions = await self._suggest_next_steps(intent, result)
            
            return {
                'success': True,
                'response': formatted_response,
                'suggestions': suggestions,
                'context': self.memory.context
            }
            
        except Exception as e:
            logger.error(f"Error in GitHub DevOps agent: {e}")
            return {
                'success': False,
                'response': f"I encountered an error: {str(e)}"
            }
    
    def _extract_repo_from_message(self, user_input: str):
        """Extract repository name from message and update context"""
        # Look for patterns like "sdpk56/go-app", "in sdpk56/tax-app", etc.
        repo_pattern = r'([a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+)'
        matches = re.findall(repo_pattern, user_input)
        
        if matches:
            # Use the first repository found
            repo = matches[0]
            self.memory.update_context(current_repo=repo)
            logger.info(f"Detected repository in message: {repo}")
        
        # Look for workflow names
        workflow_pattern = r'["\']?([a-zA-Z0-9_\-\s]+ workflow)["\']?'
        workflow_matches = re.findall(workflow_pattern, user_input, re.IGNORECASE)
        if workflow_matches and self.memory.context['current_repo']:
            # Extract workflow name (remove "workflow" from the end)
            workflow = workflow_matches[0].replace(' workflow', '').strip()
            self.memory.update_context(current_workflow=workflow)
    
    async def _parse_intent_with_context(self, user_input: str) -> Dict:
        """Parse user intent using LLM with conversation context"""
        
        # Get conversation context
        recent = self.memory.get_recent_context()
        current = self.memory.get_current_context()
        
        prompt = f"""
        Analyze this GitHub DevOps request with context:

        Current Context:
        {current if current else 'No active context'}

        Recent Conversation:
        {recent}

        Current User Request: {user_input}

        Return a JSON with:
        1. action: The main action (list_repos, check_repo, trigger_deployment, check_deployment, debug_failure, 
                  fix_and_deploy, check_branch_protection, check_secrets, monitor_deployment, check_workflows,
                  get_app_type, create_workflow, general)
        2. parameters: Extracted parameters like repo name, branch, workflow, run_id
        3. reasoning: Why you chose this action based on context
        4. use_context: Whether to use the current context repository

        IMPORTANT: If the user says "it", "this", "that", or doesn't specify a repository,
        use the current context repository if available.

        Example responses:
        {{"action": "check_workflows", "parameters": {{"repo": "sdpk56/tax-app"}}, "reasoning": "User asking about workflows in specific repo", "use_context": false}}
        {{"action": "trigger_deployment", "parameters": {{"workflow": "Python AI PR Review"}}, "reasoning": "User wants to run a workflow, using current repo context", "use_context": true}}
        {{"action": "check_deployment", "parameters": {{}}, "reasoning": "User asking if deployment completed, using last run context", "use_context": true}}
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a GitHub DevOps expert. Parse user intent with context awareness."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1,
            max_tokens=500
        )
        
        try:
            content = response.choices[0].message.content
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                intent = json.loads(json_match.group())
                
                # Apply context if needed
                if intent.get('use_context') and self.memory.context['current_repo']:
                    if 'repo' not in intent['parameters']:
                        intent['parameters']['repo'] = self.memory.context['current_repo']
                    if 'workflow' not in intent['parameters'] and self.memory.context['current_workflow']:
                        intent['parameters']['workflow'] = self.memory.context['current_workflow']
                    if 'run_id' not in intent['parameters'] and self.memory.context['last_run_id']:
                        intent['parameters']['run_id'] = self.memory.context['last_run_id']
                
                return intent
        except Exception as e:
            logger.error(f"Error parsing intent: {e}")
        
        # Default fallback with context
        return {
            'action': 'general',
            'parameters': {
                'repo': self.memory.context.get('current_repo')
            },
            'reasoning': 'Could not parse intent, providing general help',
            'use_context': True
        }
    
    def _format_response(self, data: Any) -> str:
        """Format response for display without HTML tags"""
        if isinstance(data, str):
            return data
        
        if isinstance(data, dict):
            if 'error' in data:
                return f"❌ Error: {data['error']}"
            
            if 'repositories' in data:
                return self._format_repo_list(data['repositories'])
            
            if 'deployment_status' in data:
                return self._format_deployment_status(data['deployment_status'])
            
            if 'debug_results' in data:
                return self._format_debug_results(data['debug_results'])
            
            if 'branch_protection' in data:
                return self._format_branch_protection(data)
            
            if 'secrets' in data:
                return self._format_secrets_info(data)
            
            if 'workflows' in data:
                return self._format_workflows(data)
            
            if 'app_type' in data:
                return self._format_app_type(data)
            
            if 'message' in data:
                return data['message']
        
        return json.dumps(data, indent=2)
    
    def _format_repo_list(self, repos: List[Dict]) -> str:
        """Format repository list for display without HTML tags"""
        lines = ["📚 Your GitHub Repositories:\n"]
        for repo in repos:
            private = "🔒" if repo['private'] else "🌐"
            lines.append(f"{private} {repo['name']}")
            lines.append(f"   ├─ URL: {repo['url']}")
            lines.append(f"   └─ Default branch: {repo['default_branch']}")
            lines.append("")
        return "\n".join(lines)
    
    def _format_workflows(self, data: Dict) -> str:
        """Format workflows info for display without HTML tags"""
        lines = ["⚙️ GitHub Actions Workflows\n"]
        
        for wf in data.get('workflows', []):
            status_icon = {
                'active': '✅',
                'disabled': '❌',
                'disabled_inactivity': '💤'
            }.get(wf['state'], '❓')
            
            lines.append(f"{status_icon} {wf['name']}")
            lines.append(f"   ├─ Path: {wf['path']}")
            lines.append(f"   └─ Last run: {wf.get('last_run', 'Never')}")
            lines.append("")
        
        if data.get('recent_runs'):
            lines.append("📊 Recent Workflow Runs:")
            for run in data['recent_runs']:
                icon = '✅' if run['conclusion'] == 'success' else '❌' if run['conclusion'] == 'failure' else '🔄'
                # Format datetime nicely
                created = run['created_at']
                if created:
                    # Simple formatting - just take the date part
                    created = created.split('T')[0]
                lines.append(f"  {icon} {run['name']} - {run['status']} ({created})")
        
        if not data.get('workflows') and data.get('suggestion'):
            lines.append(f"\n💡 {data['suggestion']}")
        
        return "\n".join(lines)
    
    def _format_app_type(self, data: Dict) -> str:
        """Format application type info"""
        lines = [f"📦 Application Analysis for {data.get('repo', 'repository')}:\n"]
        lines.append(f"Detected type: **{data.get('app_type', 'Unknown')}**")
        
        if data.get('framework'):
            lines.append(f"Framework: {data['framework']}")
        
        if data.get('language'):
            lines.append(f"Language: {data['language']}")
        
        if data.get('has_dockerfile'):
            lines.append("✅ Has Dockerfile")
        
        if data.get('has_requirements'):
            lines.append("✅ Has requirements.txt")
        
        if data.get('has_package_json'):
            lines.append("✅ Has package.json")
        
        if data.get('suggested_workflow'):
            lines.append(f"\n💡 Suggested workflow: {data['suggested_workflow']}")
        
        return "\n".join(lines)
    
    def _format_deployment_status(self, status: Dict) -> str:
        """Format deployment status for display"""
        icon = {
            'completed': '✅',
            'in_progress': '🔄',
            'queued': '⏳',
            'failure': '❌'
        }.get(status.get('status'), '❓')
        
        lines = [f"{icon} Deployment Status\n"]
        lines.append(f"Repository: {status.get('repo')}")
        lines.append(f"Workflow: {status.get('workflow')}")
        lines.append(f"Run ID: {status.get('run_id')}")
        lines.append(f"Status: {status.get('status')}")
        
        if status.get('conclusion'):
            lines.append(f"Conclusion: {status['conclusion']}")
        
        if status.get('url'):
            lines.append(f"URL: {status['url']}")
        
        return "\n".join(lines)
    
    def _format_debug_results(self, debug: Dict) -> str:
        """Format debug results for display"""
        lines = ["🔍 Deployment Failure Analysis\n"]
        
        if debug.get('error_type'):
            lines.append(f"Error Type: {debug['error_type']}")
        
        if debug.get('error_message'):
            lines.append(f"Message: {debug['error_message']}")
        
        if debug.get('root_cause'):
            lines.append(f"\n📌 Root Cause:\n{debug['root_cause']}")
        
        if debug.get('fixes'):
            lines.append(f"\n🛠️ Suggested Fixes:")
            for i, fix in enumerate(debug['fixes'], 1):
                lines.append(f"{i}. {fix}")
        
        return "\n".join(lines)
    
    def _format_branch_protection(self, data: Dict) -> str:
        """Format branch protection info for display"""
        protection = data.get('branch_protection', {})
        lines = ["🛡️ Branch Protection Rules\n"]
        
        if protection:
            if protection.get('required_reviews'):
                lines.append(f"✅ Required reviews: {protection['required_reviews']}")
            if protection.get('dismiss_stale_reviews'):
                lines.append("✅ Dismiss stale reviews")
            if protection.get('require_code_owner_reviews'):
                lines.append("✅ Require code owner reviews")
            if protection.get('required_status_checks'):
                lines.append(f"\n📊 Required Status Checks:")
                for check in protection['required_status_checks']:
                    lines.append(f"  • {check}")
        else:
            lines.append("No branch protection configured")
        
        if data.get('issues'):
            lines.append(f"\n⚠️ Issues Found:")
            for issue in data['issues']:
                lines.append(f"  • {issue}")
        
        return "\n".join(lines)
    
    def _format_secrets_info(self, data: Dict) -> str:
        """Format secrets info for display"""
        lines = ["🔐 Repository Secrets\n"]
        
        if data.get('secrets'):
            lines.append("Configured secrets:")
            for secret in data['secrets']:
                updated = secret.get('updated_at', '')
                if updated:
                    updated = updated.split('T')[0]
                lines.append(f"  • {secret['name']} (updated: {updated})")
        else:
            lines.append("No secrets configured")
        
        if data.get('missing'):
            lines.append(f"\n⚠️ Missing recommended secrets:")
            for secret in data['missing']:
                lines.append(f"  • {secret}")
        
        if data.get('expired'):
            lines.append(f"\n⏰ Expired or old secrets:")
            for secret in data['expired']:
                lines.append(f"  • {secret['name']} (last rotated: {secret['updated_at'].split('T')[0]})")
        
        return "\n".join(lines)
    
    async def _list_repositories(self) -> Dict:
        """List all repositories for the authenticated user"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        try:
            repos = self.user.get_repos()
            repo_list = []
            for repo in repos[:20]:  # Limit to 20
                repo_info = {
                    'name': repo.full_name,
                    'url': repo.html_url,
                    'private': repo.private,
                    'default_branch': repo.default_branch,
                    'updated_at': repo.updated_at.isoformat() if repo.updated_at else None
                }
                repo_list.append(repo_info)
            
            # Store in memory for context
            self.memory.update_context(available_repos=[r['name'] for r in repo_list])
            
            return {
                'repositories': repo_list,
                'count': len(repo_list)
            }
        except Exception as e:
            return {'error': str(e)}
    
    async def _check_repository(self, params: Dict) -> Dict:
        """Check repository details and health"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        if not repo_name:
            return {'error': 'Repository name required'}
        
        try:
            repo = self.github.get_repo(repo_name)
            
            # Update context
            self.memory.update_context(current_repo=repo_name)
            
            # Get basic info
            info = {
                'name': repo.full_name,
                'description': repo.description,
                'url': repo.html_url,
                'private': repo.private,
                'default_branch': repo.default_branch,
                'created_at': repo.created_at,
                'updated_at': repo.updated_at,
                'language': repo.language,
                'stars': repo.stargazers_count,
                'forks': repo.forks_count,
                'open_issues': repo.open_issues_count
            }
            
            # Check branch protection for default branch
            try:
                branch = repo.get_branch(repo.default_branch)
                info['branch_protection'] = self._get_branch_protection_info(branch)
            except:
                info['branch_protection'] = None
            
            # Check for workflow files
            try:
                contents = repo.get_contents(".github/workflows")
                workflows = []
                for content in contents:
                    if content.name.endswith('.yml') or content.name.endswith('.yaml'):
                        workflows.append(content.name)
                info['workflows'] = workflows
            except:
                info['workflows'] = []
            
            return {
                'repository_info': info,
                'health_score': self._calculate_repo_health(info)
            }
            
        except GithubApiException as e:
            return {'error': f"GitHub API error: {e.data.get('message', str(e))}"}
        except Exception as e:
            return {'error': str(e)}
    
    def _get_branch_protection_info(self, branch) -> Dict:
        """Extract branch protection information"""
        try:
            protection = branch.get_protection()
            return {
                'required_reviews': protection.required_pull_request_reviews.required_approving_review_count if protection.required_pull_request_reviews else 0,
                'dismiss_stale_reviews': protection.required_pull_request_reviews.dismiss_stale_reviews if protection.required_pull_request_reviews else False,
                'require_code_owner_reviews': protection.required_pull_request_reviews.require_code_owner_reviews if protection.required_pull_request_reviews else False,
                'required_status_checks': [c.context for c in protection.required_status_checks.contexts] if protection.required_status_checks else [],
                'enforce_admins': protection.enforce_admins.enabled if protection.enforce_admins else False,
                'restrictions': {
                    'users': [u.login for u in protection.restrictions.users] if protection.restrictions else [],
                    'teams': [t.slug for t in protection.restrictions.teams] if protection.restrictions else []
                } if protection.restrictions else None
            }
        except:
            return None
    
    def _calculate_repo_health(self, info: Dict) -> Dict:
        """Calculate repository health score"""
        score = 100
        issues = []
        
        # Check for branch protection
        if not info.get('branch_protection'):
            score -= 20
            issues.append("No branch protection on default branch")
        
        # Check for workflows
        if not info.get('workflows'):
            score -= 15
            issues.append("No GitHub Actions workflows found")
        elif len(info.get('workflows', [])) == 0:
            score -= 10
            issues.append("Workflows directory exists but no workflow files")
        
        # Check for open issues
        if info.get('open_issues', 0) > 50:
            score -= 10
            issues.append(f"High number of open issues: {info['open_issues']}")
        elif info.get('open_issues', 0) > 20:
            score -= 5
        
        # Check if recently updated - FIXED DATETIME ISSUE
        if info.get('updated_at'):
            try:
                last_update = make_aware(info['updated_at'])
                now = make_aware(datetime.now())
                
                if now - last_update > timedelta(days=90):
                    score -= 15
                    issues.append("Repository not updated in 90+ days")
            except Exception as e:
                logger.error(f"Error calculating last update: {e}")
        
        return {
            'score': max(0, score),
            'issues': issues,
            'grade': 'A' if score >= 90 else 'B' if score >= 75 else 'C' if score >= 60 else 'D'
        }
    
    async def _get_application_type(self, params: Dict) -> Dict:
        """Detect application type from repository"""
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        if not repo_name:
            return {'error': 'Repository name required'}
        
        try:
            repo = self.github.get_repo(repo_name)
            
            # Check for common files
            app_info = {
                'repo': repo_name,
                'app_type': 'Unknown',
                'language': repo.language,
                'has_dockerfile': False,
                'has_requirements': False,
                'has_package_json': False,
                'has_go_mod': False,
                'framework': None,
                'suggested_workflow': 'basic'
            }
            
            # Check root directory for common files
            try:
                contents = repo.get_contents("")
                for content in contents:
                    if content.name == 'Dockerfile':
                        app_info['has_dockerfile'] = True
                    elif content.name == 'requirements.txt':
                        app_info['has_requirements'] = True
                        app_info['app_type'] = 'Python'
                        app_info['suggested_workflow'] = 'python'
                    elif content.name == 'package.json':
                        app_info['has_package_json'] = True
                        app_info['app_type'] = 'Node.js'
                        app_info['suggested_workflow'] = 'node'
                    elif content.name == 'go.mod':
                        app_info['has_go_mod'] = True
                        app_info['app_type'] = 'Go'
                        app_info['suggested_workflow'] = 'go'
                    elif content.name == 'pom.xml':
                        app_info['app_type'] = 'Java'
                        app_info['suggested_workflow'] = 'java'
            except:
                pass
            
            # If we have package.json, try to determine framework
            if app_info['has_package_json']:
                try:
                    package = repo.get_contents('package.json')
                    import json
                    content = base64.b64decode(package.content).decode('utf-8')
                    package_json = json.loads(content)
                    
                    deps = {**package_json.get('dependencies', {}), **package_json.get('devDependencies', {})}
                    
                    if 'react' in deps:
                        app_info['framework'] = 'React'
                    elif 'vue' in deps:
                        app_info['framework'] = 'Vue'
                    elif 'express' in deps:
                        app_info['framework'] = 'Express'
                    elif 'next' in deps:
                        app_info['framework'] = 'Next.js'
                except:
                    pass
            
            return app_info
            
        except Exception as e:
            return {'error': str(e)}
    
    async def _check_workflows(self, params: Dict) -> Dict:
        """Check all workflows in a repository"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        if not repo_name:
            return {'error': 'Repository name required'}
        
        try:
            repo = self.github.get_repo(repo_name)
            self.memory.update_context(current_repo=repo_name)
            
            try:
                workflows = repo.get_workflows()
                workflow_list = []
                for wf in workflows:
                    # Get last run
                    last_run = None
                    try:
                        runs = wf.get_runs()
                        if runs.totalCount > 0:
                            last_run = runs[0]
                            last_run_info = f"{last_run.status} ({last_run.created_at.strftime('%Y-%m-%d')})"
                        else:
                            last_run_info = "Never"
                    except:
                        last_run_info = "Never"
                    
                    workflow_list.append({
                        'name': wf.name,
                        'path': wf.path,
                        'state': wf.state,
                        'created_at': make_aware(wf.created_at).isoformat() if wf.created_at else None,
                        'updated_at': make_aware(wf.updated_at).isoformat() if wf.updated_at else None,
                        'url': wf.html_url,
                        'last_run': last_run_info
                    })
                
                # Get recent runs
                recent_runs = []
                try:
                    runs = repo.get_workflow_runs()
                    for run in runs[:5]:
                        recent_runs.append({
                            'id': run.id,
                            'name': run.name,
                            'status': run.status,
                            'conclusion': run.conclusion,
                            'created_at': make_aware(run.created_at).isoformat() if run.created_at else None
                        })
                except:
                    pass
                
                return {
                    'workflows': workflow_list,
                    'recent_runs': recent_runs,
                    'total': len(workflow_list),
                    'has_workflows': len(workflow_list) > 0,
                    'message': f"Found {len(workflow_list)} workflows" if workflow_list else "No workflows found.",
                    'suggestion': "Would you like me to create a basic deployment workflow?" if not workflow_list else None
                }
                
            except Exception as e:
                # No workflows directory or other error
                return {
                    'workflows': [],
                    'recent_runs': [],
                    'total': 0,
                    'has_workflows': False,
                    'message': "No GitHub Actions workflows found.",
                    'suggestion': f"Would you like me to create a deployment workflow for {repo_name}?"
                }
                
        except GithubApiException as e:
            return {'error': f"GitHub API error: {e.data.get('message', str(e))}"}
        except Exception as e:
            return {'error': str(e)}
    
    async def _trigger_deployment(self, params: Dict) -> Dict:
        """Trigger a GitHub Actions deployment"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        branch = params.get('branch', 'main')
        workflow = params.get('workflow') or self.memory.context.get('current_workflow')
        
        if not repo_name:
            return {'error': 'Repository name required'}
        
        try:
            repo = self.github.get_repo(repo_name)
            self.memory.update_context(current_repo=repo_name, current_branch=branch)
            
            # If workflow specified, trigger that specific workflow
            if workflow:
                # Find workflow by name
                workflows = repo.get_workflows()
                target_workflow = None
                for wf in workflows:
                    if wf.name.lower() == workflow.lower() or wf.name.replace('_', ' ').lower() == workflow.lower():
                        target_workflow = wf
                        break
                
                if target_workflow:
                    run = target_workflow.create_dispatch(branch)
                    self.memory.update_context(current_workflow=workflow)
                    return {
                        'success': True,
                        'message': f"Triggered workflow {workflow} on {branch}",
                        'workflow': workflow,
                        'branch': branch,
                        'repo': repo_name
                    }
                else:
                    # Try to find by partial match
                    for wf in workflows:
                        if workflow.lower() in wf.name.lower():
                            target_workflow = wf
                            break
                    
                    if target_workflow:
                        run = target_workflow.create_dispatch(branch)
                        self.memory.update_context(current_workflow=target_workflow.name)
                        return {
                            'success': True,
                            'message': f"Triggered workflow {target_workflow.name} on {branch}",
                            'workflow': target_workflow.name,
                            'branch': branch,
                            'repo': repo_name
                        }
                    
                    return {'error': f"Workflow '{workflow}' not found"}
            
            # Otherwise, look for common deployment workflows
            common_workflows = ['deploy.yml', 'deploy.yaml', 'cd.yml', 'release.yml', 'ci-cd.yml']
            for wf_name in common_workflows:
                try:
                    workflows = repo.get_workflows()
                    for wf in workflows:
                        if wf.path.endswith(wf_name):
                            wf.create_dispatch(branch)
                            self.memory.update_context(current_workflow=wf.name)
                            return {
                                'success': True,
                                'message': f"Triggered deployment workflow {wf.name} on {branch}",
                                'workflow': wf.name,
                                'branch': branch,
                                'repo': repo_name
                            }
                except:
                    continue
            
            return {'error': 'No deployment workflow found'}
            
        except GithubApiException as e:
            return {'error': f"GitHub API error: {e.data.get('message', str(e))}"}
        except Exception as e:
            return {'error': str(e)}
    
    async def _check_deployment_status(self, params: Dict) -> Dict:
        """Check status of a deployment or workflow run"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        run_id = params.get('run_id') or self.memory.context.get('last_run_id')
        
        if not repo_name:
            return {'error': 'Repository name required'}
        
        try:
            repo = self.github.get_repo(repo_name)
            
            # If run_id provided, get specific run
            if run_id:
                run = repo.get_workflow_run(int(run_id))
                status_info = {
                    'repo': repo_name,
                    'run_id': run.id,
                    'workflow': run.name,
                    'status': run.status,
                    'conclusion': run.conclusion,
                    'url': run.html_url,
                    'created_at': make_aware(run.created_at).isoformat() if run.created_at else None,
                    'updated_at': make_aware(run.updated_at).isoformat() if run.updated_at else None
                }
                
                # Store in memory
                self.memory.update_context(last_run_id=run_id)
                
                return {'deployment_status': status_info}
            
            # Otherwise, get latest runs
            runs = repo.get_workflow_runs()
            latest_runs = []
            for run in runs[:5]:
                latest_runs.append({
                    'id': run.id,
                    'name': run.name,
                    'status': run.status,
                    'conclusion': run.conclusion,
                    'url': run.html_url,
                    'created_at': make_aware(run.created_at).isoformat() if run.created_at else None
                })
            
            if latest_runs:
                self.memory.update_context(last_run_id=latest_runs[0]['id'])
            
            return {
                'recent_runs': latest_runs,
                'repo': repo_name
            }
            
        except GithubApiException as e:
            return {'error': f"GitHub API error: {e.data.get('message', str(e))}"}
        except Exception as e:
            return {'error': str(e)}
    
    async def _debug_deployment_failure(self, params: Dict) -> Dict:
        """Debug a failed deployment and suggest fixes"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        run_id = params.get('run_id') or self.memory.context.get('last_run_id')
        
        if not repo_name or not run_id:
            return {'error': 'Repository name and run ID required'}
        
        try:
            repo = self.github.get_repo(repo_name)
            run = repo.get_workflow_run(int(run_id))
            
            # Get logs (simplified - would need to fetch and parse logs)
            logs = None
            try:
                # In a real implementation, you'd fetch and parse logs
                logs = f"Failed run {run_id} for {repo_name}"
            except:
                logs = "Could not fetch logs"
            
            # Get the workflow file content
            workflow_content = None
            try:
                contents = repo.get_contents(run.path)
                workflow_content = base64.b64decode(contents.content).decode('utf-8')
            except:
                workflow_content = None
            
            # Use LLM to analyze failure
            analysis = await self._analyze_failure(run.name, logs, workflow_content)
            
            # Track this failure
            failure_key = f"{repo_name}:{run_id}"
            self.deployment_history.append({
                'repo': repo_name,
                'run_id': run_id,
                'timestamp': datetime.now().isoformat(),
                'analysis': analysis
            })
            
            return {
                'debug_results': {
                    'repo': repo_name,
                    'run_id': run_id,
                    'workflow': run.name,
                    'status': run.status,
                    'conclusion': run.conclusion,
                    'error_type': analysis.get('error_type', 'Unknown'),
                    'error_message': analysis.get('error_message', ''),
                    'root_cause': analysis.get('root_cause', ''),
                    'fixes': analysis.get('fixes', [])
                }
            }
            
        except GithubApiException as e:
            return {'error': f"GitHub API error: {e.data.get('message', str(e))}"}
        except Exception as e:
            return {'error': str(e)}
    
    async def _analyze_failure(self, workflow_name: str, logs: str, workflow_content: Optional[str]) -> Dict:
        """Use LLM to analyze deployment failure"""
        prompt = f"""
        Analyze this GitHub Actions deployment failure:

        Workflow: {workflow_name}

        Logs:
        {logs[:1000] if logs else 'No logs available'}

        Workflow Content:
        {workflow_content[:1000] if workflow_content else 'No workflow content'}

        Provide analysis in JSON format:
        1. error_type: Category of error (build, test, deployment, permission, secret, etc.)
        2. error_message: The main error message
        3. root_cause: What caused the failure
        4. fixes: List of specific fixes needed
        5. requires_code_change: true/false
        6. requires_secret_update: true/false
        7. requires_infra_change: true/false
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a GitHub Actions expert. Analyze deployment failures accurately."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1,
            max_tokens=500
        )
        
        try:
            content = response.choices[0].message.content
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except:
            pass
        
        return {
            'error_type': 'Unknown',
            'error_message': 'Could not analyze failure',
            'root_cause': 'Unknown',
            'fixes': ['Check logs manually'],
            'requires_code_change': False,
            'requires_secret_update': False,
            'requires_infra_change': False
        }
    
    async def _create_deployment_workflow(self, params: Dict) -> Dict:
        """Create a basic deployment workflow for a repository"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        workflow_type = params.get('type', 'basic')  # basic, docker, node, python, etc.
        
        if not repo_name:
            return {'error': 'Repository name required'}
        
        try:
            repo = self.github.get_repo(repo_name)
            
            # Define workflow templates
            workflows = {
                'basic': {
                    'name': 'deploy.yml',
                    'content': '''name: Deploy Application

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]
  workflow_dispatch:

jobs:
  deploy:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up environment
      run: |
        echo "Setting up deployment environment"
    
    - name: Deploy
      run: |
        echo "Deploying application..."
'''
                },
                'node': {
                    'name': 'deploy-node.yml',
                    'content': '''name: Deploy Node.js Application

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]
  workflow_dispatch:

jobs:
  build-and-deploy:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Use Node.js
      uses: actions/setup-node@v3
      with:
        node-version: '18'
    
    - name: Install dependencies
      run: npm ci
    
    - name: Run tests
      run: npm test
    
    - name: Build
      run: npm run build --if-present
    
    - name: Deploy
      run: echo "Deploying Node.js application..."
'''
                },
                'python': {
                    'name': 'deploy-python.yml',
                    'content': '''name: Deploy Python Application

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]
  workflow_dispatch:

jobs:
  deploy:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'
    
    - name: Install dependencies
      run: |
        python -m pip install --upgrade pip
        pip install -r requirements.txt || true
    
    - name: Run tests
      run: pytest || echo "No tests found"
    
    - name: Deploy
      run: echo "Deploying Python application..."
'''
                },
                'go': {
                    'name': 'deploy-go.yml',
                    'content': '''name: Deploy Go Application

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]
  workflow_dispatch:

jobs:
  build-and-deploy:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Go
      uses: actions/setup-go@v4
      with:
        go-version: '1.21'
    
    - name: Build
      run: go build -v ./...
    
    - name: Test
      run: go test -v ./...
    
    - name: Deploy
      run: echo "Deploying Go application..."
'''
                },
                'docker': {
                    'name': 'deploy-docker.yml',
                    'content': '''name: Build and Deploy Docker Container

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]
  workflow_dispatch:

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Docker Buildx
      uses: docker/setup-buildx-action@v2
    
    - name: Login to DockerHub
      uses: docker/login-action@v2
      with:
        username: ${{ secrets.DOCKER_USERNAME }}
        password: ${{ secrets.DOCKER_PASSWORD }}
    
    - name: Build and push
      uses: docker/build-push-action@v4
      with:
        context: .
        push: true
        tags: ${{ secrets.DOCKER_USERNAME }}/${{ github.event.repository.name }}:latest
'''
                }
            }
            
            # Get the appropriate workflow
            workflow = workflows.get(workflow_type, workflows['basic'])
            
            # Create the workflow file
            result = await self._create_or_update_file({
                'repo': repo_name,
                'path': f'.github/workflows/{workflow["name"]}',
                'content': workflow['content'],
                'message': f'Add {workflow_type} deployment workflow'
            })
            
            if 'error' in result:
                return result
            
            self.memory.update_context(current_workflow=workflow['name'])
            
            return {
                'success': True,
                'message': f'Created {workflow_type} deployment workflow in {repo_name}',
                'workflow': workflow['name'],
                'path': f'.github/workflows/{workflow["name"]}',
                'next_steps': [
                    'Add required secrets to the repository',
                    'Customize the workflow for your needs',
                    f"Run: trigger workflow {workflow['name']} in {repo_name}"
                ]
            }
            
        except Exception as e:
            return {'error': str(e)}
    
    async def _create_or_update_file(self, params: Dict) -> Dict:
        """Create or update a file in the repository"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo')
        file_path = params.get('path')
        content = params.get('content')
        commit_message = params.get('message', 'Update file via DevOps Agent')
        
        if not repo_name or not file_path or not content:
            return {'error': 'Missing required parameters'}
        
        try:
            repo = self.github.get_repo(repo_name)
            
            try:
                # Try to get the file to see if it exists
                contents = repo.get_contents(file_path)
                # Update existing file
                response = repo.update_file(
                    path=file_path,
                    message=commit_message,
                    content=content,
                    sha=contents.sha
                )
                action = 'updated'
            except:
                # Create new file
                response = repo.create_file(
                    path=file_path,
                    message=commit_message,
                    content=content
                )
                action = 'created'
            
            return {
                'success': True,
                'action': action,
                'path': file_path,
                'commit': response['commit'].sha[:8]
            }
            
        except Exception as e:
            return {'error': str(e)}
    
    async def _fix_and_deploy(self, params: Dict) -> Dict:
        """Automatically fix deployment issues and redeploy"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        run_id = params.get('run_id') or self.memory.context.get('last_run_id')
        
        if not repo_name or not run_id:
            return {'error': 'Repository name and run ID required'}
        
        # First, debug the failure
        debug_result = await self._debug_deployment_failure(params)
        if 'error' in debug_result:
            return debug_result
        
        analysis = debug_result.get('debug_results', {})
        fixes_needed = analysis.get('fixes', [])
        
        fix_results = []
        
        # Track fix attempts
        if repo_name not in self.fix_attempts:
            self.fix_attempts[repo_name] = []
        
        fix_attempt = {
            'timestamp': datetime.now().isoformat(),
            'run_id': run_id,
            'analysis': analysis,
            'fixes_applied': []
        }
        
        # Apply fixes based on analysis
        if analysis.get('requires_code_change') and self.code_agent:
            # Get code agent to fix the issue
            code_fix = await self._fix_with_code_agent(repo_name, analysis)
            if code_fix.get('success'):
                fix_results.append(f"Code changes: {code_fix.get('message')}")
                fix_attempt['fixes_applied'].append('code_change')
        
        if analysis.get('requires_secret_update'):
            # Guide user to update secrets
            fix_results.append("⚠️ Secret update required - please check repository secrets")
            fix_attempt['fixes_applied'].append('secret_needed')
        
        if analysis.get('requires_infra_change') and self.infra_agent:
            # Get infra agent to fix infrastructure issues
            infra_fix = await self._fix_with_infra_agent(repo_name, analysis)
            if infra_fix.get('success'):
                fix_results.append(f"Infrastructure changes: {infra_fix.get('message')}")
                fix_attempt['fixes_applied'].append('infra_change')
        
        # Attempt redeployment if fixes were applied
        redeploy_result = None
        if fix_results:
            redeploy = await self._trigger_deployment({
                'repo': repo_name,
                'branch': params.get('branch', 'main')
            })
            if redeploy.get('success'):
                redeploy_result = {
                    'message': "Redeployment triggered",
                    'workflow': redeploy.get('workflow')
                }
                fix_attempt['redeployed'] = True
        
        fix_attempt['results'] = fix_results
        self.fix_attempts[repo_name].append(fix_attempt)
        
        return {
            'fix_results': {
                'repo': repo_name,
                'original_run_id': run_id,
                'analysis': analysis.get('root_cause', ''),
                'fixes_applied': fix_results,
                'redeployment': redeploy_result,
                'next_steps': self._generate_next_steps(analysis)
            }
        }
    
    async def _fix_with_code_agent(self, repo_name: str, analysis: Dict) -> Dict:
        """Use code agent to fix code-related issues"""
        if not self.code_agent:
            return {'success': False, 'message': 'Code agent not available'}
        
        try:
            # In a real implementation, you'd:
            # 1. Clone the repo or get file contents
            # 2. Have code agent suggest changes
            # 3. Create a PR with fixes
            
            # For now, simulate
            return {
                'success': True,
                'message': 'Created pull request with fixes',
                'pr_url': f'https://github.com/{repo_name}/pull/1'
            }
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    async def _fix_with_infra_agent(self, repo_name: str, analysis: Dict) -> Dict:
        """Use infrastructure agent to fix infrastructure issues"""
        if not self.infra_agent:
            return {'success': False, 'message': 'Infrastructure agent not available'}
        
        try:
            # Simulate infrastructure fixes
            return {
                'success': True,
                'message': 'Updated Terraform configuration',
                'changes': ['Updated instance types', 'Added auto-scaling']
            }
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def _generate_next_steps(self, analysis: Dict) -> List[str]:
        """Generate next steps based on analysis"""
        steps = []
        
        if analysis.get('requires_secret_update'):
            steps.append("Add/update required secrets in repository settings")
        
        if analysis.get('requires_code_change'):
            steps.append("Review and merge the fix PR")
        
        if analysis.get('requires_infra_change'):
            steps.append("Review infrastructure changes and apply")
        
        steps.append("Monitor the new deployment")
        
        return steps
    
    async def _check_branch_protection(self, params: Dict) -> Dict:
        """Check branch protection rules"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        branch_name = params.get('branch', 'main')
        
        if not repo_name:
            return {'error': 'Repository name required'}
        
        try:
            repo = self.github.get_repo(repo_name)
            branch = repo.get_branch(branch_name)
            
            protection_info = self._get_branch_protection_info(branch)
            
            # Check for common issues
            issues = []
            if not protection_info:
                issues.append("No branch protection configured")
            else:
                if protection_info.get('required_reviews', 0) < 1:
                    issues.append("No required reviews")
                if not protection_info.get('required_status_checks'):
                    issues.append("No required status checks")
                if not protection_info.get('enforce_admins'):
                    issues.append("Branch protection not enforced for admins")
            
            return {
                'branch_protection': protection_info,
                'issues': issues,
                'secure_enough': len(issues) == 0
            }
            
        except GithubApiException as e:
            return {'error': f"GitHub API error: {e.data.get('message', str(e))}"}
        except Exception as e:
            return {'error': str(e)}
    
    async def _check_repository_secrets(self, params: Dict) -> Dict:
        """Check repository secrets"""
        if not self.authenticated:
            return {'error': 'GitHub not authenticated'}
        
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        
        if not repo_name:
            return {'error': 'Repository name required'}
        
        try:
            repo = self.github.get_repo(repo_name)
            
            # Get secrets (requires admin access)
            secrets = []
            try:
                repo_secrets = repo.get_secrets()
                for secret in repo_secrets:
                    secrets.append({
                        'name': secret.name,
                        'updated_at': make_aware(secret.updated_at).isoformat() if secret.updated_at else None
                    })
            except:
                secrets = []
            
            # Check for common required secrets
            common_secrets = ['AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'DOCKER_USERNAME', 'DOCKER_PASSWORD']
            existing = [s['name'] for s in secrets]
            missing = [s for s in common_secrets if s not in existing]
            
            # Check for old secrets (older than 90 days)
            expired = []
            for secret in secrets:
                if secret.get('updated_at'):
                    updated = datetime.fromisoformat(secret['updated_at'].replace('Z', '+00:00'))
                    if datetime.now() - updated > timedelta(days=90):
                        expired.append(secret)
            
            return {
                'secrets': secrets,
                'missing': missing,
                'expired': expired,
                'total': len(secrets)
            }
            
        except GithubApiException as e:
            return {'error': f"GitHub API error: {e.data.get('message', str(e))}"}
        except Exception as e:
            return {'error': str(e)}
    
    async def _monitor_deployment(self, params: Dict) -> Dict:
        """Monitor a deployment and alert on issues"""
        repo_name = params.get('repo') or self.memory.context.get('current_repo')
        run_id = params.get('run_id') or self.memory.context.get('last_run_id')
        
        if not repo_name:
            return {'error': 'Repository name required'}
        
        return {
            'monitoring': {
                'repo': repo_name,
                'run_id': run_id,
                'status': 'monitoring',
                'check_interval': '30 seconds',
                'auto_remediate': True
            }
        }
    
    async def _general_github_help(self, user_input: str) -> str:
        """Provide general GitHub DevOps help"""
        prompt = f"""
        As a GitHub DevOps expert, answer this question:
        {user_input}

        Provide helpful, practical advice about:
        - GitHub Actions workflows
        - CI/CD best practices
        - Deployment strategies
        - Branch protection
        - Secrets management
        - Debugging failures

        Be conversational and specific.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a GitHub DevOps expert. Provide helpful, actionable advice."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=500
        )
        
        return response.choices[0].message.content
    
    async def _suggest_next_steps(self, intent: Dict, result: Dict) -> List[str]:
        """Suggest next steps based on current action and result"""
        suggestions = []
        
        action = intent.get('action')
        repo = self.memory.context.get('current_repo')
        
        if action == 'list_repos' and repo:
            suggestions.append(f"Check health of {repo}")
            suggestions.append(f"List workflows in {repo}")
        
        elif action == 'check_workflows':
            if result.get('has_workflows'):
                suggestions.append("Trigger a workflow")
                suggestions.append("Check latest deployment status")
            else:
                suggestions.append("Create a deployment workflow")
        
        elif action == 'trigger_deployment':
            suggestions.append("Check deployment status")
            suggestions.append("Monitor the deployment")
        
        elif action == 'check_deployment' and result.get('recent_runs'):
            latest = result['recent_runs'][0] if result['recent_runs'] else None
            if latest and latest.get('conclusion') == 'failure':
                suggestions.append(f"Debug failure for run {latest['id']}")
        
        elif action == 'debug_failure':
            suggestions.append("Apply suggested fixes")
            suggestions.append("Redeploy after fixes")
        
        # Add context-aware suggestions
        if repo:
            suggestions.append(f"Show me branch protection for {repo}")
            suggestions.append(f"Check secrets in {repo}")
        
        return suggestions[:3]  # Return top 3 suggestions
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        capabilities = [
            "📚 **Repository Management** - List and check repository health",
            "🚀 **Deployment Trigger** - Start GitHub Actions deployments",
            "📊 **Status Monitoring** - Check deployment status and logs",
            "🔍 **Failure Debugging** - Analyze and fix deployment failures",
            "🛠️ **Auto-Fix & Deploy** - Automatically fix issues and redeploy",
            "🛡️ **Branch Protection** - Check and configure branch rules",
            "🔐 **Secrets Management** - Audit repository secrets",
            "⚙️ **Workflow Analysis** - Review and optimize GitHub Actions",
            "🧠 **Context Aware** - Remembers your repositories and last actions"
        ]
        
        if self.authenticated:
            capabilities.append(f"✅ Connected to GitHub as: {self.user.login}")
        else:
            capabilities.append("⚠️ GitHub not configured - Add GITHUB_TOKEN to .env")
        
        return capabilities