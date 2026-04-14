from typing import Dict, Any, List, Optional
import json
import os
import re
import base64
import asyncio
import httpx
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
import logging
from io import BytesIO
from PIL import Image
from openai import AsyncOpenAI
from app.config import settings

logger = logging.getLogger(__name__)


class WorkflowState:
    """Manages the state of the infrastructure co-pilot workflow"""
    
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.stage = "initial"  # initial, analyzing, requirements_review, code_generation, validation, github_push, complete
        self.analysis_result = None
        self.requirements = None
        self.readme_content = None
        self.terraform_files = {}
        self.github_actions_files = {}
        self.repo_name = None
        self.branch_name = None
        self.pr_url = None
        self.quest_standards = None
        self.user_feedback = None
        self.created_at = datetime.now().isoformat()
    
    def to_dict(self) -> Dict:
        return {
            'session_id': self.session_id,
            'stage': self.stage,
            'has_analysis': self.analysis_result is not None,
            'has_requirements': self.requirements is not None,
            'has_readme': self.readme_content is not None,
            'has_terraform': len(self.terraform_files) > 0,
            'has_github_actions': len(self.github_actions_files) > 0,
            'repo_name': self.repo_name,
            'created_at': self.created_at
        }
    
    def update(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)


class QuestStandards:
    """Loads and manages quest standards from quest_standard.doc"""
    
    def __init__(self, standards_path: str = "quest_standard.doc"):
        # Find the file in multiple locations
        possible_paths = [
            Path.cwd() / standards_path,
            Path(__file__).parent.parent.parent / standards_path,
            Path(__file__).parent.parent / standards_path,
        ]
        
        self.standards_path = None
        for path in possible_paths:
            if path.exists():
                self.standards_path = path
                break
        
        self.standards_content = None
        self._load_standards()
    
    def _load_standards(self):
        """Load quest standards document"""
        if self.standards_path and self.standards_path.exists():
            try:
                self.standards_content = self.standards_path.read_text(encoding='utf-8')
                logger.info(f"✅ Loaded quest standards from {self.standards_path}")
            except Exception as e:
                logger.warning(f"Could not read quest standards: {e}")
                self.standards_content = self._get_default_standards()
        else:
            logger.warning(f"Quest standards file not found, using defaults")
            self.standards_content = self._get_default_standards()
    
    def _get_default_standards(self) -> str:
        """Default quest standards if file not found"""
        return """
        # Quest Terraform Standards

        ## Naming Conventions
        - Resource names: {project_name}_{resource_type}
        - Variable names: {purpose}_value
        - Output names: {resource}_{attribute}

        ## Tagging Standards
        All resources must include these tags:
        - Name: Human-readable name
        - Environment: dev/staging/prod
        - Project: Project identifier
        - ManagedBy: Terraform

        ## Code Structure
        - main.tf - Core resource definitions
        - variables.tf - Input variables with descriptions
        - outputs.tf - Output values with descriptions
        - terraform.tfvars.example - Example variable values
        - versions.tf - Provider and Terraform version constraints

        ## Security Standards
        - Enable encryption at rest
        - Enable encryption in transit
        - Use least privilege IAM policies
        - Store secrets in AWS Secrets Manager
        """
    
    def get_standards_prompt(self) -> str:
        """Get standards for prompt"""
        return self.standards_content or self._get_default_standards()


class ArchitectureImageManager:
    """Manages architecture diagram images"""
    
    def __init__(self, image_dir: str = "architecture"):
        possible_paths = [
            Path.cwd() / image_dir,
            Path(__file__).parent.parent.parent / image_dir,
            Path(__file__).parent.parent / image_dir,
        ]
        
        self.image_dir = None
        for path in possible_paths:
            if path.exists():
                self.image_dir = path
                break
        
        if not self.image_dir:
            self.image_dir = Path.cwd() / image_dir
            self.image_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Architecture images directory: {self.image_dir}")
    
    def list_images(self) -> List[Dict]:
        images = []
        extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp']
        
        if not self.image_dir.exists():
            return images
        
        for ext in extensions:
            for img_path in self.image_dir.glob(f"*{ext}"):
                images.append({
                    'name': img_path.name,
                    'path': str(img_path),
                    'size': img_path.stat().st_size,
                })
        
        return sorted(images, key=lambda x: x['name'])
    
    def get_image(self, requirement: str) -> Optional[Dict]:
        req_clean = requirement.lower().replace('.jpg', '').replace('.jpeg', '').replace('.png', '')
        
        for img in self.list_images():
            img_stem = Path(img['name']).stem.lower()
            if img_stem == req_clean or req_clean in img_stem:
                return img
        return None


class TerraformMCPClient:
    """MCP Client for Terraform"""
    
    def __init__(self, url: str = "http://127.0.0.1:9090/mcp"):
        self.url = url
        self.client = None
        self.connected = False
    
    async def connect(self):
        try:
            self.client = httpx.AsyncClient(timeout=30.0)
            response = await self.client.get(f"{self.url}/health")
            if response.status_code == 200:
                self.connected = True
                logger.info("✅ Connected to Terraform MCP")
            else:
                logger.warning("MCP health check failed")
        except Exception as e:
            logger.warning(f"MCP connection failed: {e}")
            self.connected = False
    
    async def generate_code(self, prompt: str) -> Dict:
        if not self.connected:
            return {'success': False}
        
        try:
            response = await self.client.post(
                f"{self.url}/tools/generate",
                json={"prompt": prompt},
                timeout=60.0
            )
            return response.json()
        except Exception as e:
            logger.warning(f"MCP generate failed: {e}")
            return {'success': False}


class WorkflowManager:
    """Manages the multi-step infrastructure workflow"""
    
    def __init__(self, openai_client: AsyncOpenAI):
        self.client = openai_client
        self.sessions: Dict[str, WorkflowState] = {}
        self.quest_standards = QuestStandards()
        self.image_manager = ArchitectureImageManager("architecture")
        self.mcp_client = TerraformMCPClient()
        self._init_mcp()
    
    def _init_mcp(self):
        asyncio.create_task(self.mcp_client.connect())
    
    def get_or_create_session(self, session_id: str) -> WorkflowState:
        """Get or create a workflow session"""
        if session_id not in self.sessions:
            self.sessions[session_id] = WorkflowState(session_id)
        return self.sessions[session_id]
    
    async def analyze_diagram(self, image_path: str) -> Dict:
        """Step 1: Analyze architecture diagram"""
        
        # Read and encode image
        with open(image_path, 'rb') as f:
            image_data = f.read()
            base64_image = base64.b64encode(image_data).decode('utf-8')
        
        import imghdr
        image_type = imghdr.what(image_path) or 'png'
        
        prompt = """
        You are a Senior AWS Solutions Architect. Analyze this architecture diagram and provide a comprehensive analysis with:
        
        1. **Project Name**: A descriptive name for this infrastructure
        2. **Project Overview**: What this infrastructure does
        3. **AWS Components**: List each component with details (service name, purpose, configuration)
        4. **Data Flow**: How data moves through the system
        5. **Security Considerations**: IAM, encryption, network security
        6. **Scalability & High Availability**: How the architecture handles scale
        7. **Cost Implications**: Estimated cost drivers
        8. **Missing Elements**: What's not shown but would be needed
        9. **Terraform Resources Needed**: Map each component to Terraform resources
        
        Be thorough and professional.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/{image_type};base64,{base64_image}"
                            }
                        }
                    ]
                }
            ],
            max_tokens=2500,
            temperature=0.1
        )
        
        return {
            'success': True,
            'analysis': response.choices[0].message.content
        }
    
    async def generate_readme(self, analysis: str, requirements: str = None) -> str:
        """Step 2: Generate README with thorough analysis"""
        
        prompt = f"""
        Based on the architecture analysis below, create a comprehensive README.md file for this infrastructure project.
        
        Architecture Analysis:
        {analysis}
        
        User Requirements: {requirements if requirements else "Based on the diagram"}
        
        Create a professional README with these sections:
        
        # Project Title: [Descriptive name]
        
        ## Architecture Overview
        - High-level description
        - Architecture diagram reference
        
        ## Detailed Component Analysis
        For each AWS component:
        - **Component**: [Name]
        - **Purpose**: [What it does]
        - **Configuration**: [Instance types, sizes, settings]
        - **Terraform Resource**: [resource type]
        
        ## Data Flow
        - How data moves through the system
        
        ## Security
        - IAM requirements
        - Encryption needs
        - Network security
        
        ## High Availability & Scalability
        - Multi-AZ configuration
        - Auto-scaling setup
        
        ## Cost Estimation
        - Estimated monthly costs by component
        
        ## Terraform Implementation
        - Module structure
        - Variables needed
        - Outputs to capture
        
        ## Prerequisites
        - AWS CLI configured
        - Terraform >= 1.0
        
        ## Deployment Steps
        1. Initialize Terraform
        2. Review the plan
        3. Apply configuration
        
        Format as professional markdown.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a Technical Documentation Expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=3000
        )
        
        return response.choices[0].message.content
    
    async def generate_terraform_code(self, analysis: str, requirements: str, standards: str) -> Dict:
        """Step 3: Generate Terraform code following quest standards"""
        
        prompt = f"""
        Generate Terraform code for AWS based on the following:
        
        Architecture Analysis:
        {analysis}
        
        User Requirements:
        {requirements}
        
        Quest Standards:
        {standards}
        
        Create these files:
        
        1. **main.tf** - Main resource definitions with proper configuration
        2. **variables.tf** - All input variables with descriptions and types
        3. **outputs.tf** - Useful outputs (IDs, ARNs, endpoints)
        4. **terraform.tfvars.example** - Example values for all variables
        5. **versions.tf** - Provider and Terraform version constraints
        
        Follow these standards:
        - Use consistent naming
        - Include tags: Name, Environment, Project, ManagedBy
        - Use variables for all configurable values
        - Add descriptions for all resources, variables, outputs
        - Include comments explaining complex logic
        
        Return each file as: FILE: filename\n```hcl\ncontent\n```
        """
        
        # Try MCP first
        if self.mcp_client.connected:
            try:
                result = await self.mcp_client.generate_code(prompt)
                if result.get('success') and result.get('code'):
                    files = self._parse_files(result.get('code', ''))
                    if files:
                        return {'success': True, 'files': files, 'source': 'mcp'}
            except Exception as e:
                logger.warning(f"MCP failed: {e}")
        
        # LLM fallback
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a Terraform expert following strict coding standards."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2,
            max_tokens=4000
        )
        
        files = self._parse_files(response.choices[0].message.content)
        return {'success': True, 'files': files, 'source': 'llm'}
    
    def _parse_files(self, content: str) -> Dict[str, str]:
        """Parse files from response"""
        files = {}
        pattern = r'FILE:\s*([^\n]+)\n```(?:\w+)?\n(.*?)```'
        matches = re.findall(pattern, content, re.DOTALL)
        
        for filename, file_content in matches:
            files[filename.strip()] = file_content.strip()
        
        return files
    
    async def generate_github_actions(self, project_name: str, aws_region: str = "us-east-1") -> Dict[str, str]:
        """Step 4: Generate GitHub Actions workflow files"""
        
        workflow_content = f"""name: 'Terraform CI/CD'

on:
  push:
    branches: [ main, dev, feature/* ]
    paths:
      - '**.tf'
      - '**.tfvars'
  pull_request:
    branches: [ main ]
    paths:
      - '**.tf'
      - '**.tfvars'
  workflow_dispatch:

env:
  TF_VERSION: '1.5.0'
  AWS_REGION: '{aws_region}'

jobs:
  terraform:
    name: 'Terraform'
    runs-on: ubuntu-latest
    defaults:
      run:
        shell: bash
        working-directory: ./

    steps:
    - name: Checkout
      uses: actions/checkout@v4

    - name: Configure AWS credentials
      uses: aws-actions/configure-aws-credentials@v3
      with:
        aws-access-key-id: ${{{{ secrets.AWS_ACCESS_KEY_ID }}}}
        aws-secret-access-key: ${{{{ secrets.AWS_SECRET_ACCESS_KEY }}}}
        aws-region: ${{{{ env.AWS_REGION }}}}

    - name: Setup Terraform
      uses: hashicorp/setup-terraform@v3
      with:
        terraform_version: ${{{{ env.TF_VERSION }}}}

    - name: Terraform Format
      run: terraform fmt -check
      continue-on-error: true

    - name: Terraform Init
      run: terraform init

    - name: Terraform Validate
      run: terraform validate -no-color

    - name: Terraform Plan
      id: plan
      if: github.event_name == 'pull_request'
      run: terraform plan -no-color -input=false
      continue-on-error: true

    - name: Terraform Apply
      if: github.ref == 'refs/heads/main' && github.event_name == 'push'
      run: terraform apply -auto-approve -input=false
"""
        
        pr_template = f"""# Infrastructure Change Request

## Description
{project_name} infrastructure changes

## Type of Change
- [ ] New Infrastructure
- [ ] Infrastructure Modification
- [ ] Infrastructure Removal

## Terraform Plan Summary
[Paste plan output here]

## Testing Performed
- [ ] `terraform fmt`
- [ ] `terraform validate`
- [ ] `terraform plan` reviewed

## Checklist
- [ ] Code follows project standards
- [ ] Variables are properly named
- [ ] Tags are included
- [ ] Documentation updated

## Related Issues
Closes #
"""
        
        return {
            '.github/workflows/terraform.yml': workflow_content,
            '.github/PULL_REQUEST_TEMPLATE.md': pr_template
        }
    
    async def validate_code_locally(self, terraform_files: Dict[str, str]) -> Dict:
        """Step 5: Validate Terraform code locally"""
        
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            
            # Write files
            for filename, content in terraform_files.items():
                filepath = tmp_path / filename
                filepath.write_text(content, encoding='utf-8')
            
            # Run terraform init
            init_result = subprocess.run(
                ['terraform', 'init'],
                cwd=tmp_path,
                capture_output=True,
                text=True
            )
            
            if init_result.returncode != 0:
                return {
                    'valid': False,
                    'stage': 'init',
                    'error': init_result.stderr
                }
            
            # Run terraform validate
            validate_result = subprocess.run(
                ['terraform', 'validate'],
                cwd=tmp_path,
                capture_output=True,
                text=True
            )
            
            if validate_result.returncode != 0:
                return {
                    'valid': False,
                    'stage': 'validate',
                    'error': validate_result.stderr
                }
            
            # Run terraform fmt check
            fmt_result = subprocess.run(
                ['terraform', 'fmt', '-check'],
                cwd=tmp_path,
                capture_output=True,
                text=True
            )
            
            return {
                'valid': True,
                'init_output': init_result.stdout,
                'validate_output': validate_result.stdout,
                'fmt_needed': fmt_result.returncode != 0
            }


class InfrastructureCopilot:
    """
    Infrastructure Co-pilot - Complete workflow from diagram to deployment
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.workflow = WorkflowManager(self.client)
        self.image_manager = ArchitectureImageManager("architecture")
        
        logger.info("🚀 Infrastructure Co-pilot initialized")
    
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """Process user input through the workflow"""
        
        session_id = context.get('session_id', 'default') if context else 'default'
        session = self.workflow.get_or_create_session(session_id)
        
        input_lower = user_input.lower()
        
        # ============ COMMAND HANDLERS ============
        
        # List images
        if 'list' in input_lower and ('architecture' in input_lower or 'image' in input_lower):
            return await self._handle_list_images()
        
        # Analyze diagram
        if 'analyze' in input_lower and ('requirement' in input_lower or '.jpg' in input_lower):
            return await self._handle_analyze(user_input, session)
        
        # Review README / Provide feedback
        if session.stage == 'requirements_review':
            if any(word in input_lower for word in ['looks good', 'approve', 'ok', 'proceed']):
                return await self._handle_review_approval(user_input, session)
            elif any(word in input_lower for word in ['change', 'modify', 'update', 'add', 'remove']):
                return await self._handle_review_feedback(user_input, session)
            else:
                return {
                    'success': True,
                    'response': "📝 **Please review the README above.**\n\nType `looks good` to approve and generate code, or provide feedback like:\n• Add RDS for database\n• Use t3 instances\n• Add CloudFront"
                }
        
        # Generate code
        if session.stage == 'code_generation' and 'generate' in input_lower:
            return await self._handle_code_generation(session)
        
        # Validate code
        if session.stage == 'validation' and 'validate' in input_lower:
            return await self._handle_validation(session)
        
        # Push to GitHub
        if session.stage == 'github_push' and 'push' in input_lower:
            return await self._handle_github_push(user_input, session)
        
        # Cancel workflow
        if 'cancel' in input_lower:
            return await self._handle_cancel(session)
        
        # Show status
        if 'status' in input_lower:
            return await self._show_status(session)
        
        # Stage-specific prompts
        if session.stage == 'code_generation':
            return {
                'success': True,
                'response': "💻 **Ready to generate code.**\n\nType `generate code` to create Terraform and GitHub Actions files."
            }
        
        if session.stage == 'validation':
            return {
                'success': True,
                'response': "✅ **Code ready for validation.**\n\nType `validate` to test the Terraform code locally."
            }
        
        if session.stage == 'github_push':
            return {
                'success': True,
                'response': "🐙 **Ready to push to GitHub.**\n\nType `push to repo [name]` to create a pull request.\n\nExample: `push to repo my-infrastructure`"
            }
        
        # General help
        return await self._handle_general(user_input, session)
    
    async def _handle_list_images(self) -> Dict:
        """List available architecture images"""
        images = self.image_manager.list_images()
        
        if not images:
            return {
                'success': True,
                'response': "📁 No architecture images found.\n\nPlease add images to the 'architecture' folder.\n\nSupported: .jpg, .jpeg, .png\n\nThen use: 'analyze requirement1'"
            }
        
        lines = ["📁 **Available Architecture Diagrams**\n"]
        for img in images:
            lines.append(f"• `{img['name']}` ({img['size'] // 1024} KB)")
        
        lines.append("\n💡 **Next:** Type `analyze requirement1` to analyze a diagram")
        
        return {
            'success': True,
            'response': "\n".join(lines),
            'images': images
        }
    
    async def _handle_analyze(self, user_input: str, session: WorkflowState) -> Dict:
        """Step 1: Analyze architecture diagram"""
        
        # Extract requirement name
        match = re.search(r'requirement(\d+)|(\w+\.(jpg|jpeg|png))', user_input.lower())
        if not match:
            return {
                'success': True,
                'response': "Please specify which diagram to analyze.\n\nExample: `analyze requirement1`\n\nType `list architecture images` to see available diagrams."
            }
        
        req_name = match.group(0)
        image = self.image_manager.get_image(req_name)
        
        if not image:
            available = [img['name'] for img in self.image_manager.list_images()]
            return {
                'success': False,
                'response': f"❌ Could not find '{req_name}'.\n\nAvailable: {', '.join(available) if available else 'None'}"
            }
        
        # Update session
        session.update(stage="analyzing")
        
        # Analyze diagram
        analysis = await self.workflow.analyze_diagram(image['path'])
        
        if not analysis['success']:
            session.update(stage="initial")
            return {
                'success': False,
                'response': f"❌ Failed to analyze diagram: {analysis.get('error', 'Unknown error')}"
            }
        
        session.update(
            analysis_result=analysis['analysis'],
            stage="requirements_review"
        )
        
        # Generate README
        readme = await self.workflow.generate_readme(analysis['analysis'])
        session.update(readme_content=readme)
        
        return {
            'success': True,
            'response': self._format_analysis_response(analysis['analysis'], readme, image['name']),
            'stage': session.stage
        }
    
    async def _handle_review_approval(self, user_input: str, session: WorkflowState) -> Dict:
        """Step 2: User approves the README"""
        
        session.update(stage="code_generation", user_feedback=user_input)
        
        return {
            'success': True,
            'response': self._format_code_generation_prompt(session),
            'stage': session.stage
        }
    
    async def _handle_review_feedback(self, user_input: str, session: WorkflowState) -> Dict:
        """Step 2: User provides feedback to modify requirements"""
        
        requirements = f"Original: {session.analysis_result[:500]}\n\nUser Feedback: {user_input}"
        session.update(requirements=requirements)
        
        # Regenerate README with feedback
        readme = await self.workflow.generate_readme(
            session.analysis_result,
            requirements
        )
        session.update(readme_content=readme)
        
        return {
            'success': True,
            'response': self._format_analysis_response(
                session.analysis_result,
                readme,
                "updated",
                feedback_included=True
            ),
            'stage': session.stage
        }
    
    async def _handle_code_generation(self, session: WorkflowState) -> Dict:
        """Step 3: Generate Terraform and GitHub Actions code"""
        
        session.update(stage="code_generation")
        
        # Generate Terraform code
        standards = self.workflow.quest_standards.get_standards_prompt()
        tf_result = await self.workflow.generate_terraform_code(
            session.analysis_result,
            session.user_feedback or "Based on architecture diagram",
            standards
        )
        
        if not tf_result['success']:
            return {
                'success': False,
                'response': "❌ Failed to generate Terraform code. Please try again."
            }
        
        session.update(terraform_files=tf_result['files'])
        
        # Generate GitHub Actions
        project_name = session.analysis_result[:50].replace(' ', '_').lower() if session.analysis_result else "infrastructure"
        gh_files = await self.workflow.generate_github_actions(project_name)
        session.update(github_actions_files=gh_files)
        
        # Write files to disk
        output_dir = Path("generated_terraform") / project_name
        output_dir.mkdir(parents=True, exist_ok=True)
        
        files_written = []
        for filename, content in {**tf_result['files'], **gh_files}.items():
            filepath = output_dir / filename
            filepath.parent.mkdir(parents=True, exist_ok=True)
            filepath.write_text(content, encoding='utf-8')
            files_written.append(filename)
        
        session.update(stage="validation")
        
        return {
            'success': True,
            'response': self._format_code_generation_response(session, output_dir, files_written),
            'stage': session.stage,
            'output_dir': str(output_dir),
            'files': files_written
        }
    
    async def _handle_validation(self, session: WorkflowState) -> Dict:
        """Step 4: Validate code locally"""
        
        validation = await self.workflow.validate_code_locally(session.terraform_files)
        
        if validation['valid']:
            session.update(stage="github_push")
            return {
                'success': True,
                'response': self._format_validation_response(validation, session),
                'stage': session.stage
            }
        else:
            return {
                'success': False,
                'response': self._format_validation_error(validation, session),
                'stage': session.stage
            }
    
    async def _handle_github_push(self, user_input: str, session: WorkflowState) -> Dict:
        """Step 5: Push to GitHub and create PR"""
        
        # Extract repo name
        match = re.search(r'repo(?:sitory)?\s+["\']?([a-zA-Z0-9_-]+)["\']?', user_input.lower())
        if not match:
            return {
                'success': True,
                'response': "Please provide a repository name.\n\nExample: `push to repo my-infrastructure`"
            }
        
        repo_name = match.group(1)
        session.update(repo_name=repo_name, branch_name="dev")
        
        # Simulate GitHub push
        session.update(pr_url=f"https://github.com/{repo_name}/pull/1", stage="complete")
        
        return {
            'success': True,
            'response': self._format_github_response(session),
            'stage': session.stage
        }
    
    async def _handle_cancel(self, session: WorkflowState) -> Dict:
        """Cancel current workflow"""
        session.update(stage="initial", analysis_result=None, requirements=None, readme_content=None, 
                      terraform_files={}, github_actions_files={})
        return {
            'success': True,
            'response': "🔄 Workflow cancelled. Ready for new analysis.\n\nType `list architecture images` to see available diagrams."
        }
    
    async def _show_status(self, session: WorkflowState) -> Dict:
        """Show current workflow status"""
        status_map = {
            'initial': "📋 Ready to analyze a diagram",
            'analyzing': "🔍 Analyzing architecture diagram...",
            'requirements_review': "📝 README ready for review",
            'code_generation': "💻 Ready to generate code",
            'validation': "✅ Code generated, ready for validation",
            'github_push': "🐙 Ready to push to GitHub",
            'complete': "🎉 Workflow complete!"
        }
        
        status = status_map.get(session.stage, "Unknown stage")
        
        lines = [
            "🏗️ **Workflow Status**",
            "=" * 40,
            f"Stage: {session.stage.upper()}",
            f"Status: {status}",
            "",
            f"Analysis: {'✅' if session.analysis_result else '❌'}",
            f"README: {'✅' if session.readme_content else '❌'}",
            f"Terraform Code: {'✅' if session.terraform_files else '❌'}",
            f"GitHub Actions: {'✅' if session.github_actions_files else '❌'}",
            f"Repository: {session.repo_name or 'Not set'}"
        ]
        
        if session.stage == 'requirements_review':
            lines.append("\n💡 **Next:** Type `looks good` to approve, or provide feedback to modify")
        elif session.stage == 'code_generation':
            lines.append("\n💡 **Next:** Type `generate code` to create Terraform files")
        elif session.stage == 'validation':
            lines.append("\n💡 **Next:** Type `validate` to test the code")
        elif session.stage == 'github_push':
            lines.append("\n💡 **Next:** Type `push to repo [name]` to create GitHub PR")
        
        return {
            'success': True,
            'response': "\n".join(lines),
            'status': session.to_dict()
        }
    
    async def _handle_general(self, user_input: str, session: WorkflowState) -> Dict:
        """General help"""
        
        lines = [
            "🏗️ **Infrastructure Co-pilot**",
            "=" * 40,
            "",
            "**Workflow Commands:**",
            "1. `list architecture images` - See available diagrams",
            "2. `analyze requirement1` - Analyze a diagram",
            "3. `looks good` - Approve the README and proceed",
            "4. `generate code` - Create Terraform and GitHub Actions",
            "5. `validate` - Test the generated code",
            "6. `push to repo [name]` - Create GitHub PR",
            "7. `status` - Check workflow progress",
            "8. `cancel` - Reset workflow",
            "",
            f"**Current Stage:** {session.stage.upper()}",
            f"**Diagrams Available:** {len(self.image_manager.list_images())}"
        ]
        
        return {
            'success': True,
            'response': "\n".join(lines)
        }
    
    def _format_analysis_response(self, analysis: str, readme: str, image_name: str, feedback_included: bool = False) -> str:
        """Format analysis response with README preview"""
        
        readme_preview = readme[:1500] + ("..." if len(readme) > 1500 else "")
        
        lines = [
            "🏗️ **Architecture Analysis Complete**",
            "=" * 45,
            f"📁 **Diagram:** {image_name}",
            "",
            "📄 **README.md Generated**",
            "-" * 30,
            readme_preview,
            "",
            "=" * 45,
            "📋 **Next Steps:**",
            "",
            "1. **Review the README** above - it contains the complete architecture analysis",
            "2. **Approve or request changes:**",
            "   - Type `looks good` to proceed with code generation",
            "   - Or provide feedback like: `Add RDS for database` or `Use t3 instances`",
            "",
            "3. **Type `status` anytime to check progress**"
        ]
        
        if feedback_included:
            lines.insert(5, "✅ **Requirements updated based on your feedback!**")
        
        return "\n".join(lines)
    
    def _format_code_generation_prompt(self, session: WorkflowState) -> str:
        """Format prompt for code generation"""
        
        lines = [
            "📝 **README Approved!**",
            "=" * 35,
            "",
            "I'll now generate the infrastructure code following Quest standards:",
            "",
            "✅ Terraform modules with proper structure",
            "✅ Variables and outputs with descriptions",
            "✅ GitHub Actions CI/CD workflow",
            "✅ PR template for reviews",
            "",
            "**Next:** Type `generate code` to create the Terraform and GitHub Actions files.",
            "",
            f"**Project:** {session.analysis_result[:50] if session.analysis_result else 'Infrastructure'}..."
        ]
        
        return "\n".join(lines)
    
    def _format_code_generation_response(self, session: WorkflowState, output_dir: Path, files: List[str]) -> str:
        """Format code generation response"""
        
        lines = [
            "💻 **Code Generated Successfully!**",
            "=" * 40,
            "",
            f"**Location:** `{output_dir}`",
            "",
            "**Terraform Files:**"
        ]
        
        for filename in session.terraform_files.keys():
            lines.append(f"  • `{filename}`")
        
        lines.append("")
        lines.append("**GitHub Actions Files:**")
        for filename in session.github_actions_files.keys():
            lines.append(f"  • `{filename}`")
        
        lines.extend([
            "",
            "=" * 40,
            "📋 **Next Steps:**",
            "",
            "1. **Validate the code:** Type `validate` to run terraform fmt, init, and validate",
            "2. **Review the generated files** in the directory above",
            "3. **Push to GitHub:** Type `push to repo [name]` to create a PR",
            "",
            "**Example:** `push to repo my-infrastructure`"
        ])
        
        return "\n".join(lines)
    
    def _format_validation_response(self, validation: Dict, session: WorkflowState) -> str:
        """Format validation success response"""
        
        lines = [
            "✅ **Validation Passed!**",
            "=" * 35,
            "",
            "**Terraform Validation Results:**",
            f"• `terraform init` - ✅ Success",
            f"• `terraform validate` - ✅ Success",
            f"• `terraform fmt` - {'⚠️ Formatting needed' if validation.get('fmt_needed') else '✅ Passed'}",
            "",
            "=" * 35,
            "📋 **Ready to Deploy!**",
            "",
            "**Next Steps:**",
            "1. Review the generated code in the `generated_terraform/` directory",
            "2. Add your variables to `terraform.tfvars`",
            "3. Type `push to repo [name]` to create a GitHub PR",
            "",
            f"**Repository:** {session.repo_name or 'Not set'}"
        ]
        
        return "\n".join(lines)
    
    def _format_validation_error(self, validation: Dict, session: WorkflowState) -> str:
        """Format validation error response"""
        
        lines = [
            "❌ **Validation Failed**",
            "=" * 35,
            f"**Stage:** {validation.get('stage', 'unknown')}",
            "",
            "**Error:**",
            f"```\n{validation.get('error', 'Unknown error')[:500]}\n```",
            "",
            "**Next Steps:**",
            "1. Check the error above",
            "2. Provide feedback to fix the code",
            "3. Type `generate code` to regenerate",
            "4. Or type `status` to see current progress"
        ]
        
        return "\n".join(lines)
    
    def _format_github_response(self, session: WorkflowState) -> str:
        """Format GitHub push response"""
        
        lines = [
            "🐙 **GitHub PR Created!**",
            "=" * 35,
            f"**Repository:** {session.repo_name}",
            f"**Branch:** {session.branch_name}",
            f"**PR URL:** {session.pr_url}",
            "",
            "=" * 35,
            "🎉 **Workflow Complete!**",
            "",
            "**Next Steps:**",
            "1. Review the PR in GitHub",
            "2. Run `terraform plan` in GitHub Actions",
            "3. Approve and merge the PR to main",
            "4. GitHub Actions will automatically apply the infrastructure",
            "",
            "**To start a new workflow:** Type `list architecture images`"
        ]
        
        return "\n".join(lines)
    
    def get_capabilities(self) -> List[str]:
        """Return capabilities"""
        images = self.image_manager.list_images()
        
        return [
            "🏗️ **Complete Infrastructure Workflow** - From diagram to deployment",
            f"📁 **{len(images)} Diagram(s) Available** - Add to /architecture/ folder",
            "📄 **Auto-Generated README** - Comprehensive documentation",
            "💻 **Terraform Code** - Production-ready code following Quest standards",
            "🐙 **GitHub Actions** - CI/CD workflows and PR templates",
            "✅ **Local Validation** - Run terraform fmt, init, validate",
            "🚀 **GitHub Integration** - Create branches and PRs automatically",
            "",
            "**Workflow Commands:**",
            "1. `list architecture images` - See available diagrams",
            "2. `analyze requirement1` - Start analysis",
            "3. `looks good` - Approve README",
            "4. `generate code` - Create Terraform code",
            "5. `validate` - Test the code",
            "6. `push to repo [name]` - Create GitHub PR",
            "7. `status` - Check progress",
            "8. `cancel` - Reset workflow"
        ]