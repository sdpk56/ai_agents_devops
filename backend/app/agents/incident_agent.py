from typing import Dict, Any, List, Optional
import json
from openai import AsyncOpenAI
from app.config import settings

class IncidentAgent:
    """
    Incident response agent
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        
    async def process(self, user_input: str, context: Optional[Dict] = None) -> Dict:
        """Process incident-related requests"""
        try:
            request_type = self._determine_request_type(user_input)
            
            if request_type == 'respond':
                result = await self._respond_to_incident(user_input, context)
            elif request_type == 'analyze':
                result = await self._analyze_incident(user_input, context)
            elif request_type == 'rca':
                result = await self._perform_rca(user_input, context)
            elif request_type == 'playbook':
                result = await self._generate_playbook(user_input, context)
            elif request_type == 'report':
                result = await self._generate_report(user_input, context)
            else:
                result = await self._general_incident_help(user_input, context)
            
            return {
                'success': True,
                'type': request_type,
                **result
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def _determine_request_type(self, user_input: str) -> str:
        """Determine incident request type"""
        input_lower = user_input.lower()
        
        if any(word in input_lower for word in ['respond', 'fix', 'resolve', 'mitigate']):
            return 'respond'
        elif any(word in input_lower for word in ['analyze', 'investigate', 'examine']):
            return 'analyze'
        elif any(word in input_lower for word in ['rca', 'root cause', 'why']):
            return 'rca'
        elif any(word in input_lower for word in ['playbook', 'runbook', 'procedure']):
            return 'playbook'
        elif any(word in input_lower for word in ['report', 'postmortem', 'summary']):
            return 'report'
        else:
            return 'general'
    
    async def _respond_to_incident(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Provide incident response guidance"""
        prompt = f"""
        Provide incident response guidance for:
        
        {user_input}
        
        Include:
        1. Immediate mitigation steps
        2. Investigation procedures
        3. Communication templates
        4. Escalation criteria
        5. Recovery steps
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an incident response expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'guidance': response.choices[0].message.content,
            'steps': [
                '1. Isolate affected systems',
                '2. Collect evidence',
                '3. Notify stakeholders',
                '4. Begin investigation',
                '5. Implement fixes'
            ]
        }
    
    async def _analyze_incident(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Analyze an incident"""
        incident_data = {
            'title': 'API Gateway Outage',
            'start_time': '2024-01-15 09:30:00 UTC',
            'end_time': '2024-01-15 10:15:00 UTC',
            'duration': '45 minutes',
            'impact': 'All API requests failed, affecting 50,000 users',
            'root_cause': 'Database connection pool exhaustion'
        }
        
        prompt = f"""
        Analyze this incident:
        {json.dumps(incident_data, indent=2)}
        
        User query: {user_input}
        
        Provide incident analysis.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an incident analysis expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'analysis': response.choices[0].message.content,
            'incident': incident_data
        }
    
    async def _perform_rca(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Perform root cause analysis"""
        prompt = f"""
        Perform root cause analysis for:
        
        {user_input}
        
        Include:
        1. Timeline reconstruction
        2. Contributing factors
        3. Root cause identification
        4. Preventive measures
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an RCA expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'rca': response.choices[0].message.content,
            'root_cause': 'Database connection pool exhaustion',
            'contributing_factors': ['No monitoring alert', 'Traffic spike']
        }
    
    async def _generate_playbook(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Generate incident response playbook"""
        prompt = f"""
        Generate an incident response playbook for:
        
        {user_input}
        
        Include response steps and procedures.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a playbook author."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'playbook': response.choices[0].message.content
        }
    
    async def _generate_report(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Generate incident report"""
        prompt = f"""
        Generate an incident report for:
        
        {user_input}
        
        Include executive summary and action items.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a technical writer."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        return {
            'report': response.choices[0].message.content
        }
    
    async def _general_incident_help(self, user_input: str, context: Optional[Dict]) -> Dict:
        """Provide general incident assistance"""
        prompt = f"""
        Provide incident management guidance for:
        
        {user_input}
        
        Include best practices and recommendations.
        """
        
        response = await self.client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are an incident management expert."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )
        
        return {
            'advice': response.choices[0].message.content
        }
    
    def get_capabilities(self) -> List[str]:
        """Return agent capabilities"""
        return [
            'Incident response',
            'Incident analysis',
            'Root cause analysis',
            'Playbook generation',
            'Incident reporting'
        ]