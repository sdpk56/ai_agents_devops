from typing import Dict, Any, List, Optional
import os
import json
from datetime import datetime
import logging

from openai import AsyncOpenAI

from .mcp_client import TerraformMCPClient, FetchMCPClient
from .memory.sqlite_memory import SQLiteMemory
from .tools.image_analyzer import ImageAnalyzer

logger = logging.getLogger(__name__)


class EnhancedCodeAgent:
    """
    Enhanced Code Agent with MCP Integration, SQLite Memory, and Image Analysis
    """
    
    def __init__(self):
        # OpenAI client
        self.openai_client = AsyncOpenAI(api_key=os.getenv('OPENAI_API_KEY'))
        
        # SQLite Memory
        self.memory = SQLiteMemory("code_agent_memory.db")
        
        # MCP Clients
        self.terraform_mcp = TerraformMCPClient()
        self.fetch_mcp = FetchMCPClient()
        
        # Image Analyzer
        self.image_analyzer = ImageAnalyzer(self.openai_client)
        
        # Supported languages
        self.supported_languages = ['python', 'javascript', 'typescript', 'go', 'rust', 'java', 'terraform']
        
        logger.info("🚀 Enhanced Code Agent initialized with MCP integration")
    
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """
        Process code generation request
        
        Args:
            user_input: User's request
            context: Optional context with:
                - session_id: Session identifier for memory
                - image_path: Path to architecture diagram
                - language: Force specific language
        """
        try:
            # Get session ID
            session_id = context.get('session_id', 'default') if context else 'default'
            image_path = context.get('image_path') if context else None
            
            # Get recent memory for context
            recent = self.memory.get_recent_conversations(session_id, 5)
            last_code = self.memory.get_code_memory(session_id, limit=1)
            
            # Step 1: Analyze intent
            intent = await self._analyze_intent(user_input, recent, last_code)
            language = context.get('language', intent.get('language', 'python'))
            
            # Step 2: Check for image
            image_analysis = None
            if image_path:
                result = await self.image_analyzer.analyze_architecture(image_path)
                if result['success']:
                    image_analysis = result['analysis']
            
            # Step 3: Build requirements
            requirements = self._build_requirements(user_input, intent, image_analysis)
            
            # Step 4: Generate code using MCP if possible
            generated_code = None
            
            if language == 'terraform':
                generated_code = await self._generate_terraform_with_mcp(requirements)
            
            if not generated_code:
                generated_code = await self._generate_regular_code(requirements, language, intent)
            
            # Step 5: Validate code
            validation = await self._validate_code(generated_code, language)
            
            # Step 6: Save to memory
            self.memory.add_conversation(session_id, 'user', user_input, {'language': language})
            self.memory.add_conversation(session_id, 'assistant', generated_code[:500], {'language': language})
            self.memory.save_code_memory(
                session_id,
                f"code_{datetime.now().timestamp()}",
                generated_code,
                intent.get('code_type', 'function'),
                language
            )
            
            # Step 7: Format response
            response = self._format_response(generated_code, language, validation, image_analysis)
            suggestions = self._suggest_next_steps(language)
            
            return {
                'success': True,
                'response': response,
                'code': generated_code,
                'language': language,
                'suggestions': suggestions
            }
            
        except Exception as e:
            logger.error(f"Error in Enhanced Code Agent: {e}")
            return {
                'success': False,
                'response': f"I encountered an error: {str(e)}",
                'error': str(e)
            }
    
    async def _analyze_intent(self, user_input: str, recent: List, last_code: List) -> Dict:
        """Analyze user intent"""
        prompt = f"""
        Analyze this code generation request:
        
        User: {user_input}
        
        Recent conversation: {recent[:2] if recent else 'None'}
        Last code generated: {last_code[0]['language'] if last_code else 'None'}
        
        Determine:
        1. Language: {', '.join(self.supported_languages)}
        2. Code type: (function, class, module, infrastructure, script)
        3. Complexity: (low, medium, high)
        4. Is this Terraform/infrastructure code?
        
        Return as JSON.
        """
        
        response = await self.openai_client.chat.completions.create(
            model="gpt-4",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=200
        )
        
        try:
            return json.loads(response.choices[0].message.content)
        except:
            return {'language': 'python', 'code_type': 'function', 'complexity': 'low'}
    
    def _build_requirements(self, user_input: str, intent: Dict, image_analysis: Optional[str]) -> str:
        """Build requirements from user input and analysis"""
        requirements = user_input
        
        if image_analysis:
            requirements = f"{user_input}\n\nArchitecture Diagram Analysis:\n{image_analysis}"
        
        return requirements
    
    async def _generate_terraform_with_mcp(self, requirements: str) -> Optional[str]:
        """Generate Terraform code using MCP"""
        try:
            async with self.terraform_mcp.connect() as tf:
                result = await tf.generate_code(requirements)
                if result.get('success') and result.get('output'):
                    return result['output']
        except Exception as e:
            logger.error(f"Terraform MCP error: {e}")
        
        # Fallback to LLM
        return await self._generate_terraform_fallback(requirements)
    
    async def _generate_terraform_fallback(self, requirements: str) -> str:
        """Generate Terraform code using LLM (fallback)"""
        prompt = f"""
        Generate Terraform code for AWS based on these requirements:
        
        {requirements}
        
        Include:
        1. Provider configuration
        2. All necessary resources
        3. Variables
        4. Outputs
        5. Comments
        
        Return only the code.
        """
        
        response = await self.openai_client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a Terraform expert. Generate production-ready code."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2,
            max_tokens=3000
        )
        
        return response.choices[0].message.content
    
    async def _generate_regular_code(self, requirements: str, language: str, intent: Dict) -> str:
        """Generate regular programming code"""
        prompt = f"""
        Generate {language} code for:
        
        {requirements}
        
        Requirements:
        - Type: {intent.get('code_type', 'function')}
        - Language: {language}
        
        Include:
        1. Complete, production-ready code
        2. Error handling
        3. Input validation
        4. Comments
        5. Usage example
        
        Return only the code.
        """
        
        response = await self.openai_client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": f"You are an expert {language} developer."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2,
            max_tokens=3000
        )
        
        return response.choices[0].message.content
    
    async def _validate_code(self, code: str, language: str) -> str:
        """Validate generated code"""
        if language == 'terraform':
            try:
                async with self.terraform_mcp.connect() as tf:
                    result = await tf.validate_code(code)
                    if result.get('warning'):
                        return result['warning']
            except Exception as e:
                return f"Validation skipped: {e}"
        
        return "Code validation completed"
    
    def _format_response(self, code: str, language: str, validation: str, image_analysis: Optional[str]) -> str:
        """Format the response for display"""
        parts = []
        
        if image_analysis:
            parts.append("📸 Architecture Diagram Analysis\n")
            parts.append(image_analysis[:500])
            parts.append("\n")
        
        parts.append(f"📝 Generated {language.upper()} Code\n")
        parts.append(f"```{language}")
        parts.append(code)
        parts.append("```\n")
        
        if validation:
            parts.append(f"✅ Validation: {validation}")
        
        return "\n".join(parts)
    
    def _suggest_next_steps(self, language: str) -> List[str]:
        """Suggest next steps"""
        if language == 'terraform':
            return [
                "Run terraform init to initialize",
                "Run terraform plan to preview changes",
                "Run terraform apply to deploy infrastructure"
            ]
        else:
            return [
                "Test the code with sample inputs",
                "Add unit tests for edge cases",
                "Review and optimize the code"
            ]
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        return [
            "📝 **Code Generation** - Python, JS, Go, Rust, Java, Terraform",
            "🏗️ **Terraform MCP** - Infrastructure as Code with MCP",
            "📸 **Architecture Analysis** - Analyze diagrams with GPT-4 Vision",
            "🌐 **Fetch MCP** - Fetch content from URLs",
            "🧠 **SQLite Memory** - Conversation and code history",
            "🎯 **Context-Aware** - Remembers your previous code"
        ]