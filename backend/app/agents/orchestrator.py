from typing import Dict, List, Any, Optional
import json
import asyncio
from openai import AsyncOpenAI
from app.config import settings

class OrchestratorAgent:
    """
    Main orchestrator that coordinates all DevOps agents
    """
    
    def __init__(self, agents: Dict[str, Any]):
        self.agents = agents
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.context = {}
        
    async def process_request(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """
        Process user request and delegate to appropriate agents
        """
        try:
            # Analyze intent
            intent = await self._analyze_intent(user_input)
            
            # Determine required agents
            required_agents = self._determine_agents(intent)
            
            # Delegate tasks
            results = {}
            for agent_id in required_agents:
                if agent_id in self.agents:
                    result = await self.agents[agent_id].process(user_input, context or {})
                    results[agent_id] = result
            
            # Synthesize response
            response = await self._synthesize_response(user_input, results, intent)
            
            return {
                'success': True,
                'response': response,
                'agents_used': required_agents,
                'results': results
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _analyze_intent(self, user_input: str) -> Dict:
        """Analyze user intent using LLM"""
        try:
            prompt = f"""
            Analyze the following DevOps request and determine:
            1. Primary domain (code/infra/k8s/aws/monitoring/security/incident)
            2. Required actions (as a list)
            3. Complexity level (low/medium/high)
            
            Request: {user_input}
            
            Return as JSON with keys: domain, actions, complexity
            """
            
            response = await self.client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": "You are a DevOps expert. Return only valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1
            )
            
            # Parse JSON from response
            content = response.choices[0].message.content
            # Extract JSON if wrapped in markdown
            if '```json' in content:
                content = content.split('```json')[1].split('```')[0]
            elif '```' in content:
                content = content.split('```')[1].split('```')[0]
                
            return json.loads(content.strip())
            
        except Exception as e:
            # Fallback intent
            return {
                'domain': 'general',
                'actions': ['analyze'],
                'complexity': 'low'
            }
    
    def _determine_agents(self, intent: Dict) -> List[str]:
        """Determine which agents are needed"""
        domain = intent.get('domain', 'general')
        
        domain_map = {
            'code': ['code'],
            'infra': ['infra', 'aws'],
            'k8s': ['kubernetes', 'monitoring'],
            'aws': ['aws', 'security'],
            'monitoring': ['monitoring', 'incident'],
            'security': ['security', 'aws'],
            'incident': ['incident', 'monitoring', 'security'],
            'general': ['orchestrator']
        }
        
        return domain_map.get(domain, ['orchestrator'])
    
    async def _synthesize_response(self, user_input: str, results: Dict, intent: Dict) -> str:
        """Synthesize final response from agent results"""
        try:
            prompt = f"""
            Synthesize a comprehensive response from multiple DevOps agents.
            
            Original request: {user_input}
            Intent: {json.dumps(intent)}
            Agent results: {json.dumps(results, default=str)}
            
            Provide a unified, helpful response that addresses the user's request.
            Include specific details from the agent results.
            """
            
            response = await self.client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": "You are a helpful DevOps assistant that synthesizes information from multiple sources."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            return f"Error synthesizing response: {str(e)}"