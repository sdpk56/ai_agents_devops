from typing import Dict, Any, List, Optional
import json
import os
import re
import base64
import asyncio
import httpx
from datetime import datetime
from pathlib import Path
import logging
from io import BytesIO
from PIL import Image
from openai import AsyncOpenAI
from app.config import settings

logger = logging.getLogger(__name__)


class TerraformMCPClient:
    """MCP Client for Terraform server via HTTP"""
    
    def __init__(self, server_url: str = None):
        self.server_url = server_url or os.getenv('TERRAFORM_MCP_URL', 'http://127.0.0.1:9090/mcp')
        self.client = None
        self.connected = False
        
        logger.info(f"Terraform MCP client initialized with URL: {self.server_url}")
    
    async def connect(self) -> bool:
        """Connect to Terraform MCP server via HTTP"""
        try:
            self.client = httpx.AsyncClient(timeout=30.0)
            
            # Test connection
            response = await self.client.get(f"{self.server_url}/health")
            if response.status_code == 200:
                self.connected = True
                logger.info(f"✅ Connected to Terraform MCP server")
                return True
            else:
                logger.warning(f"MCP health check failed: {response.status_code}")
                self.connected = False
                return False
                
        except Exception as e:
            logger.warning(f"MCP connection failed: {e}")
            self.connected = False
            return False
    
    async def generate_code(self, requirements: str) -> Dict:
        """Generate Terraform code using MCP"""
        if not self.connected or not self.client:
            return {'success': False, 'fallback': True}
        
        try:
            response = await self.client.post(
                f"{self.server_url}/tools/generate",
                json={"requirements": requirements},
                timeout=60.0
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                return {'success': False, 'fallback': True}
            
        except Exception as e:
            logger.warning(f"MCP generate failed: {e}")
            return {'success': False, 'fallback': True}
    
    async def close(self):
        """Close HTTP client"""
        if self.client:
            await self.client.aclose()
            self.connected = False


class ArchitectureImageManager:
    """Manages architecture diagram images"""
    
    def __init__(self, image_dir: str = "architecture"):
        possible_paths = [
            Path.cwd() / image_dir,
            Path(__file__).parent.parent.parent / image_dir,
            Path(__file__).parent / image_dir,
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
        """List all architecture images"""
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
                    'modified': datetime.fromtimestamp(img_path.stat().st_mtime).isoformat()
                })
        
        return sorted(images, key=lambda x: x['name'])
    
    def get_image_by_requirement(self, requirement_name: str) -> Optional[Dict]:
        """Get image by requirement name"""
        requirement_clean = requirement_name.lower().replace('.jpg', '').replace('.jpeg', '').replace('.png', '')
        
        for img in self.list_images():
            img_stem = Path(img['name']).stem.lower()
            if img_stem == requirement_clean or requirement_clean in img_stem:
                return img
        
        return None


class ArchitectureAnalyzer:
    """Analyzes architecture diagrams using GPT-4 Vision"""
    
    def __init__(self, openai_client: AsyncOpenAI):
        self.client = openai_client
    
    async def analyze_from_image(self, image_path: str) -> Dict:
        """Analyze architecture diagram"""
        try:
            # Read and encode image
            with open(image_path, 'rb') as f:
                image_data = f.read()
                base64_image = base64.b64encode(image_data).decode('utf-8')
            
            # Detect image type
            import imghdr
            image_type = imghdr.what(image_path) or 'png'
            
            prompt = """
            You are an AWS Solutions Architect analyzing infrastructure architecture diagrams.
            
            Analyze this diagram and provide a concise summary with:
            
            1. Project Name: Suggest a short name
            2. AWS Components: List the main AWS services shown
            3. Architecture Pattern: Microservices, Serverless, Three-tier, etc.
            4. Key Resources Needed: Compute, Storage, Networking
            5. Complexity: Low/Medium/High
            
            Keep it brief and actionable.
            """
            
            # Use GPT-4 Vision for image analysis
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",  # Correct vision model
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
                max_tokens=1000,
                temperature=0.1
            )
            
            analysis = response.choices[0].message.content
            
            # Parse structured info
            structured = self._parse_analysis(analysis)
            structured['project_name'] = self._extract_project_name(analysis, image_path)
            
            return {
                'success': True,
                'raw_analysis': analysis,
                'structured': structured
            }
            
        except Exception as e:
            logger.error(f"Error analyzing image: {e}")
            return {'success': False, 'error': str(e)}
    
    def _parse_analysis(self, analysis: str) -> Dict:
        """Parse analysis text into structured format"""
        structured = {
            'aws_components': [],
            'pattern': 'Unknown',
            'complexity': 'Medium',
            'resources': []
        }
        
        # Extract pattern
        if 'microservices' in analysis.lower():
            structured['pattern'] = 'Microservices'
        elif 'serverless' in analysis.lower():
            structured['pattern'] = 'Serverless'
        elif 'three-tier' in analysis.lower():
            structured['pattern'] = 'Three-Tier'
        
        # Extract complexity
        if 'low' in analysis.lower() and 'complexity' in analysis.lower():
            structured['complexity'] = 'Low'
        elif 'high' in analysis.lower() and 'complexity' in analysis.lower():
            structured['complexity'] = 'High'
        
        # Extract components
        components = ['EC2', 'S3', 'RDS', 'Lambda', 'VPC', 'ALB', 'API Gateway', 'DynamoDB']
        for comp in components:
            if comp.lower() in analysis.lower():
                structured['aws_components'].append(comp)
        
        return structured
    
    def _extract_project_name(self, analysis: str, source: str) -> str:
        """Extract project name"""
        lines = analysis.split('\n')
        for line in lines[:10]:
            if 'Project Name' in line or 'project name' in line.lower():
                parts = line.split(':')
                if len(parts) > 1:
                    name = parts[1].strip().strip('*').strip()
                    if name and len(name) < 50:
                        return name.replace(' ', '_').lower()
        
        source_name = Path(source).stem
        return f"{source_name}_infra".lower()


class TerraformGenerator:
    """Generates Terraform code"""
    
    def __init__(self, openai_client: AsyncOpenAI, mcp_client: TerraformMCPClient = None):
        self.client = openai_client
        self.mcp = mcp_client
        self.output_base = Path("generated_terraform")
        self.output_base.mkdir(exist_ok=True)
    
    async def generate_from_analysis(self, analysis: Dict, requirement_name: str = None) -> Dict:
        """Generate Terraform code"""
        
        structured = analysis.get('structured', {})
        project_name = structured.get('project_name', requirement_name or 'infrastructure')
        project_name = re.sub(r'[^a-zA-Z0-9_-]', '_', project_name)
        
        project_dir = self.output_base / project_name
        project_dir.mkdir(exist_ok=True)
        
        # Build prompt for Terraform generation
        prompt = f"""
        Based on the architecture analysis, generate a Terraform module for AWS:
        
        Architecture Pattern: {structured.get('pattern', 'Unknown')}
        Components: {', '.join(structured.get('aws_components', []))}
        Complexity: {structured.get('complexity', 'Medium')}
        
        Generate these files:
        1. main.tf - Main resources
        2. variables.tf - Input variables
        3. outputs.tf - Output values
        4. terraform.tfvars.example - Example values
        5. README.md - Documentation
        
        Return each file as: FILE: filename\n```hcl\ncontent\n```
        """
        
        # Try MCP if available
        if self.mcp and self.mcp.connected:
            try:
                mcp_result = await self.mcp.generate_code(prompt)
                if mcp_result.get('success') and mcp_result.get('code'):
                    files = self._parse_files(mcp_result.get('code', ''), project_dir)
                    if files:
                        return self._create_result(project_name, project_dir, files, 'mcp')
            except Exception as e:
                logger.warning(f"MCP failed: {e}")
        
        # Fallback to LLM
        logger.info("Using LLM for Terraform generation")
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a Terraform expert. Generate complete modules."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2,
            max_tokens=3500
        )
        
        files = self._parse_files(response.choices[0].message.content, project_dir)
        
        return self._create_result(project_name, project_dir, files, 'llm')
    
    def _parse_files(self, content: str, output_dir: Path) -> List[Dict]:
        """Parse and write files"""
        files_written = []
        
        pattern = r'FILE:\s*([^\n]+)\n```(?:\w+)?\n(.*?)```'
        matches = re.findall(pattern, content, re.DOTALL)
        
        for filename, file_content in matches:
            filepath = output_dir / filename.strip()
            filepath.write_text(file_content.strip(), encoding='utf-8')
            files_written.append({
                'filename': filename.strip(),
                'path': str(filepath),
                'size': len(file_content)
            })
        
        if not files_written:
            filepath = output_dir / "main.tf"
            filepath.write_text(content.strip(), encoding='utf-8')
            files_written.append({
                'filename': 'main.tf',
                'path': str(filepath),
                'size': len(content)
            })
        
        return files_written
    
    def _create_result(self, project_name: str, project_dir: Path, files: List[Dict], source: str) -> Dict:
        """Create result dictionary"""
        return {
            'success': True,
            'project_name': project_name,
            'project_path': str(project_dir),
            'files': files,
            'source': source,
            'terraform_commands': [
                f"cd {project_dir}",
                "terraform init",
                "terraform plan",
                "terraform apply"
            ]
        }


class EnhancedInfrastructureAgent:
    """Enhanced Infrastructure Agent"""
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.image_manager = ArchitectureImageManager("architecture")
        self.mcp_client = TerraformMCPClient()
        self.analyzer = ArchitectureAnalyzer(self.client)
        self.generator = TerraformGenerator(self.client, self.mcp_client)
        
        # Start MCP connection in background
        asyncio.create_task(self._init_mcp())
        
        logger.info("🚀 Enhanced Infrastructure Agent initialized")
    
    async def _init_mcp(self):
        """Initialize MCP connection"""
        await self.mcp_client.connect()
    
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """Process user request"""
        try:
            input_lower = user_input.lower()
            
            # List images
            if 'list' in input_lower and ('architecture' in input_lower or 'image' in input_lower):
                return await self._list_images()
            
            # Analyze requirement
            if ('analyze' in input_lower or 'generate' in input_lower) and ('requirement' in input_lower or '.jpg' in input_lower):
                return await self._analyze_requirement(user_input)
            
            # General help
            return await self._general_help(user_input)
            
        except Exception as e:
            logger.error(f"Error: {e}")
            return {
                'success': False,
                'response': f"Error: {str(e)}"
            }
    
    async def _list_images(self) -> Dict:
        """List available images"""
        images = self.image_manager.list_images()
        
        if not images:
            return {
                'success': True,
                'response': "📁 No architecture images found.\n\nPlease add images to the 'architecture' folder.\n\nSupported: .jpg, .jpeg, .png"
            }
        
        lines = ["📁 Available Architecture Diagrams:\n"]
        for img in images:
            size_kb = img['size'] / 1024
            lines.append(f"• {img['name']} ({size_kb:.1f} KB)")
        
        lines.append("\n💡 Usage: 'analyze requirement1'")
        
        return {
            'success': True,
            'response': "\n".join(lines),
            'images': images
        }
    
    async def _analyze_requirement(self, user_input: str) -> Dict:
        """Analyze architecture requirement"""
        
        # Extract requirement name
        match = re.search(r'requirement(\d+)|(\w+\.(jpg|jpeg|png))', user_input.lower())
        if match:
            req_name = match.group(0)
        else:
            return {
                'success': True,
                'response': "Please specify which diagram to analyze.\n\nExample: 'analyze requirement1'\n\nType 'list architecture images' to see available diagrams."
            }
        
        # Get image
        image = self.image_manager.get_image_by_requirement(req_name)
        if not image:
            available = [img['name'] for img in self.image_manager.list_images()]
            return {
                'success': False,
                'response': f"Could not find '{req_name}'.\n\nAvailable: {', '.join(available) if available else 'None'}"
            }
        
        # Analyze image
        analysis = await self.analyzer.analyze_from_image(image['path'])
        if not analysis['success']:
            return {
                'success': False,
                'response': f"Failed to analyze image: {analysis.get('error', 'Unknown error')}"
            }
        
        # Generate Terraform
        terraform = await self.generator.generate_from_analysis(analysis, req_name)
        
        # Format response
        response = self._format_response(analysis, terraform, image)
        
        return {
            'success': True,
            'response': response,
            'terraform_path': terraform.get('project_path')
        }
    
    async def _general_help(self, user_input: str) -> Dict:
        """General help"""
        images = self.image_manager.list_images()
        mcp_status = "✅ Connected" if self.mcp_client.connected else "⚠️ Using LLM fallback"
        
        prompt = f"""
        User: {user_input}
        
        Available diagrams: {len(images)} image(s)
        MCP Status: {mcp_status}
        
        Guide the user on:
        1. How to list images: 'list architecture images'
        2. How to analyze a diagram: 'analyze requirement1'
        3. Terraform best practices
        
        Be helpful and concise.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an Infrastructure expert. Help with Terraform and AWS."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=500
        )
        
        return {
            'success': True,
            'response': response.choices[0].message.content
        }
    
    def _format_response(self, analysis: Dict, terraform: Dict, image: Dict) -> str:
        """Format response"""
        
        structured = analysis.get('structured', {})
        source = "🚀 MCP" if terraform.get('source') == 'mcp' else "🤖 LLM"
        
        lines = [
            "🏗️ **Architecture Analysis**",
            "=" * 45,
            "",
            f"**Image:** {image['name']}",
            f"**Project:** {terraform.get('project_name', 'Unknown')}",
            f"**Pattern:** {structured.get('pattern', 'Unknown')}",
            f"**Complexity:** {structured.get('complexity', 'Medium')}",
            f"**Generator:** {source}",
            "",
            "**Components Detected:**"
        ]
        
        if structured.get('aws_components'):
            for comp in structured['aws_components']:
                lines.append(f"  • {comp}")
        else:
            lines.append("  • Check the generated code for full details")
        
        lines.append("")
        lines.append("=" * 45)
        lines.append("📁 **Terraform Module Generated**")
        lines.append("=" * 45)
        lines.append(f"\n**Location:** `{terraform.get('project_path')}`")
        lines.append("")
        lines.append("**Files Created:**")
        
        for f in terraform.get('files', []):
            lines.append(f"  • `{f['filename']}` ({f['size']} bytes)")
        
        lines.append("")
        lines.append("**Next Steps:**")
        for cmd in terraform.get('terraform_commands', []):
            lines.append(f"  ```bash\n  {cmd}\n  ```")
        
        return "\n".join(lines)
    
    def get_capabilities(self) -> List[str]:
        """Return capabilities"""
        images = self.image_manager.list_images()
        mcp_status = "Connected" if self.mcp_client.connected else "Using LLM fallback"
        
        return [
            f"🤖 Terraform MCP - {mcp_status}",
            f"📁 {len(images)} architecture diagram(s) available",
            "🏗️ Diagram Analysis with GPT-4 Vision",
            "📝 Terraform Module Generation",
            "🎯 Commands: 'list architecture images', 'analyze requirement1'"
        ]